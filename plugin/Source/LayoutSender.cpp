#include "LayoutSender.h"
#include <array>

static constexpr int kGapMs = 30;   // pause between RAM writes, same as the editor's Send live

// In Live, the "MPKReborn Port 4" control surface can hold the keyboard's port 4: then the
// messages go to it over UDP (this computer only) and Live sends them. Other hosts: port 4 directly.
namespace
{
    constexpr int kBridgePort = 47250;

    bool bridgeAlive()
    {
        static juce::CriticalSection lock;
        static double checkedAt = -1.0e9;
        static bool alive = false;
        const juce::ScopedLock sl (lock);
        const double now = juce::Time::getMillisecondCounterHiRes();
        if (now - checkedAt < (alive ? 3000.0 : 10000.0)) return alive;
        checkedAt = now;
        juce::DatagramSocket s (false);
        alive = false;
        if (s.bindToPort (0, "127.0.0.1") && s.write ("127.0.0.1", kBridgePort, "MPK249PING", 10) == 10
            && s.waitUntilReady (true, 300) == 1)
        {
            char answer[32] = {};
            alive = s.read (answer, (int) sizeof (answer), false) >= 10 && std::string (answer, 10) == "MPK249PONG";
        }
        return alive;
    }

    bool sendViaBridge (const std::vector<mpk::Bytes>& messages)
    {
        juce::String text ("MPK249SYSEX");
        for (const auto& m : messages)
            text << "\t" << juce::String::toHexString (m.data(), (int) m.size(), 0);
        juce::DatagramSocket s (false);
        const auto utf8 = text.toStdString();
        return s.write ("127.0.0.1", kBridgePort, utf8.data(), (int) utf8.size()) == (int) utf8.size();
    }
}

// One line per send in <user app data>/MPK249 Layouts/log.txt (Windows: %AppData%), for debugging.
void LayoutSender::writeLog (const juce::String& line)
{
    static juce::CriticalSection logLock;
    const juce::ScopedLock sl (logLock);
    auto dir = juce::File::getSpecialLocation (juce::File::userApplicationDataDirectory).getChildFile ("MPK249 Layouts");
    dir.createDirectory();
    auto file = dir.getChildFile ("log.txt");
    if (file.getSize() > 1024 * 1024) file.deleteFile();
    file.appendText (juce::Time::getCurrentTime().formatted ("%Y-%m-%d %H:%M:%S ") + line + "\n");
}

LayoutSender::LayoutSender (Provider p) : juce::Thread ("MPK249 layout sender"), provider (std::move (p))
{
    startThread();
}

LayoutSender::~LayoutSender()
{
    signalThreadShouldExit();
    wake.signal();
    stopThread (3000);
}

namespace
{
    // What the last layout send (from any instance in this process) put on the keyboard.
    // Cleared by anything else that rewrites the preset (scale, arp, reads, preset changes).
    juce::CriticalSection lastLayoutLock;
    std::vector<mpk::Bytes> lastLayout;
    void forgetLastLayout() { const juce::ScopedLock sl (lastLayoutLock); lastLayout.clear(); }

    // Pad colours from the clip grid, per pad (-1 = not set).
    juce::CriticalSection padLock;
    std::array<int, 64> padOff, padOn;
    bool padInit = [] { padOff.fill (-1); padOn.fill (-1); return true; }();

    std::vector<mpk::Bytes> padOverlayMessages()
    {
        const juce::ScopedLock sl (padLock);
        std::vector<mpk::Bytes> messages;
        for (int i = 0; i < 64;)
        {
            if (padOff[(size_t) i] < 0) { ++i; continue; }
            const int first = i;
            mpk::Bytes off, on;
            for (; i < 64 && padOff[(size_t) i] >= 0; ++i)
            {
                off.push_back ((uint8_t) padOff[(size_t) i]);
                on.push_back ((uint8_t) padOn[(size_t) i]);
            }
            for (auto& m : mpk::padColourMessages (first, off, on)) messages.push_back (std::move (m));
        }
        return messages;
    }
}

