#include "KnobsView.h"
#include <mutex>

namespace KnobsView
{
std::atomic<bool> overlayOn { true };
std::atomic<int> overlayPosition { bottom };

namespace
{
    std::mutex lock;
    mpk::KnobsState current;
    bool have = false;
    double lastMs = 0.0;
    std::string pagesDevice;
    std::vector<std::string> pageNames;

    const juce::Colour bg (0xff1e1f22), cell (0xff26282c), ring (0xff3a3d43), blue (0xff4fc3f7), orange (0xffff9f1c),
                       dim (0xffa0a4ab);
    constexpr double kShowMs = 2500.0;
}

void store (const mpk::KnobsState& s)
{
    std::lock_guard<std::mutex> g (lock);
    current = s;
    have = true;
    lastMs = juce::Time::getMillisecondCounterHiRes();
}

void storePages (const std::string& device, const std::vector<std::string>& names)
{
    std::lock_guard<std::mutex> g (lock);
    pagesDevice = device;
    pageNames = names;
}

bool get (mpk::KnobsState& s)
{
    std::lock_guard<std::mutex> g (lock);
    if (have) s = current;
    return have;
}

juce::StringArray pages (juce::String& device)
{
    std::lock_guard<std::mutex> g (lock);
    juce::StringArray out;
    if (! have || pagesDevice != current.device || current.pages == 0) return out;
    device = juce::String::fromUTF8 (pagesDevice.c_str());
    for (auto& n : pageNames) out.add (juce::String::fromUTF8 (n.c_str()));
    return out;
}

double lastPacketMs()
{
    std::lock_guard<std::mutex> g (lock);
    return lastMs;
}

void requestPage (int page)
{
    juce::DatagramSocket socket (false);
    const juce::String text = "MPK249GOTOPAGE\t" + juce::String (page);
    socket.write ("127.0.0.1", 47251, text.toRawUTF8(), (int) text.getNumBytesAsUTF8());
}

static juce::String u8 (const std::string& s) { return juce::String::fromUTF8 (s.c_str()); }

static void paintKnob (juce::Graphics& g, juce::Rectangle<float> r, const juce::String& label, const mpk::KnobCell& c,
                       bool hot, bool overlay)
{
    g.setColour (hot ? juce::Colour (0xff3a2a10) : cell);
    g.fillRoundedRectangle (r, 6.0f);
    if (hot)
    {
        g.setColour (orange);
        g.drawRoundedRectangle (r.reduced (1.0f), 6.0f, 2.0f);
    }
    auto area = r.reduced (4.0f);
    g.setColour (dim);
    g.setFont (juce::FontOptions (overlay ? 11.0f : 11.0f));
    g.drawText (label, area.removeFromTop (14.0f), juce::Justification::centred);
    auto nameArea = area.removeFromBottom (overlay ? 30.0f : 32.0f);
    const float d = juce::jmin (area.getWidth(), area.getHeight()) - 4.0f;
    auto knob = juce::Rectangle<float> (d, d).withCentre (area.getCentre());
    const float start = juce::MathConstants<float>::pi * 1.25f, span = juce::MathConstants<float>::pi * 1.5f;
    const bool empty = c.name.empty();
    juce::Path back, value;
    back.addCentredArc (knob.getCentreX(), knob.getCentreY(), d * 0.42f, d * 0.42f, 0.0f, -start + 0.0f, -start + span, true);
    g.setColour (ring);
    g.strokePath (back, juce::PathStrokeType (d * 0.09f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));
    if (! empty)
    {
        const float end = -start + span * (float) c.value / 127.0f;
        value.addCentredArc (knob.getCentreX(), knob.getCentreY(), d * 0.42f, d * 0.42f, 0.0f, -start, juce::jmax (-start + 0.02f, end), true);
        g.setColour (hot ? orange : blue);
        g.strokePath (value, juce::PathStrokeType (d * 0.09f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));
    }
    g.setColour (juce::Colours::white.withAlpha (empty ? 0.3f : 0.9f));
    g.setFont (juce::FontOptions (juce::jlimit (9.0f, 14.0f, d * 0.2f)));
    g.drawFittedText (empty ? juce::String ("-") : u8 (c.text), knob.reduced (d * 0.2f).toNearestInt(), juce::Justification::centred, 1);
    g.setColour (juce::Colours::white.withAlpha (empty ? 0.3f : 0.95f));
    g.setFont (juce::FontOptions (12.0f));
    g.drawFittedText (empty ? juce::String ("-") : u8 (c.name), nameArea.toNearestInt(), juce::Justification::centredTop, 2, 0.8f);
}

// Overlay cell: big value, name, flat bar. Arcs are too small to read over Live (dobemad, 13 Dec).
static void paintOverlayCell (juce::Graphics& g, juce::Rectangle<float> r, const juce::String& label, const mpk::KnobCell& c, bool hot)
{
    const bool empty = c.name.empty();
    g.setColour (hot ? juce::Colour (0xff3a2a10) : cell);
    g.fillRoundedRectangle (r, 6.0f);
    if (hot)
    {
        g.setColour (orange);
        g.drawRoundedRectangle (r.reduced (1.0f), 6.0f, 2.0f);
    }
    auto area = r.reduced (8.0f, 5.0f);
    auto top = area.removeFromTop (16.0f);
    g.setColour (dim);
    g.setFont (juce::FontOptions (11.0f));
    g.drawText (label, top.removeFromRight (28.0f), juce::Justification::centredRight);
    g.setColour (juce::Colours::white.withAlpha (empty ? 0.3f : 0.95f));
    g.setFont (juce::FontOptions (14.0f, juce::Font::bold));
    g.drawFittedText (empty ? juce::String ("-") : u8 (c.name), top.toNearestInt(), juce::Justification::centredLeft, 1, 0.75f);
    auto bar = area.removeFromBottom (7.0f);
    g.setColour (ring);
    g.fillRoundedRectangle (bar, 3.5f);
    if (! empty)
    {
        g.setColour (hot ? orange : blue);
        g.fillRoundedRectangle (bar.withWidth (juce::jmax (7.0f, bar.getWidth() * (float) c.value / 127.0f)), 3.5f);
    }
    g.setColour (empty ? juce::Colours::white.withAlpha (0.3f) : (hot ? orange : juce::Colours::white));
    g.setFont (juce::FontOptions (22.0f, juce::Font::bold));
    g.drawFittedText (empty ? juce::String() : u8 (c.text), area.reduced (0.0f, 2.0f).toNearestInt(), juce::Justification::centredLeft, 1, 0.7f);
}

void paint (juce::Graphics& g, juce::Rectangle<int> area, const mpk::KnobsState& s, bool overlay)
{
    auto r = area.toFloat();
    g.setColour (juce::Colours::white);
    g.setFont (juce::FontOptions (overlay ? 20.0f : 18.0f, juce::Font::bold));
    auto head = r.removeFromTop (overlay ? 30.0f : 26.0f);
    juce::String title = u8 (s.device);
    if (s.pages > 0) title << "   page " << s.page << "/" << s.pages << "   " << u8 (s.pageA);
    g.drawText (title, head, juce::Justification::centredLeft);
    for (int bank = 0; bank < 2; ++bank)
    {
        g.setColour (dim);
        g.setFont (juce::FontOptions (overlay ? 12.0f : 11.0f));
        juce::String rowTitle = bank == 0 ? "KNOBS A" : "KNOBS B";
        if (s.pages > 0)
        {
            const int page = s.page + bank;
            if (page <= s.pages) rowTitle << "  -  page " << page << "  " << u8 (bank == 0 ? s.pageA : s.pageB);
        }
        g.drawText (rowTitle, r.removeFromTop (16.0f), juce::Justification::centredLeft);
        auto row = r.removeFromTop ((r.getHeight() - (bank == 0 ? 16.0f : 0.0f)) / (bank == 0 ? 2.0f : 1.0f));
        const float w = row.getWidth() / 8.0f;
        for (int i = 0; i < 8; ++i)
        {
            const int slot = bank * 8 + i;
            auto cellArea = row.removeFromLeft (w).reduced (3.0f, 2.0f);
            const juce::String label = "K" + juce::String (i + 1) + (bank == 0 ? "A" : "B");
            if (overlay) paintOverlayCell (g, cellArea, label, s.cells[(size_t) slot], slot == s.touched);
            else         paintKnob (g, cellArea, label, s.cells[(size_t) slot], slot == s.touched, overlay);
        }
    }
}

// ------------------------------------------------------------------ overlay window
struct Overlay::Window : public juce::Component
{
    Window()
    {
        setOpaque (false);
        setInterceptsMouseClicks (false, false);
        setWantsKeyboardFocus (false);
        setAlwaysOnTop (true);
    }
    void paint (juce::Graphics& g) override
    {
        g.setColour (bg.withAlpha (0.94f));
        g.fillRoundedRectangle (getLocalBounds().toFloat(), 10.0f);
        g.setColour (juce::Colours::white.withAlpha (0.12f));
        g.drawRoundedRectangle (getLocalBounds().toFloat().reduced (0.5f), 10.0f, 1.0f);
        if (have) KnobsView::paint (g, getLocalBounds().reduced (12, 8), state, true);
    }
    mpk::KnobsState state;
    bool have = false;
};

Overlay::Overlay() { startTimerHz (20); }

Overlay::~Overlay()
{
    stopTimer();
    window.reset();
}

void Overlay::place()
{
    const auto* display = juce::Desktop::getInstance().getDisplays().getPrimaryDisplay();
    if (display == nullptr || window == nullptr) return;
    const auto area = display->userArea;
    const int w = juce::jmin (1040, area.getWidth() - 40), h = 250;
    juce::Rectangle<int> r (w, h);
    switch (overlayPosition.load())
    {
        case top:         r = r.withCentre ({ area.getCentreX(), area.getY() + 40 + h / 2 }); break;
        case bottomRight: r.setPosition (area.getRight() - w - 20, area.getBottom() - h - 20); break;
        case topRight:    r.setPosition (area.getRight() - w - 20, area.getY() + 40); break;
        default:          r = r.withCentre ({ area.getCentreX(), area.getBottom() - 60 - h / 2 }); break;
    }
    window->setBounds (r);
}

void Overlay::timerCallback()
{
    mpk::KnobsState s;
    const bool have = get (s);
    const double now = juce::Time::getMillisecondCounterHiRes();
    if (have && s.seq != shownSeq)
    {
        const bool first = shownSeq < 0;
        shownSeq = s.seq;
        // The first packet after the plugin starts only sets the counter: no overlay at load time.
        if (! first && overlayOn.load() && now - lastPacketMs() < 1000.0)
        {
            if (window == nullptr)
            {
                window = std::make_unique<Window>();
                // A tool window above everything that never takes the focus: Live keeps the keyboard.
                window->addToDesktop (juce::ComponentPeer::windowIsTemporary
                                      | juce::ComponentPeer::windowIgnoresKeyPresses
                                      | juce::ComponentPeer::windowIgnoresMouseClicks);
            }
            place();
            hideAt = now + kShowMs;
            window->setVisible (true);
            window->toFront (false);
        }
    }
    if (window != nullptr && window->isVisible())
    {
        if (now > hideAt || ! overlayOn.load())
            window->setVisible (false);
        else
        {
            window->state = s;
            window->have = have;
            if (s.touched >= 0) hideAt = juce::jmax (hideAt, now + 800.0);
            window->repaint();
        }
    }
}
} // namespace KnobsView

