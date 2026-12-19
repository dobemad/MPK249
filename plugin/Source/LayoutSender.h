// Sends layouts to the keyboard on a background thread, one at a time.
// The keyboard's 4th output port is opened only while sending and closed right after:
// on Windows a MIDI port can be used by one program at a time, so the plugin must not
// keep it from the editor app or from other instances of itself.
#pragma once
#include <juce_audio_devices/juce_audio_devices.h>
#include "MpkCore.h"

class LayoutSender : private juce::Thread
{
public:
    // quiet: no log, no status. key: a pending job with the same key is replaced (only the
    // newest arp, tempo, pad colours... is sent); jobs with other keys wait their turn.
    struct Job
    {
        Job() = default;
        Job (juce::String l, std::vector<mpk::Bytes> m) : label (std::move (l)), messages (std::move (m)) {}
        juce::String label;
        std::vector<mpk::Bytes> messages;
        bool quiet = false;
        juce::String key;
    };
    using Provider = std::function<bool (int index, Job& job)>;   // builds the job for layout `index`

    explicit LayoutSender (Provider provider);
    ~LayoutSender() override;

    // Ask for layout `index` (1-based). If a send is running, only the last request is kept.
    // reason: why ("Send now", "Layout parameter"...), written in the log with the track name.
    // Without force, a layout identical to the last one sent (by any instance) and still on the
    // keyboard is not sent again: rewriting the RAM while a key is held leaves notes stuck.
    void request (int index, const juce::String& reason = {}, bool force = false);
    // Send any other messages (e.g. a pad scale) the same way, after the pending layout.
    void requestMessages (Job job);
    // Text for the keyboard's screen (parameter display): lowest priority, only the last kept.
    void requestDisplay (Job job);
    // Read a stored preset from the keyboard: select `slot` (1-30), read its RAM, and call
    // `done` on the message thread with the RAM image (empty on error) and a message.
    // nameOnly: read just the 8-character name, then put the previous preset back.
    // This opens the keyboard's 4th input AND output together for about a second.
    struct Read { int slot = 1; bool nameOnly = false; std::function<void (mpk::Bytes ram, juce::String error)> done; };
    void requestRead (Read read);
    void setPortName (const juce::String& name);   // empty = find the keyboard by itself
    juce::String getPortName() const;

    juce::String getStatus() const;
    // Pad colours set from outside a layout (the Ableton script's clip grid on bank D). They
    // are written again after every layout or scale, which would otherwise overwrite them.
    static void rememberPadColours (int first, const mpk::Bytes& off, const mpk::Bytes& on);
    static void forgetPadColours();
    static void forgetPadColours (int first, int count);
    // One line in <user app data>/MPK249 Layouts/log.txt.
    static void writeLog (const juce::String& line);
    int getLastApplied() const noexcept { return lastApplied.load(); }

    // The keyboard's SysEx output: the saved name if present, else the best MPK2 port 4.
    static juce::MidiDeviceInfo findPort (const juce::String& preferred);

private:
    void run() override;
    void setStatus (const juce::String& s);
    bool sendJob (const Job& job, int index, const juce::String& reason = {});
    void readJob (const Read& read);
    juce::String readViaBridge (const Read& read, mpk::Bytes& ram);   // in Live, through MPKReborn_Port4
    void sendPadOverlay();

    Provider provider;
    std::atomic<int> pending { 0 }, lastApplied { 0 };
    std::atomic<bool> pendingForce { false };
    juce::WaitableEvent wake;
    mutable juce::CriticalSection lock;
    juce::String portName, status { "Ready" }, pendingReason;
    std::vector<Job> pendingCustom;
    std::unique_ptr<Job> pendingDisplay;
    std::unique_ptr<Read> pendingRead;
};