void LayoutSender::rememberPadColours (int first, const mpk::Bytes& off, const mpk::Bytes& on)
{
    const juce::ScopedLock sl (padLock);
    for (size_t i = 0; i < off.size() && i < on.size(); ++i)
        if (first + (int) i >= 0 && first + (int) i < 64)
        {
            padOff[(size_t) first + i] = off[i];
            padOn[(size_t) first + i] = on[i];
        }
}

void LayoutSender::forgetPadColours()
{
    const juce::ScopedLock sl (padLock);
    padOff.fill (-1);
    padOn.fill (-1);
}

void LayoutSender::forgetPadColours (int first, int count)
{
    const juce::ScopedLock sl (padLock);
    for (int i = first; i < first + count && i < 64; ++i)
        if (i >= 0) { padOff[(size_t) i] = -1; padOn[(size_t) i] = -1; }
}

void LayoutSender::sendPadOverlay()
{
    auto messages = padOverlayMessages();
    if (messages.empty()) return;
    Job job { "clip grid colours", std::move (messages) };
    job.quiet = true;
    sendJob (job, 0);
}

void LayoutSender::request (int index, const juce::String& reason, bool force)
{
    if (index <= 0) return;
    {
        const juce::ScopedLock sl (lock);
        pendingReason = reason;
        if (force) pendingForce = true;
    }
    pending = index;
    wake.signal();
}

void LayoutSender::setPortName (const juce::String& name) { const juce::ScopedLock sl (lock); portName = name; }
juce::String LayoutSender::getPortName() const { const juce::ScopedLock sl (lock); return portName; }
juce::String LayoutSender::getStatus() const { const juce::ScopedLock sl (lock); return status; }
void LayoutSender::setStatus (const juce::String& s) { const juce::ScopedLock sl (lock); status = s; }

juce::MidiDeviceInfo LayoutSender::findPort (const juce::String& preferred)
{
    const auto devices = juce::MidiOutput::getAvailableDevices();
    if (preferred.isNotEmpty())
        for (const auto& d : devices)
            if (d.name == preferred) return d;
    juce::MidiDeviceInfo best;
    int bestScore = 0;
    for (const auto& d : devices)
    {
        const int score = mpk::port4Score (d.name.toStdString());
        if (score > bestScore) { best = d; bestScore = score; }
    }
    return best;
}

void LayoutSender::requestMessages (Job job)
{
    {
        const juce::ScopedLock sl (lock);
        auto same = std::find_if (pendingCustom.begin(), pendingCustom.end(),
                                  [&job] (const Job& j) { return j.key.isNotEmpty() && j.key == job.key; });
        if (same != pendingCustom.end()) *same = std::move (job);
        else pendingCustom.push_back (std::move (job));
    }
    wake.signal();
}

void LayoutSender::requestDisplay (Job job)
{
    {
        const juce::ScopedLock sl (lock);
        if (job.key.isEmpty()) job.key = "display";
        pendingDisplay = std::make_unique<Job> (std::move (job));
    }
    wake.signal();
}

void LayoutSender::requestRead (Read read)
{
    {
        const juce::ScopedLock sl (lock);
        pendingRead = std::make_unique<Read> (std::move (read));
    }
    wake.signal();
}

