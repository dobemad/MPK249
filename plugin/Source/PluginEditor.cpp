#include "PluginEditor.h"
#include "AbletonScript.h"
#include "AbletonPort4.h"

namespace
{
const juce::Colour bg (0xff1e1f22), panel (0xff2a2c31), accent (0xff3b82c4), live (0xff2e8b57), textDim (0xffa0a4ab);
}

const char* const kHelp = R"(MPK249 LAYOUTS - HELP

WHAT IT DOES
The plugin makes no sound. It keeps a list of keyboard layouts inside your project and puts one on the MPK249 when you ask: through the Layout parameter, the "Send now" parameter, the buttons here, or (in Ableton) by selecting the track that holds it. It talks to the keyboard on its 4th MIDI port (Windows MIDIOUT4, macOS "MPK249 Remote"): on Windows turn that port off in the DAW's MIDI settings so the plugin can open it. In Live the MPK249MX_Port4 control surface holds port 4 and the plugin sends through it.

TABS
Layouts - the list. Number N is the layout that goes on the keyboard when the Layout parameter is N.
  Add preset files: a .syx preset (one preset, saved by the editor app or by the keyboard's Send Program). It is written live into the RAM of the keyboard's active preset: instant, nothing saved. Turning the keyboard off or changing preset brings the stored one back.
  Add stored preset: one of the 30 presets saved in the keyboard. Sending it = selecting that preset on the keyboard. The plugin asks the keyboard for its name (it selects the slot for a moment, then goes back).
  Make editable: reads a stored preset from the keyboard (about a second; it opens port 4 in and out together) and turns it into a live layout you can change in the Edit tab. Preset-wide settings that are not readable come from the LiveSuit template.
  Up / Down / Remove: order of the list. Name: shown in the list. Screen (8): name on the keyboard display (live layouts only).
  Send to keyboard (or double-click a row): sends that layout now and sets the Layout parameter to it.
  Send the layout when the project opens: the project brings its keyboard back.
  Program Change / CC (AU and Standalone only; the VST3 receives neither): select a layout from MIDI messages.
Edit - the preset editor. Pick a layout, click a control on the drawing, change its fields below it. "Show what each control does in Live" writes on the drawing the job each knob, fader and switch has with the MPK249MX script (from the CC and channel it sends: give a control another one's CC and it takes over that job); with no layout the drawing shows LiveSuit (preset 25). A-D (pads) and A-C (knobs, faders, switches) change bank. Click the keys for the keyboard's own MIDI channel and octave: every live layout sends them too, so each track can play the keys on its own channel. With "Keyboard follows the edits" each change goes to the keyboard at once (only the changed byte, so it is instant). New layout: start from a template (Ableton + MPK249MX = your LiveSuit, or Generic, a plain MIDI CC layout) or copy the current one. Save as .syx: a file you can load in the editor app or send to a keyboard slot. Save preset: saves the layout on the keyboard as one of its 30 presets, for good (asks first; 25 is the LiveSuit the Ableton script needs). Stored presets can't be edited here: the plugin has no copy of them.
Pad scales - for DAWs other than Live: root, scale or mode (major, minor, dorian, phrygian, lydian, mixolydian, locrian, pentatonics, blues, chromatic), lowest octave, bank and colours, written into the keyboard's pads. "Add the scale to every layout sent" folds the scale into each live layout. "Set bank A: chromatic drum pads" = notes 36-51, like a drum rack in any DAW. The keys can't be remapped by a preset: for them use the DAW's scale tool. In Live with the MPK249MX script the script plays the pads (Pads tab), so this tab does nothing there. Note names: C4 = 60 (Live and most DAWs call it C3); the octave lists show both.
Arp - the keyboard's arpeggiator, written live into the active preset's RAM. Click the 16 steps (or drag over them) to switch them on or off; "Steps" sets the pattern length. Type, Division, Range, Gate and Swing are the keyboard's own settings. "Add the arpeggiator to every layout sent" puts these settings back after each layout. "Keyboard tempo follows the DAW" (not in Live, where the keyboard follows Live's MIDI clock) sets the keyboard's clock to Internal (Global setting, not saved) and writes the DAW's tempo whenever it changes: the arp then runs even with the transport stopped, at the right tempo but not locked to the bar.
Pads - one role for each pad bank A-D. Any DAW: "Scale written by the plugin" (a root, scale and octave of its own for that bank) or "Preset notes" (the layout's own pads). Live only, played by the MPK249MX script: Drums (the selected track's Drum Rack, pads coloured by sound), Live's scale, Chords, Clips 4x4. The roles are written into MPK249MX_settings.txt in the script's folder, so they stay in sets without the plugin.
Colours - Live only: the pad colours the script uses for each role. With Display > Pads: Track colour in the keyboard's menu, scale and chord banks take the selected track's colour instead.
Tracks - Live only: switch Master on and choose a layout for each track of the set; selecting a track puts its layout on the keyboard. A track with its own MPK249 Layouts wins.
Knobs - Live only: the knobs A and B of the device in focus, with the pages of its map (Remote Scripts/MPK249MX/maps), and an optional overlay above Live.

PARAMETERS (seen by the DAW)
Layout (0-128): N puts layout N on the keyboard when it changes; 0 does nothing. Automate it, draw it in a clip envelope, or map it to a control (Ctrl+M in Live).
Send now: sends the current layout again when it goes from off to on. The MPK249MX script presses it when you select a track.

ABLETON AND THE MPK249MX SCRIPT
"Install Ableton script..." (Layouts tab) copies MPK249MX and MPK249MX_Port4 into User Library/Remote Scripts. In Live's MIDI settings: MPK249MX as Control Surface with input and output "MPK249" (port 1); MPK249MX_Port4 in another row with input and output on the MPK249's port 4, so Live holds port 4 and the plugin sends through it. Keep preset 25 (LiveSuit) on the keyboard. The script draws the keyboard's display itself (knob turned, track, scale, preset). "Link with the MPK249MX script" in the Layouts tab switches the whole link off.
The script listens to these CCs (LiveSuit), so a layout that keeps them keeps the Live controls working:
  Transport: Play 118, Stop 117, Loop 114, Record 119, Back 116, Forward 115 - channel 1
  DAW buttons: Up 88 / Down 89 (scenes), Left 20 / Right 21 (tracks), Enter 90 - channel 1
  Knobs A (channel 1, CC 22-29): the device in focus (a rack: macros 1-8; a device with a map: its pages)
  Knobs B (channel 2, CC 22-29): macros 9-16 of the rack (other devices: parameters 9-16)
  Knobs C (channel 3, CC 22-29): K1C pan, K2C send A, K3C send B, K4C groove, K5C root and K6C scale of Live's scale, K7C drum page / clip grid, K8C presets
  Faders A / B / C (channels 1-3, CC 12-19): volume / send A / send B of tracks 1-8
  Switches A (channel 2, CC 32-39): select track 1-8 (press again: arm); switches B (channel 3): mute tracks 1-8
  Switches C (channel 4): S1C undo 32, S2C quantize 33, S3C duplicate 34, S4C metronome 35, S5C scale 36, S6C length 37, S7C / S8C preset -/+ 112 / 113
  Pads A-D: notes 60-86 on channels 2-5; the script turns them into drums, scale, chords or clips (Pads tab)
Edit > "Show what each control does in Live" uses the same list. Everything else is free: use other CCs (or other channels) and map them with Ctrl+M.

OTHER DAWS
Automate the Layout parameter (Bitwig, Reaper, Cubase, Studio One, Logic), or set it from each patch/rackspace (MainStage, Gig Performer).

LOG
Every send is written to <user app data>/MPK249 Layouts/log.txt (Windows: %AppData%) with the time it took.
)";

