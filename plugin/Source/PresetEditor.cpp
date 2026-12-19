#include "PresetEditor.h"
#include "BinaryData.h"
#include <map>

namespace
{
const juce::Colour bg (0xff1e1f22), panel (0xff2a2c31), accent (0xff3b82c4), textDim (0xffa0a4ab);

// Box positions in pixels of the keyboard picture, as in layout.json of the editor app.
const juce::Rectangle<float> view (30.0f, 124.0f, 1000.0f, 334.0f);   // panel and the keys
struct Row { float x, y, w, h, dx, dy; };
const Row knobs { 690.0f, 150.0f, 27, 27, 39.05f, 0 }, faders { 695.0f, 203.0f, 17, 77, 38.8f, 0 },
          switches { 693.0f, 300.5f, 21, 16, 38.75f, 0 }, pads { 295.0f, 153.5f, 35, 35, 41.2f, 41.2f },
          padBanks { 250.0f, 207.0f, 24, 17, 0, 29.8f }, controlBanks { 538.0f, 299.0f, 20, 15, 31.0f, 0 },
          daw { 179.0f, 199.0f, 18, 12, 20.0f, 13.0f };
const int dawCell[5][2] = { { 1, 1 }, { 0, 1 }, { 2, 1 }, { 1, 0 }, { 1, 2 } };   // Enter, Left, Right, Up, Down

const juce::uint32 padColours[17] = { 0xff2a2a2a, 0xffe0242b, 0xffff7a1a, 0xffffaa00, 0xffffe41a, 0xff2ec42e,
                                      0xff00c48c, 0xff1ad6d6, 0xff4aa8ff, 0xff2a4dff, 0xff8a3cff, 0xffff63c8,
                                      0xffff1a8c, 0xffc7a8ff, 0xffb0f5b0, 0xffffbfdc, 0xff9a9a9a };

juce::Rectangle<float> box (const Row& r, int i) { return { r.x + i * r.dx, r.y + i * r.dy, r.w, r.h }; }
juce::Rectangle<float> padBox (int i)   // pad 1 is bottom left
{
    return { pads.x + (i % 4) * pads.dx, pads.y + (3 - i / 4) * pads.dy, pads.w, pads.h };
}
juce::Rectangle<float> dawBox (int i) { return { daw.x + dawCell[i][0] * daw.dx, daw.y + dawCell[i][1] * daw.dy, daw.w, daw.h }; }

const char* kindName (mpk::Control c)
{
    switch (c)
    {
        case mpk::Control::Pad: return "Pad"; case mpk::Control::Knob: return "Knob";
        case mpk::Control::Fader: return "Fader"; case mpk::Control::Switch: return "Switch";
        case mpk::Control::Daw: return "DAW button";
        case mpk::Control::Keys: return "Keys";
    }
    return "";
}
} // namespace

// --- KeyboardView --------------------------------------------------------------------
juce::Rectangle<float> KeyboardView::divisionBox (int i) const
{
    const auto w = box (switches, i);
    return { w.getCentreX() - 19.0f, w.getBottom() + 13.0f, 38.0f, 9.0f };
}

juce::AffineTransform KeyboardView::toScreen() const
{
    const float s = juce::jmin (getWidth() / view.getWidth(), getHeight() / view.getHeight());
    const float ox = (getWidth() - view.getWidth() * s) / 2, oy = (getHeight() - view.getHeight() * s) / 2;
    return juce::AffineTransform::translation (-view.getX(), -view.getY()).scaled (s).translated (ox, oy);
}

juce::String KeyboardView::legend (mpk::Control c, int i) const
{
    if (dump == nullptr || dump->size() < mpk::kDumpSize) return {};
    if (liveNames && c != mpk::Control::Pad)
    {
        const auto role = mpk::liveRole (*dump, c, i);
        if (! role.label.empty()) return role.label;
    }
    const auto& f = mpk::controlFields (c);
    const int type = mpk::fieldValue (*dump, c, i, f[0]);
    for (const auto& field : f)
    {
        if (! mpk::fieldShown (field, type)) continue;
        if (field.label == "CC") return juce::String (mpk::fieldValue (*dump, c, i, field));
        if (field.label == "Note") return mpk::noteName (mpk::fieldValue (*dump, c, i, field));
        if (field.label == "Program") return "P" + juce::String (mpk::fieldValue (*dump, c, i, field));
    }
    static const std::map<std::string, const char*> shortNames { { "Aftertouch", "AFT" }, { "Inc/Dec 1", "ID1" },
                                                                 { "Program Bank", "PGB" }, { "Keystroke", "KEY" } };
    const auto t = mpk::optionLabel (f[0], type);
    const auto it = shortNames.find (t);
    return it != shortNames.end() ? it->second : t.c_str();
}

