#include "MapEditor.h"
#include "PluginProcessor.h"
#include <mutex>

namespace
{
    const juce::Colour cellColour (0xff26282c), dimColour (0xffa0a4ab), accentColour (0xff4fc3f7);
    constexpr int kSlots = 8;
}

// ------------------------------------------------------------------ parameter list from the script
namespace MapParams
{
namespace
{
    std::mutex lock;
    juce::String dev, cls;
    juce::StringArray names;
    int total = -1, received = 0;
}

void storeChunk (const juce::String& packet)
{
    juce::StringArray parts;
    parts.addTokens (packet, "\t", {});
    if (parts.size() < 5 || parts[0] != "MPK249PARAMLIST") return;
    const int first = parts[3].getIntValue(), count = parts[4].getIntValue();
    juce::StringArray chunk;
    if (parts.size() > 5 && parts[5].isNotEmpty()) chunk.addTokens (parts[5], juce::String::charToString (0x1f), {});
    std::lock_guard<std::mutex> g (lock);
    if (first == 0 || parts[1] != dev || count != total)
    {
        dev = parts[1];
        cls = parts[2];
        total = count;
        received = 0;
        names.clear();
        for (int i = 0; i < count; ++i) names.add ({});
    }
    for (int i = 0; i < chunk.size() && first + i < names.size(); ++i)
    {
        names.set (first + i, chunk[i]);
        ++received;
    }
}

bool get (juce::String& device, juce::String& className, juce::StringArray& list)
{
    std::lock_guard<std::mutex> g (lock);
    if (total < 0 || received < total) return false;
    device = dev;
    className = cls;
    list = names;
    return true;
}

namespace
{
    int touchedCount = 0;
    juce::String touchedDevice, touchedName;
    int touchedIndex = -1;
}

void storeTouched (const juce::String& packet)
{
    juce::StringArray parts;
    parts.addTokens (packet, "\t", {});
    if (parts.size() < 3 || parts[0] != "MPK249TOUCHED") return;
    std::lock_guard<std::mutex> g (lock);
    touchedDevice = parts[1];
    touchedName = parts[2];
    touchedIndex = parts.size() > 3 ? parts[3].getIntValue() : -1;
    ++touchedCount;
}

int touched (juce::String& device, juce::String& name, int* index)
{
    std::lock_guard<std::mutex> g (lock);
    device = touchedDevice;
    name = touchedName;
    if (index != nullptr) *index = touchedIndex;
    return touchedCount;
}

void learn (bool on)
{
    juce::DatagramSocket socket (false);
    const juce::String text = juce::String ("MPK249LEARN\t") + (on ? "1" : "0");
    socket.write ("127.0.0.1", 47251, text.toRawUTF8(), (int) text.getNumBytesAsUTF8());
}

void request()
{
    {
        std::lock_guard<std::mutex> g (lock);
        total = -1;
        received = 0;
    }
    juce::DatagramSocket socket (false);
    const juce::String text ("MPK249PARAMLIST");
    socket.write ("127.0.0.1", 47251, text.toRawUTF8(), (int) text.getNumBytesAsUTF8());
}
} // namespace MapParams

// ------------------------------------------------------------------ list models
struct MapEditor::ParamList : public juce::ListBoxModel
{
    explicit ParamList (MapEditor& e) : owner (e) {}
    int getNumRows() override { return owner.shownParams.size(); }
    void paintListBoxItem (int row, juce::Graphics& g, int w, int h, bool selected) override
    {
        if (selected) g.fillAll (accentColour);
        g.setColour (selected ? juce::Colours::black : juce::Colours::white);
        g.setFont (juce::FontOptions (13.0f));
        g.drawText (owner.shownParams[row], 6, 0, w - 8, h, juce::Justification::centredLeft);
    }
    void listBoxItemClicked (int row, const juce::MouseEvent&) override
    {
        // One click: onto the selected knob, then the next knob is selected.
        if (juce::isPositiveAndBelow (row, owner.shownParams.size())) owner.assign (owner.shownParams[row], owner.shownIndex[row]);
    }
    MapEditor& owner;
};

struct MapEditor::PageList : public juce::ListBoxModel
{
    explicit PageList (MapEditor& e) : owner (e) {}
    int getNumRows() override
    {
        auto* a = owner.map["pages"].getArray();
        return a != nullptr ? a->size() : 0;
    }
    void paintListBoxItem (int row, juce::Graphics& g, int w, int h, bool selected) override
    {
        if (selected) g.fillAll (accentColour);
        g.setColour (selected ? juce::Colours::black : juce::Colours::white);
        g.setFont (juce::FontOptions (13.0f));
        g.drawText (juce::String (row + 1) + "  " + owner.page (row)["name"].toString(), 6, 0, w - 8, h,
                    juce::Justification::centredLeft);
    }
    void selectedRowsChanged (int row) override
    {
        if (row < 0) return;
        owner.currentPage = row;
        owner.pageName.setText (owner.page (row)["name"].toString(), juce::dontSendNotification);
        owner.refreshSlots();
    }
    MapEditor& owner;
};