// --- ScalePanel -------------------------------------------------------------------
ScalePanel::ScalePanel (MPKLayoutsProcessor& p) : proc (p)
{
    const auto ps = proc.getPadScale();
    auto setup = [this] (juce::Label& l, const juce::String& text, juce::ComboBox& box) {
        l.setText (text, juce::dontSendNotification);
        addAndMakeVisible (l);
        addAndMakeVisible (box);
        box.onChange = [this] { store(); };
    };
    setup (rootLabel, "Root:", root);
    setup (scaleLabel, "Scale:", scale);
    setup (octaveLabel, "Lowest octave:", octave);
    setup (bankLabel, "Pads:", bank);
    setup (rootColLabel, "Root colour:", rootCol);
    setup (scaleColLabel, "Other notes:", scaleCol);
    setup (onColLabel, "When hit:", onCol);
    for (int i = 0; i < 12; ++i) root.addItem (mpk::kNoteNames[i], i + 1);
    for (size_t i = 0; i < mpk::scales().size(); ++i) scale.addItem (mpk::scales()[i].name, (int) i + 1);
    for (int o = -1; o <= 8; ++o) octave.addItem (mpk::octaveLabel (12 * (o + 1)), o + 2);
    const char* banks[] = { "Bank A", "Bank B", "Bank C", "Bank D", "All banks (A to D, going up)" };
    for (int b = 0; b < 5; ++b) bank.addItem (banks[b], b + 1);
    for (auto* box : { &rootCol, &scaleCol, &onCol })
        for (int c = 0; c < 17; ++c) box->addItem (mpk::kPadColours[c], c + 1);
    root.setSelectedId (ps.root + 1, juce::dontSendNotification);
    scale.setSelectedId (ps.scale + 1, juce::dontSendNotification);
    octave.setSelectedId (ps.octave + 2, juce::dontSendNotification);
    bank.setSelectedId (ps.bank + 1, juce::dontSendNotification);
    liveInfo.setColour (juce::Label::textColourId, textDim);
    liveInfo.setFont (juce::FontOptions (12.5f));
    addAndMakeVisible (liveInfo);
    rootCol.setSelectedId (ps.rootColour + 1, juce::dontSendNotification);
    scaleCol.setSelectedId (ps.scaleColour + 1, juce::dontSendNotification);
    onCol.setSelectedId (ps.onColour + 1, juce::dontSendNotification);
    colours.setToggleState (ps.colours, juce::dontSendNotification);
    afterLayout.setToggleState (proc.scaleAfterLayout.load(), juce::dontSendNotification);
    colours.onClick = [this] { store(); };
    afterLayout.onClick = [this] { proc.scaleAfterLayout = afterLayout.getToggleState(); };
    send.onClick = [this] { proc.sendPadScale(); };
    // Drum pads with plain notes 36-51 (C1-D#2 in Live): the 16 pads of a Drum Rack in any DAW,
    // without the MPK249MX script's pad translation. Then Send.
    drumPads.setTooltip ("Bank A, chromatic from note 36: pad 1 = note 36 ... pad 16 = note 51, like a Drum Rack. Press Send after.");
    drumPads.onClick = [this] {
        root.setSelectedId (1, juce::dontSendNotification);
        for (size_t i = 0; i < mpk::scales().size(); ++i)
            if (juce::String (mpk::scales()[i].name) == "Chromatic") scale.setSelectedId ((int) i + 1, juce::dontSendNotification);
        octave.setSelectedId (2 + 2, juce::dontSendNotification);   // octave 2 = note 36
        bank.setSelectedId (1, juce::dontSendNotification);
        store();
        refreshLive();
    };
    send.setColour (juce::TextButton::buttonColourId, accent);
    keysNote.setText ("Only the pads: the keyboard does not let presets remap its keys. For the keys use your DAW's "
                      "scale tool (in Live: the Scale MIDI effect with Use Current Scale). Note names: C4 = 60 (Live and "
                      "most DAWs call it C3). Written into the active preset's RAM: instant, not saved on the keyboard.",
                      juce::dontSendNotification);
    keysNote.setColour (juce::Label::textColourId, textDim);
    keysNote.setFont (juce::FontOptions (12.5f));
    keysNote.setJustificationType (juce::Justification::topLeft);
    for (auto* c : std::initializer_list<juce::Component*> { &colours, &afterLayout, &send, &drumPads, &keysNote })
        addAndMakeVisible (c);
    refreshLive();
    startTimer (500);
}

void ScalePanel::refreshLive()
{
    shownBlocked = proc.scaleBlockedOnBankA();
    liveInfo.setText (shownBlocked ? juce::String ("In Live the MPK249MX script plays the pads in Live's scale (knobs K5C / K6C) "
                                                   "with the roles of the Pads tab: this tab is for the other DAWs.")
                                   : juce::String ("Root and scale chosen here."),
                      juce::dontSendNotification);
    send.setEnabled (! shownBlocked);
}

void ScalePanel::timerCallback()
{
    if (proc.scaleBlockedOnBankA() != shownBlocked) { refreshLive(); repaint(); }
}

void ScalePanel::store()
{
    mpk::PadScale p;
    p.root = root.getSelectedId() - 1;
    p.scale = scale.getSelectedId() - 1;
    p.octave = octave.getSelectedId() - 2;
    p.bank = bank.getSelectedId() - 1;
    p.chordBank = -1;
    p.chordColour = proc.getPadScale().chordColour;
    p.colours = colours.getToggleState();
    p.rootColour = rootCol.getSelectedId() - 1;
    p.scaleColour = scaleCol.getSelectedId() - 1;
    p.onColour = onCol.getSelectedId() - 1;
    proc.setPadScale (p);
    for (auto* box : { &rootCol, &scaleCol, &onCol }) box->setEnabled (p.colours);
    repaint();
}

static juce::Colour padColour (int code)
{
    static const juce::uint32 c[17] = { 0xff2a2a2a, 0xffe0242b, 0xffff7a1a, 0xffffaa00, 0xffffe41a, 0xff2ec42e, 0xff00c48c,
                                        0xff1ad6d6, 0xff4aa8ff, 0xff2a4dff, 0xff8a3cff, 0xffff63c8, 0xffff1a8c, 0xffc7a8ff,
                                        0xffb0f5b0, 0xffffbfdc, 0xff9a9a9a };
    return juce::Colour (c[juce::jlimit (0, 16, code)]);
}

void ScalePanel::paint (juce::Graphics& g)
{
    // Preview: the 16 pads of the chosen bank (bank A when all banks), pad 1 bottom left.
    const auto p = proc.effectivePadScale();
    const int bankIndex = p.bank >= 4 ? 0 : p.bank;
    const auto notes = p.steps.empty() ? mpk::scaleNotes (p.root, p.scale, p.octave, p.bank >= 4 ? 64 : 16)
                                       : mpk::scaleNotes (p.root, p.steps, p.octave, p.bank >= 4 ? 64 : 16);
    g.setColour (textDim);
    g.setFont (juce::FontOptions (12.5f));
    g.drawText ("Preview: bank " + juce::String::charToString ((juce::juce_wchar) ('A' + bankIndex)),
                preview.getX(), preview.getY() - 20, preview.getWidth(), 18, juce::Justification::centredLeft);
    const float cell = (float) juce::jmin (preview.getWidth(), preview.getHeight()) / 4.0f;
    for (int i = 0; i < 16; ++i)
    {
        const int n = notes[(size_t) i];
        const bool isRoot = (n - p.root) % 12 == 0;
        const int col = i % 4, row = 3 - i / 4;
        auto r = juce::Rectangle<float> (preview.getX() + col * cell, preview.getY() + row * cell, cell, cell).reduced (4.0f);
        const auto fill = p.colours ? padColour (isRoot ? p.rootColour : p.scaleColour) : padColour (0);
        g.setColour (fill);
        g.fillRoundedRectangle (r, 6.0f);
        g.setColour (fill.getPerceivedBrightness() > 0.6f ? juce::Colours::black : juce::Colours::white);
        g.setFont (juce::FontOptions (13.0f, isRoot ? juce::Font::bold : juce::Font::plain));
        g.drawText (juce::String (mpk::kNoteNames[n % 12]) + juce::String (n / 12 - 1), r, juce::Justification::centred);
    }
}

void ScalePanel::resized()
{
    auto r = getLocalBounds();
    keysNote.setBounds (r.removeFromBottom (54));
    r.removeFromBottom (6);
    auto right = r.removeFromRight (juce::jmin (260, r.getWidth() / 2));
    right.removeFromTop (22);
    // The button sits under the preview, so it keeps its size however small the window is.
    const int side = juce::jmax (0, juce::jmin (right.getWidth(), right.getHeight() - 76));
    preview = right.withSizeKeepingCentre (side, side).withY (right.getY());
    const int buttonWidth = juce::jmin (right.getWidth(), juce::jmax (side, 180));
    send.setBounds (juce::Rectangle<int> (side >= buttonWidth ? preview.getX() : right.getX(), preview.getBottom() + 12, buttonWidth, 32));
    drumPads.setBounds (send.getBounds().translated (0, 38).withHeight (26));
    r.removeFromRight (16);
    auto line = [&r] (juce::Label& l, juce::Component& c) {
        auto row = r.removeFromTop (28);
        l.setBounds (row.removeFromLeft (110));
        c.setBounds (row);
        r.removeFromTop (6);
    };
    line (rootLabel, root);
    line (scaleLabel, scale);
    line (octaveLabel, octave);
    line (bankLabel, bank);
    liveInfo.setBounds (r.removeFromTop (20));
    r.removeFromTop (4);
    colours.setBounds (r.removeFromTop (26));
    r.removeFromTop (4);
    line (rootColLabel, rootCol);
    line (scaleColLabel, scaleCol);
    line (onColLabel, onCol);
    afterLayout.setBounds (r.removeFromTop (26));
}

