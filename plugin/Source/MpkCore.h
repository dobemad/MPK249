// MpkCore: the MPK249 SysEx protocol, without JUCE (so it can be tested on its own).
// Port of mpk2_rammap.py / mpk2_midi.py / mpk2_setlist.py from the Python editor.
#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace mpk
{
using Bytes = std::vector<uint8_t>;

constexpr uint8_t kAkaiId = 0x47;
constexpr uint8_t kMpk249 = 0x24;
constexpr size_t kDumpSize = 1555;
constexpr int kNameDump = 0x08, kNameLen = 8;

// True when data is a single-preset dump (F0 47 00 mm 10 ... F7, more than 500 bytes).
bool isPresetDump (const Bytes& data);

// 8-character name shown on the keyboard screen, read from / written into a dump copy.
std::string presetName (const Bytes& dump);
Bytes withDisplayName (const Bytes& dump, const std::string& text);

// SysEx cmd 0x30 at global 0x0001: make stored preset `number` (1-30) the active one.
Bytes selectPresetMessage (int number, uint8_t modelId = kMpk249);

// SysEx cmd 0x31 messages that write a dump into the active preset's RAM
// (instant, nothing saved). Same bytes as mpk2_rammap.live_messages().
std::vector<Bytes> liveMessages (const Bytes& dump, int chunk = 64);

// How sure we are that a MIDI port name is an MPK2 keyboard's 4th (SysEx) port; 0 = not it.
// Windows "MIDIOUT4 (MPK249)", macOS "MPK249 Remote", Linux "MPK249 MIDI 4".
int port4Score (const std::string& name);

// Program (1-128) of a Program Change message, or 0. channel 0 = any, else 1-16.
int programChange (const uint8_t* msg, size_t size, int channel = 0);
} // namespace mpk
