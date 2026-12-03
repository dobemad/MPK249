#include "PluginProcessor.h"
#include "PluginEditor.h"

static juce::AudioProcessorValueTreeState::ParameterLayout makeParams()
{
    return { std::make_unique<juce::AudioParameterInt> (juce::ParameterID { "layout", 1 }, "Layout", 0,
                                                        MPKLayoutsProcessor::kMaxLayouts, 0) };
}

juce::String Layout::describe() const
{
    if (! live) return "stored preset #" + juce::String (slot);
    auto name = mpk::presetName (mpk::Bytes ((const uint8_t*) dump.getData(), (const uint8_t*) dump.getData() + dump.getSize()));
    return "live: " + juce::String (name) + (display.isNotEmpty() ? "  -> screen \"" + display + "\"" : juce::String());
}

MPKLayoutsProcessor::MPKLayoutsProcessor()
    : juce::AudioProcessor (BusesProperties().withOutput ("Output", juce::AudioChannelSet::stereo(), true)),
      sender ([this] (int i, LayoutSender::Job& j) { return buildJob (i, j); }),
      params (*this, nullptr, "MPK249Layouts", makeParams())
{
    params.addParameterListener ("layout", this);
}

MPKLayoutsProcessor::~MPKLayoutsProcessor()
{
    params.removeParameterListener ("layout", this);
    cancelPendingUpdate();
}

void MPKLayoutsProcessor::processBlock (juce::AudioBuffer<float>& buffer, juce::MidiBuffer& midi)
{
    buffer.clear();   // no sound: the plugin only listens
    for (const auto meta : midi)
    {
        const auto m = meta.getMessage();
        const int ch = channel.load(), cc = ccNumber.load();
        if (ch != 0 && m.getChannel() != ch) continue;
        int index = 0;
        if (usePC && m.isProgramChange()) index = m.getProgramChangeNumber() + 1;
        else if (cc >= 0 && m.isController() && m.getControllerNumber() == cc) index = m.getControllerValue();
        if (index > 0) midiRequest = index;
    }
    midi.clear();
    if (midiRequest.load() > 0) triggerAsyncUpdate();   // never touch MIDI ports on the audio thread
}

void MPKLayoutsProcessor::handleAsyncUpdate()
{
    const int index = midiRequest.exchange (0);
    if (index > 0) selectLayout (index);
}

void MPKLayoutsProcessor::selectLayout (int index)
{
    auto* p = params.getParameter ("layout");
    const float norm = p->convertTo0to1 ((float) index);
    if (std::abs (p->getValue() - norm) > 1.0e-6f)
        p->setValueNotifyingHost (norm);      // parameterChanged() applies it
    else
        apply (index);                        // same value again (e.g. the same Program Change): send anyway
}

void MPKLayoutsProcessor::parameterChanged (const juce::String&, float value)
{
    const int index = juce::roundToInt (value);
    if (index > 0) sender.request (index);
}

void MPKLayoutsProcessor::apply (int index) { sender.request (index); }

bool MPKLayoutsProcessor::buildJob (int index, LayoutSender::Job& job)
{
    const juce::ScopedLock sl (layoutLock);
    if (index < 1 || index > layouts.size()) return false;
    const auto& l = layouts.getReference (index - 1);
    job.label = l.label;
    if (! l.live)
    {
        job.messages = { mpk::selectPresetMessage (l.slot) };
        return true;
    }
    mpk::Bytes dump ((const uint8_t*) l.dump.getData(), (const uint8_t*) l.dump.getData() + l.dump.getSize());
    if (l.display.isNotEmpty()) dump = mpk::withDisplayName (dump, l.display.toStdString());
    job.messages = mpk::liveMessages (dump);
    return ! job.messages.empty();
}

juce::Array<Layout> MPKLayoutsProcessor::getLayouts() const { const juce::ScopedLock sl (layoutLock); return layouts; }
void MPKLayoutsProcessor::setLayouts (const juce::Array<Layout>& l) { const juce::ScopedLock sl (layoutLock); layouts = l; }