// --- Arpeggiator ----------------------------------------------------------------
ArpPanel::ArpPanel (MPKLayoutsProcessor& p) : proc (p), arp (p.getArp())
{
    auto setup = [this] (juce::Label& l, const juce::String& text, juce::Component& c) {
        l.setText (text, juce::dontSendNotification);
        addAndMakeVisible (l);
        addAndMakeVisible (c);
    };
    setup (typeLabel, "Type:", type);
    setup (divisionLabel, "Division:", division);
    setup (rangeLabel, "Range:", range);
    setup (lengthLabel, "Steps:", length);
    setup (gateLabel, "Gate %:", gate);
    setup (swingLabel, "Swing %:", swing);
    for (size_t i = 0; i < mpk::arpTypeNames().size(); ++i) type.addItem (mpk::arpTypeNames()[i], (int) i + 1);
    for (size_t i = 0; i < mpk::arpDivisionNames().size(); ++i) division.addItem (mpk::arpDivisionNames()[i], (int) i + 1);
    for (int i = 0; i < 4; ++i) range.addItem (juce::String (i + 1) + (i == 0 ? " octave" : " octaves"), i + 1);
    for (auto* s : { &length, &gate, &swing })
    {
        s->setSliderStyle (juce::Slider::LinearHorizontal);
        s->setTextBoxStyle (juce::Slider::TextBoxLeft, false, 44, 22);
    }
    length.setRange (1, 16, 1);
    gate.setRange (0, 99, 1);
    swing.setRange (50, 75, 1);
    type.setSelectedId (arp.type + 1, juce::dontSendNotification);
    division.setSelectedId (arp.division + 1, juce::dontSendNotification);
    range.setSelectedId (arp.range + 1, juce::dontSendNotification);
    length.setValue (arp.length, juce::dontSendNotification);
    gate.setValue (arp.gate, juce::dontSendNotification);
    swing.setValue (arp.swing, juce::dontSendNotification);
    pattern.setToggleState (arp.pattern, juce::dontSendNotification);
    afterLayout.setToggleState (proc.arpAfterLayout.load(), juce::dontSendNotification);
    tempo.setToggleState (proc.tempoFollowsHost.load(), juce::dontSendNotification);
    for (auto* b : { &type, &division, &range }) b->onChange = [this] { store(); };
    for (auto* s : { &length, &gate, &swing }) s->onValueChange = [this] { store(); };
    pattern.onClick = [this] { store(); };
    afterLayout.onClick = [this] { proc.arpAfterLayout = afterLayout.getToggleState(); };
    tempo.onClick = [this] { proc.setTempoFollowsHost (tempo.getToggleState()); };
    send.onClick = [this] { proc.setArp (arp, true); };
    send.setColour (juce::TextButton::buttonColourId, accent);
    for (auto* c : std::initializer_list<juce::Component*> { &pattern, &afterLayout, &tempo, &send, &tempoInfo, &note })
        addAndMakeVisible (c);
    tempoInfo.setColour (juce::Label::textColourId, textDim);
    note.setText ("Every change goes into the active preset's RAM at once (not saved). Switch the arpeggiator on with "
                  "ARPEGGIATOR on the keyboard (LATCH holds the notes). Selecting another stored preset brings back its own "
                  "arp settings: tick \"Add the arpeggiator to every layout sent\" to keep these. With the clock on External "
                  "(the keyboard's Global setting) the arp only runs while the DAW's transport plays.", juce::dontSendNotification);
    note.setColour (juce::Label::textColourId, textDim);
    note.setFont (juce::FontOptions (12.5f));
    note.setJustificationType (juce::Justification::topLeft);
    startTimerHz (4);
}

void ArpPanel::timerCallback()
{
    const int bpm = proc.hostBpm.load();
    // In Live the keyboard follows Live's MIDI clock: the option is hidden there, unless it is on
    // (then it stays, with the warning, so it can be switched off).
    tempo.setVisible (! MPKLayoutsProcessor::liveFeatures() || proc.tempoFollowsHost.load());
    // The keyboard's clock is Internal while this is on: the DAW's MIDI clock (Clock External) is ignored.
    tempoInfo.setText (! proc.tempoFollowsHost.load() ? juce::String()
                       : MPKLayoutsProcessor::scriptActive() ? juce::String ("Warning: in Live the keyboard follows Live's MIDI clock (Clock External). Switch this off.")
                       : bpm > 0 ? "Keyboard tempo: " + juce::String (bpm) + " BPM (clock Internal: the DAW's MIDI clock is ignored)"
                                 : "Waiting for the DAW's tempo (the standalone app has none)", juce::dontSendNotification);
}

void ArpPanel::store()
{
    arp.type = type.getSelectedId() - 1;
    arp.division = division.getSelectedId() - 1;
    arp.range = range.getSelectedId() - 1;
    arp.length = (int) length.getValue();
    arp.gate = (int) gate.getValue();
    arp.swing = (int) swing.getValue();
    arp.pattern = pattern.getToggleState();
    proc.setArp (arp, true);
    repaint();
}

int ArpPanel::stepAt (juce::Point<int> p) const
{
    if (! grid.contains (p)) return -1;
    return juce::jlimit (0, 15, (p.x - grid.getX()) * 16 / grid.getWidth());
}

void ArpPanel::mouseDown (const juce::MouseEvent& e)
{
    const int step = stepAt (e.getPosition());
    if (step < 0) return;
    // Click a step to switch it on or off; drag over more steps to set them the same way.
    // Editing the steps also switches the step pattern on.
    dragValue = arp.steps[(size_t) step] ? 0 : 1;
    lastDragStep = -1;
    mouseDrag (e);
}

void ArpPanel::mouseDrag (const juce::MouseEvent& e)
{
    const int step = stepAt (e.getPosition());
    if (step < 0 || dragValue < 0 || step == lastDragStep) return;
    lastDragStep = step;
    arp.steps[(size_t) step] = dragValue == 1;
    if (! pattern.getToggleState()) pattern.setToggleState (true, juce::dontSendNotification);   // steps only count with the pattern on
    store();
}

void ArpPanel::paint (juce::Graphics& g)
{
    const float w = (float) grid.getWidth() / 16.0f;
    g.setFont (juce::FontOptions (12.0f));
    for (int i = 0; i < 16; ++i)
    {
        auto r = juce::Rectangle<float> (grid.getX() + i * w, (float) grid.getY() + 18.0f, w, (float) grid.getHeight() - 18.0f).reduced (3.0f);
        const bool inLength = i < arp.length;
        const bool on = arp.steps[(size_t) i];
        auto fill = on ? (arp.pattern ? juce::Colour (0xfff0a030) : juce::Colour (0xff8a6a3a)) : panel.brighter (0.15f);
        if (! inLength) fill = fill.withAlpha (0.25f);
        g.setColour (fill);
        g.fillRoundedRectangle (r, 5.0f);
        g.setColour (i % 4 == 0 ? juce::Colours::white.withAlpha (inLength ? 0.8f : 0.3f) : textDim.withAlpha (inLength ? 1.0f : 0.4f));
        g.drawText (juce::String (i + 1), juce::Rectangle<float> (grid.getX() + i * w, (float) grid.getY(), w, 16.0f),
                    juce::Justification::centred);
    }
}

void ArpPanel::resized()
{
    auto r = getLocalBounds();
    grid = r.removeFromTop (90);
    r.removeFromTop (12);
    pattern.setBounds (r.removeFromTop (26));
    r.removeFromTop (6);
    auto left = r.removeFromLeft (r.getWidth() / 2 - 8);
    r.removeFromLeft (16);
    auto line = [] (juce::Rectangle<int>& area, juce::Label& l, juce::Component& c) {
        auto row = area.removeFromTop (28);
        l.setBounds (row.removeFromLeft (80));
        c.setBounds (row);
        area.removeFromTop (6);
    };
    line (left, typeLabel, type);
    line (left, divisionLabel, division);
    line (left, rangeLabel, range);
    line (r, lengthLabel, length);
    line (r, gateLabel, gate);
    line (r, swingLabel, swing);
    auto rest = left.getUnion (r).withTop (juce::jmax (left.getY(), r.getY()));
    afterLayout.setBounds (rest.removeFromTop (26));
    tempo.setBounds (rest.removeFromTop (26));
    tempoInfo.setBounds (rest.removeFromTop (20).withTrimmedLeft (30));
    rest.removeFromTop (6);
    send.setBounds (rest.removeFromTop (30).removeFromLeft (180));
    rest.removeFromTop (8);
    note.setBounds (rest);
}

// --- Tracks (master) ------------------------------------------------------------
TracksPanel::TracksPanel (MPKLayoutsProcessor& p) : proc (p)
{
    master.setToggleState (proc.masterMode.load(), juce::dontSendNotification);
    master.onClick = [this] { proc.masterMode = master.getToggleState(); shown = {}; shownRows = {}; };
    defaultLabel.setText ("Other tracks:", juce::dontSendNotification);
    selected.setFont (juce::FontOptions (15.0f, juce::Font::bold));
    tableHead.setText ("Tracks of the set (from the MPK249MX script): choose the layout of each one", juce::dontSendNotification);
    tableHead.setColour (juce::Label::textColourId, textDim);
    defaultBox.onChange = [this] { proc.masterDefault = juce::jmax (0, defaultBox.getSelectedId() - 1); };
    viewport.setViewedComponent (&rowsHolder, false);
    viewport.setScrollBarsShown (true, false);
    note.setText ("Put one MPK249 Layouts with all your layouts on any track and switch Master on, then choose a layout "
                  "for each track below: selecting that track in Live sends its layout. The link stays with the track "
                  "when you rename or move it (saved in the Live Set), and a duplicated track keeps it. A track with its "
                  "own MPK249 Layouts sends its own layout.",
                  juce::dontSendNotification);
    note.setColour (juce::Label::textColourId, textDim);
    note.setFont (juce::FontOptions (12.5f));
    note.setJustificationType (juce::Justification::topLeft);
    for (auto* c : std::initializer_list<juce::Component*> { &master, &selected, &tableHead, &viewport, &defaultLabel, &defaultBox, &note })
        addAndMakeVisible (c);
    refresh();
    startTimer (300);
}