// ------------------------------------------------------------------ editor
MapEditor::MapEditor() : paramModel (std::make_unique<ParamList> (*this)), pageModel (std::make_unique<PageList> (*this))
{
    params.setModel (paramModel.get());
    pages.setModel (pageModel.get());
    for (auto* lb : { &params, &pages })
    {
        lb->setRowHeight (22);
        lb->setColour (juce::ListBox::backgroundColourId, cellColour);
    }
    title.setFont (juce::FontOptions (16.0f, juce::Font::bold));
    status.setColour (juce::Label::textColourId, juce::Colour (0xffffb74d));
    status.setFont (juce::FontOptions (12.5f));
    status.setJustificationType (juce::Justification::topLeft);
    for (auto* l : { &help })
    {
        l->setColour (juce::Label::textColourId, dimColour);
        l->setFont (juce::FontOptions (12.5f));
        l->setJustificationType (juce::Justification::topLeft);
    }
    searchLabel.setText ("Parameters (filter):", juce::dontSendNotification);
    pageNameLabel.setText ("Page name:", juce::dontSendNotification);
    presetsLabel.setText ("Keyboard presets:", juce::dontSendNotification);
    slotsHead.setText ("Knobs of this page (knobs A; knobs B show the next page)", juce::dontSendNotification);
    help.setText ("Pick a page and click a knob, then click a parameter in the list (or press Learn and move it with the "
                  "mouse in the plugin's window): it goes on that knob and the next knob is selected. Every change is saved at once. "
                  "Keyboard presets: numbers 1-30, e.g. \"1, 7\": choosing one on the keyboard selects this synth in Live. "
                  "Without them a preset whose name matches the synth (e.g. SYLENTH1) does the same.",
                  juce::dontSendNotification);
    presets.setTextToShowWhenEmpty ("e.g. 1, 7", dimColour);
    presets.setInputRestrictions (40, "0123456789, ");
    presets.onTextChange = [this] { changed(); };
    pageName.onTextChange = [this]
    {
        auto& pg = page (currentPage);
        if (auto* o = pg.getDynamicObject()) { o->setProperty ("name", pageName.getText()); changed(); pages.repaintRow (currentPage); }
    };
    search.onTextChange = [this] { filterParams(); };

    for (int i = 0; i < kSlots; ++i)
    {
        auto* b = slots.add (new juce::TextButton());
        b->setClickingTogglesState (false);
        b->onClick = [this, i]
        {
            selectedSlot = i;                        // the knob that the next double-clicked parameter goes to
            refreshSlots();
        };
        addAndMakeVisible (b);
    }
    learnButton.setClickingTogglesState (true);
    learnButton.setColour (juce::TextButton::buttonOnColourId, juce::Colour (0xffd08a2a));
    learnButton.onClick = [this]
    {
        juce::String d, n;
        shownTouched = MapParams::touched (d, n);       // only what moves after the press
        lastLearn = 0.0;
        if (! learnButton.getToggleState()) MapParams::learn (false);
        status.setText (learnButton.getToggleState()
                            ? "Learn: move ONE parameter with the mouse in the plugin's window (not with the keyboard)."
                            : "Learn off.", juce::dontSendNotification);
    };
    clearSlot.onClick = [this]
    {
        if (auto* list = page (currentPage)["params"].getArray(); list != nullptr && selectedSlot < list->size())
        {
            list->set (selectedSlot, juce::var());
            changed();
            refreshSlots();
        }
    };
    addPage.onClick = [this]
    {
        auto* pagesArray = map["pages"].getArray();
        if (pagesArray == nullptr) return;
        auto* pg = new juce::DynamicObject();
        pg->setProperty ("name", "Page " + juce::String (pagesArray->size() + 1));
        juce::Array<juce::var> empty;
        for (int i = 0; i < kSlots; ++i) empty.add (juce::var());
        pg->setProperty ("params", empty);
        pagesArray->insert (currentPage + 1, juce::var (pg));
        changed();
        refreshPages();
        pages.selectRow (juce::jmin (currentPage + 1, pagesArray->size() - 1));
    };
    removePage.onClick = [this]
    {
        auto* pagesArray = map["pages"].getArray();
        if (pagesArray == nullptr || pagesArray->size() <= 1) return;
        pagesArray->remove (currentPage);
        changed();
        refreshPages();
        pages.selectRow (juce::jmin (currentPage, pagesArray->size() - 1));
    };
    auto move = [this] (int delta)
    {
        auto* pagesArray = map["pages"].getArray();
        if (pagesArray == nullptr) return;
        const int to = currentPage + delta;
        if (! juce::isPositiveAndBelow (to, pagesArray->size())) return;
        pagesArray->swap (currentPage, to);
        changed();
        refreshPages();
        pages.selectRow (to);
    };
    pageUp.onClick = [move] { move (-1); };
    pageDown.onClick = [move] { move (1); };
    reload.onClick = [this] { start(); };
    saveButton.onClick = [this] { save(); };
    saveButton.setColour (juce::TextButton::buttonColourId, accentColour.darker (0.6f));
    close.onClick = [this] { stopTimer(); learnButton.setToggleState (false, juce::dontSendNotification); MapParams::learn (false); if (onClose) onClose(); };
    saveButton.setVisible (false);                       // every change is saved at once

    for (auto* c : std::initializer_list<juce::Component*> { &title, &status, &searchLabel, &pageNameLabel, &presetsLabel, &slotsHead,
                                                             &help, &search, &pageName, &presets, &params, &pages, &reload,
                                                             &close, &addPage, &removePage, &pageUp, &pageDown, &clearSlot, &learnButton })
        addAndMakeVisible (c);
}