void KeyboardView::paint (juce::Graphics& g)
{
    const auto t = toScreen();
    const float s = t.mat00;
    const juce::Colour keyLabel (0xffe0e0e0);            // white print next to knobs, faders, switches
    auto area = [&t] (juce::Rectangle<float> r) { return r.transformedBy (t); };
    auto text = [&] (juce::Rectangle<float> r, const juce::String& str, float size, juce::Colour col, bool bold = false) {
        g.setColour (col);
        g.setFont (juce::FontOptions (size * s, bold ? juce::Font::bold : juce::Font::plain));
        g.drawFittedText (str, area (r).toNearestInt(), juce::Justification::centred, 1, 0.7f);
    };
    const bool hasDump = dump != nullptr && dump->size() >= mpk::kDumpSize;
    g.reduceClipRegion (area (view).toNearestInt());

    // Body, keys, display.
    g.setColour (juce::Colour (0xff161616));
    g.fillRoundedRectangle (area ({ 36, 128, 988, 326 }), 16 * s);
    g.setColour (juce::Colour (0xff3c3c3c));
    g.drawRoundedRectangle (area ({ 36, 128, 988, 326 }), 16 * s, 2 * s);
    const juce::Rectangle<float> keys (66, 352, 930, 96);
    const float kw = keys.getWidth() / 29;
    for (int i = 0; i < 29; ++i)
    {
        g.setColour (juce::Colour (0xfff4f4f2));
        g.fillRoundedRectangle (area ({ keys.getX() + i * kw + 0.6f, keys.getY(), kw - 1.2f, keys.getHeight() }), 3 * s);
    }
    g.setColour (juce::Colour (0xff101010));
    for (int i = 0; i < 28; ++i)
        if (const int n = i % 7; n == 0 || n == 1 || n == 3 || n == 4 || n == 5)
            g.fillRoundedRectangle (area ({ keys.getX() + (i + 1) * kw - kw * 0.29f, keys.getY(), kw * 0.58f, keys.getHeight() * 0.62f }), 2 * s);
    g.setColour (juce::Colour (0xff1f3fc4));
    g.fillRect (area ({ 482, 162, 113, 59 }));
    text ({ 482, 168, 113, 20 }, "MPK249", 11, juce::Colour (0xffe8eeff));
    text ({ 482, 190, 113, 24 }, hasDump ? juce::String (mpk::presetName (*dump)) : juce::String ("No layout"), 15,
          juce::Colour (0xffe8eeff), true);
    text ({ 70, 315, 120, 26 }, "MPK249", 19, juce::Colours::white, true);
    text ({ 150, 172, 90, 12 }, "DAW CONTROL", 6, textDim);
    text ({ 240, 135, 60, 12 }, "PAD BANK", 6, textDim);
    text ({ 520, 284, 100, 12 }, "CONTROL BANK", 6, textDim);

    auto outline = [&] (juce::Rectangle<float> r, bool isSelected) {
        if (! isSelected) return;
        g.setColour (juce::Colours::white);
        g.drawRoundedRectangle (area (r.expanded (3)), 4 * s, 2.5f);
    };

    // Banks.
    for (int b = 0; b < 4; ++b)
    {
        g.setColour (b == padBank ? juce::Colour (0xfff2b51c) : juce::Colour (0xff7d7d7d));
        g.fillRoundedRectangle (area (box (padBanks, b)), 2 * s);
        text (box (padBanks, b), juce::String::charToString ((juce::juce_wchar) ('A' + b)), 9, juce::Colours::black, true);
    }
    for (int b = 0; b < 3; ++b)
    {
        g.setColour (b == controlBank ? juce::Colour (0xfff2b51c) : juce::Colour (0xff7d7d7d));
        g.fillRoundedRectangle (area (box (controlBanks, b)), 2 * s);
        text (box (controlBanks, b), juce::String::charToString ((juce::juce_wchar) ('A' + b)), 9, juce::Colours::black, true);
    }

    // Pads with their off colour.
    for (int i = 0; i < 16; ++i)
    {
        const int idx = padBank * 16 + i;
        const auto r = padBox (i);
        int colour = 0;
        if (hasDump) colour = juce::jlimit (0, 16, (int) (*dump)[(size_t) (mpk::controlOffset (mpk::Control::Pad, idx) + 9)]);
        const auto c = juce::Colour (padColours[colour]);
        g.setColour (c);
        g.fillRoundedRectangle (area (r), 4 * s);
        text (r.withTrimmedBottom (r.getHeight() / 2), juce::String::charToString ((juce::juce_wchar) ("ABCD"[padBank])) + juce::String (i + 1), 6,
              c.getPerceivedBrightness() > 0.55f ? juce::Colours::black : juce::Colours::white);
        text (r.withTrimmedTop (r.getHeight() / 2), legend (mpk::Control::Pad, idx), 10,
              c.getPerceivedBrightness() > 0.55f ? juce::Colours::black : juce::Colours::white, true);
        outline (r, sel (mpk::Control::Pad, idx));
    }

    // Knobs, faders, switches of the current control bank.
    for (int i = 0; i < 8; ++i)
    {
        const int idx = controlBank * 8 + i;
        auto k = box (knobs, i);
        // Knurled black knob: outer ring with grip lines, white pointer at the top.
        const auto c = k.getCentre();
        const float r = k.getWidth() / 2;
        g.setColour (juce::Colour (0xff050505));
        g.fillEllipse (area (k.expanded (5)));
        g.setColour (juce::Colour (0xff3a3a3a));
        g.drawEllipse (area (k.expanded (5)), 1.0f);
        g.setColour (juce::Colour (0xff262626));
        for (int tick = 0; tick < 24; ++tick)
        {
            const float a = juce::MathConstants<float>::twoPi * (float) tick / 24.0f;
            const auto p1 = juce::Point<float> (c.x + std::cos (a) * (r + 1.5f), c.y + std::sin (a) * (r + 1.5f)).transformedBy (t);
            const auto p2 = juce::Point<float> (c.x + std::cos (a) * (r + 4.5f), c.y + std::sin (a) * (r + 4.5f)).transformedBy (t);
            g.drawLine ({ p1, p2 }, 1.0f);
        }
        g.setColour (juce::Colour (0xff1c1c1c));
        g.fillEllipse (area (k));
        g.setColour (juce::Colour (0xfff0f0f0));
        g.drawLine ({ juce::Point<float> (c.x, k.getY() - 5).transformedBy (t), juce::Point<float> (c.x, k.getY() + 1).transformedBy (t) }, 2.0f * s);
        text (k, legend (mpk::Control::Knob, idx), 10, juce::Colours::white, true);
        text ({ k.getX() - 6, k.getBottom() + 7, k.getWidth() + 12, 9 }, "K" + juce::String (i + 1), 6.5f, keyLabel, true);
        outline (k.expanded (4), sel (mpk::Control::Knob, idx));

        auto f = box (faders, i);
        g.setColour (juce::Colour (0xffd0d0d0));
        for (int tick = 0; tick < 9; ++tick)       // scale ticks on both sides, longer in the middle
        {
            const float ty = f.getY() + 4 + tick * (f.getHeight() - 8) / 8, ln = tick == 4 ? 7.0f : 5.0f;
            g.fillRect (area ({ f.getX() - 2 - ln, ty - 0.4f, ln, 0.8f }));
            g.fillRect (area ({ f.getRight() + 2, ty - 0.4f, ln, 0.8f }));
        }
        g.setColour (juce::Colour (0xff0b0b0b));
        g.fillRect (area ({ f.getCentreX() - 1.5f, f.getY() + 2, 3, f.getHeight() - 4 }));
        g.setColour (juce::Colour (0xff9a9a9a));
        g.fillRoundedRectangle (area ({ f.getX(), f.getCentreY() - 6, f.getWidth(), 12 }), 2 * s);
        text ({ f.getX() - 8, f.getCentreY() - 6, f.getWidth() + 16, 12 }, legend (mpk::Control::Fader, idx), 7, juce::Colours::black, true);
        text ({ f.getX() - 6, f.getBottom() + 4, f.getWidth() + 12, 9 }, "F" + juce::String (i + 1), 6.5f, keyLabel, true);
        outline (f, sel (mpk::Control::Fader, idx));

        auto w = box (switches, i);
        g.setColour (juce::Colour (0xffb5b5b5));
        g.fillRoundedRectangle (area (w.expanded (2)), 3 * s);
        text (w, legend (mpk::Control::Switch, idx), 7, juce::Colours::black, true);
        text ({ w.getX() - 6, w.getBottom() + 3, w.getWidth() + 12, 9 }, "S" + juce::String (i + 1), 6, keyLabel, true);
        outline (w.expanded (2), sel (mpk::Control::Switch, idx));
    }

    // Red band under the switches: the arpeggiator's time division of each switch, as on the
    // panel. The layout's division is highlighted; click one to change it.
    {
        const auto first = divisionBox (0), last = divisionBox (7);
        g.setColour (juce::Colour (0xffc41e24));
        g.fillRect (area ({ first.getX() - 12, first.getY(), last.getRight() - first.getX() + 24, first.getHeight() }));
        const int current = hasDump ? (int) (*dump)[0x14] : -1;
        static const char* names[] = { "1/4", "1/4T", "1/8", "1/8T", "1/16", "1/16T", "1/32", "1/32T" };
        for (int i = 0; i < 8; ++i)
        {
            const auto d = divisionBox (i);
            if (i == current)
            {
                g.setColour (juce::Colour (0xfff2b51c));
                g.fillRoundedRectangle (area (d.reduced (2, 1)), 2 * s);
            }
            text (d, names[i], 6.5f, i == current ? juce::Colours::black : juce::Colours::white, true);
        }
    }

    if (sel (mpk::Control::Keys, 0))
    {
        g.setColour (juce::Colours::white);
        g.drawRect (area ({ 64, 350, 934, 40 }), 2.5f);
    }
    if (hasDump)
    {
        const auto& kf = mpk::controlFields (mpk::Control::Keys);
        text ({ 250, 337, 410, 14 }, "KEYS: " + juce::String (mpk::optionLabel (kf[0], mpk::fieldValue (*dump, mpk::Control::Keys, 0, kf[0])))
                                        + "   OCTAVE " + juce::String (mpk::optionLabel (kf[1], mpk::fieldValue (*dump, mpk::Control::Keys, 0, kf[1])))
                                        + "   (click the keys to change)", 9, textDim);
    }

    // DAW buttons.
    for (int i = 0; i < 5; ++i)
    {
        const auto r = dawBox (i);
        g.setColour (juce::Colour (0xff7d7d7d));
        g.fillRoundedRectangle (area (r), 2 * s);
        outline (r, sel (mpk::Control::Daw, i));
    }
}