void TracksPanel::refresh()
{
    const auto list = proc.getLayouts();
    defaultBox.clear (juce::dontSendNotification);
    defaultBox.addItem ("Leave the keyboard as it is", 1);
    for (int i = 0; i < list.size(); ++i)
        defaultBox.addItem ("Layout " + juce::String (i + 1) + "  " + list[i].label, i + 2);
    defaultBox.setSelectedId (proc.masterDefault.load() <= list.size() ? proc.masterDefault.load() + 1 : 1, juce::dontSendNotification);
    shown = {};
    shownRows = {};
}

void TracksPanel::rebuildRows()
{
    const auto tracks = MPKLayoutsProcessor::getTrackList();
    const auto layoutList = proc.getLayouts();
    mpk::SelectedTrack sel;
    const bool known = MPKLayoutsProcessor::getSelectedTrack (sel);
    const juce::String selectedId (juce::CharPointer_UTF8 (sel.id.c_str()));
    const bool on = master.getToggleState();
    rows.clear();
    rowsHolder.removeAllChildren();
    for (const auto& t : tracks)
    {
        auto* row = rows.add (new Row());
        row->id = juce::String (juce::CharPointer_UTF8 (t.id.c_str()));
        row->trackName = juce::String (juce::CharPointer_UTF8 (t.name.c_str()));
        const bool isSelected = known && row->id == selectedId;
        row->name.setText (row->trackName, juce::dontSendNotification);
        row->name.setFont (juce::FontOptions (14.0f, isSelected ? juce::Font::bold : juce::Font::plain));
        if (isSelected) row->name.setColour (juce::Label::textColourId, accent.brighter (0.6f));
        if (t.own)
        {
            row->layout.addItem ("Has its own MPK249 Layouts", 1);
            row->layout.setSelectedId (1, juce::dontSendNotification);
            row->layout.setEnabled (false);
        }
        else
        {
            row->layout.addItem ("No link (other tracks)", 1);
            for (int i = 0; i < layoutList.size(); ++i)
                row->layout.addItem (juce::String (i + 1) + "  " + layoutList[i].label, i + 2);
            row->layout.setSelectedId (proc.linkedLayout (row->id) + 1, juce::dontSendNotification);
            row->layout.setEnabled (on && row->id.isNotEmpty());
            row->layout.onChange = [this, row] { proc.linkTrack (row->id, row->trackName, row->layout.getSelectedId() - 1); shownRows = {}; };
        }
        rowsHolder.addAndMakeVisible (row->name);
        rowsHolder.addAndMakeVisible (row->layout);
    }
    resized();
}

void TracksPanel::timerCallback()
{
    mpk::SelectedTrack t;
    const bool known = MPKLayoutsProcessor::getSelectedTrack (t);
    const juce::String id (juce::CharPointer_UTF8 (t.id.c_str())), name (juce::CharPointer_UTF8 (t.name.c_str()));
    const auto layoutList = proc.getLayouts();
    const int linked = known ? proc.linkedLayout (id) : 0;
    const juce::String text = ! known ? juce::String ("Selected track: waiting for the MPK249MX script...")
                                      : "Selected track: " + name
                                            + (t.own ? juce::String ("  (has its own MPK249 Layouts)")
                                               : linked > 0 && linked <= layoutList.size() ? "  ->  layout " + juce::String (linked) + " " + layoutList[linked - 1].label
                                                                                           : juce::String ("  (no link)"));
    if (text != shown) { shown = text; selected.setText (text, juce::dontSendNotification); }
    // Rebuild the table when the tracks, their links or the layouts change (not while a menu is open).
    juce::String key = (master.getToggleState() ? "1|" : "0|") + id + "|";
    for (const auto& tr : MPKLayoutsProcessor::getTrackList())
    {
        const juce::String tid (juce::CharPointer_UTF8 (tr.id.c_str()));
        key << tid << "/" << juce::String (juce::CharPointer_UTF8 (tr.name.c_str())) << "/" << (tr.own ? 1 : 0) << "/" << proc.linkedLayout (tid) << ";";
    }
    for (const auto& l : layoutList) key << l.label << ";";
    for (auto* row : rows)
        if (row->layout.isPopupActive()) return;   // not while a menu is open
    if (key == shownRows) return;
    shownRows = key;
    rebuildRows();
}

void TracksPanel::resized()
{
    auto r = getLocalBounds();
    master.setBounds (r.removeFromTop (26));
    r.removeFromTop (8);
    selected.setBounds (r.removeFromTop (26));
    r.removeFromTop (6);
    auto row = r.removeFromTop (28);
    defaultLabel.setBounds (row.removeFromLeft (110));
    defaultBox.setBounds (row);
    r.removeFromTop (8);
    note.setBounds (r.removeFromBottom (54));
    r.removeFromBottom (6);
    tableHead.setBounds (r.removeFromTop (22));
    viewport.setBounds (r);
    const int w = juce::jmax (200, viewport.getWidth() - viewport.getScrollBarThickness());
    rowsHolder.setSize (w, rows.size() * 30);
    for (int i = 0; i < rows.size(); ++i)
    {
        auto line = juce::Rectangle<int> (0, i * 30, w, 28);
        rows[i]->name.setBounds (line.removeFromLeft (w * 2 / 5));
        rows[i]->layout.setBounds (line.reduced (4, 0));
    }
}

// --- Editor ---------------------------------------------------------------------
MPKLayoutsEditor::MPKLayoutsEditor (MPKLayoutsProcessor& p) : juce::AudioProcessorEditor (p), proc (p), scalePanel (p), tracksPanel (p), padsPanel (p), coloursPanel (p), arpPanel (p), editPanel (p)
{
    title.setText ("MPK249 Layouts", juce::dontSendNotification);
    title.setFont (juce::FontOptions (20.0f, juce::Font::bold));
   #ifndef MPK_BUILD
    #define MPK_BUILD "dev"
   #endif
    buildLabel.setText (juce::String ("build ") + MPK_BUILD, juce::dontSendNotification);
    buildLabel.setColour (juce::Label::textColourId, textDim);
    buildLabel.setFont (juce::FontOptions (11.0f));
    buildLabel.setJustificationType (juce::Justification::bottomLeft);
    help.setText ("Layout N goes on the keyboard when the Layout parameter is N (automation, clip envelope), "
                  "or on Program Change N. Live layouts are written into the active preset's RAM: instant, not saved.",
                  juce::dontSendNotification);
    help.setColour (juce::Label::textColourId, textDim);
    help.setFont (juce::FontOptions (12.5f));
    help.setJustificationType (juce::Justification::topLeft);
    portLabel.setText ("Keyboard port:", juce::dontSendNotification);
    labelLabel.setText ("Name:", juce::dontSendNotification);
    displayLabel.setText ("Screen (8):", juce::dontSendNotification);
    status.setColour (juce::Label::textColourId, textDim);

    for (auto* c : std::initializer_list<juce::Component*> { &title, &buildLabel, &help, &portLabel, &portBox, &refreshPorts, &list, &addFile,
                                                             &addSlot, &remove, &up, &down, &tryButton, &editable, &labelLabel, &labelEdit,
                                                             &displayLabel, &displayEdit, &pcToggle, &channelBox, &ccBox,
                                                             &loadToggle, &paramToggle, &installScript, &status })
        addAndMakeVisible (c);

    for (auto* t : { &layoutsTab, &scalesTab })
    {
        addAndMakeVisible (t);
        t->setClickingTogglesState (false);
    }
    for (auto* t : { &editTab, &arpTab, &helpTab, &tracksTab, &padsTab, &coloursTab, &knobsTab })
    {
        addAndMakeVisible (t);
        t->setClickingTogglesState (false);
    }
    layoutsTab.onClick = [this] { showTab (0); };
    editTab.onClick = [this] { editPanel.reload(); showTab (2); };
    scalesTab.onClick = [this] { showTab (1); };
    helpTab.onClick = [this] { showTab (3); };
    arpTab.onClick = [this] { showTab (4); };
    tracksTab.onClick = [this] { tracksPanel.refresh(); showTab (5); };
    padsTab.onClick = [this] { padsPanel.refresh(); showTab (6); };
    coloursTab.onClick = [this] { coloursPanel.refresh(); showTab (7); };
    knobsTab.onClick = [this] { showTab (8); };
    addChildComponent (knobsPanel);
    addChildComponent (padsPanel);
    addChildComponent (coloursPanel);
    addChildComponent (scalePanel);
    addChildComponent (tracksPanel);
    addChildComponent (arpPanel);
    addChildComponent (editPanel);
    addChildComponent (helpText);
    helpText.setMultiLine (true);
    helpText.setReadOnly (true);
    helpText.setScrollbarsShown (true);
    helpText.setCaretVisible (false);
    helpText.setFont (juce::FontOptions (14.0f));
    helpText.setColour (juce::TextEditor::backgroundColourId, panel);
    helpText.setText (kHelp, false);
    list.setRowHeight (26);
    list.setColour (juce::ListBox::backgroundColourId, panel);
    displayEdit.setInputRestrictions (mpk::kNameLen);
    labelEdit.onTextChange = displayEdit.onTextChange = [this] { storeSelectedFields(); };

    fillPorts();
    portBox.onChange = [this] {
        const int i = portBox.getSelectedItemIndex();
        proc.sender.setPortName (i <= 0 ? juce::String() : portNames[i - 1]);
    };
    refreshPorts.onClick = [this] { fillPorts(); };

    channelBox.addItem ("Any channel", 1);
    for (int c = 1; c <= 16; ++c) channelBox.addItem ("Channel " + juce::String (c), c + 1);
    channelBox.setSelectedId (proc.channel.load() + 1, juce::dontSendNotification);
    channelBox.onChange = [this] { proc.channel = channelBox.getSelectedId() - 1; };

    ccBox.addItem ("No CC", 1);
    for (int c = 0; c < 128; ++c) ccBox.addItem ("CC " + juce::String (c) + " selects layout", c + 2);
    ccBox.setSelectedId (proc.ccNumber.load() + 2, juce::dontSendNotification);
    ccBox.onChange = [this] { proc.ccNumber = ccBox.getSelectedId() - 2; };

    pcToggle.setToggleState (proc.usePC.load(), juce::dontSendNotification);
    pcToggle.onClick = [this] { proc.usePC = pcToggle.getToggleState(); };
    loadToggle.setToggleState (proc.sendOnLoad.load(), juce::dontSendNotification);
    loadToggle.onClick = [this] { proc.sendOnLoad = loadToggle.getToggleState(); };
    paramToggle.setToggleState (proc.showParameters.load(), juce::dontSendNotification);
    paramToggle.onClick = [this] { proc.showParameters = paramToggle.getToggleState(); };

    addFile.onClick = [this] { addFiles(); };
    addSlot.onClick = [this] { addStored(); };
    installScript.onClick = [this] { installAbletonScript(); };
    installScript.setTooltip ("Copies the MPK249MX Remote Script into Ableton's User Library (only needed with Ableton Live)");
    remove.onClick = [this] { removeSelected(); };
    up.onClick = [this] { move (-1); };
    down.onClick = [this] { move (1); };
    tryButton.onClick = [this] {
        const int row = list.getSelectedRow();
        if (row >= 0) proc.selectLayout (row + 1);
    };
    tryButton.setColour (juce::TextButton::buttonColourId, accent);
    editable.onClick = [this] {
        const int row = list.getSelectedRow();
        if (row < 0) return;
        editable.setEnabled (false);
        juce::Component::SafePointer<MPKLayoutsEditor> safe (this);   // (MSVC: no init-capture of `this` in a nested lambda)
        proc.makeEditable (row + 1, [safe, row] (juce::String error) {
            if (safe == nullptr) return;
            if (error.isNotEmpty())
                juce::AlertWindow::showMessageBoxAsync (juce::MessageBoxIconType::WarningIcon, "MPK249 Layouts", error);
            else { safe->editPanel.selectLayout (row + 1); safe->showTab (2); }
        });
    };
    proc.onLayoutsChanged = [safe = juce::Component::SafePointer<MPKLayoutsEditor> (this)] {
        if (safe == nullptr) return;
        safe->refresh();
        safe->editPanel.reload();
        safe->tracksPanel.refresh();
    };
    // The VST3 gets no Program Change or CC (see CMakeLists.txt): use the Layout parameter there.
    midiOptions = p.wrapperType != juce::AudioProcessor::wrapperType_VST3 && p.acceptsMidi();

    refresh();
    showTab (0);
    setResizable (true, true);
    setResizeLimits (720, 480, 1800, 1400);
    setSize (1000, 680);
    applyLiveFeatures();
    startTimerHz (5);
}