MapEditor::~MapEditor()
{
    params.setModel (nullptr);
    pages.setModel (nullptr);
}

juce::File MapEditor::mapsFolder() const
{
    return MPKLayoutsProcessor::remoteScriptsFolder().getChildFile ("MPKReborn").getChildFile ("maps");
}

juce::var& MapEditor::page (int index)
{
    static juce::var none;
    auto* a = map["pages"].getArray();
    if (a == nullptr || ! juce::isPositiveAndBelow (index, a->size())) { none = juce::var(); return none; }
    return a->getReference (index);
}

void MapEditor::start()
{
    waiting = true;
    askedAt = juce::Time::getMillisecondCounterHiRes();
    title.setText ("Map editor", juce::dontSendNotification);
    status.setText ("Asking the MPKReborn script for the device in focus...", juce::dontSendNotification);
    MapParams::request();
    juce::String d, n;
    shownTouched = MapParams::touched (d, n);           // only parameters moved from now on
    lastLearn = 0.0;
    learnButton.setToggleState (false, juce::dontSendNotification);
    startTimer (100);
}

void MapEditor::assign (const juce::String& parameter, int index)
{
    auto& pg = page (currentPage);
    auto* list = pg["params"].getArray();
    if (list == nullptr) return;
    while (list->size() < kSlots) list->add (juce::var());
    auto* entry = new juce::DynamicObject();
    entry->setProperty ("name", parameter);
    entry->setProperty ("param", parameter);
    if (index > 0) entry->setProperty ("index", index);   // Live's parameter number: names can repeat (Diva: two "Attack")
    list->set (selectedSlot, juce::var (entry));
    const int slot = selectedSlot;
    selectedSlot = (selectedSlot + 1) % kSlots;
    changed();
    refreshSlots();
    status.setText (parameter + " on K" + juce::String (slot + 1) + "A (saved). Now K" + juce::String (selectedSlot + 1)
                    + "A: click a parameter, or press Learn and move one in the plugin's window.", juce::dontSendNotification);
}

void MapEditor::changed()
{
    dirty = true;
    save();
}

void MapEditor::timerCallback()
{
    const double now = juce::Time::getMillisecondCounterHiRes();
    if (! waiting)
    {
        // 17 Dec: parameters added in Live (Configure) show up in the list without reloading.
        if (isShowing() && now - lastListAsk > 2000.0) { lastListAsk = now; MapParams::request(); }
        {
            juce::String d, c;
            juce::StringArray names;
            if (MapParams::get (d, c, names) && d == device && names != allParams)
            {
                allParams = names;
                filterParams();
            }
        }
        // Learn (17 Dec): only while the Learn button is on, and only ONE parameter per press, so nothing
        // is assigned by itself and the keyboard's knobs never change the map.
        if (! learnButton.getToggleState()) return;
        if (! isShowing()) { learnButton.setToggleState (false, juce::dontSendNotification); MapParams::learn (false); return; }
        if (now - lastLearn > 2000.0) { lastLearn = now; MapParams::learn (true); }
        juce::String d, name;
        int index = -1;
        const int n = MapParams::touched (d, name, &index);
        if (n != shownTouched)
        {
            shownTouched = n;
            if (map.isObject() && name.isNotEmpty() && d == device)
            {
                learnButton.setToggleState (false, juce::dontSendNotification);
                MapParams::learn (false);
                assign (name, index);
            }
        }
        return;
    }
    juce::String d, c;
    juce::StringArray names;
    if (MapParams::get (d, c, names))
    {
        waiting = false;
        device = d;
        className = c;
        allParams = names;
        loadMap();
        return;
    }
    if (juce::Time::getMillisecondCounterHiRes() - askedAt > 3000.0)
    {
        waiting = false;
        status.setText ("No answer from the MPKReborn script (version 0.18.2 or newer, in Live, with MPKReborn_Port4).",
                        juce::dontSendNotification);
    }
}