bool KeyboardView::sel (mpk::Control c, int index) const { return selected.valid() && selected.kind == c && selected.index == index; }

void KeyboardView::mouseDown (const juce::MouseEvent& e)
{
    const auto p = e.position.transformedBy (toScreen().inverted());
    auto hit = [&p] (juce::Rectangle<float> r) { return r.expanded (4).contains (p); };
    for (int b = 0; b < 4; ++b) if (hit (box (padBanks, b))) { padBank = b; repaint(); return; }
    for (int d = 0; d < 8; ++d)
        if (divisionBox (d).contains (p)) { if (onDivision) onDivision (d); return; }
    for (int b = 0; b < 3; ++b) if (hit (box (controlBanks, b))) { controlBank = b; repaint(); return; }
    ControlRef c;
    for (int i = 0; i < 16 && ! c.valid(); ++i) if (hit (padBox (i))) c = { mpk::Control::Pad, padBank * 16 + i };
    for (int i = 0; i < 8 && ! c.valid(); ++i)
    {
        if (hit (box (knobs, i))) c = { mpk::Control::Knob, controlBank * 8 + i };
        else if (hit (box (faders, i))) c = { mpk::Control::Fader, controlBank * 8 + i };
        else if (hit (box (switches, i))) c = { mpk::Control::Switch, controlBank * 8 + i };
    }
    for (int i = 0; i < 5 && ! c.valid(); ++i) if (hit (dawBox (i))) c = { mpk::Control::Daw, i };
    if (! c.valid() && p.y >= 352.0f) c = { mpk::Control::Keys, 0 };
    if (c.valid() && onSelect) onSelect (c);
}