MPKLayoutsEditor::~MPKLayoutsEditor() { proc.onLayoutsChanged = nullptr; }

void MPKLayoutsEditor::showTab (int t)
{
    tab = t;
    for (auto* c : std::initializer_list<juce::Component*> { &help, &list, &addFile, &addSlot, &remove, &up, &down, &tryButton, &editable,
                                                             &labelLabel, &labelEdit, &displayLabel, &displayEdit, &pcToggle,
                                                             &channelBox, &ccBox, &loadToggle, &paramToggle, &installScript })
        c->setVisible (t == 0);
    pcToggle.setVisible (t == 0 && midiOptions);
    channelBox.setVisible (t == 0 && midiOptions);
    ccBox.setVisible (t == 0 && midiOptions);
    scalePanel.setVisible (t == 1);
    editPanel.setVisible (t == 2);
    helpText.setVisible (t == 3);
    arpPanel.setVisible (t == 4);
    tracksPanel.setVisible (t == 5);
    padsPanel.setVisible (t == 6);
    coloursPanel.setVisible (t == 7);
    knobsPanel.setVisible (t == 8);
    knobsTab.setColour (juce::TextButton::buttonColourId, t == 8 ? accent : panel);
    coloursTab.setColour (juce::TextButton::buttonColourId, t == 7 ? accent : panel);
    padsTab.setColour (juce::TextButton::buttonColourId, t == 6 ? accent : panel);
    if (t == 0) refresh();
    layoutsTab.setColour (juce::TextButton::buttonColourId, t == 0 ? accent : panel);
    scalesTab.setColour (juce::TextButton::buttonColourId, t == 1 ? accent : panel);
    editTab.setColour (juce::TextButton::buttonColourId, t == 2 ? accent : panel);
    helpTab.setColour (juce::TextButton::buttonColourId, t == 3 ? accent : panel);
    arpTab.setColour (juce::TextButton::buttonColourId, t == 4 ? accent : panel);
    tracksTab.setColour (juce::TextButton::buttonColourId, t == 5 ? accent : panel);
}

void MPKLayoutsEditor::fillPorts()
{
    portBox.clear (juce::dontSendNotification);
    portNames.clear();
    const auto autoPort = LayoutSender::findPort ({});
    portBox.addItem ("Find automatically" + (autoPort.name.isNotEmpty() ? " (" + autoPort.name + ")" : juce::String (" (not found)")), 1);
    for (const auto& d : juce::MidiOutput::getAvailableDevices())
    {
        portNames.add (d.name);
        portBox.addItem (d.name, portNames.size() + 1);
    }
    const int saved = portNames.indexOf (proc.sender.getPortName());
    portBox.setSelectedItemIndex (saved >= 0 ? saved + 1 : 0, juce::dontSendNotification);
}

void MPKLayoutsEditor::refresh()
{
    layouts = proc.getLayouts();
    list.updateContent();
    list.repaint();
    selectedRowsChanged (list.getSelectedRow());
}

int MPKLayoutsEditor::getNumRows() { return layouts.size(); }

void MPKLayoutsEditor::paintListBoxItem (int row, juce::Graphics& g, int w, int h, bool selected)
{
    if (row < 0 || row >= layouts.size()) return;
    const auto& l = layouts.getReference (row);
    if (selected) g.fillAll (accent.withAlpha (0.55f));
    if (row + 1 == proc.sender.getLastApplied())
    {
        g.setColour (live);
        g.fillRect (0, 0, 4, h);
    }
    g.setColour (juce::Colours::white);
    g.setFont (juce::FontOptions (14.0f, juce::Font::bold));
    g.drawText (juce::String (row + 1), 10, 0, 34, h, juce::Justification::centredLeft);
    g.setFont (juce::FontOptions (14.0f));
    g.drawText (l.label, 46, 0, w / 2 - 46, h, juce::Justification::centredLeft, true);
    g.setColour (textDim);
    g.drawText (l.describe(), w / 2, 0, w / 2 - 8, h, juce::Justification::centredLeft, true);
}

void MPKLayoutsEditor::selectedRowsChanged (int row)
{
    const bool has = row >= 0 && row < layouts.size();
    for (auto* c : std::initializer_list<juce::Component*> { &remove, &up, &down, &tryButton, &labelEdit })
        c->setEnabled (has);
    displayEdit.setEnabled (has && layouts.getReference (row).live);
    editable.setEnabled (has && ! layouts.getReference (row).live);
    labelEdit.setText (has ? layouts.getReference (row).label : juce::String(), juce::dontSendNotification);
    displayEdit.setText (has ? layouts.getReference (row).display : juce::String(), juce::dontSendNotification);
}

void MPKLayoutsEditor::listBoxItemDoubleClicked (int row, const juce::MouseEvent&) { proc.selectLayout (row + 1); }

void MPKLayoutsEditor::storeSelectedFields()
{
    const int row = list.getSelectedRow();
    if (row < 0 || row >= layouts.size()) return;
    auto& l = layouts.getReference (row);
    l.label = labelEdit.getText();
    if (l.live) l.display = displayEdit.getText().substring (0, mpk::kNameLen);
    proc.setLayouts (layouts);
    list.repaintRow (row);
}

