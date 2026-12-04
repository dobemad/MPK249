#include "PluginEditor.h"

namespace
{
const juce::Colour bg (0xff1e1f22), panel (0xff2a2c31), accent (0xff3b82c4), live (0xff2e8b57), textDim (0xffa0a4ab);
}

const char* const kHelp = R"(MPK249 LAYOUTS - HELP

WHAT IT DOES
The plugin makes no sound. It keeps a list of keyboard layouts inside your project and puts one on the MPK249 when you ask: through the Layout parameter, the "Send now" parameter, the buttons here, or (in Ableton) by selecting the track that holds it. It talks to the keyboard on its 4th MIDI port (Windows MIDIOUT4, macOS "MPK249 Remote"): on Windows turn that port off in the DAW's MIDI settings so the plugin can open it.

TABS
Layouts - the list. Number N is the layout that goes on the keyboard when the Layout parameter is N.
  Add preset files: a .syx preset (one preset, saved by the editor app or by the keyboard's Send Program). It is written live into the RAM of the keyboard's active preset: instant, nothing saved. Turning the keyboard off or changing preset brings the stored one back.
  Add stored preset: one of the 30 presets saved in the keyboard. Sending it = selecting that preset on the keyboard. The plugin asks the keyboard for its name (it selects the slot for a moment, then goes back).
  Make editable: reads a stored preset from the keyboard (about a second; it opens port 4 in and out together) and turns it into a live layout you can change in the Edit tab. Preset-wide settings that are not readable come from the LiveSuit template.
  Up / Down / Remove: order of the list. Name: shown in the list. Screen (8): name on the keyboard display (live layouts only).
  Send to keyboard (or double-click a row): sends that layout now and sets the Layout parameter to it.
  Send the layout when the project opens: the project brings its keyboard back.
  Program Change / CC (AU and Standalone only; the VST3 receives neither): select a layout from MIDI messages.
Edit - the preset editor. Pick a layout, click a control on the drawing, change its fields below it. A-D (pads) and A-C (knobs, faders, switches) change bank. Click the keys for the keyboard's own MIDI channel and octave: every live layout sends them too, so each track can play the keys on its own channel. With "Keyboard follows the edits" each change goes to the keyboard at once (only the changed byte, so it is instant). New layout: start from a template (Ableton + MPK249MX = your LiveSuit, or Generic, a plain MIDI CC layout) or copy the current one. Save as .syx: a file you can load in the editor app or send to a keyboard slot. Stored presets can't be edited here: the plugin has no copy of them.
Pad scales - root, scale or mode (major, minor, dorian, phrygian, lydian, mixolydian, locrian, pentatonics, blues, chromatic), lowest octave, bank and colours. "Add the scale to every layout sent" folds the scale into each live layout. The keys can't be remapped by a preset: for them use the DAW's scale tool (Live: Scale MIDI effect).

PARAMETERS (seen by the DAW)
Layout (0-128): N puts layout N on the keyboard when it changes; 0 does nothing. Automate it, draw it in a clip envelope, or map it to a control (Ctrl+M in Live).
Send now: sends the current layout again when it goes from off to on. The MPK249MX script presses it when you select a track.

ABLETON AND THE MPK249MX SCRIPT
Install the MPK249MX folder in User Library/Remote Scripts, choose it as Control Surface with input and output "MPK249" (port 1). Leave port 4 off. Put one plugin on each track that needs its own layout: selecting the track puts that layout on the keyboard.
Parameter display: when you turn a knob or move a fader, the script shows "device | parameter: value" in Live's status bar and sends it to the plugin, which writes it on the keyboard's screen in place of the preset name (5 letters + the value 0-127, e.g. "Fltr1 64") and puts the name back after 1.5 s. One plugin anywhere in the set is enough. Clip grid: pad bank D (pads 49-64) launches the clips of 4 tracks x 4 scenes starting at the selected track and scene, and its pads take the clip colours (empty slot = off, playing clip = blinking). Turn both off with "Ableton script link" in the Layouts tab.
The script listens to these CCs, so a layout that keeps them keeps the DAW controls working:
  Transport: Play 118, Stop 117, Loop 114, Record 119, Back 116 (Arrangement), Forward 115 (Session) - channel 1
  DAW buttons: Up 88 / Down 89 (scenes), Left 20 / Right 21 (tracks) - channel 1
  Faders A-C: CC 12-19 on channels 1-3 = volume of tracks 1-24
  Knobs A-C: CC 22-29 on channels 2-4, relative (Inc/Dec) = pan of tracks 1-24
  Switches A-C: CC 32-39 on channels 2-4 = arm tracks 1-24
  Knobs on channel 1, CC 22-29, relative = parameters of the selected device
Everything else is free: use other CCs (or other channels) and map them with Ctrl+M to any parameter, e.g. a synth's filter.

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
    for (int o = -1; o <= 8; ++o) octave.addItem ("C" + juce::String (o) + "  (note " + juce::String (12 * (o + 1)) + ")", o + 2);
    const char* banks[] = { "Bank A", "Bank B", "Bank C", "Bank D", "All banks (A to D, going up)" };
    for (int b = 0; b < 5; ++b) bank.addItem (banks[b], b + 1);
    for (auto* box : { &rootCol, &scaleCol, &onCol })
        for (int c = 0; c < 17; ++c) box->addItem (mpk::kPadColours[c], c + 1);
    root.setSelectedId (ps.root + 1, juce::dontSendNotification);
    scale.setSelectedId (ps.scale + 1, juce::dontSendNotification);
    octave.setSelectedId (ps.octave + 2, juce::dontSendNotification);
    bank.setSelectedId (ps.bank + 1, juce::dontSendNotification);
    rootCol.setSelectedId (ps.rootColour + 1, juce::dontSendNotification);
    scaleCol.setSelectedId (ps.scaleColour + 1, juce::dontSendNotification);
    onCol.setSelectedId (ps.onColour + 1, juce::dontSendNotification);
    colours.setToggleState (ps.colours, juce::dontSendNotification);
    afterLayout.setToggleState (proc.scaleAfterLayout.load(), juce::dontSendNotification);
    colours.onClick = [this] { store(); };
    afterLayout.onClick = [this] { proc.scaleAfterLayout = afterLayout.getToggleState(); };
    send.onClick = [this] { proc.sendPadScale(); };
    send.setColour (juce::TextButton::buttonColourId, accent);
    keysNote.setText ("Only the pads: the keyboard does not let presets remap its keys. For the keys use your DAW's "
                      "scale tool (in Live: the Scale MIDI effect). The scale is written into the active preset's RAM: "
                      "instant, not saved on the keyboard.", juce::dontSendNotification);
    keysNote.setColour (juce::Label::textColourId, textDim);
    keysNote.setFont (juce::FontOptions (12.5f));
    keysNote.setJustificationType (juce::Justification::topLeft);
    for (auto* c : std::initializer_list<juce::Component*> { &colours, &afterLayout, &send, &keysNote })
        addAndMakeVisible (c);
}