void MapEditor::loadMap()
{
    const juce::String key = className.isNotEmpty() ? className : device;
    if (key.isEmpty())
    {
        status.setText ("No device in focus in Live: select the synth (its title bar), then \"Read the device again\".",
                        juce::dontSendNotification);
        return;
    }
    title.setText ("Map of " + key + (device != key && device.isNotEmpty() ? " (" + device + ")" : juce::String()),
                   juce::dontSendNotification);
    // The map that names this device (like the script: class name or device name), else a new file.
    file = juce::File();
    map = juce::var();
    const auto folder = mapsFolder();
    for (auto& f : folder.findChildFiles (juce::File::findFiles, false, "*.json"))
    {
        auto data = juce::JSON::parse (f);
        juce::StringArray devs;
        if (auto* a = data["devices"].getArray()) for (auto& v : *a) devs.add (v.toString().toLowerCase());
        if (devs.isEmpty()) devs.add (f.getFileNameWithoutExtension().toLowerCase());
        if (devs.contains (className.toLowerCase()) || devs.contains (device.toLowerCase()))
        {
            file = f;
            map = data;
            break;
        }
    }
    if (! map.isObject())
    {
        auto* o = new juce::DynamicObject();
        o->setProperty ("devices", juce::Array<juce::var> { juce::var (key) });
        map = juce::var (o);
        file = folder.getChildFile (juce::File::createLegalFileName (key) + ".json");
    }
    if (map["pages"].getArray() == nullptr || map["pages"].getArray()->isEmpty())
    {
        auto* pg = new juce::DynamicObject();
        pg->setProperty ("name", "Main");
        juce::Array<juce::var> empty;
        for (int i = 0; i < kSlots; ++i) empty.add (juce::var());
        pg->setProperty ("params", empty);
        map.getDynamicObject()->setProperty ("pages", juce::Array<juce::var> { juce::var (pg) });
    }
    for (auto& pg : *map["pages"].getArray())
        if (pg["params"].getArray() == nullptr && pg.getDynamicObject() != nullptr)
            pg.getDynamicObject()->setProperty ("params", juce::Array<juce::var>());
    juce::StringArray numbers;
    if (auto* a = map["presets"].getArray()) for (auto& v : *a) numbers.add (v.toString());
    presets.setText (numbers.joinIntoString (", "), juce::dontSendNotification);
    if (allParams.isEmpty())
        // Plugins with many parameters show none in Live until they are configured (Sylenth1, Diva...).
        status.setText ("Live shows no parameters of " + key + ": press Configure on its title bar in Live, move the "
                        "parameters you want, press Configure again (right-click the title > Save as Default "
                        "Configuration keeps them), then \"Read the device again\".", juce::dontSendNotification);
    else
        status.setText ((file.existsAsFile() ? "Editing " : "New map: ") + file.getFullPathName() + "  -  "
                        + juce::String (allParams.size()) + " parameters", juce::dontSendNotification);
    dirty = false;
    currentPage = 0;
    selectedSlot = 0;
    filterParams();
    refreshPages();
    pages.selectRow (0);
}

bool MapEditor::save()
{
    if (! map.isObject() || file == juce::File()) return false;
    juce::Array<juce::var> numbers;
    juce::StringArray parts;
    parts.addTokens (presets.getText(), ", ", {});
    for (auto& p : parts)
        if (const int n = p.getIntValue(); n >= 1 && n <= 30 && ! numbers.contains (n)) numbers.add (n);
    if (numbers.isEmpty()) map.getDynamicObject()->removeProperty ("presets");
    else map.getDynamicObject()->setProperty ("presets", numbers);
    file.getParentDirectory().createDirectory();
    if (! file.replaceWithText (juce::JSON::toString (map, false), false, false, "\n"))
    {
        status.setText ("Could not write " + file.getFullPathName(), juce::dontSendNotification);
        return false;
    }
    dirty = false;
    return true;
}

