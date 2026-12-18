#pragma once
#include <juce_audio_utils/juce_audio_utils.h>
#include "PluginProcessor.h"
#include "PresetEditor.h"
#include "KnobsView.h"

// Arpeggiator: a 16-step grid (click to switch a step on or off), type, division, range,
// gate, swing. Every change goes straight into the keyboard's RAM.
class ArpPanel : public juce::Component, private juce::Timer
{
public:
    explicit ArpPanel (MPKLayoutsProcessor&);
    void paint (juce::Graphics&) override;
    void resized() override;
    void mouseDown (const juce::MouseEvent&) override;
    void mouseDrag (const juce::MouseEvent&) override;

private:
    void timerCallback() override;
    void store();                                // controls -> processor (and keyboard)
    int stepAt (juce::Point<int>) const;         // -1 = none
    MPKLayoutsProcessor& proc;
    mpk::Arp arp;
    juce::Rectangle<int> grid;
    int dragValue = -1;                          // while dragging over steps: 1 = turning on, 0 = off
    int lastDragStep = -1;
    juce::Label typeLabel, divisionLabel, rangeLabel, lengthLabel, gateLabel, swingLabel, note, tempoInfo;
    juce::ComboBox type, division, range;
    juce::Slider length, gate, swing;
    juce::ToggleButton pattern { "Step pattern on (off: every step plays)" },
                      afterLayout { "Add the arpeggiator to every layout sent" },
                      tempo { "Keyboard tempo follows the DAW (clock Internal: the arp runs without the transport)" };
    juce::TextButton send { "Send to keyboard" };
};

// Colours: the pad colours the MPKReborn script uses in Live (drum sounds, scale, chords, clips).
class ColoursPanel : public juce::Component
{
public:
    explicit ColoursPanel (MPKLayoutsProcessor&);
    void resized() override;
    void paint (juce::Graphics&) override;
    void refresh();

private:
    void store();
    MPKLayoutsProcessor& proc;
    juce::OwnedArray<juce::Label> labels, heads;
    juce::OwnedArray<juce::ComboBox> boxes;
    juce::Label note;
    juce::TextButton reset { "Default colours" };
};

// Pads: the role of each pad bank (A-D). In Live the MPKReborn script plays Drums, Scale, Chords and
// Clips; Plugin writes a scale of its own into the bank (any DAW); Preset leaves the layout's notes.
class PadsPanel : public juce::Component, private juce::Timer
{
public:
    explicit PadsPanel (MPKLayoutsProcessor&);
    void resized() override;
    void refresh();

private:
    void timerCallback() override;
    void store();
    MPKLayoutsProcessor& proc;
    juce::Label header[5], bankLabel[4], note, liveInfo;
    juce::ComboBox role[4], octave[4], root[4], scale[4];
    juce::TextButton reset { "Default: A drums, B scale, C chords, D clips" },
                     drumBank { "Bank A: chromatic drum pads (any DAW)" },
                     sendBanks { "Send to keyboard" };
    // Colours of the "Scale written by the plugin" banks (any DAW)
    juce::Label pluginHead, rootColLabel, scaleColLabel, onColLabel, liveHead;
    juce::ComboBox rootCol, scaleCol, onCol;
    juce::ToggleButton colourPads { "Colour the pads" };
    // Colours of the (Live) roles, used by the MPKReborn script
    ColoursPanel colours;
    bool shownLive = false;
    int shownLiveFeatures = -1;
    void storeColours();
public:
    int preferredHeight() const;
};

// Tracks: this plugin as master. Live's selected track (from the MPKReborn script) gets the
// layout linked to it; links are kept in the project.
class TracksPanel : public juce::Component, private juce::Timer
{
public:
    explicit TracksPanel (MPKLayoutsProcessor&);
    void resized() override;
    void refresh();                              // layouts or links changed

private:
    void timerCallback() override;
    void rebuildRows();
    MPKLayoutsProcessor& proc;
    juce::ToggleButton master { "Master: send the layout linked to the track selected in Live (needs the MPKReborn script)" };
    juce::Label selected, defaultLabel, note, tableHead;
    juce::ComboBox defaultBox;
    // One row per track of the set: its name and the layout linked to it.
    struct Row { juce::Label name; juce::ComboBox layout; juce::String id, trackName; };
    juce::OwnedArray<Row> rows;
    juce::Component rowsHolder;
    juce::Viewport viewport;
    juce::String shown, shownRows;
};