// --- PresetEditorPanel ----------------------------------------------------------------
PresetEditorPanel::PresetEditorPanel (MPKLayoutsProcessor& p) : proc (p)
{
    layoutLabel.setText ("Layout:", juce::dontSendNotification);
    nameLabel.setText ("Screen name:", juce::dontSendNotification);
    info.setColour (juce::Label::textColourId, textDim);
    info.setJustificationType (juce::Justification::topLeft);
    info.setFont (juce::FontOptions (13.0f));
    fieldTitle.setFont (juce::FontOptions (16.0f, juce::Font::bold));
    nameEdit.setInputRestrictions (mpk::kNameLen);
    for (auto* c : std::initializer_list<juce::Component*> { &keyboard, &layoutLabel, &layoutBox, &nameLabel, &nameEdit, &newButton,
                                                             &saveButton, &sendButton, &storeButton, &follow, &liveMap, &info, &fieldTitle })
        addAndMakeVisible (c);
    keyboard.onSelect = [this] (ControlRef c) { select (c); };
    keyboard.onDivision = [this] (int d) {
        if (current <= 0 || dump.size() < mpk::kDumpSize) return;
        dump[0x14] = (uint8_t) d;
        proc.editLayout (current, dump, 0x14);    // also the keyboard's RAM when it follows the edits
        layouts = proc.getLayouts();
        keyboard.repaint();
    };
    layoutBox.onChange = [this] { current = layoutBox.getSelectedId(); loadCurrent(); };
    nameEdit.onTextChange = [this] { pendingName = nameEdit.getText(); startTimer (250); };
    newButton.onClick = [this] { newFromTemplate(); };
    addChildComponent (editableButton);
    editableButton.onClick = [this] {
        editableButton.setEnabled (false);
        juce::Component::SafePointer<PresetEditorPanel> safe (this);   // (MSVC: no init-capture of `this` in a nested lambda)
        proc.makeEditable (current, [safe] (juce::String error) {
            if (safe == nullptr) return;
            safe->editableButton.setEnabled (true);
            if (error.isNotEmpty())
                juce::AlertWindow::showMessageBoxAsync (juce::MessageBoxIconType::WarningIcon, "MPK249 Layouts", error);
            safe->selectLayout (safe->current);
        });
    };
    saveButton.onClick = [this] { saveAsFile(); };
    storeButton.onClick = [this] { storeInMemory(); };
    sendButton.onClick = [this] { if (current > 0) proc.selectLayout (current); };
    sendButton.setColour (juce::TextButton::buttonColourId, accent);
    newButton.setTooltip ("Read a preset from the keyboard, or start a new layout from the Ableton or the generic preset");
    sendButton.setTooltip ("Puts this layout on the keyboard now, in the active preset's RAM: instant, nothing saved");
    storeButton.setTooltip ("Saves this layout on the keyboard in one of its 30 slots, for good");
    follow.setToggleState (proc.liveEdit.load(), juce::dontSendNotification);
    follow.onClick = [this] { proc.liveEdit = follow.getToggleState(); };
    liveMap.setToggleState (true, juce::dontSendNotification);
    liveMap.onClick = [this] { keyboard.liveNames = liveMap.getToggleState(); keyboard.repaint(); buildFields(); };
    reload();
}