void MapEditor::filterParams()
{
    shownParams.clear();
    shownIndex.clear();
    const auto f = search.getText().trim();
    for (int i = 0; i < allParams.size(); ++i)
    {
        const auto& p = allParams[i];
        if (p.isNotEmpty() && (f.isEmpty() || p.containsIgnoreCase (f)))
        {
            shownParams.add (p);
            shownIndex.add (i + 1);                      // Live's index: 0 is "Device On", not in the list
        }
    }
    params.updateContent();
    params.repaint();
}

void MapEditor::refreshPages()
{
    pages.updateContent();
    pages.repaint();
    refreshSlots();
}

void MapEditor::refreshSlots()
{
    auto* list = page (currentPage)["params"].getArray();
    for (int i = 0; i < kSlots; ++i)
    {
        juce::String name;
        if (list != nullptr && i < list->size())
        {
            const auto& e = list->getReference (i);
            name = e["param"].toString();
            if (name.isEmpty()) name = e["name"].toString();
        }
        auto* b = slots[i];
        b->setButtonText ("K" + juce::String (i + 1) + "A\n" + (name.isEmpty() ? juce::String ("-") : name));
        b->setColour (juce::TextButton::buttonColourId, i == selectedSlot ? accentColour.darker (0.4f) : cellColour);
    }
    const bool hasMap = map.isObject();
    for (auto* c : std::initializer_list<juce::Component*> { &saveButton, &addPage, &removePage, &pageUp, &pageDown, &clearSlot,
                                                             &pageName, &presets, &learnButton })
        c->setEnabled (hasMap);
    repaint();
}

void MapEditor::paint (juce::Graphics& g)
{
    g.setColour (juce::Colour (0xff1e1f22));
    g.fillRoundedRectangle (getLocalBounds().toFloat(), 6.0f);
}

void MapEditor::resized()
{
    auto r = getLocalBounds().reduced (8);
    auto top = r.removeFromTop (28);
    close.setBounds (top.removeFromRight (80));
    top.removeFromRight (6);
    saveButton.setBounds (top.removeFromRight (110));
    top.removeFromRight (6);
    reload.setBounds (top.removeFromRight (170));
    title.setBounds (top);
    status.setBounds (r.removeFromTop (34));
    help.setBounds (r.removeFromBottom (36));
    r.removeFromTop (6);

    auto left = r.removeFromLeft (juce::jmax (200, r.getWidth() / 3));
    searchLabel.setBounds (left.removeFromTop (20));
    search.setBounds (left.removeFromTop (26));
    left.removeFromTop (4);
    params.setBounds (left);
    r.removeFromLeft (10);

    auto middle = r.removeFromLeft (juce::jmax (180, r.getWidth() / 3));
    auto buttons2 = middle.removeFromBottom (26);
    middle.removeFromBottom (4);
    auto buttons = middle.removeFromBottom (26);
    addPage.setBounds (buttons.removeFromLeft (buttons.getWidth() / 2).reduced (1, 0));
    removePage.setBounds (buttons.reduced (1, 0));
    pageUp.setBounds (buttons2.removeFromLeft (buttons2.getWidth() / 2).reduced (1, 0));
    pageDown.setBounds (buttons2.reduced (1, 0));
    middle.removeFromBottom (4);
    auto nameRow = middle.removeFromBottom (26);
    pageNameLabel.setBounds (nameRow.removeFromLeft (80));
    pageName.setBounds (nameRow);
    middle.removeFromBottom (4);
    pages.setBounds (middle);
    r.removeFromLeft (10);

    auto presetRow = r.removeFromBottom (26);
    presetsLabel.setBounds (presetRow.removeFromLeft (120));
    presets.setBounds (presetRow);
    r.removeFromBottom (8);
    auto slotButtons = r.removeFromBottom (26);
    clearSlot.setBounds (slotButtons.removeFromLeft (120));
    slotButtons.removeFromLeft (6);
    learnButton.setBounds (slotButtons.removeFromLeft (90));
    r.removeFromBottom (6);
    slotsHead.setBounds (r.removeFromTop (20));
    const int h = juce::jmin (64, (r.getHeight() - 6) / 2);
    const int w = (r.getWidth() - 3 * 6) / 4;
    for (int i = 0; i < kSlots; ++i)
    {
        const int col = i % 4, row = i / 4;   // K1-K4 above, K5-K8 below
        slots[i]->setBounds (r.getX() + col * (w + 6), r.getY() + row * (h + 6), w, h);
    }
}
