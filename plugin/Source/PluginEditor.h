#pragma once
#include <juce_audio_utils/juce_audio_utils.h>
#include "PluginProcessor.h"
#include "PresetEditor.h"

// Pad scales: tonic, scale, octave, bank and colours, with a preview of the 4x4 pads.
class ScalePanel : public juce::Component
{
public:
    explicit ScalePanel (MPKLayoutsProcessor&);
    void paint (juce::Graphics&) override;
    void resized() override;

private:
    void store();
    MPKLayoutsProcessor& proc;
    juce::Label rootLabel, scaleLabel, octaveLabel, bankLabel, rootColLabel, scaleColLabel, onColLabel, keysNote;
    juce::ComboBox root, scale, octave, bank, rootCol, scaleCol, onCol;
    juce::ToggleButton colours { "Colour the pads (root / other notes)" }, afterLayout { "Add the scale to every layout sent" };
    juce::TextButton send { "Send scale to pads" };
    juce::Rectangle<int> preview;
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

    MPKLayoutsProcessor& proc;
    juce::Array<Layout> layouts;
    std::unique_ptr<juce::FileChooser> chooser;

    void showTab (int);
    juce::TextButton layoutsTab { "Layouts" }, editTab { "Edit" }, scalesTab { "Pad scales" }, helpTab { "Help" };
    ScalePanel scalePanel;
    PresetEditorPanel editPanel;
    juce::TextEditor helpText;
    int tab = 0;
    bool midiOptions = true;

    juce::Label title, portLabel, labelLabel, displayLabel, status, help;
    juce::ComboBox portBox, channelBox, ccBox;
    juce::TextButton refreshPorts { "Refresh" }, addFile { "Add preset files..." }, addSlot { "Add stored preset..." },
                     remove { "Remove" }, up { "Up" }, down { "Down" }, tryButton { "Send to keyboard" },
                     editable { "Make editable" };
    juce::ToggleButton pcToggle { "Program Change selects layout" }, loadToggle { "Send the layout when the project opens" },
                      paramToggle { "Ableton script link: knob you turn on the screen, clip colours on pad bank D" };
    juce::TextEditor labelEdit, displayEdit;
    juce::ListBox list { "Layouts", this };
    juce::StringArray portNames;
    int shownApplied = -1;
    juce::String shownStatus;
};