void LayoutSender::run()
{
    while (! threadShouldExit())
    {
        wake.wait (-1);
        while (! threadShouldExit())
        {
            const int index = pending.exchange (0);
            std::unique_ptr<Job> custom;
            std::unique_ptr<Read> read;
            juce::String reason;
            {
                const juce::ScopedLock sl (lock);
                if (index > 0) reason = pendingReason;
                if (index <= 0 && ! pendingCustom.empty())
                {
                    custom = std::make_unique<Job> (std::move (pendingCustom.front()));
                    pendingCustom.erase (pendingCustom.begin());
                }
                if (index <= 0 && custom == nullptr) read = std::move (pendingRead);
                if (index <= 0 && custom == nullptr && read == nullptr) custom = std::move (pendingDisplay);
            }
            if (index > 0)
            {
                const bool force = pendingForce.exchange (false);
                Job job;
                if (! provider (index, job))
                    setStatus ("Layout " + juce::String (index) + " is not in the list");
                else
                {
                    bool same;
                    {
                        const juce::ScopedLock sl (lastLayoutLock);
                        same = ! force && ! lastLayout.empty() && lastLayout == job.messages;
                    }
                    if (same)
                    {
                        writeLog ("skipped layout " + juce::String (index) + " " + job.label + ": already on the keyboard"
                                  + (reason.isNotEmpty() ? " | " + reason : juce::String()));
                        lastApplied = index;
                        setStatus (juce::String (index) + ": " + job.label + " is already on the keyboard");
                    }
                    else
                    {
                        forgetLastLayout();
                        if (sendJob (job, index, reason))
                        {
                            {
                                const juce::ScopedLock sl (lastLayoutLock);
                                lastLayout = job.messages;
                            }
                            sendPadOverlay();
                        }
                    }
                }
            }
            else if (custom != nullptr)
            {
                // Pad colours, tempo and screen text leave the layout in place; anything else changes it.
                const bool rewritesPreset = custom->key != "pads" && custom->key != "tempo" && custom->key != "clock"
                                            && custom->key != "display";
                if (rewritesPreset)
                    forgetLastLayout();
                if (sendJob (*custom, 0) && rewritesPreset)
                    sendPadOverlay();
            }
            else if (read != nullptr)
            {
                forgetLastLayout();   // a read selects other presets
                readJob (*read);
            }
            else
                break;
        }
    }
}

bool LayoutSender::sendJob (const Job& job, int index, const juce::String& reason)
{
    if (bridgeAlive())
    {
        if (! sendViaBridge (job.messages)) return false;
        if (! job.quiet)
            writeLog ("sent " + (index > 0 ? "layout " + juce::String (index) + " " : juce::String ("custom ")) + job.label
                      + " | " + juce::String ((int) job.messages.size()) + " messages via Live (MPKReborn Port 4)"
                      + (reason.isNotEmpty() ? " | " + reason : juce::String()));
        if (index > 0) lastApplied = index;
        if (! job.quiet)
            setStatus ((index > 0 ? juce::String (index) + ": " : juce::String()) + job.label + " sent through Live (MPKReborn Port 4)");
        return true;
    }
    const auto info = findPort (getPortName());
    if (info.identifier.isEmpty())
    {
        if (job.quiet) return false;
        writeLog ("no port 4 found");
        setStatus ("MPK keyboard not found: is it connected? Choose its port 4 (MIDIOUT4 / Remote)");
        return false;
    }
    const auto started = juce::Time::getMillisecondCounterHiRes();
    auto out = juce::MidiOutput::openDevice (info.identifier);
    const auto opened = juce::Time::getMillisecondCounterHiRes();
    if (out == nullptr)
    {
        if (job.quiet) return false;
        writeLog ("cannot open " + info.name);
        setStatus ("Cannot open " + info.name + ": another program uses it (on Windows turn this port off in the DAW's MIDI preferences)");
        return false;
    }
    for (size_t i = 0; i < job.messages.size() && ! threadShouldExit(); ++i)
    {
        const auto& m = job.messages[i];
        out->sendMessageNow (juce::MidiMessage::createSysExMessage (m.data() + 1, (int) m.size() - 2));
        if (i + 1 < job.messages.size()) juce::Thread::sleep (kGapMs);
    }
    const auto sent = juce::Time::getMillisecondCounterHiRes();
    out.reset();
    const auto closed = juce::Time::getMillisecondCounterHiRes();
    if (job.quiet) return true;
    writeLog ("sent " + (index > 0 ? "layout " + juce::String (index) + " " : juce::String ("custom ")) + job.label
              + " | " + juce::String ((int) job.messages.size()) + " messages on " + info.name
              + " | open " + juce::String (juce::roundToInt (opened - started)) + " ms"
              + ", send " + juce::String (juce::roundToInt (sent - opened)) + " ms"
              + ", close " + juce::String (juce::roundToInt (closed - sent)) + " ms"
              + (reason.isNotEmpty() ? " | " + reason : juce::String()));
    if (index > 0) lastApplied = index;
    setStatus ((index > 0 ? juce::String (index) + ": " : juce::String()) + job.label + " is on the keyboard ("
               + juce::String ((juce::Time::getMillisecondCounterHiRes() - started) / 1000.0, 2) + " s)");
    return true;
}