void PresetEditorPanel::reload()
{
    layouts = proc.getLayouts();
    if (current > layouts.size()) current = 0;
    if (current == 0)
        for (int i = 0; i < layouts.size() && current == 0; ++i)
            if (layouts.getReference (i).live) current = i + 1;
    fillLayoutBox();
    loadCurrent();
}

void PresetEditorPanel::selectLayout (int index)
{
    layouts = proc.getLayouts();
    current = index;
    fillLayoutBox();
    loadCurrent();
}

void PresetEditorPanel::fillLayoutBox()
{
    layoutBox.clear (juce::dontSendNotification);
    for (int i = 0; i < layouts.size(); ++i)
        layoutBox.addItem (juce::String (i + 1) + "  " + layouts.getReference (i).label
                               + (layouts.getReference (i).live ? juce::String() : juce::String ("  (stored preset)")), i + 1);
    layoutBox.setSelectedId (current, juce::dontSendNotification);
}

void PresetEditorPanel::loadCurrent()
{
    dump.clear();
    const bool ok = current > 0 && current <= layouts.size() && layouts.getReference (current - 1).live;
    if (ok)
    {
        const auto& l = layouts.getReference (current - 1);
        dump.assign ((const uint8_t*) l.dump.getData(), (const uint8_t*) l.dump.getData() + l.dump.getSize());
        if (l.display.isNotEmpty()) dump = mpk::withDisplayName (dump, l.display.toStdString());
        nameEdit.setText (mpk::presetName (dump), juce::dontSendNotification);
    }
    else
    {
        // Nothing editable: show the Ableton preset (the map the MPKReborn script works with) as a reference.
        dump.assign ((const uint8_t*) BinaryData::Ableton_MPKReborn_syx,
                     (const uint8_t*) BinaryData::Ableton_MPKReborn_syx + BinaryData::Ableton_MPKReborn_syxSize);
        dump = mpk::withDisplayName (dump, "Ableton");
        nameEdit.setText ({}, juce::dontSendNotification);
    }
    showingTemplate = ! ok;
    nameEdit.setEnabled (ok);
    saveButton.setEnabled (ok);
    storeButton.setEnabled (ok);
    sendButton.setEnabled (current > 0);
    if (! ok && current <= 0)
        info.setText ("Nothing to edit yet. \"Open / new...\": read any preset (1-30) from the keyboard, or start from the Ableton "
                      "preset (the map the MPKReborn script expects) or from a generic one. Then change it here: \"Send to keyboard\" "
                      "tries it at once (the active preset's RAM, nothing saved), \"Save on keyboard...\" stores it in a slot for good. "
                      "The drawing shows the Ableton preset, read-only, as a reference: click a control to see what it does.",
                      juce::dontSendNotification);
    else if (! ok)
        info.setText ("This layout only selects a preset stored in the keyboard. Press \"Make editable\" to read it from the "
                      "keyboard (about a second) and edit it here. The drawing shows the Ableton preset as a reference.",
                      juce::dontSendNotification);
    else
        info.setText ("Click a pad, knob, fader, switch or DAW button. A-D and A-C change bank. \"Send to keyboard\" tries the layout "
                      "(RAM, nothing saved); \"Save on keyboard...\" stores it in a slot.", juce::dontSendNotification);
    editableButton.setVisible (! ok && current > 0);
    keyboard.setDump (&dump);
    select (sel);
}