void ScalePanel::store()
{
    mpk::PadScale p;
    p.root = root.getSelectedId() - 1;
    p.scale = scale.getSelectedId() - 1;
    p.octave = octave.getSelectedId() - 2;
    p.bank = bank.getSelectedId() - 1;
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
    const auto p = proc.getPadScale();
    const int bankIndex = p.bank >= 4 ? 0 : p.bank;
    const auto notes = mpk::scaleNotes (p.root, p.scale, p.octave, p.bank >= 4 ? 64 : 16);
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
    const int side = juce::jmin (right.getWidth(), right.getHeight());
    preview = right.withSizeKeepingCentre (side, side).withY (right.getY());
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
    colours.setBounds (r.removeFromTop (26));
    r.removeFromTop (4);
    line (rootColLabel, rootCol);
    line (scaleColLabel, scaleCol);
    line (onColLabel, onCol);
    afterLayout.setBounds (r.removeFromTop (26));
    r.removeFromTop (8);
    send.setBounds (r.removeFromTop (32).removeFromLeft (200));
}

// --- Editor ---------------------------------------------------------------------
MPKLayoutsEditor::MPKLayoutsEditor (MPKLayoutsProcessor& p) : juce::AudioProcessorEditor (p), proc (p), scalePanel (p), editPanel (p)
{
    title.setText ("MPK249 Layouts", juce::dontSendNotification);
    title.setFont (juce::FontOptions (20.0f, juce::Font::bold));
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

    for (auto* c : std::initializer_list<juce::Component*> { &title, &help, &portLabel, &portBox, &refreshPorts, &list, &addFile,
                                                             &addSlot, &remove, &up, &down, &tryButton, &editable, &labelLabel, &labelEdit,
                                                             &displayLabel, &displayEdit, &pcToggle, &channelBox, &ccBox,
                                                             &loadToggle, &paramToggle, &status })
        addAndMakeVisible (c);

    for (auto* t : { &layoutsTab, &scalesTab })
    {
        addAndMakeVisible (t);
        t->setClickingTogglesState (false);
    }
    for (auto* t : { &editTab, &helpTab })
    {
        addAndMakeVisible (t);
        t->setClickingTogglesState (false);
    }
    layoutsTab.onClick = [this] { showTab (0); };
    editTab.onClick = [this] { editPanel.reload(); showTab (2); };
    scalesTab.onClick = [this] { showTab (1); };
    helpTab.onClick = [this] { showTab (3); };
    addChildComponent (scalePanel);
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
    };
    // The VST3 gets no Program Change or CC (see CMakeLists.txt): use the Layout parameter there.
    midiOptions = p.wrapperType != juce::AudioProcessor::wrapperType_VST3;

    refresh();
    showTab (0);
    setResizable (true, true);
    setResizeLimits (720, 480, 1800, 1400);
    setSize (1000, 620);
    startTimerHz (5);
}

