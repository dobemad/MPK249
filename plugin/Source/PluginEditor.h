#pragma once
#include <juce_audio_utils/juce_audio_utils.h>
#include "PluginProcessor.h"
#include "PresetEditor.h"
#include "KnobsView.h"

// Pad scales: tonic, scale, octave, bank and colours, with a preview of the 4x4 pads.
class ScalePanel : public juce::Component, private juce::Timer
{
public:
    explicit ScalePanel (MPKLayoutsProcessor&);
    void paint (juce::Graphics&) override;
    void resized() override;

private:
    void store();
    void timerCallback() override;   // shows Live's scale when it changes
    void refreshLive();
    MPKLayoutsProcessor& proc;
    juce::Label rootLabel, scaleLabel, octaveLabel, bankLabel, chordLabel, rootColLabel, scaleColLabel, onColLabel, keysNote, liveInfo;
    juce::ComboBox root, scale, octave, bank, chords, rootCol, scaleCol, onCol;
    juce::ToggleButton followLive { "Follow Live's scale (needs the MPK249MX script)" };
    juce::String shownLive;
    bool shownBlocked = false;
    juce::ToggleButton colours { "Colour the pads (root / other notes)" }, afterLayout { "Add the scale to every layout sent" };
    juce::TextButton send { "Send scale to pads" }, drumPads { "Set bank A: chromatic drum pads" };
    juce::Rectangle<int> preview;
};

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

// Pads: the role of each pad bank (A-D). In Live the MPK249MX script plays Drums, Scale, Chords and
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
    juce::TextButton reset { "Default: A drums, B scale, C chords, D clips" };
    bool shownLive = false;
};

// Colours: the pad colours the MPK249MX script uses in Live (drum sounds, scale, chords, clips).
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

// Tracks: this plugin as master. Live's selected track (from the MPK249MX script) gets the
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
    juce::ToggleButton master { "Master: send the layout linked to the track selected in Live (needs the MPK249MX script)" };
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
    juce::TextButton layoutsTab { "Layouts" }, editTab { "Edit" }, scalesTab { "Pad scales" }, arpTab { "Arp" }, helpTab { "Help" },
                     tracksTab { "Tracks" }, padsTab { "Pads" }, coloursTab { "Colours" }, knobsTab { "Knobs" };
    ScalePanel scalePanel;
    TracksPanel tracksPanel;
    PadsPanel padsPanel;
    ColoursPanel coloursPanel;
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
                     editable { "Make editable" }, installScript { "Install Ableton script..." };
    juce::ToggleButton pcToggle { "Program Change selects layout" }, loadToggle { "Send the layout when the project opens" },
                      paramToggle { "Ableton script link: knob you turn on the screen, clip colours on pad bank D" };
    juce::TextEditor labelEdit, displayEdit;
    juce::ListBox list { "Layouts", this };
    juce::StringArray portNames;
    int shownApplied = -1;
    juce::String shownStatus;
};
