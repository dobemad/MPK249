#pragma once
#include <juce_gui_basics/juce_gui_basics.h>
#include "MpkCore.h"
#include "MapEditor.h"

// The 16 knobs A/B of the device focused in Live, sent by the MPKReborn script ("MPK249KNOBS" and
// "MPK249PAGES" packets): shown in the Knobs tab and, for a moment, in an overlay window above Live
// whenever the page changes or a knob is turned. Live only (the data comes from the script).
namespace KnobsView
{
    // Shared by every instance in the process (any thread).
    void store (const mpk::KnobsState&);
    void storePages (const std::string& device, const std::vector<std::string>& names);
    bool get (mpk::KnobsState&);                         // false until the script sent one
    juce::StringArray pages (juce::String& device);
    double lastPacketMs();                               // Time::getMillisecondCounterHiRes of the last one
    void requestPage (int page);                         // 1-n: asks the script (UDP 47251)

    // Overlay options, kept in the project by every instance (the last one loaded wins).
    enum Position { bottom = 0, top, bottomRight, topRight };
    extern std::atomic<bool> overlayOn;
    extern std::atomic<int> overlayPosition;

    // Draws the 16 knobs in `area`: header (device, page), two rows of 8.
    void paint (juce::Graphics&, juce::Rectangle<int> area, const mpk::KnobsState&, bool overlay);

    // The overlay: one per process, kept alive while a plugin instance exists.
    class Overlay : private juce::Timer
    {
    public:
        Overlay();
        ~Overlay() override;
    private:
        void timerCallback() override;
        void place();
        struct Window;
        std::unique_ptr<Window> window;
        int shownSeq = -1;
        double hideAt = 0.0;
        JUCE_DECLARE_NON_COPYABLE (Overlay)
    };
}

// Knobs tab: the 16 knobs, the page list and the overlay options.
class KnobsPanel : public juce::Component, private juce::Timer, private juce::ListBoxModel
{
public:
    KnobsPanel();
    void paint (juce::Graphics&) override;
    void resized() override;

private:
    void timerCallback() override;
    int getNumRows() override;
    void paintListBoxItem (int row, juce::Graphics&, int w, int h, bool selected) override;
    void listBoxItemClicked (int row, const juce::MouseEvent&) override;
    juce::Rectangle<int> knobsArea;
    mpk::KnobsState state;
    bool hasState = false;
    juce::StringArray pageNames;
    juce::TextButton prev { juce::String::charToString (0x25C0) }, next { juce::String::charToString (0x25B6) };
    juce::ToggleButton overlay { "Show an overlay above Live when you change page or turn a knob" };
    juce::ComboBox position;
    juce::Label note, pagesHead;
    juce::ListBox list { "Pages", this };
    juce::TextButton editMap { "Edit map..." };
    MapEditor mapEditor;
    std::string shownKey;
};