namespace
{
// Collects the keyboard's SysEx answers on the MIDI input thread.
struct Answers : public juce::MidiInputCallback
{
    void handleIncomingMidiMessage (juce::MidiInput*, const juce::MidiMessage& m) override
    {
        if (! m.isSysEx()) return;
        const auto* d = m.getRawData();
        const juce::ScopedLock sl (lock);
        got.emplace_back (d, d + m.getRawDataSize());
        arrived.signal();
    }
    // Waits for the answer to address `addr`.
    bool wait (int addr, mpk::Bytes& data, int timeoutMs = 600, int size = -1)
    {
        const auto end = juce::Time::getMillisecondCounter() + (juce::uint32) timeoutMs;
        for (;;)
        {
            {
                const juce::ScopedLock sl (lock);
                for (auto it = got.begin(); it != got.end(); ++it)
                {
                    int a = -1;
                    mpk::Bytes d;
                    // (size: in Live the script's own reads come back through the bridge too)
                    if (mpk::parseReadAnswer (*it, a, d) && a == addr && (size < 0 || (int) d.size() == size))
                    { data = std::move (d); got.erase (it); return true; }
                }
                got.clear();
            }
            const auto now = juce::Time::getMillisecondCounter();
            if (now >= end) return false;
            arrived.wait ((int) (end - now));
        }
    }
    juce::CriticalSection lock;
    juce::WaitableEvent arrived;
    std::vector<mpk::Bytes> got;
};

juce::MidiDeviceInfo findInput()
{
    juce::MidiDeviceInfo best;
    int bestScore = 0;
    for (const auto& d : juce::MidiInput::getAvailableDevices())
    {
        const int score = mpk::port4Score (d.name.toStdString());
        if (score > bestScore) { best = d; bestScore = score; }
    }
    return best;
}
} // namespace

// In Live the MPKReborn_Port4 bridge holds port 4: the requests go through it and it sends the
// keyboard's answers back to this socket for 10 s after "MPK249LISTEN".
juce::String LayoutSender::readViaBridge (const Read& read, mpk::Bytes& ram)
{
    juce::DatagramSocket s (false);
    if (! s.bindToPort (0, "127.0.0.1")) return "Cannot open a local socket for the port 4 bridge";
    Answers answers;
    double listenedAt = 0.0;
    auto listen = [&] {
        const double now = juce::Time::getMillisecondCounterHiRes();
        if (now - listenedAt < 5000.0) return;
        listenedAt = now;
        s.write ("127.0.0.1", kBridgePort, "MPK249LISTEN", 12);
    };
    auto send = [&] (const mpk::Bytes& m) {
        listen();
        const auto text = ("MPK249SYSEX\t" + juce::String::toHexString (m.data(), (int) m.size(), 0)).toStdString();
        s.write ("127.0.0.1", kBridgePort, text.data(), (int) text.size());
    };
    // Packets from the bridge go into `answers`, the way the MIDI input does elsewhere.
    auto pump = [&] (int ms) {
        const auto end = juce::Time::getMillisecondCounter() + (juce::uint32) ms;
        while (juce::Time::getMillisecondCounter() < end)
        {
            if (s.waitUntilReady (true, 20) != 1) continue;
            char buffer[2048];
            const int n = s.read (buffer, (int) sizeof (buffer) - 1, false);
            if (n <= 0) continue;
            const juce::String text (buffer, (size_t) n);
            if (! text.startsWith ("MPK249SYSEXIN\t")) continue;
            juce::MemoryBlock mb;
            mb.loadFromHexString (text.fromFirstOccurrenceOf ("\t", false, false).trim());
            const juce::ScopedLock sl (answers.lock);
            answers.got.emplace_back ((const uint8_t*) mb.getData(), (const uint8_t*) mb.getData() + mb.getSize());
            answers.arrived.signal();
        }
    };
    auto waitFor = [&] (int addr, mpk::Bytes& data, int size) {
        for (int i = 0; i < 30; ++i)                 // up to 3 s: the bridge sends 3 messages per 100 ms tick
        {
            pump (100);
            if (answers.wait (addr, data, 0, size)) return true;
        }
        return false;
    };
    setStatus ("Reading preset " + juce::String (read.slot) + " from the keyboard (through Live)...");
    listen();
    mpk::Bytes data;
    int previous = 0;
    if (read.nameOnly)
    {
        send (mpk::readGlobalRequest (0, 2));
        if (waitFor (0, data, -1) && data.size() > 1) previous = data[1] + 1;
    }
    send (mpk::selectPresetMessage (read.slot));
    pump (400);                                      // let the keyboard load the preset
    const int size = read.nameOnly ? mpk::kNameLen : mpk::kRamSize;
    for (int addr = 0; addr < size; addr += 64)
    {
        const int n = juce::jmin (64, size - addr);
        send (mpk::readRequest (addr, n));
        if (waitFor (addr, data, n)) ram.insert (ram.end(), data.begin(), data.end());
        else return "No answer from the keyboard through Live (address " + juce::String::toHexString (addr)
                    + "). Update the scripts in Live (Script tab: Install / update the script) and restart Live.";
    }
    if (read.nameOnly && previous > 0 && previous != read.slot)
        send (mpk::selectPresetMessage (previous));
    return {};
}

