#pragma once
#include <juce_gui_basics/juce_gui_basics.h>

// Map editor (Knobs tab, Live only): pages of 8 parameters for the device in focus in Live, saved as
// <Remote Scripts>/MPKReborn/maps/<device>.json, the file the MPKReborn script reads (knobs A = the
// page, knobs B = the next one). The parameter names come from the script ("MPK249PARAMLIST").
// Other fields of an existing map (e.g. "faders") are kept as they are.
// "Keyboard presets": choosing one of them on the keyboard focuses this synth in Live; without such a
// line the script matches the preset's name against the maps' device names.
namespace MapParams
{
    // Shared by every instance (any thread): the parameter list of the focused device, sent in chunks.
    void storeChunk (const juce::String& packet);        // "MPK249PARAMLIST\t<device>\t<class>\t<first>\t<total>\t<names>"
    bool get (juce::String& device, juce::String& className, juce::StringArray& names);   // true when complete
    void request();                                      // asks the script (UDP 47251)
    // Learn: the parameter you move with the mouse in Live ("MPK249TOUCHED\t<device>\t<name>\t<Live index>").
    void storeTouched (const juce::String& packet);
    int touched (juce::String& device, juce::String& name, int* index = nullptr);   // a number that goes up with each one
    void learn (bool on);                                // tells the script (UDP 47251)
}

class MapEditor : public juce::Component, private juce::Timer
{
public:
    MapEditor();
    ~MapEditor() override;
    void resized() override;
    void paint (juce::Graphics&) override;
    std::function<void()> onClose;
    void start();                                        // asks the script for the focused device

private:
    void timerCallback() override;
    void loadMap();                                      // the existing map of the device, or a new one
    bool save();
    void refreshPages();
    void refreshSlots();
    void filterParams();
    juce::var& page (int index);
    juce::File mapsFolder() const;

    struct ParamList;
    struct PageList;
    std::unique_ptr<ParamList> paramModel;
    std::unique_ptr<PageList> pageModel;

    juce::String device, className;
    juce::StringArray allParams, shownParams;
    juce::Array<int> shownIndex;
    juce::File file;
    juce::var map;                                       // the whole JSON object
    int currentPage = 0, selectedSlot = 0;
    bool waiting = false, dirty = false;
    double askedAt = 0.0;

    juce::Label title, status, searchLabel, pageNameLabel, presetsLabel, slotsHead, help;
    juce::TextEditor search, pageName, presets;
    juce::ListBox params, pages;
    void assign (const juce::String& parameter, int index);        // onto the selected knob, then the next knob
    void changed();                                      // saves at once: the script reads it within a second
    int shownTouched = 0;
    double lastLearn = 0.0, lastListAsk = 0.0;
    juce::TextButton reload { "Read the device again" }, saveButton { "Save map" }, close { "Close" },
                     addPage { "Add page" }, removePage { "Remove page" }, pageUp { "Up" }, pageDown { "Down" },
                     clearSlot { "Clear knob" }, learnButton { "Learn" };
    juce::OwnedArray<juce::TextButton> slots;
};