int PresetEditorPanel::typeOfSelected() const
{
    return sel.valid() && ! dump.empty() ? mpk::fieldValue (dump, sel.kind, sel.index, mpk::controlFields (sel.kind)[0]) : 0;
}

void PresetEditorPanel::select (ControlRef c)
{
    sel = dump.empty() ? ControlRef() : c;
    keyboard.setSelected (sel);
    buildFields();
}

void PresetEditorPanel::buildFields()
{
    fieldLabels.clear();
    fieldEditors.clear();
    if (! sel.valid())
    {
        fieldTitle.setText ({}, juce::dontSendNotification);
        resized();
        return;
    }
    juce::String name = kindName (sel.kind);
    if (sel.kind == mpk::Control::Keys) name = "Keys (the keyboard's own channel and octave)";
    else if (sel.kind == mpk::Control::Pad) name << " " << juce::String::charToString ((juce::juce_wchar) ("ABCD"[sel.index / 16])) << (sel.index % 16 + 1);
    else if (sel.kind == mpk::Control::Daw) name << " " << mpk::kDawNames[sel.index];
    else name << " " << juce::String::charToString ((juce::juce_wchar) ("ABC"[sel.index / 8])) << (sel.index % 8 + 1);
    juce::String what;
    if (liveMap.getToggleState())
    {
        if (sel.kind == mpk::Control::Pad)
        {
            static const char* roleText[] = { "Drums: the Drum Rack of the selected track (elsewhere Live's scale)",
                                              "Live's scale", "Chords in Live's scale", "Clips 4x4: launches the clips of the grid",
                                              "a scale written by the plugin", "the notes of the preset" };
            const int role = proc.getBanks()[(size_t) (sel.index / 16)].role;
            what = juce::String ("In Live this bank plays ") + roleText[juce::jlimit (0, 5, role)]
                   + " (Pads tab), with the colours chosen there: the script sets them, not this preset. It expects the Ableton preset's pad notes.";
        }
        else if (sel.kind != mpk::Control::Keys)
        {
            const auto role = mpk::liveRole (dump, sel.kind, sel.index);
            if (! role.label.empty())
            {
                name << "  -  " << role.label;
                what = juce::String ("In Live: ") + role.text
                       + " Give this control another CC or channel and it takes over that control's job (or none).";
            }
            else
                what = "In Live the MPKReborn script does nothing with this message: map it with Live's MIDI Map (Ctrl+M / Cmd+M).";
        }
    }
    fieldTitle.setText (name, juce::dontSendNotification);
    info.setText (showingTemplate ? what + (what.isEmpty() ? "" : "\n") + "The Ableton preset is shown read-only: \"Open / new...\" for one you can edit."
                                  : what, juce::dontSendNotification);

    const int type = typeOfSelected();
    for (const auto& field : mpk::controlFields (sel.kind))
    {
        if (! mpk::fieldShown (field, type)) continue;
        auto* l = fieldLabels.add (new juce::Label ({}, juce::String (field.label) + ":"));
        addAndMakeVisible (l);
        const int value = mpk::fieldValue (dump, sel.kind, sel.index, field);
        const mpk::Field* fp = &field;
        if (! field.options.empty())
        {
            auto* box = new juce::ComboBox();
            for (size_t i = 0; i < field.options.size(); ++i) box->addItem (field.options[i].label, (int) i + 1);
            for (size_t i = 0; i < field.options.size(); ++i)
                if (field.options[i].value == value) box->setSelectedId ((int) i + 1, juce::dontSendNotification);
            box->onChange = [this, fp, box] {
                const int i = box->getSelectedId() - 1;
                if (i >= 0) setField (*fp, fp->options[(size_t) i].value);
            };
            fieldEditors.add (box);
            addAndMakeVisible (box);
        }
        else
        {
            auto* slider = new juce::Slider (juce::Slider::IncDecButtons, juce::Slider::TextBoxLeft);
            slider->setRange (field.minValue, field.maxValue, 1);
            slider->setValue (value, juce::dontSendNotification);
            slider->setTextBoxStyle (juce::Slider::TextBoxLeft, false, 50, 24);
            slider->onValueChange = [this, fp, slider] { setField (*fp, (int) slider->getValue()); };
            fieldEditors.add (slider);
            addAndMakeVisible (slider);
        }
    }
    for (auto* e : fieldEditors) e->setEnabled (! showingTemplate);
    resized();
}

