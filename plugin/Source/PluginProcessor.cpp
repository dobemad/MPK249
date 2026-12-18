#include "PluginProcessor.h"
#include "KnobsView.h"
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

namespace
{
    // Every instance in this plugin file (Layouts and Layouts FX are separate files), for the
    // track packets: whichever instance holds the UDP port hands them to all of them.
    juce::CriticalSection instanceLock;
    juce::Array<MPKLayoutsProcessor*> instances;
    bool selectedKnown = false;
    mpk::SelectedTrack selectedTrack;
    juce::Array<mpk::SelectedTrack> trackList;           // every track of the set (under instanceLock)

    void registerInstance (MPKLayoutsProcessor* p, bool add)
    {
        const juce::ScopedLock sl (instanceLock);
        if (add) instances.addIfNotAlreadyThere (p); else instances.removeAllInstancesOf (p);
    }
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
    registerInstance (this, true);
}

MPKLayoutsProcessor::~MPKLayoutsProcessor()
{
    registerInstance (this, false);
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

bool MPKLayoutsProcessor::storeLayoutInMemory (int index, int slot)
{
    if (slot < 1 || slot > 30) return false;
    mpk::Bytes dump;
    juce::String name;
    {
        const juce::ScopedLock sl (layoutLock);
        if (index < 1 || index > layouts.size()) return false;
        const auto& l = layouts.getReference (index - 1);
        if (! l.live || l.dump.getSize() < mpk::kDumpSize) return false;
        dump.assign ((const uint8_t*) l.dump.getData(), (const uint8_t*) l.dump.getData() + l.dump.getSize());
        if (l.display.isNotEmpty()) dump = mpk::withDisplayName (dump, l.display.toStdString());
        name = l.label;
    }
    return storeDumpInMemory (std::move (dump), slot, name);
}

bool MPKLayoutsProcessor::storeDumpInMemory (mpk::Bytes dump, int slot, const juce::String& name)
{
    if (slot < 1 || slot > 30 || dump.size() < mpk::kDumpSize) return false;
    dump = mpk::repairTail (dump);
    dump[7] = (uint8_t) slot;   // the memory the keyboard stores the preset in
    LayoutSender::Job job;
    job.label = "memory " + juce::String (slot) + " <- " + name;
    job.messages.push_back (std::move (dump));
    sender.requestMessages (std::move (job));
    return true;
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
            else if (! pluginBankMessages().empty())
                sendPluginBanks();   // no layouts: the plugin's scale banks alone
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
    if (scriptActive())
    {
        // In Live the MPKReborn script needs the controls of the Ableton preset: warn about a layout
        // that moves knobs, faders or switches elsewhere.
        juce::String warning;
        // A stored preset can be the Ableton preset in any slot: only live layouts are checked.
        if (l.live)
        {
            const mpk::Bytes tmpl ((const uint8_t*) BinaryData::Ableton_MPKReborn_syx,
                                   (const uint8_t*) BinaryData::Ableton_MPKReborn_syx + BinaryData::Ableton_MPKReborn_syxSize);
            const mpk::Bytes mine ((const uint8_t*) l.dump.getData(), (const uint8_t*) l.dump.getData() + l.dump.getSize());
            const auto changed = mpk::changedControls (mine, tmpl);
            if (! changed.empty())
            {
                juce::StringArray names;
                for (size_t i = 0; i < changed.size() && i < 4; ++i) names.add (changed[i]);
                warning = juce::String ((int) changed.size()) + " controls differ from the Ableton preset (" + names.joinIntoString (", ")
                          + (changed.size() > 4 ? ", ..." : "") + "): the script may lose them";
            }
        }
        if (warning.isNotEmpty())
        {
            LayoutSender::writeLog ("warning, layout " + l.label + ": " + warning);
            job.label << " - WARNING: " << warning;
        }
    }
    if (! l.live)
    {
        job.messages = { mpk::selectPresetMessage (l.slot) };
        for (auto& m : pluginBankMessages()) job.messages.push_back (std::move (m));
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
    if (const auto own = pluginBankMessages(); ! own.empty())   // the Plugin banks keep their scale
        job.messages = mpk::mergeRamWrites (std::move (job.messages), own);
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

namespace { std::atomic<double> lastScriptPacket { -1.0e9 }; }

void MPKLayoutsProcessor::scriptSeen() { lastScriptPacket = juce::Time::getMillisecondCounterHiRes(); }
bool MPKLayoutsProcessor::liveFeatures()
{
    static const bool inLive = juce::PluginHostType().isAbletonLive();
    return inLive || scriptActive();
}

bool MPKLayoutsProcessor::scriptActive() { return juce::Time::getMillisecondCounterHiRes() - lastScriptPacket.load() < 10000.0; }

bool MPKLayoutsProcessor::scaleBlockedOnBankA() const
{
    // In Live the MPKReborn script plays the pads itself (bank A Drum Rack, banks B/C in Live's scale
    // and chords): pad notes written here would break its translation.
    return scriptActive();
}

bool MPKLayoutsProcessor::scaleGoesWithLayouts() const
{
    int root = 0;
    std::vector<int> steps;
    juce::String name;
    if (scaleBlockedOnBankA()) return false;   // the MPKReborn script plays the pads
    return scaleAfterLayout || (followLiveScale && getLiveScale (root, steps, name));
}

// ---------------------------------------------------------------- pad banks

MPKLayoutsProcessor::Banks MPKLayoutsProcessor::defaultBanks()
{
    Banks b;
    const int roles[4] = { mpk::kRoleDrums, mpk::kRoleScale, mpk::kRoleChords, mpk::kRoleClips };
    const int octaves[4] = { 2, 1, 1, 1 };
    for (int i = 0; i < 4; ++i) { b[(size_t) i].role = roles[i]; b[(size_t) i].octave = octaves[i]; }
    return b;
}

MPKLayoutsProcessor::Banks MPKLayoutsProcessor::getBanks() const { const juce::ScopedLock sl (layoutLock); return banks; }

std::vector<mpk::Bytes> MPKLayoutsProcessor::pluginBankMessages() const
{
    std::vector<mpk::Bytes> msgs;
    const auto look = getPadScale();      // the colours of the plugin's scale banks (Pads tab)
    const auto all = getBanks();
    for (int b = 0; b < 4; ++b)
    {
        const auto& s = all[(size_t) b];
        if (s.role != mpk::kRolePlugin) continue;
        mpk::PadScale p;
        p.colours = look.colours;
        p.rootColour = look.rootColour;
        p.scaleColour = look.scaleColour;
        p.onColour = look.onColour;
        p.root = s.root;
        p.scale = s.scale;
        p.octave = s.octave + 1;                         // PadScale counts C1 = octave 2
        p.bank = b;
        for (auto& m : mpk::padScaleMessages (p)) msgs.push_back (std::move (m));
    }
    return msgs;
}

void MPKLayoutsProcessor::setBanks (const Banks& now)
{
    Banks before;
    {
        const juce::ScopedLock sl (layoutLock);
        before = banks;
        banks = now;
    }
    // Plugin banks get their scale; a bank that was Plugin gets its notes back: the Ableton preset ones
    // in Live (the script translates those), else the layout on the keyboard is sent again.
    std::vector<mpk::Bytes> msgs = pluginBankMessages();
    bool resend = false;
    const mpk::Bytes liveSuit ((const uint8_t*) BinaryData::Ableton_MPKReborn_syx,
                               (const uint8_t*) BinaryData::Ableton_MPKReborn_syx + BinaryData::Ableton_MPKReborn_syxSize);
    for (int b = 0; b < 4; ++b)
        if (before[(size_t) b].role == mpk::kRolePlugin && now[(size_t) b].role != mpk::kRolePlugin)
        {
            if (scriptActive())
                for (auto& m : mpk::padBankMessages (liveSuit, b)) msgs.push_back (std::move (m));
            else
                resend = true;
        }
    const int current = juce::roundToInt (params.getRawParameterValue ("layout")->load());
    if (resend && current > 0)
        sender.request (current, "pad banks changed", true);   // carries the Plugin banks too
    else if (! msgs.empty())
    {
        LayoutSender::Job job;
        job.label = "pad banks";
        job.key = "banks";
        job.messages = std::move (msgs);
        sender.requestMessages (std::move (job));
    }
}

std::vector<int> MPKLayoutsProcessor::getColours() const { const juce::ScopedLock sl (layoutLock); return colours; }

void MPKLayoutsProcessor::setColours (const std::vector<int>& now)
{
    const juce::ScopedLock sl (layoutLock);
    colours = now;
    colours.resize (mpk::colourKeys().size());
}

juce::String MPKLayoutsProcessor::coloursPacketToSend()
{
    const juce::ScopedLock sl (instanceLock);
    MPKLayoutsProcessor* source = nullptr;
    for (auto* p : instances)
        if (source == nullptr || (p->masterMode.load() && ! source->masterMode.load())) source = p;
    if (source == nullptr) return {};
    return juce::String (mpk::coloursPacket (source->getColours()));
}

juce::String MPKLayoutsProcessor::rolesPacketToSend()
{
    const juce::ScopedLock sl (instanceLock);
    MPKLayoutsProcessor* source = nullptr;
    for (auto* p : instances)
        if (source == nullptr || (p->masterMode.load() && ! source->masterMode.load())) source = p;
    if (source == nullptr) return {};
    const auto b = source->getBanks();
    int roles[4], octaves[4];
    for (int i = 0; i < 4; ++i) { roles[i] = b[(size_t) i].role; octaves[i] = b[(size_t) i].octave; }
    return juce::String (mpk::rolesPacket (roles, octaves));
}

juce::File MPKLayoutsProcessor::remoteScriptsFolder()
{
    juce::Array<juce::File> candidates;
    auto docs = juce::File::getSpecialLocation (juce::File::userDocumentsDirectory);
    auto home = juce::File::getSpecialLocation (juce::File::userHomeDirectory);
   #if JUCE_WINDOWS
    candidates.add (docs.getChildFile ("Ableton/User Library"));
    candidates.add (home.getChildFile ("Documents/Ableton/User Library"));
    candidates.add (home.getChildFile ("OneDrive/Documents/Ableton/User Library"));
    candidates.add (home.getChildFile ("OneDrive/Documenti/Ableton/User Library"));
   #else
    candidates.add (home.getChildFile ("Music/Ableton/User Library"));
    candidates.add (docs.getChildFile ("Ableton/User Library"));
   #endif
    for (auto& c : candidates)
        if (c.isDirectory())
            return c.getChildFile ("Remote Scripts");
    return {};
}

void MPKLayoutsProcessor::writeScriptSettings()
{
    static juce::CriticalSection writeLock;
    static juce::String lastWritten;
    const auto roles = rolesPacketToSend();
    const auto colourLine = coloursPacketToSend();
    if (roles.isEmpty() || colourLine.isEmpty()) return;
    const auto text = roles + "\n" + colourLine + "\n";
    const juce::ScopedLock sl (writeLock);
    if (text == lastWritten) return;
    const auto folder = remoteScriptsFolder().getChildFile ("MPKReborn");
    if (! folder.isDirectory()) return;                  // script not installed: nothing to write
    const auto file = folder.getChildFile ("MPKReborn_settings.txt");
    if (file.existsAsFile() && file.loadFileAsString() == text) { lastWritten = text; return; }
    if (file.replaceWithText (text, false, false, "\n"))
    {
        lastWritten = text;
        LayoutSender::writeLog ("pad roles and colours written to " + file.getFullPathName());
    }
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

void MPKLayoutsProcessor::sendPluginBanks()
{
    auto msgs = pluginBankMessages();
    if (msgs.empty()) return;
    LayoutSender::Job job { "plugin scale banks", std::move (msgs) };
    job.key = "banks";
    sender.requestMessages (std::move (job));
}

void MPKLayoutsProcessor::sendPadScale()
{
    if (scaleBlockedOnBankA())
    {
        LayoutSender::writeLog ("pad scale not sent: in Live the MPKReborn script plays the pads in Live's scale");
        return;
    }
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
            // Settings not found in RAM (and the header) come from the Ableton template.
            const mpk::Bytes tmpl ((const uint8_t*) BinaryData::Ableton_MPKReborn_syx,
                                   (const uint8_t*) BinaryData::Ableton_MPKReborn_syx + BinaryData::Ableton_MPKReborn_syxSize);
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
    root.setAttribute ("knobsOverlay", KnobsView::overlayOn.load());
    root.setAttribute ("knobsOverlayPosition", KnobsView::overlayPosition.load());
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
    {
        auto* e = root.createNewChildElement ("Banks");
        const auto b = getBanks();
        for (int i = 0; i < 4; ++i)
        {
            auto* k = e->createNewChildElement ("Bank");
            k->setAttribute ("role", b[(size_t) i].role); k->setAttribute ("octave", b[(size_t) i].octave);
            k->setAttribute ("root", b[(size_t) i].root); k->setAttribute ("scale", b[(size_t) i].scale);
        }
    }
    {
        auto* e = root.createNewChildElement ("Colours");
        const auto c = getColours();
        const auto& keys = mpk::colourKeys();
        for (size_t i = 0; i < keys.size() && i < c.size(); ++i) e->setAttribute (keys[i].key, c[i]);
    }
    {
        auto* e = root.createNewChildElement ("Master");
        e->setAttribute ("on", masterMode.load());
        e->setAttribute ("default", masterDefault.load());
        for (const auto& l : getTrackLinks())
        {
            auto* t = e->createNewChildElement ("Track");
            t->setAttribute ("id", l.id); t->setAttribute ("name", l.name);
            t->setAttribute ("layout", l.layout); t->setAttribute ("layoutLabel", l.layoutLabel);
        }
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
    KnobsView::overlayOn = xml->getBoolAttribute ("knobsOverlay", KnobsView::overlayOn.load());
    KnobsView::overlayPosition = xml->getIntAttribute ("knobsOverlayPosition", KnobsView::overlayPosition.load());
    tempoFollowsHost = xml->getBoolAttribute ("tempoFollowsHost", false);
    if (auto* e = xml->getChildByName ("Banks"))
    {
        auto b = defaultBanks();
        int i = 0;
        for (auto* k : e->getChildWithTagNameIterator ("Bank"))
        {
            if (i >= 4) break;
            auto& s = b[(size_t) i++];
            s.role = juce::jlimit (0, mpk::kRoleCount - 1, k->getIntAttribute ("role", s.role));
            s.octave = juce::jlimit (-1, 8, k->getIntAttribute ("octave", s.octave));
            s.root = juce::jlimit (0, 11, k->getIntAttribute ("root", 0));
            s.scale = juce::jlimit (0, (int) mpk::scales().size() - 1, k->getIntAttribute ("scale", 0));
        }
        const juce::ScopedLock sl (layoutLock);
        banks = b;
    }
    if (auto* e = xml->getChildByName ("Colours"))
    {
        auto c = mpk::defaultColours();
        const auto& keys = mpk::colourKeys();
        for (size_t i = 0; i < keys.size(); ++i)
            c[i] = juce::jlimit (keys[i].clipColour ? mpk::kClipColour : 0, 16, e->getIntAttribute (keys[i].key, keys[i].def));
        setColours (c);
    }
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
        p.chordBank = -1;   // chord pads left the plugin (17 Dec): in Live the script's Chords role plays them
        p.chordColour = juce::jlimit (0, 16, e->getIntAttribute ("chordColour", 10));
        setPadScale (p);
        scaleAfterLayout = e->getBoolAttribute ("afterLayout", false);
        followLiveScale = false;   // left the plugin (17 Dec): it only worked without the script it needed
        // 17 Dec: the Pad scales tab became the "Scale written by the plugin" role of the Pads tab.
        // A project that added its scale to every layout gets that role on the same bank(s) (all
        // banks: going up two octaves a bank). Not in Live, where the script blocked the old tab.
        auto b = getBanks();
        bool anyPlugin = false;
        for (const auto& s : b) anyPlugin = anyPlugin || s.role == mpk::kRolePlugin;
        if (scaleAfterLayout && ! anyPlugin && ! juce::PluginHostType().isAbletonLive())
        {
            for (int i = 0; i < 4; ++i)
            {
                if (p.bank < 4 && p.bank != i) continue;
                auto& s = b[(size_t) i];
                s.role = mpk::kRolePlugin;
                s.root = p.root;
                s.scale = p.scale;
                s.octave = juce::jlimit (-1, 7, p.octave - 1 + (p.bank < 4 ? 0 : 2 * i));
            }
            const juce::ScopedLock sl (layoutLock);
            banks = b;
        }
        scaleAfterLayout = false;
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
    {
        juce::Array<TrackLink> links;
        if (auto* e = xml->getChildByName ("Master"))
        {
            masterMode = e->getBoolAttribute ("on", false);
            masterDefault = juce::jmax (0, e->getIntAttribute ("default", 0));
            for (auto* t : e->getChildWithTagNameIterator ("Track"))
                links.add ({ t->getStringAttribute ("id"), t->getStringAttribute ("name"),
                             t->getStringAttribute ("layoutLabel"), t->getIntAttribute ("layout", 0) });
        }
        const juce::ScopedLock sl (layoutLock);
        trackLinks = links;
    }
    const int current = xml->getIntAttribute ("layout", 0);
    auto* p = params.getParameter ("layout");
    params.removeParameterListener ("layout", this);
    p->setValueNotifyingHost (p->convertTo0to1 ((float) current));
    params.addParameterListener ("layout", this);
    if (sendOnLoad && current > 0) requestOpenSend (current);   // the project brings its keyboard back
}

// When a project opens every instance with "Send the layout when the project opens" asks to send:
// only one does, after the project has loaded (the master if there is one, else the first loaded).
// In Live with the MPKReborn script, the script sends the selected track's layout instead.
namespace { bool openSendScheduled = false; }

void MPKLayoutsProcessor::requestOpenSend (int layout)
{
    const juce::ScopedLock sl (instanceLock);
    openPending = layout;
    if (openSendScheduled) return;
    openSendScheduled = true;
    juce::Timer::callAfterDelay (2000, [] { pickOpenSender(); });
}

void MPKLayoutsProcessor::pickOpenSender()
{
    const juce::ScopedLock sl (instanceLock);
    openSendScheduled = false;
    MPKLayoutsProcessor* chosen = nullptr;
    int waiting = 0;
    for (auto* p : instances)
        if (p->openPending.load() > 0)
        {
            ++waiting;
            if (chosen == nullptr || (p->masterMode.load() && ! chosen->masterMode.load())) chosen = p;
        }
    if (chosen == nullptr) return;
    if (scriptActive())
        LayoutSender::writeLog ("project opened: the MPKReborn script sends the selected track's layout");
    else
        chosen->sender.request (chosen->openPending.load(), waiting > 1 ? "project opened (one plugin of " + juce::String (waiting) + ")"
                                                                        : juce::String ("project opened"));
    for (auto* p : instances)
        p->openPending = 0;
}

// ---------------------------------------------------------------- master: layout by track

void MPKLayoutsProcessor::trackSelected (const mpk::SelectedTrack& t)
{
    const juce::ScopedLock sl (instanceLock);   // held while calling: no instance goes away meanwhile
    selectedKnown = true;
    selectedTrack = t;
    for (auto* p : instances)
        p->onTrackSelected (t);
}

bool MPKLayoutsProcessor::getSelectedTrack (mpk::SelectedTrack& t)
{
    const juce::ScopedLock sl (instanceLock);
    if (! selectedKnown) return false;
    t = selectedTrack;
    return true;
}

int MPKLayoutsProcessor::resolveLink (const TrackLink& l) const
{
    // By number while that layout still has the same name; else the layout with that name
    // (the list was reordered); else 0.
    if (l.layout >= 1 && l.layout <= layouts.size() && layouts.getReference (l.layout - 1).label == l.layoutLabel)
        return l.layout;
    for (int i = 0; i < layouts.size(); ++i)
        if (layouts.getReference (i).label == l.layoutLabel)
            return i + 1;
    return 0;
}

void MPKLayoutsProcessor::onTrackSelected (const mpk::SelectedTrack& t)
{
    if (! masterMode.load()) return;
    const juce::String id (juce::CharPointer_UTF8 (t.id.c_str())), name (juce::CharPointer_UTF8 (t.name.c_str()));
    int index = 0;
    juce::String how;
    {
        const juce::ScopedLock sl (layoutLock);
        int found = -1;
        for (int i = 0; i < trackLinks.size() && id.isNotEmpty(); ++i)
            if (trackLinks.getReference (i).id == id) found = i;
        if (found < 0 && ! t.copyOf.empty())
        {
            // A duplicated track: same layout as the original.
            const juce::String original (juce::CharPointer_UTF8 (t.copyOf.c_str()));
            for (int i = 0; i < trackLinks.size(); ++i)
                if (trackLinks.getReference (i).id == original)
                {
                    auto copy = trackLinks.getReference (i);
                    copy.id = id;
                    trackLinks.add (copy);
                    found = trackLinks.size() - 1;
                    break;
                }
        }
        if (found < 0)   // Live without track data: by name
            for (int i = 0; i < trackLinks.size(); ++i)
                if (trackLinks.getReference (i).id.isEmpty() && trackLinks.getReference (i).name.equalsIgnoreCase (name)) found = i;
        if (found >= 0)
        {
            trackLinks.getReference (found).name = name;
            index = resolveLink (trackLinks.getReference (found));
            how = "linked";
        }
        else
        {
            index = masterDefault.load();
            if (index > layouts.size()) index = 0;
            how = "default";
        }
    }
    if (t.own || index <= 0) return;   // a track with its own MPK249 Layouts sends its own layout
    sender.request (index, "master, track \"" + name + "\" (" + how + ")", true);
}

juce::Array<MPKLayoutsProcessor::TrackLink> MPKLayoutsProcessor::getTrackLinks() const
{
    const juce::ScopedLock sl (layoutLock);
    return trackLinks;
}

int MPKLayoutsProcessor::linkedLayout (const juce::String& id) const
{
    const juce::ScopedLock sl (layoutLock);
    for (const auto& l : trackLinks)
        if (l.id == id) return resolveLink (l);
    return 0;
}

void MPKLayoutsProcessor::linkSelectedTrack (int layoutIndex)
{
    mpk::SelectedTrack t;
    if (! getSelectedTrack (t)) return;
    const juce::String id (juce::CharPointer_UTF8 (t.id.c_str())), name (juce::CharPointer_UTF8 (t.name.c_str()));
    {
        const juce::ScopedLock sl (layoutLock);
        if (layoutIndex < 1 || layoutIndex > layouts.size()) return;
        int found = -1;
        for (int i = 0; i < trackLinks.size(); ++i)
        {
            const auto& l = trackLinks.getReference (i);
            if (id.isNotEmpty() ? l.id == id : (l.id.isEmpty() && l.name.equalsIgnoreCase (name))) found = i;
        }
        if (found < 0) { trackLinks.add ({}); found = trackLinks.size() - 1; }
        auto& l = trackLinks.getReference (found);
        l.id = id;
        l.name = name;
        l.layout = layoutIndex;
        l.layoutLabel = layouts.getReference (layoutIndex - 1).label;
    }
    LayoutSender::writeLog ("master: track \"" + name + "\" -> layout " + juce::String (layoutIndex));
    if (! t.own) sender.request (layoutIndex, "master, track \"" + name + "\" (just linked)", true);
}

juce::Array<mpk::SelectedTrack> MPKLayoutsProcessor::getTrackList()
{
    const juce::ScopedLock sl (instanceLock);
    return trackList;
}

void MPKLayoutsProcessor::trackListed (int index, int count, const mpk::SelectedTrack& t)
{
    const juce::ScopedLock sl (instanceLock);
    trackList.resize (count);
    trackList.set (index, t);
}

void MPKLayoutsProcessor::linkTrack (const juce::String& id, const juce::String& name, int layoutIndex)
{
    if (id.isEmpty()) return;
    if (layoutIndex <= 0)
    {
        removeTrackLink (id);
        LayoutSender::writeLog ("master: track \"" + name + "\" unlinked");
        return;
    }
    {
        const juce::ScopedLock sl (layoutLock);
        if (layoutIndex > layouts.size()) return;
        int found = -1;
        for (int i = 0; i < trackLinks.size(); ++i)
            if (trackLinks.getReference (i).id == id) found = i;
        if (found < 0) { trackLinks.add ({}); found = trackLinks.size() - 1; }
        auto& l = trackLinks.getReference (found);
        l.id = id;
        l.name = name;
        l.layout = layoutIndex;
        l.layoutLabel = layouts.getReference (layoutIndex - 1).label;
    }
    LayoutSender::writeLog ("master: track \"" + name + "\" -> layout " + juce::String (layoutIndex));
    mpk::SelectedTrack t;
    if (masterMode.load() && getSelectedTrack (t) && juce::String (juce::CharPointer_UTF8 (t.id.c_str())) == id && ! t.own)
        sender.request (layoutIndex, "master, track \"" + name + "\" (just linked)", true);
}

void MPKLayoutsProcessor::removeTrackLink (const juce::String& id)
{
    const juce::ScopedLock sl (layoutLock);
    for (int i = trackLinks.size(); --i >= 0;)
        if (trackLinks.getReference (i).id == id) trackLinks.remove (i);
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

namespace
{
    // One listener per plugin file: "MPK249 Layouts" and "MPK249 Layouts FX" are two files with their
    // own state, so each needs the script's packets. The first to start takes port 47249 and writes to
    // the keyboard; the other takes 47252 and only keeps the state (scale, selected track, pad colours).
    std::atomic<bool> listeningInThisFile { false };
}

void MPKLayoutsProcessor::ParameterListener::run()
{
    constexpr int kPort = 47249;           // same as DISPLAY_PORT in the MPKReborn script
    constexpr int kSecondPort = 47252;     // the other plugin file (the script sends to both)
    bool holding = false, primary = false;
    double lastUpgrade = 0.0, lastRoles = 0.0;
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
            if (holding) { holding = false; listeningInThisFile = false; }
            wait (500);
            continue;
        }
        if (socket == nullptr)
        {
            // One instance per plugin file listens; the others wait, so one takes over when that
            // instance is removed.
            bool expected = false;
            if (! listeningInThisFile.compare_exchange_strong (expected, true)) { wait (2000); continue; }
            holding = true;
            auto s = std::make_unique<juce::DatagramSocket> (false);
            primary = s->bindToPort (kPort, "127.0.0.1");
            if (! primary)
            {
                s = std::make_unique<juce::DatagramSocket> (false);
                if (! s->bindToPort (kSecondPort, "127.0.0.1"))
                {
                    holding = false;
                    listeningInThisFile = false;
                    wait (2000);
                    continue;
                }
                LayoutSender::writeLog ("script messages on port 47252: the other MPK249 Layouts plugin file writes to the keyboard");
            }
            socket = std::move (s);
        }
        if (primary && juce::Time::getMillisecondCounterHiRes() - lastRoles > 2000.0)
        {
            // Pad bank roles and colours go into the script's settings file, only when they change
            // (a comparison in memory every 2 s, nothing is sent): the script reads the file itself.
            lastRoles = juce::Time::getMillisecondCounterHiRes();
            writeScriptSettings();
        }
        if (! primary && juce::Time::getMillisecondCounterHiRes() - lastUpgrade > 2000.0)
        {
            // The other plugin file was removed: take the main port and write to the keyboard.
            lastUpgrade = juce::Time::getMillisecondCounterHiRes();
            auto s = std::make_unique<juce::DatagramSocket> (false);
            if (s->bindToPort (kPort, "127.0.0.1")) { socket = std::move (s); primary = true; }
        }
        if (socket->waitUntilReady (true, 200) == 1)
        {
            char buffer[4096];
            const int n = socket->read (buffer, (int) sizeof (buffer) - 1, false);
            const std::string packet (buffer, (size_t) juce::jmax (0, n));
            std::string name, valueText;
            int value = 0, first = 0, scaleRoot = 0;
            std::vector<int> scaleSteps;
            mpk::Bytes off, on;
            const bool padPacket = mpk::parsePadColoursPacket (packet, first, off, on);
            if (packet.rfind ("MPK249", 0) == 0) scriptSeen();
            if (packet.rfind ("MPK249PARAMLIST", 0) == 0) MapParams::storeChunk (juce::String::fromUTF8 (packet.c_str()));   // map editor
            if (packet.rfind ("MPK249TOUCHED", 0) == 0) MapParams::storeTouched (juce::String::fromUTF8 (packet.c_str()));   // map editor: learn
            mpk::KnobsState knobs;
            std::vector<std::string> pageNames;
            if (mpk::parseKnobsPacket (packet, knobs))
            {
                KnobsView::store (knobs);              // Knobs tab and overlay (both plugin files)
            }
            else if (mpk::parsePagesPacket (packet, name, pageNames))
            {
                KnobsView::storePages (name, pageNames);
            }
            else if (mpk::parseScalePacket (packet, scaleRoot, scaleSteps, name))
            {
                // Live's scale: remembered for every instance; the script then presses Send now
                // on the selected track, whose layout carries the pads in the new scale.
                setLiveScale (scaleRoot, scaleSteps, juce::String (name));
            }
            else if (mpk::SelectedTrack track; mpk::parseTrackPacket (packet, track))
            {
                trackSelected (track);
            }
            else if (int index = 0, count = 0; mpk::parseTrackListPacket (packet, index, count, track))
            {
                trackListed (index, count, track);
            }
            else if (padPacket && off[0] == mpk::kForgetPadColour)
            {
                // The script left a drum track: the next layout shows its own colours on these pads.
                LayoutSender::forgetPadColours (first, (int) off.size());
            }
            else if (padPacket && ! primary)
            {
                LayoutSender::rememberPadColours (first, off, on);   // put back after this file's layouts
            }
            else if (! primary)
            {
                // Screen text: the other plugin file writes it.
            }
            else if (padPacket)
            {
                // Pad colours (e.g. the clip colours of the selected track): a normal message,
                // so a parameter shown on the screen does not replace it.
                LayoutSender::Job job;
                job.label = "pad colours";
                job.quiet = true;
                job.key = "pads" + juce::String (first);   // one pending job per bank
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
                lastPacket = juce::Time::getMillisecondCounterHiRes() + 3000.0;   // about 4.5 s on screen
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
            auto restore = owner.screenNameOnKeyboard();
            if (restore.isEmpty())
            {
                // No layout sent from here (e.g. only the script drives the keyboard): put back the
                // name of the Ableton preset the script works with, never leave the text on screen.
                const mpk::Bytes liveSuit ((const uint8_t*) BinaryData::Ableton_MPKReborn_syx,
                                           (const uint8_t*) BinaryData::Ableton_MPKReborn_syx + BinaryData::Ableton_MPKReborn_syxSize);
                restore = juce::String (mpk::presetName (liveSuit));
            }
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
    if (holding) listeningInThisFile = false;
}
