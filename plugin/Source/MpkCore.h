// MpkCore: the MPK249 SysEx protocol, without JUCE (so it can be tested on its own).
// Port of mpk2_rammap.py / mpk2_midi.py / mpk2_setlist.py from the Python editor.
#pragma once
#include <cstdint>
#include <string>
#include <vector>
#include <array>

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

// --- Pad scales ---------------------------------------------------------------
// Pads 1-16 of a bank go from bottom left to top right; bank A = pads 1-16 ... D = 49-64.
struct Scale { const char* name; std::vector<int> steps; };
const std::vector<Scale>& scales();
extern const char* const kNoteNames[12];
extern const char* const kPadColours[17];   // same order as the keyboard's colour codes 0x00-0x10

// MIDI notes for `count` pads: scale `scaleIndex` from root (0 = C) in `octave` (-1..8; as in the editor app, C4 = 60, so octave 2 starts at 36).
std::vector<int> scaleNotes (int root, int scaleIndex, int octave, int count);

// The same with the scale's steps given directly (e.g. Live's current scale).
std::vector<int> scaleNotes (int root, const std::vector<int>& steps, int octave, int count);

struct PadScale
{
    int root = 0, scale = 0, octave = 2;
    int bank = 0;                 // 0-3 = A-D, 4 = all banks (the scale goes on across A..D)
    bool colours = true;
    int rootColour = 1, scaleColour = 9, onColour = 0x10;   // red, blue, grey
    std::vector<int> steps;       // not empty: these steps instead of scales()[scale] (Live's scale)
    std::string stepsName;        // the name of those steps, e.g. "Dorian"
    int chordBank = -1;           // 0-3 = chord pads on bank A-D (see chordPadNotes), -1 = none
    int chordColour = 10;         // sevenths row colour (purple); triads use rootColour / scaleColour
};

// Chord pads: 16 notes that a Live rack turns into chords. Pads 1-7 = degrees I-VII of the
// scale as notes 96-107 (C7-B7, pitch class only), pad 8 = pad 1; pads 9-15 = the same degrees
// as notes 108-119 (C8-B8), pad 16 = pad 9. A rack chain with key zone 96-107, Pitch -48 and
// Chord +4 +7 makes triads; a chain with zone 108-119, Pitch -60 and Chord +4 +7 +11 makes
// sevenths. With the Chord device's "Use current scale" on, the added notes fall in the scale.
std::vector<int> chordPadNotes (int root, const std::vector<int>& steps);
constexpr int kTriadZoneLow = 96, kSeventhZoneLow = 108;

// SysEx cmd 0x31 messages that put the scale on the pads of the active preset (RAM, not saved):
// pad type = Note, the notes, and (optionally) off colours (root / other notes) and on colour.
std::vector<Bytes> padScaleMessages (const PadScale& p, uint8_t modelId = kMpk249);

// The 16 pads of one bank (0-3 = A-D) as they are in `dump`: type, channel, note and colours
// (RAM writes). Puts a bank back after a scale was written on it.
std::vector<Bytes> padBankMessages (const Bytes& dump, int bank);

// Pad bank roles (Pads tab), sent to the MPKReborn script: "MPK249ROLES\t0,1,2,3\t2,1,1,1".
enum BankRole { kRoleDrums, kRoleScale, kRoleChords, kRoleClips, kRolePlugin, kRolePreset, kRoleCount };
std::string rolesPacket (const int roles[4], const int octaves[4]);

// Pad colours the MPKReborn script uses in Live (Colours tab), sent with the roles:
// "MPK249COLOURS\tscale_root=1,scale_note=9,...". Value = keyboard colour code 0-16, or
// kClipColour (-1) = the clip's own colour (clip keys only).
constexpr int kClipColour = -1;
struct ColourKey { const char* key; const char* label; const char* group; int def; bool clipColour; };
const std::vector<ColourKey>& colourKeys();
std::vector<int> defaultColours();
std::string coloursPacket (const std::vector<int>& values);

// Folds RAM writes (0x31) of `extra` into the RAM writes of `base` that already cover
// the same addresses, so a layout and a pad scale arrive together. Writes not covered
// by `base` are appended.
std::vector<Bytes> mergeRamWrites (std::vector<Bytes> base, const std::vector<Bytes>& extra);