void PresetEditorPanel::setField (const mpk::Field& field, int value)
{
    if (! sel.valid() || dump.empty() || showingTemplate) return;
    const int before = typeOfSelected();
    mpk::setFieldValue (dump, sel.kind, sel.index, field, value);
    proc.editLayout (current, dump, mpk::controlOffset (sel.kind, sel.index) + field.offset);
    layouts = proc.getLayouts();
    keyboard.repaint();
    if (field.offset == 0 && typeOfSelected() != before)
        juce::MessageManager::callAsync ([safe = juce::Component::SafePointer<PresetEditorPanel> (this)] {
            if (safe != nullptr) safe->buildFields();   // other fields for the new type
        });
}

void PresetEditorPanel::timerCallback()
{
    stopTimer();
    if (current <= 0 || dump.empty()) return;
    proc.setScreenName (current, pendingName);
    dump = mpk::withDisplayName (dump, pendingName.toStdString());
    layouts = proc.getLayouts();
    keyboard.repaint();
    fillLayoutBox();
}

void PresetEditorPanel::newFromTemplate()
{
    juce::PopupMenu m;
    juce::PopupMenu stored;
    for (int s = 1; s <= 30; ++s) stored.addItem (100 + s, "Preset " + juce::String (s));
    m.addSubMenu ("Read a preset from the keyboard", stored);
    m.addSeparator();
    m.addItem (1, "New from the Ableton preset (the map the MPKReborn script expects)");
    m.addItem (2, "New from a generic preset (plain MIDI CCs, not tied to the script)");
    if (! dump.empty() && ! showingTemplate) m.addItem (3, "Copy of this layout");
    m.showMenuAsync (juce::PopupMenu::Options().withTargetComponent (newButton), [this] (int choice) {
        if (choice > 100) { readFromKeyboard (choice - 100); return; }
        mpk::Bytes d;
        juce::String label;
        if (choice == 1)
        {
            d.assign ((const uint8_t*) BinaryData::Ableton_MPKReborn_syx, (const uint8_t*) BinaryData::Ableton_MPKReborn_syx + BinaryData::Ableton_MPKReborn_syxSize);
            d = mpk::withDisplayName (d, "Ableton");
            label = "Ableton preset";
        }
        else if (choice == 2) { d.assign ((const uint8_t*) BinaryData::Generic_syx, (const uint8_t*) BinaryData::Generic_syx + BinaryData::Generic_syxSize); label = "Generic layout"; }
        else if (choice == 3) { d = dump; label = layouts.getReference (current - 1).label + " copy"; }
        else return;
        const int index = proc.addLayoutFromDump (label, d);
        if (index > 0) selectLayout (index);
    });
}

void PresetEditorPanel::readFromKeyboard (int slot)
{
    proc.addStoredLayout (slot);
    const int index = proc.getLayouts().size();
    layouts = proc.getLayouts();
    fillLayoutBox();
    info.setText ("Reading preset " + juce::String (slot) + " from the keyboard...", juce::dontSendNotification);
    juce::Component::SafePointer<PresetEditorPanel> safe (this);
    proc.makeEditable (index, [safe, index] (juce::String error) {
        if (safe == nullptr) return;
        if (error.isNotEmpty())
            juce::AlertWindow::showMessageBoxAsync (juce::MessageBoxIconType::WarningIcon, "MPK249 Layouts", error);
        safe->selectLayout (index);
    });
}