void MPKLayoutsEditor::addFiles()
{
    chooser = std::make_unique<juce::FileChooser> ("Choose MPK249 preset files (.syx)", juce::File(), "*.syx");
    chooser->launchAsync (juce::FileBrowserComponent::openMode | juce::FileBrowserComponent::canSelectFiles
                              | juce::FileBrowserComponent::canSelectMultipleItems,
                          [this] (const juce::FileChooser& fc) {
                              juce::StringArray errors;
                              for (const auto& f : fc.getResults())
                              {
                                  const auto err = proc.addLiveLayout (f);
                                  if (err.isNotEmpty()) errors.add (err);
                              }
                              refresh();
                              list.selectRow (layouts.size() - 1);
                              if (! errors.isEmpty())
                                  juce::AlertWindow::showMessageBoxAsync (juce::MessageBoxIconType::WarningIcon, "MPK249 Layouts",
                                                                          errors.joinIntoString ("\n"));
                          });
}

void MPKLayoutsEditor::addStored()
{
    juce::PopupMenu m;
    for (int s = 1; s <= 30; ++s) m.addItem (s, "Stored preset " + juce::String (s));
    m.showMenuAsync (juce::PopupMenu::Options().withTargetComponent (addSlot), [this] (int s) {
        if (s <= 0) return;
        proc.addStoredLayout (s);
        refresh();
        list.selectRow (layouts.size() - 1);
    });
}

void MPKLayoutsEditor::removeSelected()
{
    const int row = list.getSelectedRow();
    if (row < 0) return;
    layouts.remove (row);
    proc.setLayouts (layouts);
    refresh();
    list.selectRow (juce::jmin (row, layouts.size() - 1));
}

void MPKLayoutsEditor::move (int delta)
{
    const int row = list.getSelectedRow(), to = row + delta;
    if (row < 0 || to < 0 || to >= layouts.size()) return;
    layouts.swap (row, to);
    proc.setLayouts (layouts);
    refresh();
    list.selectRow (to);
}

void MPKLayoutsEditor::timerCallback()
{
    const auto s = proc.sender.getStatus();
    if (s != shownStatus) { shownStatus = s; status.setText (s, juce::dontSendNotification); }
    if (proc.sender.getLastApplied() != shownApplied) { shownApplied = proc.sender.getLastApplied(); list.repaint(); }
    if ((int) MPKLayoutsProcessor::liveFeatures() != shownLiveFeatures) applyLiveFeatures();
}

// Outside Ableton Live the Live-only parts are hidden or switched off, and the Layouts tab says so.
void MPKLayoutsEditor::applyLiveFeatures()
{
    const bool live = MPKLayoutsProcessor::liveFeatures();
    shownLiveFeatures = (int) live;
    tracksTab.setVisible (live);
    coloursTab.setVisible (live);
    knobsTab.setVisible (live);
    paramToggle.setEnabled (live);
    help.setText (juce::String ("Layout N goes on the keyboard when the Layout parameter is N (automation, clip envelope), "
                                "or on Program Change N. Live layouts are written into the active preset's RAM: instant, not saved.")
                      + (live ? juce::String()
                              : juce::String ("\nNot in Ableton Live: the Live-only parts (Tracks, Colours and Knobs tabs, (Live) pad roles, "
                                              "script link) are hidden or off. They need Live and the MPK249MX script.")),
                  juce::dontSendNotification);
    padsPanel.refresh();
    if (! live && (tab == 5 || tab == 7 || tab == 8)) showTab (0);
    resized();
}

void MPKLayoutsEditor::paint (juce::Graphics& g) { g.fillAll (bg); }

void MPKLayoutsEditor::resized()
{
    auto r = getLocalBounds().reduced (14);
    auto top = r.removeFromTop (28);
    helpTab.setBounds (top.removeFromRight (70));
    top.removeFromRight (6);
    arpTab.setBounds (top.removeFromRight (60));
    top.removeFromRight (6);
    tracksTab.setBounds (top.removeFromRight (70));
    top.removeFromRight (6);
    coloursTab.setBounds (top.removeFromRight (70));
    top.removeFromRight (6);
    knobsTab.setBounds (top.removeFromRight (60));
    top.removeFromRight (6);
    padsTab.setBounds (top.removeFromRight (60));
    top.removeFromRight (6);
    scalesTab.setBounds (top.removeFromRight (100));
    top.removeFromRight (6);
    editTab.setBounds (top.removeFromRight (70));
    top.removeFromRight (6);
    layoutsTab.setBounds (top.removeFromRight (90));
    title.setBounds (top.removeFromLeft (170));
    buildLabel.setBounds (top.withTrimmedBottom (4));
    r.removeFromTop (4);
    auto helpArea = r.removeFromTop (shownLiveFeatures == 0 ? 52 : 36);   // one more line outside Live
    help.setBounds (helpArea);
    r.removeFromTop (6);
    auto row = r.removeFromTop (28);
    portLabel.setBounds (row.removeFromLeft (110));
    refreshPorts.setBounds (row.removeFromRight (80));
    row.removeFromRight (6);
    portBox.setBounds (row);
    r.removeFromTop (10);

    status.setBounds (r.removeFromBottom (24));
    scalePanel.setBounds (r);
    tracksPanel.setBounds (r);
    padsPanel.setBounds (r);
    coloursPanel.setBounds (r);
    knobsPanel.setBounds (r);
    arpPanel.setBounds (r);
    editPanel.setBounds (r);
    helpText.setBounds (r);
    r.removeFromBottom (6);
    auto opts2 = r.removeFromBottom (28);
    loadToggle.setBounds (opts2.removeFromLeft (opts2.getWidth() / 2));
    ccBox.setBounds (opts2.reduced (2, 0));
    r.removeFromBottom (4);
    auto opts = r.removeFromBottom (28);
    pcToggle.setBounds (opts.removeFromLeft (opts.getWidth() / 2));
    channelBox.setBounds (opts.reduced (2, 0));
    r.removeFromBottom (4);
    auto scriptRow = r.removeFromBottom (28);
    installScript.setBounds (scriptRow.removeFromRight (200));
    paramToggle.setBounds (scriptRow);
    r.removeFromBottom (8);
    auto fields = r.removeFromBottom (28);
    labelLabel.setBounds (fields.removeFromLeft (50));
    labelEdit.setBounds (fields.removeFromLeft (fields.getWidth() / 2).reduced (2, 0));
    displayLabel.setBounds (fields.removeFromLeft (80));
    displayEdit.setBounds (fields.reduced (2, 0));
    r.removeFromBottom (8);
    auto buttons = r.removeFromBottom (30);
    const int big = juce::jmax (110, (buttons.getWidth() - 60 - 60 - 80 - 120 - 6 * 6) / 3);
    addFile.setBounds (buttons.removeFromLeft (big));
    buttons.removeFromLeft (6);
    addSlot.setBounds (buttons.removeFromLeft (big));
    buttons.removeFromLeft (6);
    tryButton.setBounds (buttons.removeFromRight (big));
    buttons.removeFromRight (6);
    editable.setBounds (buttons.removeFromRight (120));
    buttons.removeFromRight (6);
    remove.setBounds (buttons.removeFromRight (80));
    buttons.removeFromRight (6);
    up.setBounds (buttons.removeFromLeft (buttons.getWidth() / 2).reduced (2, 0));
    down.setBounds (buttons.reduced (2, 0));
    r.removeFromBottom (8);
    list.setBounds (r);
}

//==============================================================================
// Pads tab
static const char* const kRoleNames[] = { "Drums (Live)", "Live's scale (Live)", "Chords (Live)", "Clips 4x4 (Live)",
                                           "Scale written by the plugin", "Preset notes (untouched)" };

PadsPanel::PadsPanel (MPKLayoutsProcessor& p) : proc (p)
{
    const char* heads[] = { "Bank", "Role", "From octave", "Root", "Scale" };
    for (int i = 0; i < 5; ++i)
    {
        header[i].setText (heads[i], juce::dontSendNotification);
        header[i].setColour (juce::Label::textColourId, textDim);
        addAndMakeVisible (header[i]);
    }
    for (int b = 0; b < 4; ++b)
    {
        bankLabel[b].setText (juce::String ("Bank ") + "ABCD"[b], juce::dontSendNotification);
        bankLabel[b].setFont (juce::FontOptions (15.0f, juce::Font::bold));
        addAndMakeVisible (bankLabel[b]);
        for (int r = 0; r < mpk::kRoleCount; ++r) role[b].addItem (kRoleNames[r], r + 1);
        for (int o = -1; o <= 7; ++o) octave[b].addItem (mpk::octaveLabel (12 * (o + 2)), o + 2);
        for (int n = 0; n < 12; ++n) root[b].addItem (mpk::kNoteNames[n], n + 1);
        for (size_t s = 0; s < mpk::scales().size(); ++s) scale[b].addItem (mpk::scales()[s].name, (int) s + 1);
        for (auto* c : { &role[b], &octave[b], &root[b], &scale[b] })
        {
            addAndMakeVisible (c);
            c->onChange = [this] { store(); };
        }
    }
    reset.onClick = [this]
    {
        auto b = proc.getBanks();
        const int roles[4] = { mpk::kRoleDrums, mpk::kRoleScale, mpk::kRoleChords, mpk::kRoleClips };
        const int octaves[4] = { 2, 1, 1, 1 };
        for (int i = 0; i < 4; ++i) { b[(size_t) i].role = roles[i]; b[(size_t) i].octave = octaves[i]; }
        proc.setBanks (b);
        refresh();
    };
    addAndMakeVisible (reset);
    note.setText ("(Live) roles: the MPK249MX script plays the bank in Live, in Live's scale (knobs K5C / K6C), and colours it: "
                  "Drum Rack pads by sound (on a track without a Drum Rack: Live's scale), clips by clip colour. "
                  "Several Clips banks = the next 4 tracks each. Keep preset 25 (LiveSuit) on the keyboard.\n"
                  "Scale written by the plugin: its own root and scale, in any DAW, written into the keyboard with every layout. "
                  "Preset notes: the layout's own pads.\n"
                  "In Live the roles come from the Master plugin (Tracks tab), or else from the first MPK249 Layouts in the set.",
                  juce::dontSendNotification);
    note.setColour (juce::Label::textColourId, textDim);
    note.setJustificationType (juce::Justification::topLeft);
    addAndMakeVisible (note);
    liveInfo.setColour (juce::Label::textColourId, accent);
    addAndMakeVisible (liveInfo);
    refresh();
    startTimer (1000);
}