// ------------------------------------------------------------------ Knobs tab
KnobsPanel::KnobsPanel()
{
    for (auto* c : std::initializer_list<juce::Component*> { &prev, &next, &overlay, &position, &note, &pagesHead, &list, &editMap })
        addAndMakeVisible (c);
    // The map editor covers the tab while it is open (pages of parameters for the synth in focus).
    addChildComponent (mapEditor);
    editMap.setTooltip ("Make or change the pages of parameters of the device in focus in Live (maps/<synth>.json)");
    editMap.onClick = [this] { mapEditor.setVisible (true); mapEditor.toFront (true); mapEditor.start(); };
    mapEditor.onClose = [this] { mapEditor.setVisible (false); };
    prev.onClick = [this] { if (hasState && state.page > 1) KnobsView::requestPage (state.page - 1); };
    next.onClick = [this] { if (hasState && state.page < state.pages) KnobsView::requestPage (state.page + 1); };
    overlay.setToggleState (KnobsView::overlayOn.load(), juce::dontSendNotification);
    overlay.onClick = [this] { KnobsView::overlayOn = overlay.getToggleState(); };
    position.addItemList ({ "Bottom", "Top", "Bottom right", "Top right" }, 1);
    position.setSelectedId (KnobsView::overlayPosition.load() + 1, juce::dontSendNotification);
    position.onChange = [this] { KnobsView::overlayPosition = position.getSelectedId() - 1; };
    note.setText ("The knobs A and B of the device selected in Live, as the MPKReborn script maps them. A device with a "
                  "map (Remote Scripts/MPKReborn/maps) has pages: knobs A = this page, knobs B = the next one; the panel "
                  "arrows up/down or the list change page. Live only.",
                  juce::dontSendNotification);
    note.setColour (juce::Label::textColourId, juce::Colour (0xffa0a4ab));
    note.setFont (juce::FontOptions (12.5f));
    note.setJustificationType (juce::Justification::topLeft);
    pagesHead.setText ("PAGES", juce::dontSendNotification);
    pagesHead.setColour (juce::Label::textColourId, juce::Colour (0xffa0a4ab));
    list.setRowHeight (22);
    list.setColour (juce::ListBox::backgroundColourId, juce::Colour (0xff26282c));
    startTimerHz (15);
}