MPKLayoutsEditor::~MPKLayoutsEditor() { proc.onLayoutsChanged = nullptr; }

void MPKLayoutsEditor::showTab (int t)
{
    tab = t;
    for (auto* c : std::initializer_list<juce::Component*> { &help, &list, &addFile, &addSlot, &remove, &up, &down, &tryButton, &editable,
                                                             &labelLabel, &labelEdit, &displayLabel, &displayEdit, &pcToggle,
                                                             &channelBox, &ccBox, &loadToggle, &paramToggle })
        c->setVisible (t == 0);
    pcToggle.setVisible (t == 0 && midiOptions);
    channelBox.setVisible (t == 0 && midiOptions);
    ccBox.setVisible (t == 0 && midiOptions);
    scalePanel.setVisible (t == 1);
    editPanel.setVisible (t == 2);
    helpText.setVisible (t == 3);
    if (t == 0) refresh();
    layoutsTab.setColour (juce::TextButton::buttonColourId, t == 0 ? accent : panel);
    scalesTab.setColour (juce::TextButton::buttonColourId, t == 1 ? accent : panel);
    editTab.setColour (juce::TextButton::buttonColourId, t == 2 ? accent : panel);
    helpTab.setColour (juce::TextButton::buttonColourId, t == 3 ? accent : panel);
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
}

void MPKLayoutsEditor::paint (juce::Graphics& g) { g.fillAll (bg); }

void MPKLayoutsEditor::resized()
{
    auto r = getLocalBounds().reduced (14);
    auto top = r.removeFromTop (28);
    helpTab.setBounds (top.removeFromRight (70));
    top.removeFromRight (6);
    scalesTab.setBounds (top.removeFromRight (100));
    top.removeFromRight (6);
    editTab.setBounds (top.removeFromRight (70));
    top.removeFromRight (6);
    layoutsTab.setBounds (top.removeFromRight (90));
    title.setBounds (top);
    r.removeFromTop (4);
    auto helpArea = r.removeFromTop (36);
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
    paramToggle.setBounds (r.removeFromBottom (28));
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
