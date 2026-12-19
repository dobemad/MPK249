// Preset editor inside the plugin: a drawing of the MPK249 where every pad, knob, fader,
// switch and DAW button can be clicked and edited. Changes go straight to the keyboard
// (RAM, not saved) when "Keyboard follows the edits" is on.
#pragma once
#include <juce_audio_utils/juce_audio_utils.h>
#include "PluginProcessor.h"

struct ControlRef
{
    mpk::Control kind = mpk::Control::Pad;
    int index = -1;              // 0-based inside its kind; -1 = nothing selected
    bool valid() const { return index >= 0; }
};

// The keyboard drawing (same coordinates as layout.json of the editor app).
class KeyboardView : public juce::Component
{
public:
    std::function<void (ControlRef)> onSelect;
    std::function<void (int)> onDivision;   // a time division on the red band was clicked (0-7)
    void setDump (const mpk::Bytes* d) { dump = d; repaint(); }
    void setSelected (ControlRef c) { selected = c; repaint(); }
    int padBank = 0, controlBank = 0;
    bool liveNames = true;    // legends: what each control does in Live (MPKReborn script), else its CC

    void paint (juce::Graphics&) override;
    void mouseDown (const juce::MouseEvent&) override;

private:
    juce::AffineTransform toScreen() const;
    juce::Rectangle<float> divisionBox (int i) const;   // label i on the red band under the switches
    juce::String legend (mpk::Control, int index) const;
    bool sel (mpk::Control, int index) const;
    const mpk::Bytes* dump = nullptr;
    ControlRef selected;
};

class PresetEditorPanel : public juce::Component, private juce::Timer
{
public:
    explicit PresetEditorPanel (MPKLayoutsProcessor&);
    void paint (juce::Graphics&) override;
    void resized() override;
    void reload();                         // layouts changed in the other tab
    void selectLayout (int index);         // 1-based

private:
    void timerCallback() override;
    void fillLayoutBox();
    void loadCurrent();
    void select (ControlRef);
    void buildFields();
    void setField (const mpk::Field&, int value);
    void newFromTemplate();
    void saveAsFile();
    void storeInMemory();
    int typeOfSelected() const;

    MPKLayoutsProcessor& proc;
    juce::Array<Layout> layouts;
    int current = 0;                       // 1-based layout being edited, 0 = none
    mpk::Bytes dump;
    ControlRef sel;
    juce::String pendingName;

    KeyboardView keyboard;
    juce::Label layoutLabel, nameLabel, info, fieldTitle;
    juce::ComboBox layoutBox;
    juce::TextEditor nameEdit;
    juce::TextButton newButton { "Open / new..." }, saveButton { "Save as .syx..." }, sendButton { "Send to keyboard" },
                     storeButton { "Save on keyboard..." },
                     editableButton { "Make editable (read it from the keyboard)" };
    juce::ToggleButton follow { "Keyboard follows the edits" };
    juce::ToggleButton liveMap { "Show what each control does in Live" };
    bool showingTemplate = false;   // no editable layout: the Ableton preset shown read-only, as a reference
    void readFromKeyboard (int slot);    // a stored preset becomes an editable layout
    juce::OwnedArray<juce::Label> fieldLabels;
    juce::OwnedArray<juce::Component> fieldEditors;
    std::unique_ptr<juce::FileChooser> chooser;
};