void LayoutSender::readJob (const Read& read)
{
    mpk::Bytes ram;
    juce::String error;
    const auto outInfo = findPort (getPortName());
    const auto inInfo = findInput();
    if (bridgeAlive())
        error = readViaBridge (read, ram);   // Live holds port 4 (MPKReborn_Port4): ask and listen through it
    else if (outInfo.identifier.isEmpty() || inInfo.identifier.isEmpty())
        error = "MPK keyboard not found (port 4 in and out)";
    else
    {
        setStatus ("Reading preset " + juce::String (read.slot) + " from the keyboard...");
        Answers answers;
        auto out = juce::MidiOutput::openDevice (outInfo.identifier);
        auto in = juce::MidiInput::openDevice (inInfo.identifier, &answers);
        if (out == nullptr || in == nullptr)
            error = "Cannot open the keyboard's port 4: another program uses it (turn it off in the DAW's MIDI preferences)";
        else
        {
            in->start();
            auto send = [&out] (const mpk::Bytes& m) { out->sendMessageNow (juce::MidiMessage::createSysExMessage (m.data() + 1, (int) m.size() - 2)); };
            mpk::Bytes data;
            int previous = 0;
            if (read.nameOnly)
            {
                send (mpk::readGlobalRequest (0, 2));
                if (answers.wait (0, data) && data.size() > 1) previous = data[1] + 1;
            }
            send (mpk::selectPresetMessage (read.slot));
            juce::Thread::sleep (250);                       // let the keyboard load the preset
            const int size = read.nameOnly ? mpk::kNameLen : mpk::kRamSize;
            for (int addr = 0; addr < size && error.isEmpty(); addr += 64)
            {
                const int n = juce::jmin (64, size - addr);
                send (mpk::readRequest (addr, n));
                if (answers.wait (addr, data) && (int) data.size() == n) ram.insert (ram.end(), data.begin(), data.end());
                else error = "No answer from the keyboard (address " + juce::String::toHexString (addr) + ")";
            }
            if (read.nameOnly && previous > 0 && previous != read.slot)
            {
                juce::Thread::sleep (30);
                send (mpk::selectPresetMessage (previous));
            }
            in->stop();
        }
        in.reset();
        out.reset();
    }
    writeLog ((error.isEmpty() ? "read preset " : "read FAILED preset ") + juce::String (read.slot)
              + (read.nameOnly ? " (name)" : "") + (error.isEmpty() ? juce::String() : ": " + error));
    if (! read.nameOnly) lastApplied = 0;
    setStatus (error.isEmpty() ? "Preset " + juce::String (read.slot) + " read from the keyboard" : error);
    if (! error.isEmpty()) ram.clear();
    auto done = read.done;
    juce::MessageManager::callAsync ([done, ram, error] { if (done) done (ram, error); });
}