void KnobsPanel::timerCallback()
{
    mpk::KnobsState s;
    if (! KnobsView::get (s)) return;
    juce::String device;
    const auto names = KnobsView::pages (device);
    const std::string key = s.device + "|" + std::to_string (s.page) + "|" + std::to_string (names.size());
    const bool pagesChanged = key != shownKey || names != pageNames;
    state = s;
    hasState = true;
    if (pagesChanged)
    {
        shownKey = key;
        pageNames = names;
        list.updateContent();
        if (state.page > 0) list.selectRow (state.page - 1, false, true);
        else list.deselectAllRows();
    }
    prev.setEnabled (state.pages > 0 && state.page > 1);
    next.setEnabled (state.pages > 0 && state.page < state.pages);
    repaint (knobsArea);
}

int KnobsPanel::getNumRows() { return pageNames.size(); }

void KnobsPanel::paintListBoxItem (int row, juce::Graphics& g, int w, int h, bool)
{
    const bool cur = row == state.page - 1, nextPage = row == state.page;
    if (cur) g.fillAll (juce::Colour (0xff4fc3f7));
    else if (nextPage) g.fillAll (juce::Colour (0xff26414d));
    g.setColour (cur ? juce::Colours::black : juce::Colours::white);
    g.setFont (juce::FontOptions (13.0f));
    g.drawText (juce::String (row + 1) + "  " + pageNames[row], 6, 0, w - 8, h, juce::Justification::centredLeft);
}