// --- Preset editing ----------------------------------------------------------
// The editable fields of each control in a dump, as in mpk2_preset.py.
enum class Control { Pad, Knob, Fader, Switch, Daw, Keys };   // Keys: the keyboard's own channel and octave
struct Option { int value; std::string label; };
struct Field
{
    std::string label;
    int offset;                    // inside the control's block
    int minValue, maxValue;        // used when options is empty
    std::vector<Option> options;   // a choice list (type, channel, note, colour...)
    std::vector<int> types;        // shown only for these control types (block byte 0); empty = always
};
int controlCount (Control);                          // 64 pads, 24 knobs/faders/switches, 5 DAW buttons
int controlOffset (Control, int index);              // dump offset of control `index` (0-based)
const std::vector<Field>& controlFields (Control);   // field 0 is the control type
bool fieldShown (const Field&, int type);
int fieldValue (const Bytes& dump, Control, int index, const Field&);
void setFieldValue (Bytes& dump, Control, int index, const Field&, int value);
std::string optionLabel (const Field&, int value);   // the option's label, or the number
// Knobs, faders, switches and DAW buttons whose settings differ from `reference` (e.g. "knob 3"):
// in Live the MPKReborn script expects the controls of the Ableton preset.
std::vector<std::string> changedControls (const Bytes& dump, const Bytes& reference);
std::string noteName (int note);                     // 60 -> "C4"
std::string octaveLabel (int note);                  // 48 -> "C3  (note 48, Live C2)": one way to name octaves in every tab
extern const char* const kDawNames[5];               // Enter, Left, Right, Up, Down (dump order)

// RAM writes for the keyboard's channel and octave (preset header, RAM 0x016-0x017).
// Not part of liveMessages(): measured by reading only, so they go as a separate message.
Bytes keysMessage (const Bytes& dump);

// RAM address of a dump byte (-1 if it has none) and the 0x31 message writing that one byte now.
int ramAddress (int dumpOffset);
Bytes ramWriteMessage (uint8_t modelId, int address, const Bytes& data);

// A dump whose end table (0x5FA-0x611) is all zeros gets the factory one: early editor
// versions wrote zeros there and the keyboard does not like it.
Bytes repairTail (const Bytes& dump);

// --- Reading the keyboard (SysEx 0x21 / 0x20, answers 0x31 / 0x30) -------------
constexpr int kRamSize = 0x600;                       // program RAM 0x000-0x5FF
Bytes readRequest (int address, int count = 64, uint8_t modelId = kMpk249);         // active preset's RAM
Bytes readGlobalRequest (int address, int count = 64, uint8_t modelId = kMpk249);   // global RAM: 0x0001 = active preset - 1
// Address and data of a read answer, or false.
bool parseReadAnswer (const Bytes& msg, int& address, Bytes& data);
// A full dump rebuilt from the active preset's RAM: name, controls and the preset-wide
// settings found in RAM come from `ram`; the rest from `templateDump`. `slot` (1-30) sets byte 7.
Bytes ramToDump (const Bytes& ram, const Bytes& templateDump, int slot);

// Program (1-128) of a Program Change message, or 0. channel 0 = any, else 1-16.
// --- arpeggiator (active preset's RAM; addresses from the MPK261 map, checked on an MPK249) ---
struct Arp
{
    int division = 4;            // 0-7: 1/4, 1/4T, 1/8, 1/8T, 1/16, 1/16T, 1/32, 1/32T
    int gate = 50;               // 0-99 %
    int swing = 50;              // 50-75 %
    int type = 0;                // 0-10: Up, Up Double, Down, Down Double, ... Chord (arpTypeNames)
    int range = 0;               // 0-3 octaves
    bool pattern = false;        // step pattern on
    int length = 16;             // 1-16 steps
    std::array<bool, 16> steps { { true, true, true, true, true, true, true, true,
                                   true, true, true, true, true, true, true, true } };
};
const std::vector<std::string>& arpDivisionNames();
const std::vector<std::string>& arpTypeNames();
Arp arpFromRam (const Bytes& ram);                   // ram = RAM image from 0x000 (at least 0x5B bytes)
std::vector<Bytes> arpMessages (const Arp&, uint8_t modelId = kMpk249);
// Keyboard tempo (RAM 0x008-0x009, 7 bits each, high first), 30-300 BPM.
Bytes tempoMessage (int bpm, uint8_t modelId = kMpk249);
// Global setting Clock source (global RAM 0x00C: 0 = Internal, 1 = External). Not saved.
Bytes clockSourceMessage (bool external, uint8_t modelId = kMpk249);