class MPKLayoutsEditor : public juce::AudioProcessorEditor,
                         private juce::ListBoxModel,
                         private juce::Timer
{
public:
    explicit MPKLayoutsEditor (MPKLayoutsProcessor&);
    ~MPKLayoutsEditor() override;
    void paint (juce::Graphics&) override;
    void resized() override;

private:
    int getNumRows() override;
    void paintListBoxItem (int row, juce::Graphics&, int w, int h, bool selected) override;
    void selectedRowsChanged (int) override;
    void listBoxItemDoubleClicked (int row, const juce::MouseEvent&) override;
    void timerCallback() override;

    void refresh();
    void fillPorts();
    void addFiles();
    void addStored();
    void removeSelected();
    void move (int delta);
    void storeSelectedFields();
    void installAbletonScript();
    void chooseRemoteScriptsFolder();
    void writeAbletonScript (juce::File remoteScripts);

    MPKLayoutsProcessor& proc;
    juce::Array<Layout> layouts;
    std::unique_ptr<juce::FileChooser> chooser;

    void showTab (int);
    juce::TextButton layoutsTab { "Layouts" }, editTab { "Edit" }, arpTab { "Arp" }, helpTab { "Help" },
                     tracksTab { "Tracks" }, padsTab { "Pads" }, knobsTab { "Knobs" }, scriptTab { "Script" };
    // Script tab: the MPKReborn script, the Ableton preset, the firmware patch
    juce::TextEditor scriptText;
    juce::Label scriptStatus;
    juce::TextButton storeAbleton { "Save the Ableton preset on the keyboard..." }, saveAbletonSyx { "Save the Ableton preset as .syx..." },
                     patchFirmware { "Patch the Akai firmware file..." };
    juce::ComboBox patchLevel;
    juce::HyperlinkButton akaiLink { "Akai firmware downloads (akaipro.com)", juce::URL ("https://www.akaipro.com/mpk249") },
                          toolLink { "Firmware patcher for Python (GitHub)", juce::URL ("https://github.com/dobemad/MPK249/tree/main/tools/firmware") };
    void refreshScriptStatus();
    void storeAbletonPreset();
    void saveAbletonPresetFile();
    void patchFirmwareFile();
    TracksPanel tracksPanel;
    PadsPanel padsPanel;
    juce::Viewport padsView;
    KnobsPanel knobsPanel;
    ArpPanel arpPanel;
    PresetEditorPanel editPanel;
    juce::TextEditor helpText;
    int tab = 0;
    int shownLiveFeatures = -1;   // -1 = not applied yet
    void applyLiveFeatures();
    bool midiOptions = true;

    juce::Label title, buildLabel, portLabel, labelLabel, displayLabel, status, help;
    juce::ComboBox portBox, channelBox, ccBox;
    juce::TextButton refreshPorts { "Refresh" }, addFile { "Add preset files..." }, addSlot { "Add stored preset..." },
                     remove { "Remove" }, up { "Up" }, down { "Down" }, tryButton { "Send to keyboard" },
                     editable { "Make editable" }, installScript { "Install / update the script..." };
    juce::ToggleButton pcToggle { "Program Change selects layout" }, loadToggle { "Send the layout when the project opens" },
                      paramToggle { "Link with the MPKReborn script (Live): tracks, pad roles and colours, knobs view" };
    juce::TextEditor labelEdit, displayEdit;
    juce::ListBox list { "Layouts", this };
    juce::StringArray portNames;
    int shownApplied = -1;
    juce::String shownStatus;
};