void PresetEditorPanel::saveAsFile()
{
    if (dump.empty()) return;
    chooser = std::make_unique<juce::FileChooser> ("Save the layout as an MPK249 preset file",
                                                   juce::File::getSpecialLocation (juce::File::userDocumentsDirectory)
                                                       .getChildFile (juce::File::createLegalFileName (layouts.getReference (current - 1).label) + ".syx"),
                                                   "*.syx");
    chooser->launchAsync (juce::FileBrowserComponent::saveMode | juce::FileBrowserComponent::warnAboutOverwriting,
                          [this] (const juce::FileChooser& fc) {
                              const auto f = fc.getResult();
                              if (f == juce::File()) return;
                              const auto d = mpk::repairTail (dump);
                              f.replaceWithData (d.data(), d.size());
                          });
}

void PresetEditorPanel::storeInMemory()
{
    if (dump.empty() || current <= 0) return;
    juce::PopupMenu m;
    for (int s = 1; s <= 30; ++s)
        m.addItem (s, "Preset " + juce::String (s));
    juce::Component::SafePointer<PresetEditorPanel> safe (this);
    m.showMenuAsync (juce::PopupMenu::Options().withTargetComponent (&storeButton), [safe] (int slot) {
        if (safe == nullptr || slot <= 0) return;
        juce::String text = "The layout is saved on the keyboard as preset " + juce::String (slot)
                            + ", for good (it stays after power off). The preset saved there now is lost unless you have a copy (e.g. the editor app's backup).";
        juce::AlertWindow::showOkCancelBox (juce::MessageBoxIconType::WarningIcon, "Save preset " + juce::String (slot),
                                            text, "Save", "Cancel", nullptr,
                                            juce::ModalCallbackFunction::create ([safe, slot] (int ok) {
                                                if (safe == nullptr || ok == 0) return;
                                                if (! safe->proc.storeLayoutInMemory (safe->current, slot))
                                                    juce::AlertWindow::showMessageBoxAsync (juce::MessageBoxIconType::WarningIcon, "MPK249 Layouts",
                                                                                            "Only a layout made or edited here can be saved.");
                                            }));
    });
}

void PresetEditorPanel::paint (juce::Graphics& g)
{
    g.setColour (panel);
    g.fillRoundedRectangle (keyboard.getBounds().toFloat(), 6.0f);
}

void PresetEditorPanel::resized()
{
    auto r = getLocalBounds();
    auto top = r.removeFromTop (28);
    layoutLabel.setBounds (top.removeFromLeft (60));
    sendButton.setBounds (top.removeFromRight (130));
    top.removeFromRight (6);
    saveButton.setBounds (top.removeFromRight (120));
    top.removeFromRight (6);
    storeButton.setBounds (top.removeFromRight (140));
    top.removeFromRight (6);
    newButton.setBounds (top.removeFromRight (110));
    top.removeFromRight (6);
    layoutBox.setBounds (top);
    r.removeFromTop (6);
    auto second = r.removeFromTop (26);
    nameLabel.setBounds (second.removeFromLeft (95));
    nameEdit.setBounds (second.removeFromLeft (120));
    second.removeFromLeft (16);
    follow.setBounds (second.removeFromLeft (210));
    second.removeFromLeft (10);
    liveMap.setBounds (second);
    r.removeFromTop (6);

    // Drawing on top at full width, the fields of the selected control below in two columns.
    keyboard.setBounds (r.removeFromTop (juce::jmin (r.getHeight() - 150, juce::roundToInt (r.getWidth() * view.getHeight() / view.getWidth()))));
    r.removeFromTop (8);
    fieldTitle.setBounds (r.removeFromTop (24));
    const int rows = (fieldEditors.size() + 1) / 2;
    auto cols = r.removeFromTop (rows * 28);
    auto left = cols.removeFromLeft (cols.getWidth() / 2 - 8);
    cols.removeFromLeft (16);
    for (int i = 0; i < fieldEditors.size(); ++i)
    {
        auto row = (i < rows ? left : cols).removeFromTop (28);
        fieldLabels[i]->setBounds (row.removeFromLeft (100));
        fieldEditors[i]->setBounds (row.reduced (0, 2));
    }
    r.removeFromTop (4);
    if (editableButton.isVisible()) editableButton.setBounds (r.removeFromTop (30).removeFromLeft (320));
    info.setBounds (r);
}