// --- parameter display (the Ableton script sends the parameter you turn) ---
// UDP packet "MPK249PARAM\t<name>\t<value text>\t<0-127>" -> false if it is not one.
bool parseParameterPacket (const std::string& packet, std::string& name, std::string& valueText, int& value127);
// 8 characters for the keyboard's screen: the name shortened to 5, then the value 0-127.
std::string parameterScreenText (const std::string& name, int value127);
// "MPK249SCALE\t<root 0-11>\t<steps a,b,c...>\t<name>": Live's current scale, from the Ableton script.
bool parseScalePacket (const std::string& packet, int& root, std::vector<int>& steps, std::string& name);
// "MPK249TEXT\t<text>" from the Ableton script (e.g. the preset just loaded).
bool parseTextPacket (const std::string& packet, std::string& text);
// "MPK249TRACK\t<id>\t<name>\t<own 0/1>\t<copy of id>": the track selected in Live. own = 1: the
// track has its own MPK249 Layouts. "copy of": the track was duplicated from that id.
struct SelectedTrack { std::string id, name, copyOf; bool own = false; };
bool parseTrackPacket (const std::string& packet, SelectedTrack& track);
// One track of the set: "MPK249TRACKLIST\t<index>\t<count>\t<id>\t<name>\t<own>".
bool parseTrackListPacket (const std::string& packet, int& index, int& count, SelectedTrack& track);
// Any name in 8 characters: kept if it fits, else words shortened ("A Model D Ford" -> "AMdlDFrd").
std::string screenText8 (const std::string& name);
// Writes 8 characters into the active preset's name (RAM 0x000): nothing is saved.
Bytes screenTextMessage (const std::string& text, uint8_t modelId = kMpk249);
// Pad colours from the Ableton script (clip colours): UDP packet
// "MPK249PADS\t<first pad 0-63>\t<off colours a,b,c...>\t<on colours a,b,c...>", colours 0-16.
// Colours "x,x,..." (all of them) = forget those pads: they come back to the layout's colours.
constexpr uint8_t kForgetPadColour = 255;
// The two lists have the same length and stay inside pads 0-63.
bool parsePadColoursPacket (const std::string& packet, int& first, Bytes& off, Bytes& on);
// RAM writes for those pads: "off" colours at 0x57C + n, "on" colours at 0x5BC + n.
std::vector<Bytes> padColourMessages (int first, const Bytes& off, const Bytes& on, uint8_t modelId = kMpk249);

// The 16 knobs A/B of the device focused in Live, from the Ableton script (Knobs tab and overlay):
// "MPK249KNOBS\t<seq>\t<device>\t<page 1-n, 0 = no map>\t<pages>\t<page A name>\t<page B name>
//  \t<touched slot 0-15, -1 = none>\t<16 x name\x1fvalue text\x1f0-127>". seq goes up when the page or
// the device changes or a knob is turned.
struct KnobCell { std::string name, text; int value = 0; };
struct KnobsState
{
    int seq = 0, page = 0, pages = 0, touched = -1;
    std::string device, pageA, pageB;
    std::array<KnobCell, 16> cells {};
};
bool parseKnobsPacket (const std::string& packet, KnobsState& state);
// "MPK249PAGES\t<device>\t<name 1>\x1f<name 2>...": the pages of the device's map.
bool parsePagesPacket (const std::string& packet, std::string& device, std::vector<std::string>& names);

int programChange (const uint8_t* msg, size_t size, int channel = 0);

// What a knob, fader, switch or DAW button does in Ableton Live with the MPKReborn script,
// found from the MIDI message it sends (type, channel, CC), so a control given another
// control's CC takes over that job. Empty label: the script does nothing with it.
struct LiveRole { std::string label, text; };   // label: a few letters for the drawing
LiveRole liveRole (const Bytes& dump, Control, int index);
} // namespace mpk
