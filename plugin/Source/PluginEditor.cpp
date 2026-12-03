#include "PluginEditor.h"

namespace
{
const juce::Colour bg (0xff1e1f22), panel (0xff2a2c31), accent (0xff3b82c4), live (0xff2e8b57), textDim (0xffa0a4ab);
}

MPKLayoutsEditor::MPKLayoutsEditor (MPKLayoutsProcessor& p) : juce::AudioProcessorEditor (p), proc (p)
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
                                                             &addSlot, &remove, &up, &down, &tryButton, &labelLabel, &labelEdit,
                                                             &displayLabel, &displayEdit, &pcToggle, &channelBox, &ccBox,
                                                             &loadToggle, &status })
        addAndMakeVisible (c);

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

    refresh();
    setResizable (true, true);
    setResizeLimits (620, 420, 1400, 1200);
    setSize (680, 540);
    startTimerHz (5);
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
    title.setBounds (r.removeFromTop (28));
    help.setBounds (r.removeFromTop (36));
    r.removeFromTop (6);
    auto row = r.removeFromTop (28);
    portLabel.setBounds (row.removeFromLeft (110));
    refreshPorts.setBounds (row.removeFromRight (80));
    row.removeFromRight (6);
    portBox.setBounds (row);
    r.removeFromTop (10);

    status.setBounds (r.removeFromBottom (24));
    r.removeFromBottom (6);
    auto opts2 = r.removeFromBottom (28);
    loadToggle.setBounds (opts2.removeFromLeft (opts2.getWidth() / 2));
    ccBox.setBounds (opts2.reduced (2, 0));
    r.removeFromBottom (4);
    auto opts = r.removeFromBottom (28);
    pcToggle.setBounds (opts.removeFromLeft (opts.getWidth() / 2));
    channelBox.setBounds (opts.reduced (2, 0));
    r.removeFromBottom (8);
    auto fields = r.removeFromBottom (28);
    labelLabel.setBounds (fields.removeFromLeft (50));
    labelEdit.setBounds (fields.removeFromLeft (fields.getWidth() / 2).reduced (2, 0));
    displayLabel.setBounds (fields.removeFromLeft (80));
    displayEdit.setBounds (fields.reduced (2, 0));
    r.removeFromBottom (8);
    auto buttons = r.removeFromBottom (30);
    const int big = juce::jmax (120, (buttons.getWidth() - 190) / 3);
    addFile.setBounds (buttons.removeFromLeft (big));
    buttons.removeFromLeft (6);
    addSlot.setBounds (buttons.removeFromLeft (big));
    buttons.removeFromLeft (6);
    tryButton.setBounds (buttons.removeFromRight (big));
    buttons.removeFromRight (6);
    remove.setBounds (buttons.removeFromRight (juce::jmax (70, buttons.getWidth() / 3)).reduced (2, 0));
    up.setBounds (buttons.removeFromLeft (buttons.getWidth() / 2).reduced (2, 0));
    down.setBounds (buttons.reduced (2, 0));
    r.removeFromBottom (8);
    list.setBounds (r);
}
