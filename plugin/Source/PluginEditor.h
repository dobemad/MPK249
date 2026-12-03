#pragma once
#include <juce_audio_utils/juce_audio_utils.h>
#include "PluginProcessor.h"

class MPKLayoutsEditor : public juce::AudioProcessorEditor,
                         private juce::ListBoxModel,
                         private juce::Timer
{
public:
    explicit MPKLayoutsEditor (MPKLayoutsProcessor&);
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

    juce::Label title, portLabel, labelLabel, displayLabel, status, help;
    juce::ComboBox portBox, channelBox, ccBox;
    juce::TextButton refreshPorts { "Refresh" }, addFile { "Add preset files..." }, addSlot { "Add stored preset..." },
                     remove { "Remove" }, up { "Up" }, down { "Down" }, tryButton { "Send to keyboard" };
    juce::ToggleButton pcToggle { "Program Change selects layout" }, loadToggle { "Send the layout when the project opens" };
    juce::TextEditor labelEdit, displayEdit;
    juce::ListBox list { "Layouts", this };
    juce::StringArray portNames;
    int shownApplied = -1;
    juce::String shownStatus;
};
