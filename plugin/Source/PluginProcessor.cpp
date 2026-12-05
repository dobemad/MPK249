#include "PluginProcessor.h"
#include "BinaryData.h"
#include "PluginEditor.h"

static juce::AudioProcessorValueTreeState::ParameterLayout makeParams()
{
    juce::AudioProcessorValueTreeState::ParameterLayout l;
    l.add (std::make_unique<juce::AudioParameterInt> (juce::ParameterID { "layout", 1 }, "Layout", 0, MPKLayoutsProcessor::kMaxLayouts, 0));
    // "Send now": going from off to on sends the current layout again (used by the Ableton
    // script when you select the track, and by anyone who maps it to a button).
    l.add (std::make_unique<juce::AudioParameterBool> (juce::ParameterID { "send", 1 }, "Send now", false));
    return l;
}

juce::String Layout::describe() const
{
    if (! live) return "stored preset #" + juce::String (slot);
    auto name = mpk::presetName (mpk::Bytes ((const uint8_t*) dump.getData(), (const uint8_t*) dump.getData() + dump.getSize()));
    return "live: " + juce::String (name) + (display.isNotEmpty() ? "  -> screen \"" + display + "\"" : juce::String());
}

MPKLayoutsProcessor::MPKLayoutsProcessor()
   #if MPK_EFFECT
    // Effect version: audio in = audio out, untouched.
    : juce::AudioProcessor (BusesProperties().withInput ("Input", juce::AudioChannelSet::stereo(), true)
                                             .withOutput ("Output", juce::AudioChannelSet::stereo(), true)),
   #else
    : juce::AudioProcessor (BusesProperties().withOutput ("Output", juce::AudioChannelSet::stereo(), true)),
   #endif
      sender ([this] (int i, LayoutSender::Job& j) { return buildJob (i, j); }),
      params (*this, nullptr, "MPK249Layouts", makeParams())
{
    params.addParameterListener ("layout", this);
    params.addParameterListener ("send", this);
   #ifdef MPK_BUILD
    LayoutSender::writeLog (juce::String ("Plugin loaded, build ") + MPK_BUILD);
   #endif
    parameterListener.startThread();
}

MPKLayoutsProcessor::~MPKLayoutsProcessor()
{
    *alive = false;
    parameterListener.stopThread (2000);
    params.removeParameterListener ("layout", this);
    params.removeParameterListener ("send", this);
    cancelPendingUpdate();
}

void MPKLayoutsProcessor::processBlock (juce::AudioBuffer<float>& buffer, juce::MidiBuffer& midi)
{
   #if ! MPK_EFFECT
    buffer.clear();   // no sound: the plugin only listens (the effect version passes the audio through)
   #else
    juce::ignoreUnused (buffer);
   #endif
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
    if (tempoFollowsHost)
        if (auto* ph = getPlayHead())
            if (auto pos = ph->getPosition())
                if (auto bpm = pos->getBpm())
                {
                    const int rounded = juce::jlimit (30, 300, juce::roundToInt (*bpm));
                    if (hostBpm.exchange (rounded) != rounded) tempoChanged = true;
                }
    if (midiRequest.load() > 0 || tempoChanged.load()) triggerAsyncUpdate();   // never touch MIDI ports on the audio thread
}