juce::String MPKLayoutsProcessor::addLiveLayout (const juce::File& file)
{
    juce::MemoryBlock data;
    if (! file.loadFileAsData (data)) return "Cannot read " + file.getFileName();
    mpk::Bytes bytes ((const uint8_t*) data.getData(), (const uint8_t*) data.getData() + data.getSize());
    if (! mpk::isPresetDump (bytes) || bytes.size() != mpk::kDumpSize)
        return file.getFileName() + " is not a single-preset dump (Send Program of ONE preset, not ALL)";
    if (bytes[3] != mpk::kMpk249)
        return file.getFileName() + ": live layouts are only measured on the MPK249";
    const juce::ScopedLock sl (layoutLock);
    if (layouts.size() >= kMaxLayouts) return "The list is full (128 layouts)";
    Layout l;
    l.label = file.getFileNameWithoutExtension();
    l.dump = data;
    layouts.add (l);
    return {};
}

void MPKLayoutsProcessor::addStoredLayout (int slot)
{
    const juce::ScopedLock sl (layoutLock);
    if (layouts.size() >= kMaxLayouts) return;
    Layout l;
    l.live = false;
    l.slot = juce::jlimit (1, 30, slot);
    l.label = "Preset " + juce::String (l.slot);
    layouts.add (l);
}

void MPKLayoutsProcessor::getStateInformation (juce::MemoryBlock& dest)
{
    juce::XmlElement root ("MPK249Layouts");
    root.setAttribute ("version", 1);
    root.setAttribute ("layout", juce::roundToInt (params.getRawParameterValue ("layout")->load()));
    root.setAttribute ("usePC", usePC.load());
    root.setAttribute ("channel", channel.load());
    root.setAttribute ("cc", ccNumber.load());
    root.setAttribute ("sendOnLoad", sendOnLoad.load());
    root.setAttribute ("port", sender.getPortName());
    for (const auto& l : getLayouts())
    {
        auto* e = root.createNewChildElement ("Layout");
        e->setAttribute ("label", l.label);
        e->setAttribute ("mode", l.live ? "live" : "slot");
        if (l.live)
        {
            e->setAttribute ("display", l.display);
            e->setAttribute ("dump", l.dump.toBase64Encoding());
        }
        else
            e->setAttribute ("slot", l.slot);
    }
    copyXmlToBinary (root, dest);
}

void MPKLayoutsProcessor::setStateInformation (const void* data, int size)
{
    auto xml = getXmlFromBinary (data, size);
    if (xml == nullptr || ! xml->hasTagName ("MPK249Layouts")) return;
    usePC = xml->getBoolAttribute ("usePC", true);
    channel = juce::jlimit (0, 16, xml->getIntAttribute ("channel", 0));
    ccNumber = juce::jlimit (-1, 127, xml->getIntAttribute ("cc", -1));
    sendOnLoad = xml->getBoolAttribute ("sendOnLoad", true);
    sender.setPortName (xml->getStringAttribute ("port"));
    juce::Array<Layout> list;
    for (auto* e : xml->getChildWithTagNameIterator ("Layout"))
    {
        Layout l;
        l.label = e->getStringAttribute ("label");
        l.live = e->getStringAttribute ("mode", "live") == "live";
        l.display = e->getStringAttribute ("display").substring (0, mpk::kNameLen);
        l.slot = juce::jlimit (1, 30, e->getIntAttribute ("slot", 1));
        if (l.live && ! l.dump.fromBase64Encoding (e->getStringAttribute ("dump"))) continue;
        list.add (l);
    }
    setLayouts (list);
    const int current = xml->getIntAttribute ("layout", 0);
    auto* p = params.getParameter ("layout");
    params.removeParameterListener ("layout", this);
    p->setValueNotifyingHost (p->convertTo0to1 ((float) current));
    params.addParameterListener ("layout", this);
    if (sendOnLoad && current > 0) sender.request (current);   // the project brings its keyboard back
}

juce::AudioProcessorEditor* MPKLayoutsProcessor::createEditor() { return new MPKLayoutsEditor (*this); }

juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter() { return new MPKLayoutsProcessor(); }
