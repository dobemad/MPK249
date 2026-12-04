#include "LayoutSender.h"

static constexpr int kGapMs = 30;   // pause between RAM writes, same as the editor's Send live

// One line per send in <user app data>/MPK249 Layouts/log.txt (Windows: %AppData%), for debugging.
static void writeLog (const juce::String& line)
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

void LayoutSender::request (int index)
{
    if (index <= 0) return;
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
        pendingCustom = std::make_unique<Job> (std::move (job));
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
            {
                const juce::ScopedLock sl (lock);
                if (index <= 0) custom = std::move (pendingCustom);
            }
            if (index > 0)
            {
                Job job;
                if (provider (index, job)) sendJob (job, index);
                else setStatus ("Layout " + juce::String (index) + " is not in the list");
            }
            else if (custom != nullptr)
                sendJob (*custom, 0);
            else
                break;
        }
    }
}

void LayoutSender::sendJob (const Job& job, int index)
{
    const auto info = findPort (getPortName());
    if (info.identifier.isEmpty())
    {
        writeLog ("no port 4 found");
        setStatus ("MPK keyboard not found: is it connected? Choose its port 4 (MIDIOUT4 / Remote)");
        return;
    }
    const auto started = juce::Time::getMillisecondCounterHiRes();
    auto out = juce::MidiOutput::openDevice (info.identifier);
    const auto opened = juce::Time::getMillisecondCounterHiRes();
    if (out == nullptr)
    {
        writeLog ("cannot open " + info.name);
        setStatus ("Cannot open " + info.name + ": another program uses it (on Windows turn this port off in the DAW's MIDI preferences)");
        return;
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
    writeLog ("sent " + (index > 0 ? "layout " + juce::String (index) + " " : juce::String ("custom ")) + job.label
              + " | " + juce::String ((int) job.messages.size()) + " messages on " + info.name
              + " | open " + juce::String (juce::roundToInt (opened - started)) + " ms"
              + ", send " + juce::String (juce::roundToInt (sent - opened)) + " ms"
              + ", close " + juce::String (juce::roundToInt (closed - sent)) + " ms");
    if (index > 0) lastApplied = index;
    setStatus ((index > 0 ? juce::String (index) + ": " : juce::String()) + job.label + " is on the keyboard ("
               + juce::String ((juce::Time::getMillisecondCounterHiRes() - started) / 1000.0, 2) + " s)");
}