void PadsPanel::refresh()
{
    const auto b = proc.getBanks();
    for (int i = 0; i < 4; ++i)
    {
        const auto& s = b[(size_t) i];
        role[i].setSelectedId (s.role + 1, juce::dontSendNotification);
        octave[i].setSelectedId (s.octave + 2, juce::dontSendNotification);
        root[i].setSelectedId (s.root + 1, juce::dontSendNotification);
        scale[i].setSelectedId (s.scale + 1, juce::dontSendNotification);
        const bool own = s.role == mpk::kRolePlugin;
        octave[i].setEnabled (own || s.role == mpk::kRoleScale || s.role == mpk::kRoleDrums);
        root[i].setEnabled (own);
        scale[i].setEnabled (own);
    }
    shownLive = MPKLayoutsProcessor::scriptActive();
    const bool live = MPKLayoutsProcessor::liveFeatures();
    for (int i = 0; i < 4; ++i)
        for (int r = 0; r < mpk::kRoleCount; ++r)
            role[i].setItemEnabled (r + 1, live || r >= mpk::kRolePlugin);   // (Live) roles: only in Live
    reset.setEnabled (live);
    liveInfo.setText (! live ? "Not in Ableton Live: the (Live) roles are off. Use \"Scale written by the plugin\" or \"Preset notes\"."
                      : shownLive ? "MPK249MX script running: the (Live) roles are active."
                                  : "No MPK249MX script: only \"Scale written by the plugin\" and \"Preset notes\" do something.",
                      juce::dontSendNotification);
}

void PadsPanel::store()
{
    auto b = proc.getBanks();
    for (int i = 0; i < 4; ++i)
    {
        auto& s = b[(size_t) i];
        s.role = juce::jmax (0, role[i].getSelectedId() - 1);
        s.octave = octave[i].getSelectedId() - 2;
        s.root = juce::jmax (0, root[i].getSelectedId() - 1);
        s.scale = juce::jmax (0, scale[i].getSelectedId() - 1);
    }
    proc.setBanks (b);
    refresh();
}

void PadsPanel::timerCallback()
{
    if (MPKLayoutsProcessor::scriptActive() != shownLive) refresh();
}

void PadsPanel::resized()
{
    auto r = getLocalBounds();
    const int widths[] = { 70, 230, 150, 70, 200 };
    auto row = r.removeFromTop (22);
    for (int i = 0; i < 5; ++i) { header[i].setBounds (row.removeFromLeft (widths[i])); row.removeFromLeft (8); }
    for (int b = 0; b < 4; ++b)
    {
        r.removeFromTop (6);
        row = r.removeFromTop (28);
        juce::Component* cells[] = { &bankLabel[b], &role[b], &octave[b], &root[b], &scale[b] };
        for (int i = 0; i < 5; ++i) { cells[i]->setBounds (row.removeFromLeft (widths[i])); row.removeFromLeft (8); }
    }
    r.removeFromTop (10);
    reset.setBounds (r.removeFromTop (28).removeFromLeft (340));
    r.removeFromTop (8);
    liveInfo.setBounds (r.removeFromTop (22));
    note.setBounds (r.removeFromTop (110));
}

//==============================================================================
// Colours tab
ColoursPanel::ColoursPanel (MPKLayoutsProcessor& p) : proc (p)
{
    const auto& keys = mpk::colourKeys();
    juce::String group;
    for (size_t i = 0; i < keys.size(); ++i)
    {
        if (group != keys[i].group)
        {
            group = keys[i].group;
            auto* h = heads.add (new juce::Label ({}, group));
            h->setFont (juce::FontOptions (15.0f, juce::Font::bold));
            h->getProperties().set ("first", (int) i);
            addAndMakeVisible (h);
        }
        auto* l = labels.add (new juce::Label ({}, keys[i].label));
        addAndMakeVisible (l);
        auto* box = boxes.add (new juce::ComboBox());
        if (keys[i].clipColour) box->addItem ("Clip colour", 100);
        for (int c = 0; c < 17; ++c) box->addItem (mpk::kPadColours[c], c + 1);
        box->onChange = [this] { store(); };
        addAndMakeVisible (box);
    }
    reset.onClick = [this] { proc.setColours (mpk::defaultColours()); refresh(); };
    addAndMakeVisible (reset);
    note.setText ("Pad colours of the (Live) roles of the Pads tab, used by the MPK249MX script in Ableton Live. "
                  "Drum Rack pads take the colour of their sound, read from the pad names. "
                  "Pad hit = colour while the pad is held. Saved in the set; the script gets them within 2 s. "
                  "With Display > Pads: Track colour in the keyboard's menu the scale and chord banks take the selected "
                  "track's colour instead of the scale and chord colours chosen here.",
                  juce::dontSendNotification);
    note.setColour (juce::Label::textColourId, textDim);
    note.setJustificationType (juce::Justification::topLeft);
    addAndMakeVisible (note);
    refresh();
}

void ColoursPanel::refresh()
{
    const auto c = proc.getColours();
    for (int i = 0; i < boxes.size() && i < (int) c.size(); ++i)
        boxes[i]->setSelectedId (c[(size_t) i] == mpk::kClipColour ? 100 : c[(size_t) i] + 1, juce::dontSendNotification);
    repaint();
}

void ColoursPanel::store()
{
    std::vector<int> c;
    for (auto* box : boxes)
    {
        const int id = box->getSelectedId();
        c.push_back (id == 100 ? mpk::kClipColour : juce::jmax (0, id - 1));
    }
    proc.setColours (c);
    repaint();
}

void ColoursPanel::paint (juce::Graphics& g)
{
    // A swatch left of each box: the colour the pad gets (striped for "clip colour").
    for (auto* box : boxes)
    {
        const auto r = box->getBounds().withWidth (18).translated (-24, 0).reduced (0, 4).toFloat();
        const int id = box->getSelectedId();
        if (id == 100)
        {
            g.setGradientFill (juce::ColourGradient (padColour (1), r.getTopLeft(), padColour (9), r.getBottomRight(), false));
            g.fillRoundedRectangle (r, 3.0f);
        }
        else
        {
            g.setColour (padColour (juce::jmax (0, id - 1)));
            g.fillRoundedRectangle (r, 3.0f);
        }
    }
}

void ColoursPanel::resized()
{
    // Four columns: Scale + Chords, Drums (two columns), Clips.
    auto r = getLocalBounds();
    note.setBounds (r.removeFromBottom (44));
    const int colW = r.getWidth() / 4, rowH = 28;
    const auto& keys = mpk::colourKeys();
    auto placeRow = [&] (juce::Rectangle<int>& col, int i)
    {
        auto row = col.removeFromTop (rowH).reduced (0, 2);
        labels[i]->setBounds (row.removeFromLeft (juce::jmin (120, colW / 2)));
        row.removeFromLeft (26);
        boxes[i]->setBounds (row.removeFromLeft (juce::jmin (130, row.getWidth() - 8)));
    };
    juce::Rectangle<int> cols[4];
    for (int c = 0; c < 4; ++c) cols[c] = juce::Rectangle<int> (r.getX() + c * colW, r.getY(), colW, r.getHeight());
    int drumRow = 0, drumCount = 0;
    for (const auto& k : keys) if (juce::String (k.group) == "Drums") ++drumCount;
    int h = 0;
    for (size_t i = 0; i < keys.size(); ++i)
    {
        const juce::String group (keys[i].group);
        int c = group == "Scale" || group == "Chords" ? 0 : group == "Clips" ? 3 : (drumRow++ < (drumCount + 1) / 2 ? 1 : 2);
        if (h < heads.size() && (int) heads[h]->getProperties()["first"] == (int) i)
        {
            if (c == 0 && group == "Chords") cols[0].removeFromTop (10);
            heads[h++]->setBounds (cols[c].removeFromTop (24));
            if (c == 1) cols[2].removeFromTop (24);
        }
        placeRow (cols[c], (int) i);
    }
    cols[3].removeFromTop (14);
    reset.setBounds (cols[3].removeFromTop (28).removeFromLeft (juce::jmin (160, colW - 10)));
}

//==============================================================================
// "Install Ableton script...": copies the MPK249MX Remote Script (embedded in the plugin)
// into <User Library>/Remote Scripts/MPK249MX. Looks in the usual places first; if Live's
// User Library is not there, it says where it usually is and lets the user choose it.
static juce::String usualUserLibraryText()
{
   #if JUCE_WINDOWS
    return "Documents\\Ableton\\User Library\\Remote Scripts";
   #else
    return "~/Music/Ableton/User Library/Remote Scripts";
   #endif
}