void MPKLayoutsProcessor::handleAsyncUpdate()
{
    const int index = midiRequest.exchange (0);
    if (index > 0) selectLayout (index);
    if (tempoChanged.exchange (false)) sendTempoIfChanged();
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

void MPKLayoutsProcessor::parameterChanged (const juce::String& id, float value)
{
    if (id == "send")
    {
        if (value > 0.5f)
        {
            int index = juce::roundToInt (params.getRawParameterValue ("layout")->load());
            if (index <= 0)   // no layout chosen yet (Layout parameter 0): use the first one in the list
            {
                const juce::ScopedLock sl (layoutLock);
                index = layouts.isEmpty() ? 0 : 1;
            }
            if (index > 0)
                sender.request (index, "Send now, track " + getTrackName());
            else if (scaleGoesWithLayouts())
                sendPadScale();   // no layouts, but the pads follow Live's scale: send the scale alone
            else
                LayoutSender::writeLog ("Send now on track " + getTrackName() + ": the layout list is empty");
            resendTempo();   // also when the layout is skipped: the tempo may have been changed on the keyboard
        }
        return;
    }
    const int index = juce::roundToInt (value);
    if (index > 0) sender.request (index, "Layout parameter, track " + getTrackName());
}

void MPKLayoutsProcessor::apply (int index) { sender.request (index, "track " + getTrackName(), true); }

void MPKLayoutsProcessor::updateTrackProperties (const TrackProperties& properties)
{
    const juce::ScopedLock sl (trackLock);
    trackName = properties.name;
}

juce::String MPKLayoutsProcessor::getTrackName() const
{
    const juce::ScopedLock sl (trackLock);
    return trackName.isNotEmpty() ? "\"" + trackName + "\"" : juce::String ("?");
}

bool MPKLayoutsProcessor::buildJob (int index, LayoutSender::Job& job)
{
    const juce::ScopedLock sl (layoutLock);
    if (index < 1 || index > layouts.size()) return false;
    const auto& l = layouts.getReference (index - 1);
    job.label = l.label;
    if (! l.live)
    {
        job.messages = { mpk::selectPresetMessage (l.slot) };
        if (scaleGoesWithLayouts())
            for (auto& m : mpk::padScaleMessages (effectivePadScale())) job.messages.push_back (std::move (m));
        if (arpAfterLayout)
            for (auto& m : mpk::arpMessages (arp)) job.messages.push_back (std::move (m));
        if (tempoFollowsHost && hostBpm.load() > 0)
            job.messages.push_back (mpk::tempoMessage (hostBpm.load()));
        return true;
    }
    mpk::Bytes dump ((const uint8_t*) l.dump.getData(), (const uint8_t*) l.dump.getData() + l.dump.getSize());
    if (l.display.isNotEmpty()) dump = mpk::withDisplayName (dump, l.display.toStdString());
    job.messages = mpk::liveMessages (dump);
    if (job.messages.empty()) return false;
    job.messages.push_back (mpk::keysMessage (dump));   // keys channel and octave of this layout
    if (scaleGoesWithLayouts())   // folded into the layout's own writes: layout and scale arrive together
        job.messages = mpk::mergeRamWrites (std::move (job.messages), mpk::padScaleMessages (effectivePadScale()));
    if (arpAfterLayout)
        for (auto& m : mpk::arpMessages (arp)) job.messages.push_back (std::move (m));
    if (tempoFollowsHost && hostBpm.load() > 0)
        job.messages.push_back (mpk::tempoMessage (hostBpm.load()));
    return true;
}

namespace
{
    juce::CriticalSection liveScaleLock;
    bool liveScaleKnown = false;
    int liveScaleRoot = 0;
    std::vector<int> liveScaleSteps;
    juce::String liveScaleName;
}

void MPKLayoutsProcessor::setLiveScale (int root, const std::vector<int>& steps, const juce::String& name)
{
    const juce::ScopedLock sl (liveScaleLock);
    liveScaleKnown = true;
    liveScaleRoot = root;
    liveScaleSteps = steps;
    liveScaleName = name;
}

bool MPKLayoutsProcessor::getLiveScale (int& root, std::vector<int>& steps, juce::String& name)
{
    const juce::ScopedLock sl (liveScaleLock);
    if (! liveScaleKnown) return false;
    root = liveScaleRoot;
    steps = liveScaleSteps;
    name = liveScaleName;
    return true;
}

mpk::PadScale MPKLayoutsProcessor::effectivePadScale() const
{
    auto p = getPadScale();
    int root = 0;
    std::vector<int> steps;
    juce::String name;
    if (followLiveScale && getLiveScale (root, steps, name))
    {
        p.root = root;
        p.steps = steps;
        p.stepsName = name.isNotEmpty() ? name.toStdString() : std::string ("Live scale");
    }
    return p;
}

bool MPKLayoutsProcessor::scaleGoesWithLayouts() const
{
    int root = 0;
    std::vector<int> steps;
    juce::String name;
    return scaleAfterLayout || (followLiveScale && getLiveScale (root, steps, name));
}

mpk::PadScale MPKLayoutsProcessor::getPadScale() const { const juce::ScopedLock sl (layoutLock); return padScale; }
void MPKLayoutsProcessor::setPadScale (const mpk::PadScale& p) { const juce::ScopedLock sl (layoutLock); padScale = p; }

juce::String MPKLayoutsProcessor::describe (const mpk::PadScale& p)
{
    static const char* banks[] = { "bank A", "bank B", "bank C", "bank D", "all banks" };
    const juce::String name = p.steps.empty() ? juce::String (mpk::scales()[(size_t) p.scale].name) : juce::String (p.stepsName);
    auto text = juce::String (mpk::kNoteNames[juce::jlimit (0, 11, p.root)]) + " " + name + " on the pads ("
                + banks[juce::jlimit (0, 4, p.bank)] + ")";
    if (p.chordBank >= 0 && p.chordBank <= 3 && p.bank < 4 && p.chordBank != p.bank)
        text << ", chords on " << banks[p.chordBank];
    return text;
}

void MPKLayoutsProcessor::sendPadScale()
{
    const auto p = effectivePadScale();
    LayoutSender::Job job { describe (p), mpk::padScaleMessages (p) };
    job.key = "scale";
    sender.requestMessages (std::move (job));
}

mpk::Arp MPKLayoutsProcessor::getArp() const { const juce::ScopedLock sl (layoutLock); return arp; }

void MPKLayoutsProcessor::setArp (const mpk::Arp& a, bool sendNow)
{
    { const juce::ScopedLock sl (layoutLock); arp = a; }
    if (! sendNow) return;
    LayoutSender::Job job { "arpeggiator", mpk::arpMessages (a) };
    job.key = "arp";
    job.quiet = true;
    sender.requestMessages (std::move (job));
}

void MPKLayoutsProcessor::setTempoFollowsHost (bool on)
{
    tempoFollowsHost = on;
    sentBpm = 0;
    // Internal clock: the arpeggiator and note repeat run without the DAW's transport,
    // at the tempo the plugin writes. Off: back to the DAW's clock (External).
    LayoutSender::Job job { on ? "clock internal" : "clock external", { mpk::clockSourceMessage (! on) } };
    job.key = "clock";
    if (on && hostBpm.load() > 0)
    {
        job.messages.push_back (mpk::tempoMessage (hostBpm.load()));
        sentBpm = hostBpm.load();
    }
    sender.requestMessages (std::move (job));
}

void MPKLayoutsProcessor::resendTempo()
{
    const int bpm = hostBpm.load();
    if (! tempoFollowsHost || bpm <= 0) return;
    sentBpm = bpm;
    LayoutSender::Job job { "tempo " + juce::String (bpm) + " (track " + getTrackName() + ")",
                            { mpk::clockSourceMessage (false), mpk::tempoMessage (bpm) } };
    job.key = "tempo";
    sender.requestMessages (std::move (job));
}

void MPKLayoutsProcessor::sendTempoIfChanged()
{
    const int bpm = hostBpm.load();
    if (! tempoFollowsHost || bpm <= 0 || bpm == sentBpm) return;
    sentBpm = bpm;
    LayoutSender::Job job { "tempo " + juce::String (bpm), { mpk::tempoMessage (bpm) } };
    job.key = "tempo";
    job.quiet = true;
    sender.requestMessages (std::move (job));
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

void MPKLayoutsProcessor::editLayout (int index, const mpk::Bytes& dump, int changedOffset, int changedLength)
{
    {
        const juce::ScopedLock sl (layoutLock);
        if (index < 1 || index > layouts.size() || ! layouts.getReference (index - 1).live) return;
        layouts.getReference (index - 1).dump = juce::MemoryBlock (dump.data(), dump.size());
    }
    if (! liveEdit) return;
    if (sender.getLastApplied() != index) { selectLayout (index); return; }
    std::vector<mpk::Bytes> msgs;
    for (int i = 0; i < changedLength; ++i)
    {
        const int addr = mpk::ramAddress (changedOffset + i);
        if (addr >= 0 && (size_t) (changedOffset + i) < dump.size())
            msgs.push_back (mpk::ramWriteMessage (dump[3], addr, { dump[(size_t) (changedOffset + i)] }));
    }
    if (! msgs.empty()) sender.requestMessages ({ "Edit", std::move (msgs) });
}

void MPKLayoutsProcessor::setScreenName (int index, const juce::String& name)
{
    mpk::Bytes dump;
    {
        const juce::ScopedLock sl (layoutLock);
        if (index < 1 || index > layouts.size() || ! layouts.getReference (index - 1).live) return;
        auto& l = layouts.getReference (index - 1);
        l.display = name.substring (0, mpk::kNameLen);
        dump.assign ((const uint8_t*) l.dump.getData(), (const uint8_t*) l.dump.getData() + l.dump.getSize());
        dump = mpk::withDisplayName (dump, l.display.toStdString());
    }
    if (! liveEdit || dump.size() < mpk::kDumpSize) return;
    if (sender.getLastApplied() != index) { selectLayout (index); return; }
    sender.requestMessages ({ "Name", { mpk::ramWriteMessage (dump[3], 0, mpk::Bytes (dump.begin() + mpk::kNameDump,
                                                                                       dump.begin() + mpk::kNameDump + mpk::kNameLen)) } });
}

int MPKLayoutsProcessor::addLayoutFromDump (const juce::String& label, const mpk::Bytes& dump)
{
    const juce::ScopedLock sl (layoutLock);
    if (layouts.size() >= kMaxLayouts || ! mpk::isPresetDump (dump)) return 0;
    Layout l;
    l.label = label;
    const auto fixed = mpk::repairTail (dump);
    l.dump = juce::MemoryBlock (fixed.data(), fixed.size());
    layouts.add (l);
    return layouts.size();
}

void MPKLayoutsProcessor::addStoredLayout (int slot)
{
    {
        const juce::ScopedLock sl (layoutLock);
        if (layouts.size() >= kMaxLayouts) return;
        Layout l;
        l.live = false;
        l.slot = juce::jlimit (1, 30, slot);
        l.label = "Preset " + juce::String (l.slot);
        layouts.add (l);
    }
    // Ask the keyboard for the preset's name (it selects the slot for a moment, then goes back).
    slot = juce::jlimit (1, 30, slot);
    sender.requestRead ({ slot, true, [this, flag = alive, slot] (mpk::Bytes ram, juce::String) {
        if (! *flag || ram.size() < (size_t) mpk::kNameLen) return;
        juce::String name;
        for (int i = 0; i < mpk::kNameLen; ++i)
            if (ram[(size_t) i] >= 0x20 && ram[(size_t) i] < 0x7F) name += (juce::juce_wchar) ram[(size_t) i];
        name = name.trim();
        {
            const juce::ScopedLock sl (layoutLock);
            for (auto& l : layouts)
                if (! l.live && l.slot == slot && l.label == "Preset " + juce::String (slot))
                    l.label = juce::String (slot) + " " + name;
        }
        if (onLayoutsChanged) onLayoutsChanged();
    } });
}

void MPKLayoutsProcessor::makeEditable (int index, std::function<void (juce::String)> done)
{
    int slot = 0;
    {
        const juce::ScopedLock sl (layoutLock);
        if (index < 1 || index > layouts.size() || layouts.getReference (index - 1).live) return;
        slot = layouts.getReference (index - 1).slot;
    }
    sender.requestRead ({ slot, false, [this, flag = alive, index, slot, done] (mpk::Bytes ram, juce::String error) {
        if (! *flag) return;
        if (error.isEmpty())
        {
            // Settings not found in RAM (and the header) come from the LiveSuit template.
            const mpk::Bytes tmpl ((const uint8_t*) BinaryData::LiveSuit_MPK249MX_syx,
                                   (const uint8_t*) BinaryData::LiveSuit_MPK249MX_syx + BinaryData::LiveSuit_MPK249MX_syxSize);
            const auto dump = mpk::ramToDump (ram, tmpl, slot);
            const juce::ScopedLock sl (layoutLock);
            if (index <= layouts.size() && ! layouts.getReference (index - 1).live && layouts.getReference (index - 1).slot == slot)
            {
                auto& l = layouts.getReference (index - 1);
                l.live = true;
                l.dump = juce::MemoryBlock (dump.data(), dump.size());
                l.display = {};
                if (l.label.startsWith ("Preset ")) l.label = juce::String (mpk::presetName (dump)).trim();
            }
        }
        if (onLayoutsChanged) onLayoutsChanged();
        if (done) done (error);
    } });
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
    root.setAttribute ("liveEdit", liveEdit.load());
    root.setAttribute ("showParameters", showParameters.load());
    root.setAttribute ("tempoFollowsHost", tempoFollowsHost.load());
    {
        const auto a = getArp();
        auto* e = root.createNewChildElement ("Arp");
        e->setAttribute ("division", a.division); e->setAttribute ("gate", a.gate); e->setAttribute ("swing", a.swing);
        e->setAttribute ("type", a.type); e->setAttribute ("range", a.range); e->setAttribute ("pattern", a.pattern);
        e->setAttribute ("length", a.length); e->setAttribute ("afterLayout", arpAfterLayout.load());
        juce::String steps;
        for (bool on : a.steps) steps << (on ? "1" : "0");
        e->setAttribute ("steps", steps);
    }
    {
        const auto p = getPadScale();
        auto* e = root.createNewChildElement ("PadScale");
        e->setAttribute ("root", p.root); e->setAttribute ("scale", p.scale); e->setAttribute ("octave", p.octave);
        e->setAttribute ("bank", p.bank); e->setAttribute ("colours", p.colours);
        e->setAttribute ("rootColour", p.rootColour); e->setAttribute ("scaleColour", p.scaleColour);
        e->setAttribute ("onColour", p.onColour); e->setAttribute ("afterLayout", scaleAfterLayout.load());
        e->setAttribute ("followLive", followLiveScale.load()); e->setAttribute ("chordBank", p.chordBank);
        e->setAttribute ("chordColour", p.chordColour);
    }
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
    liveEdit = xml->getBoolAttribute ("liveEdit", true);
    showParameters = xml->getBoolAttribute ("showParameters", true);
    tempoFollowsHost = xml->getBoolAttribute ("tempoFollowsHost", false);
    if (auto* e = xml->getChildByName ("Arp"))
    {
        mpk::Arp a;
        a.division = e->getIntAttribute ("division", a.division); a.gate = e->getIntAttribute ("gate", a.gate);
        a.swing = e->getIntAttribute ("swing", a.swing); a.type = e->getIntAttribute ("type", a.type);
        a.range = e->getIntAttribute ("range", a.range); a.pattern = e->getBoolAttribute ("pattern", a.pattern);
        a.length = e->getIntAttribute ("length", a.length);
        arpAfterLayout = e->getBoolAttribute ("afterLayout", false);
        const auto steps = e->getStringAttribute ("steps");
        for (int i = 0; i < 16 && i < steps.length(); ++i) a.steps[(size_t) i] = steps[i] == '1';
        setArp (a, false);
    }
    if (auto* e = xml->getChildByName ("PadScale"))
    {
        mpk::PadScale p;
        p.root = juce::jlimit (0, 11, e->getIntAttribute ("root"));
        p.scale = juce::jlimit (0, (int) mpk::scales().size() - 1, e->getIntAttribute ("scale"));
        p.octave = juce::jlimit (-1, 8, e->getIntAttribute ("octave", 2));
        p.bank = juce::jlimit (0, 4, e->getIntAttribute ("bank"));
        p.colours = e->getBoolAttribute ("colours", true);
        p.rootColour = juce::jlimit (0, 16, e->getIntAttribute ("rootColour", 1));
        p.scaleColour = juce::jlimit (0, 16, e->getIntAttribute ("scaleColour", 9));
        p.onColour = juce::jlimit (0, 16, e->getIntAttribute ("onColour", 16));
        p.chordBank = juce::jlimit (-1, 3, e->getIntAttribute ("chordBank", -1));
        p.chordColour = juce::jlimit (0, 16, e->getIntAttribute ("chordColour", 10));
        setPadScale (p);
        scaleAfterLayout = e->getBoolAttribute ("afterLayout", false);
        followLiveScale = e->getBoolAttribute ("followLive", false);
    }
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
    if (sendOnLoad && current > 0) sender.request (current, "project opened");   // the project brings its keyboard back
}

juce::AudioProcessorEditor* MPKLayoutsProcessor::createEditor() { return new MPKLayoutsEditor (*this); }

juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter() { return new MPKLayoutsProcessor(); }

// ---------------------------------------------------------------- parameter display

juce::String MPKLayoutsProcessor::screenNameOnKeyboard() const
{
    const int index = sender.getLastApplied();
    const juce::ScopedLock sl (layoutLock);
    if (index < 1 || index > layouts.size()) return {};
    const auto& l = layouts.getReference (index - 1);
    if (l.live)
    {
        if (l.display.isNotEmpty()) return l.display;
        return juce::String (mpk::presetName (mpk::Bytes ((const uint8_t*) l.dump.getData(),
                                                          (const uint8_t*) l.dump.getData() + l.dump.getSize())));
    }
    // Stored preset: its label is "N NAME" once the name was read from the keyboard.
    const auto prefix = juce::String (l.slot) + " ";
    return l.label.startsWith (prefix) ? l.label.substring (prefix.length()) : juce::String();
}

void MPKLayoutsProcessor::ParameterListener::run()
{
    constexpr int kPort = 47249;           // same as DISPLAY_PORT in the MPK249MX script
    constexpr double kRestoreMs = 1500.0;  // the preset name comes back after this pause
    std::unique_ptr<juce::DatagramSocket> socket;
    double lastPacket = 0.0;
    bool shown = false;

    while (! threadShouldExit())
    {
        if (! owner.showParameters.load())
        {
            if (socket != nullptr) LayoutSender::forgetPadColours();
            socket.reset();
            wait (500);
            continue;
        }
        if (socket == nullptr)
        {
            // Only one plugin in the set gets the port; the others retry, so one takes over
            // when that plugin is removed.
            auto s = std::make_unique<juce::DatagramSocket> (false);
            if (! s->bindToPort (kPort, "127.0.0.1")) { wait (2000); continue; }
            socket = std::move (s);
        }
        if (socket->waitUntilReady (true, 200) == 1)
        {
            char buffer[512];
            const int n = socket->read (buffer, (int) sizeof (buffer) - 1, false);
            const std::string packet (buffer, (size_t) juce::jmax (0, n));
            std::string name, valueText;
            int value = 0, first = 0, scaleRoot = 0;
            std::vector<int> scaleSteps;
            mpk::Bytes off, on;
            const bool padPacket = mpk::parsePadColoursPacket (packet, first, off, on);
            if (mpk::parseScalePacket (packet, scaleRoot, scaleSteps, name))
            {
                // Live's scale: remembered for every instance; the script then presses Send now
                // on the selected track, whose layout carries the pads in the new scale.
                setLiveScale (scaleRoot, scaleSteps, juce::String (name));
            }
            else if (padPacket && off[0] == mpk::kForgetPadColour)
            {
                // The script left a drum track: the next layout shows its own colours on these pads.
                LayoutSender::forgetPadColours (first, (int) off.size());
            }
            else if (padPacket)
            {
                // Pad colours (e.g. the clip colours of the selected track): a normal message,
                // so a parameter shown on the screen does not replace it.
                LayoutSender::Job job;
                job.label = "pad colours";
                job.quiet = true;
                job.key = "pads";
                job.messages = mpk::padColourMessages (first, off, on);
                LayoutSender::rememberPadColours (first, off, on);
                owner.sender.requestMessages (std::move (job));
            }
            else if (mpk::parseTextPacket (packet, valueText))
            {
                // A preset name: stays a little longer than a knob value.
                LayoutSender::Job job;
                job.label = "text";
                job.quiet = true;
                job.messages.push_back (mpk::screenTextMessage (mpk::screenText8 (valueText)));
                owner.sender.requestDisplay (std::move (job));
                lastPacket = juce::Time::getMillisecondCounterHiRes() + 1500.0;
                shown = true;
            }
            else if (mpk::parseParameterPacket (packet, name, valueText, value))
            {
                LayoutSender::Job job;
                job.label = "parameter";
                job.quiet = true;
                job.messages.push_back (mpk::screenTextMessage (mpk::parameterScreenText (name, value)));
                owner.sender.requestDisplay (std::move (job));
                lastPacket = juce::Time::getMillisecondCounterHiRes();
                shown = true;
            }
        }
        else if (shown && juce::Time::getMillisecondCounterHiRes() - lastPacket > kRestoreMs)
        {
            shown = false;
            const auto restore = owner.screenNameOnKeyboard();
            if (restore.isNotEmpty())
            {
                LayoutSender::Job job;
                job.label = "screen name";
                job.quiet = true;
                job.messages.push_back (mpk::screenTextMessage (restore.toStdString()));
                owner.sender.requestDisplay (std::move (job));
            }
        }
    }
}
