// MPK249 Layouts: a list of keyboard layouts saved inside the DAW project.
// The "Layout" parameter (automation, clip envelopes), a Program Change or a chosen CC
// picks one, and the plugin puts it on the keyboard: a preset file written live into
// the active preset's RAM, or one of the 30 presets stored in the keyboard.
#pragma once
#include <juce_audio_processors/juce_audio_processors.h>
#include "LayoutSender.h"
#include "KnobsView.h"

struct Layout
{
    juce::String label;
    bool live = true;            // true: dump written into RAM; false: stored preset `slot`
    juce::MemoryBlock dump;      // whole .syx file, kept in the project
    int slot = 1;                // 1-30
    juce::String display;        // optional 8-character screen name (live only)

    juce::String describe() const;
};

class MPKLayoutsProcessor : public juce::AudioProcessor,
                            private juce::AudioProcessorValueTreeState::Listener,
                            private juce::AsyncUpdater
{
public:
    static constexpr int kMaxLayouts = 128;

    MPKLayoutsProcessor();
    ~MPKLayoutsProcessor() override;

    void prepareToPlay (double, int) override {}
    void releaseResources() override {}
   #if MPK_EFFECT
    bool isBusesLayoutSupported (const BusesLayout& l) const override { return l.getMainInputChannelSet() == l.getMainOutputChannelSet(); }
    const juce::String getName() const override { return "MPK249 Layouts FX"; }
    bool acceptsMidi() const override { return false; }
   #else
    bool isBusesLayoutSupported (const BusesLayout&) const override { return true; }
   #endif
    void processBlock (juce::AudioBuffer<float>&, juce::MidiBuffer&) override;
    using juce::AudioProcessor::processBlock;

    juce::AudioProcessorEditor* createEditor() override;
    bool hasEditor() const override { return true; }

   #if ! MPK_EFFECT
    const juce::String getName() const override { return "MPK249 Layouts"; }
    bool acceptsMidi() const override { return true; }
   #endif
    bool producesMidi() const override { return false; }
    bool isMidiEffect() const override { return false; }
    double getTailLengthSeconds() const override { return 0.0; }

    int getNumPrograms() override { return 1; }
    int getCurrentProgram() override { return 0; }
    void setCurrentProgram (int) override {}
    const juce::String getProgramName (int) override { return {}; }
    void changeProgramName (int, const juce::String&) override {}

    void getStateInformation (juce::MemoryBlock&) override;
    void setStateInformation (const void*, int) override;

    // --- layouts (message thread) ---
    juce::Array<Layout> getLayouts() const;
    void setLayouts (const juce::Array<Layout>&);
    juce::String addLiveLayout (const juce::File&);     // empty string = added, else the error
    void addStoredLayout (int slot);
    void apply (int index);                              // put layout `index` (1-based) on the keyboard now
    void selectLayout (int index);                       // set the parameter (host sees it) and apply
    // Write layout `index` (a live layout) into keyboard memory `slot` (1-30): saved, survives power off.
    bool storeLayoutInMemory (int index, int slot);
    bool storeDumpInMemory (mpk::Bytes dump, int slot, const juce::String& label);   // any preset into a slot, for good

    // --- preset editor (message thread) ---
    // Changes the dump of live layout `index` (1-based). With liveEdit on, the keyboard follows:
    // the changed bytes go straight into its RAM when this layout is the one on it,
    // otherwise the whole layout is sent first.
    void editLayout (int index, const mpk::Bytes& dump, int changedOffset, int changedLength = 1);
    void setScreenName (int index, const juce::String& name);
    int addLayoutFromDump (const juce::String& label, const mpk::Bytes& dump);   // new index, 0 if full
    std::atomic<bool> liveEdit { true };
    // Reads stored layout `index` from the keyboard and turns it into an editable live layout.
    // `done` (message thread) gets an empty string when it worked, else the error.
    void makeEditable (int index, std::function<void (juce::String)> done);
    std::function<void()> onLayoutsChanged;              // the editor refreshes (message thread)

    // --- options ---
    std::atomic<bool> usePC { true }, sendOnLoad { true };
    void requestOpenSend (int layout);
    static void pickOpenSender();
    std::atomic<int> openPending { 0 };
    std::atomic<int> channel { 0 };     // 0 = any
    std::atomic<int> ccNumber { -1 };   // -1 = off; else CC value n selects layout n
    // --- pad scale (message thread) ---
    mpk::PadScale getPadScale() const;
    void setPadScale (const mpk::PadScale&);
    void sendPadScale();                                 // put the scale on the pads now
    void sendPluginBanks();                              // the "Scale written by the plugin" banks, now
    std::atomic<bool> scaleAfterLayout { false };        // add the scale to every layout sent
    static juce::String describe (const mpk::PadScale&);
    // Live's current scale, sent by the MPKReborn script ("MPK249SCALE" packets). Shared by every
    // instance in the process. With followLiveScale on, root and scale come from Live and the
    // pad scale goes with every layout sent.
    std::atomic<bool> followLiveScale { false };
    static void setLiveScale (int root, const std::vector<int>& steps, const juce::String& name);
    static bool getLiveScale (int& root, std::vector<int>& steps, juce::String& name);
    mpk::PadScale effectivePadScale() const;
    // While the MPKReborn script runs (a packet in the last 10 s), pad bank A belongs to the Drum Rack
    // (the script maps the pads onto it): no scale or chords are written there.
    static bool scriptActive();
    // Ableton Live features (Tracks and Colours tabs, the (Live) pad roles, the script link): only
    // in Live, or in a standalone plugin while the MPKReborn script talks to it. Elsewhere hidden.
    static bool liveFeatures();
    static void scriptSeen();
    bool scaleBlockedOnBankA() const;            // the pad scale with Live's root and steps when followed
    bool scaleGoesWithLayouts() const;
    // --- pad banks (Pads tab): the role of each bank A-D ---
    // Drums, Scale, Chords, Clips: played by the MPKReborn script in Live (the plugin sends it the
    // roles). Plugin: this plugin writes its own scale (root, scale, octave) into the bank's notes,
    // in any DAW. Preset: the notes of the layout, untouched. Octaves in Live's naming (C1 = note 36).
    struct BankSetup { int role = mpk::kRolePreset, octave = 1, root = 0, scale = 0; };
    using Banks = std::array<BankSetup, 4>;
    Banks getBanks() const;
    void setBanks (const Banks&);                        // message thread; applies them now
    std::vector<mpk::Bytes> pluginBankMessages() const;  // the Plugin banks' scales (RAM writes)
    static juce::String rolesPacketToSend();             // from the master, else the first instance
    // Pad colours for the MPKReborn script (Colours tab), one value per mpk::colourKeys() entry.
    std::vector<int> getColours() const;
    void setColours (const std::vector<int>&);
    static juce::String coloursPacketToSend();           // same source as the roles
    // Roles and colours are written into MPKReborn_settings.txt in the script's folder (only when
    // they change): the script reads it at start and when it changes, so no packets every 2 s.
    static juce::File remoteScriptsFolder();             // <User Library>/Remote Scripts, or {} if not found
    static void writeScriptSettings();                   // any thread; does nothing if unchanged
    // --- arpeggiator (message thread) ---
    mpk::Arp getArp() const;
    void setArp (const mpk::Arp&, bool sendNow);         // sendNow: write it into the keyboard's RAM
    std::atomic<bool> arpAfterLayout { false };          // add the arp to every layout sent
    // Keyboard tempo follows the DAW: sets the keyboard's clock to Internal and writes the
    // host tempo whenever it changes, so the arpeggiator runs without the transport.
    void setTempoFollowsHost (bool on);
    std::atomic<bool> tempoFollowsHost { false };
    std::atomic<int> hostBpm { 0 };                      // last tempo seen from the host (0 = none)

    // --- parameter display ---
    // The Ableton script sends the name and value of the parameter you turn (UDP, this
    // computer only); the plugin writes them in place of the preset name on the keyboard's
    // screen and puts the name back after a moment. One plugin in the set is enough.
    // The same channel carries pad colours ("MPK249PADS" packets), written into the pads' RAM.
    std::atomic<bool> showParameters { true };
    juce::String screenNameOnKeyboard() const;           // name to put back ("" = unknown)

    // --- master: the layout of the track selected in Live ---
    // The MPKReborn script sends the selected track ("MPK249TRACK": a hidden id saved in the track,
    // its name, whether it has its own MPK249 Layouts). With masterMode on, this plugin sends the
    // layout linked to that track; a track with its own MPK249 Layouts keeps its own.
    struct TrackLink { juce::String id, name, layoutLabel; int layout = 0; };
    std::atomic<bool> masterMode { false };
    std::atomic<int> masterDefault { 0 };                // layout for tracks with no link (0 = none)
    juce::Array<TrackLink> getTrackLinks() const;
    void linkSelectedTrack (int layoutIndex);            // message thread; also sends it now
    // Links track `id` to layout `layoutIndex` (0 = no link). Sends it now when that track is selected.
    void linkTrack (const juce::String& id, const juce::String& name, int layoutIndex);
    // Every track of the set, from the MPKReborn script (order of the set).
    static juce::Array<mpk::SelectedTrack> getTrackList();
    static void trackListed (int index, int count, const mpk::SelectedTrack&);
    void removeTrackLink (const juce::String& id);
    int linkedLayout (const juce::String& id) const;     // 0 = no link
    static bool getSelectedTrack (mpk::SelectedTrack&);  // the last track Live selected
    static void trackSelected (const mpk::SelectedTrack&);

    LayoutSender sender;
    juce::AudioProcessorValueTreeState params;

private:
    void parameterChanged (const juce::String&, float) override;
    void updateTrackProperties (const TrackProperties&) override;
    juce::String getTrackName() const;
    void resendTempo();
    mutable juce::CriticalSection trackLock;
    juce::String trackName;
    void handleAsyncUpdate() override;
    bool buildJob (int index, LayoutSender::Job&);

    mutable juce::CriticalSection layoutLock;
    juce::Array<Layout> layouts;
    juce::Array<TrackLink> trackLinks;                   // under layoutLock
    int resolveLink (const TrackLink&) const;            // layoutLock held; 0 = layout gone
    void onTrackSelected (const mpk::SelectedTrack&);
    mpk::PadScale padScale;
    Banks banks = defaultBanks();                        // under layoutLock
    std::vector<int> colours = mpk::defaultColours();   // under layoutLock
    static Banks defaultBanks();
    mpk::Arp arp;
    std::atomic<bool> tempoChanged { false };
    int sentBpm = 0;                                     // message thread
    void sendTempoIfChanged();
    std::atomic<int> midiRequest { 0 };
    struct ParameterListener : juce::Thread
    {
        explicit ParameterListener (MPKLayoutsProcessor& p) : juce::Thread ("MPK249 parameter display"), owner (p) {}
        ~ParameterListener() override { stopThread (2000); }
        void run() override;
        MPKLayoutsProcessor& owner;
    };
    ParameterListener parameterListener { *this };
    // The knobs overlay above Live (one per process, alive while an instance exists).
    juce::SharedResourcePointer<KnobsView::Overlay> knobsOverlay;
    std::shared_ptr<std::atomic<bool>> alive = std::make_shared<std::atomic<bool>> (true);

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (MPKLayoutsProcessor)
};