static juce::File findRemoteScriptsFolder() { return MPKLayoutsProcessor::remoteScriptsFolder(); }

// SCRIPT_VERSION = u'0.16.1' in the script text -> {0, 16, 1}; empty if not found.
static juce::Array<int> scriptVersion (const juce::String& text)
{
    juce::Array<int> v;
    const int at = text.indexOf ("SCRIPT_VERSION");
    if (at < 0) return v;
    const auto line = text.substring (at, text.indexOfChar (at, '\n'));
    const int q = line.indexOfAnyOf ("'\"");
    if (q < 0) return v;
    const auto quoted = line.substring (q + 1).upToFirstOccurrenceOf (line.substring (q, q + 1), false, false);
    for (auto& part : juce::StringArray::fromTokens (quoted, ".", ""))
        v.add (part.getIntValue());
    return v;
}

static int compareVersions (const juce::Array<int>& a, const juce::Array<int>& b)
{
    for (int i = 0; i < juce::jmax (a.size(), b.size()); ++i)
    {
        const int x = a[i], y = b[i];
        if (x != y) return x < y ? -1 : 1;
    }
    return 0;
}

void MPKLayoutsEditor::installAbletonScript()
{
    auto target = findRemoteScriptsFolder();
    if (target == juce::File())
    {
        juce::Component::SafePointer<MPKLayoutsEditor> safe (this);
        juce::AlertWindow::showAsync (juce::MessageBoxOptions()
                                          .withIconType (juce::MessageBoxIconType::QuestionIcon)
                                          .withTitle ("Install the Ableton script")
                                          .withMessage ("Ableton's User Library was not found in the usual place.\n\n"
                                                        "It is usually here:\n" + usualUserLibraryText() + "\n\n"
                                                        "If you moved it, you can see where it is in Live: Settings > Library > "
                                                        "Location of User Library.\n\nChoose the User Library folder (or its "
                                                        "Remote Scripts folder) in the next window.")
                                          .withButton ("Choose folder...")
                                          .withButton ("Cancel"),
                                      [safe] (int result) { if (safe != nullptr && result == 1) safe->chooseRemoteScriptsFolder(); });
        return;
    }
    juce::Component::SafePointer<MPKLayoutsEditor> safe (this);
    // Never replace a newer script with the older copy inside this plugin without asking.
    juce::String message = "The MPK249MX scripts will be copied to:\n" + target.getFullPathName()
                           + "\n(MPK249MX and MPK249MX_Port4)\n\nAn older copy there is replaced.";
    auto icon = juce::MessageBoxIconType::QuestionIcon;
    juce::String install = "Install";
    const auto installed = target.getChildFile ("MPK249MX").getChildFile ("MPK249MX.py");
    int size = 0;
    const auto* data = AbletonScript::getNamedResource ("MPK249MX_py", size);
    juce::MemoryBlock current;
    if (installed.existsAsFile() && data != nullptr && installed.loadFileAsData (current)
        && current.getSize() == (size_t) size && std::memcmp (current.getData(), data, (size_t) size) == 0)
    {
        message = "The MPK249MX script in:\n" + target.getFullPathName() + "\nis already the same as the one in this plugin.\n\n"
                  "Install again anyway (also MPK249MX_Port4)?";
    }
    else if (installed.existsAsFile() && data != nullptr
             && compareVersions (scriptVersion (juce::String::fromUTF8 ((const char*) current.getData(), (int) current.getSize())),
                                 scriptVersion (juce::String::fromUTF8 (data, size))) > 0)
    {
        icon = juce::MessageBoxIconType::WarningIcon;
        install = "Replace with the older one";
        message = "The MPK249MX script already installed is a NEWER version than the one in this plugin.\n\n"
                  "Installing would put an older script back. Usually: Cancel, and update this plugin instead.";
    }
   #ifdef MPK_BUILD_ISO
    else if (installed.existsAsFile())
    {
        const auto built = juce::Time::fromISO8601 (MPK_BUILD_ISO);
        const auto changed = installed.getLastModificationTime();
        if (built.toMilliseconds() > 0 && changed > built)
        {
            icon = juce::MessageBoxIconType::WarningIcon;
            install = "Replace with the older one";
            message = "The MPK249MX script already installed is NEWER than the one in this plugin:\n\n"
                      "installed: changed " + changed.formatted ("%Y-%m-%d %H:%M") + "\n"
                      "in this plugin: build " + built.formatted ("%Y-%m-%d %H:%M") + "\n\n"
                      "Installing would put an older script back. Usually: Cancel, and update this plugin instead.";
        }
    }
   #endif
    juce::AlertWindow::showAsync (juce::MessageBoxOptions()
                                      .withIconType (icon)
                                      .withTitle ("Install the Ableton script")
                                      .withMessage (message)
                                      .withButton (install)
                                      .withButton ("Other folder...")
                                      .withButton ("Cancel"),
                                  [safe, target] (int result)
                                  {
                                      if (safe == nullptr) return;
                                      if (result == 1) safe->writeAbletonScript (target);
                                      else if (result == 2) safe->chooseRemoteScriptsFolder();
                                  });
}

void MPKLayoutsEditor::chooseRemoteScriptsFolder()
{
    auto start = juce::File::getSpecialLocation (juce::File::userDocumentsDirectory);
   #if ! JUCE_WINDOWS
    start = juce::File::getSpecialLocation (juce::File::userMusicDirectory);
   #endif
    if (start.getChildFile ("Ableton").isDirectory())
        start = start.getChildFile ("Ableton");
    chooser = std::make_unique<juce::FileChooser> ("Choose Ableton's User Library (usually " + usualUserLibraryText() + ")", start);
    chooser->launchAsync (juce::FileBrowserComponent::openMode | juce::FileBrowserComponent::canSelectDirectories,
                          [this] (const juce::FileChooser& fc)
                          {
                              auto dir = fc.getResult();
                              if (dir == juce::File() || ! dir.isDirectory())
                                  return;
                              if (dir.getFileName().equalsIgnoreCase ("MPK249MX"))
                                  dir = dir.getParentDirectory();
                              if (! dir.getFileName().equalsIgnoreCase ("Remote Scripts"))
                                  dir = dir.getChildFile ("Remote Scripts");
                              writeAbletonScript (dir);
                          });
}

template <typename Resources>
static juce::String writeScriptFolder (juce::File folder, Resources)
{
    if (! folder.createDirectory())
        return "Could not create " + folder.getFullPathName();
    folder.getChildFile ("__pycache__").deleteRecursively();   // Live rebuilds it from the new .py
    for (int i = 0; i < Resources::count(); ++i)
    {
        int size = 0;
        auto* data = Resources::get (i, size);
        auto file = folder.getChildFile (Resources::name (i));
        if (data == nullptr || ! file.replaceWithData (data, (size_t) size))
            return "Could not write " + file.getFullPathName();
    }
    return {};
}

struct MainScript
{
    static int count() { return AbletonScript::namedResourceListSize; }
    static const char* get (int i, int& size) { return AbletonScript::getNamedResource (AbletonScript::namedResourceList[i], size); }
    static const char* name (int i) { return AbletonScript::getNamedResourceOriginalFilename (AbletonScript::namedResourceList[i]); }
};

struct Port4Script
{
    static int count() { return AbletonPort4::namedResourceListSize; }
    static const char* get (int i, int& size) { return AbletonPort4::getNamedResource (AbletonPort4::namedResourceList[i], size); }
    static const char* name (int i) { return AbletonPort4::getNamedResourceOriginalFilename (AbletonPort4::namedResourceList[i]); }
};

void MPKLayoutsEditor::writeAbletonScript (juce::File remoteScripts)
{
    auto folder = remoteScripts.getChildFile ("MPK249MX");
    juce::String error = writeScriptFolder (folder, MainScript());
    if (error.isEmpty())
        error = writeScriptFolder (remoteScripts.getChildFile ("MPK249MX_Port4"), Port4Script());
    if (error.isNotEmpty())
    {
        juce::AlertWindow::showMessageBoxAsync (juce::MessageBoxIconType::WarningIcon, "Install the Ableton script",
                                                error + "\n\nCheck that the folder is writable, or copy the MPK249MX folder "
                                                        "from the release zip by hand.");
        return;
    }
    juce::AlertWindow::showMessageBoxAsync (juce::MessageBoxIconType::InfoIcon, "Ableton script installed",
        "MPK249MX is in:\n" + folder.getFullPathName() + "\n\n"
        "In Ableton Live:\n"
        "1. Restart Live (or open it).\n"
        "2. Settings (Preferences) > Link, Tempo & MIDI.\n"
        "3. In a free Control Surface row choose MPK249MX, Input: MPK249, Output: MPK249 (the first MPK249 port).\n"
        "4. In another row choose MPK249MX_Port4, Input and Output: MPK249 (Port 4). It holds port 4 in Live; "
        "this plugin sends its layouts through it.\n"
        "5. Load preset 25 (LiveSuit) on the keyboard.");
}