void KnobsPanel::listBoxItemClicked (int row, const juce::MouseEvent&) { KnobsView::requestPage (row + 1); }

void KnobsPanel::paint (juce::Graphics& g)
{
    if (hasState) KnobsView::paint (g, knobsArea, state, false);
    else
    {
        g.setColour (juce::Colour (0xffa0a4ab));
        g.drawText ("Waiting for the MPKReborn script (Live only)...", knobsArea, juce::Justification::centred);
    }
}

void KnobsPanel::resized()
{
    auto r = getLocalBounds();
    auto side = r.removeFromRight (230);
    r.removeFromRight (10);
    pagesHead.setBounds (side.removeFromTop (22));
    list.setBounds (side);
    note.setBounds (r.removeFromBottom (48));
    auto row = r.removeFromBottom (28);
    overlay.setBounds (row.removeFromLeft (460));
    position.setBounds (row.removeFromLeft (140));
    r.removeFromBottom (8);
    mapEditor.setBounds (getLocalBounds());
    auto arrows = r.removeFromTop (28);
    editMap.setBounds (arrows.removeFromLeft (120));
    next.setBounds (arrows.removeFromRight (40));
    arrows.removeFromRight (6);
    prev.setBounds (arrows.removeFromRight (40));
    knobsArea = r;
}
