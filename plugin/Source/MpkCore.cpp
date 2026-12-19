#include "MpkCore.h"
#include <algorithm>
#include <cctype>
#include <map>
#include <regex>

namespace mpk
{
namespace
{
// Same numbers as mpk2_preset.py / mpk2_rammap.py (measured on an MPK249, Dec 2026).
constexpr int PAD_OFFSET = 0x3D, PAD_SIZE = 11;
constexpr int KNOB_OFFSET = 0x2FD, KNOB_SIZE = 9;
constexpr int FADER_OFFSET = 0x3D5, FADER_SIZE = 6;
constexpr int SWITCH_OFFSET = 0x465, DAW_OFFSET = 0x59D, CONTROL_SIZE = 13;

struct Group { int dumpOffset, size, count; std::vector<int> fields; };

const std::vector<Group>& groups()
{
    static const std::vector<Group> g {
        { PAD_OFFSET, PAD_SIZE, 64, { 0x33C, 0x37C, 0x3BC, 0x53C, 0x3FC, 0x43C, 0x47C, 0x4BC, 0x4FC, 0x57C, 0x5BC } },
        { KNOB_OFFSET, KNOB_SIZE, 24, { 0x264, 0x27C, 0x294, 0x2AC, 0x2C4, 0x324, 0x2DC, 0x2F4, 0x30C } },
        { FADER_OFFSET, FADER_SIZE, 24, { 0x1D4, 0x1EC, 0x204, 0x21C, 0x234, 0x24C } },
        { SWITCH_OFFSET, CONTROL_SIZE, 24, { 0x09C, 0x0B4, 0x0CC, 0x0E4, 0x0FC, 0x114, 0x12C, 0x15C, 0x144,
                                             0x174, 0x18C, 0x1A4, 0x1BC } },
        { DAW_OFFSET, CONTROL_SIZE, 5, { 0x05B, 0x060, 0x065, 0x06A, 0x06F, 0x074, 0x079, 0x083, 0x07E,
                                         0x088, 0x08D, 0x092, 0x097 } },
    };
    return g;
}

// RAM address -> dump offset, sorted by address.
const std::map<int, int>& ramMap()
{
    static const std::map<int, int> m = [] {
        std::map<int, int> r;
        for (int i = 0; i < kNameLen; ++i)
            r[i] = kNameDump + i;
        for (const auto& g : groups())
            for (size_t f = 0; f < g.fields.size(); ++f)
                for (int i = 0; i < g.count; ++i)
                    r[g.fields[f] + i] = g.dumpOffset + i * g.size + (int) f;
        return r;
    }();
    return m;
}

std::string upper (std::string s)
{
    std::transform (s.begin(), s.end(), s.begin(), [] (unsigned char c) { return (char) std::toupper (c); });
    return s;
}
} // namespace

bool isPresetDump (const Bytes& d)
{
    return d.size() > 500 && d.front() == 0xF0 && d.back() == 0xF7 && d[1] == kAkaiId
        && (d[3] == 0x23 || d[3] == 0x24 || d[3] == 0x25) && d[4] == 0x10;
}

std::string presetName (const Bytes& dump)
{
    if (dump.size() < (size_t) (kNameDump + kNameLen)) return {};
    std::string s (dump.begin() + kNameDump, dump.begin() + kNameDump + kNameLen);
    while (! s.empty() && (s.back() == ' ' || s.back() == '\0')) s.pop_back();
    return s;
}

Bytes withDisplayName (const Bytes& dump, const std::string& text)
{
    Bytes d = dump;
    for (int i = 0; i < kNameLen; ++i)
    {
        char c = i < (int) text.size() ? text[(size_t) i] : ' ';
        if ((unsigned char) c < 0x20 || (unsigned char) c > 0x7E) c = ' ';
        d[(size_t) (kNameDump + i)] = (uint8_t) c;
    }
    return d;
}

Bytes selectPresetMessage (int number, uint8_t modelId)
{
    number = std::clamp (number, 1, 30);
    return { 0xF0, kAkaiId, 0x00, modelId, 0x30, 0x00, 0x04, 0x01, 0x00, 0x01, (uint8_t) (number - 1), 0xF7 };
}

std::vector<Bytes> liveMessages (const Bytes& dump, int chunk)
{
    std::vector<Bytes> msgs;
    if (! isPresetDump (dump) || dump.size() < kDumpSize) return msgs;
    const auto& m = ramMap();
    auto it = m.begin();
    while (it != m.end())
    {
        const int start = it->first;
        Bytes data;
        while (it != m.end() && it->first == start + (int) data.size() && (int) data.size() < chunk)
        {
            data.push_back (dump[(size_t) it->second]);
            ++it;
        }
        const int n = (int) data.size();
        Bytes msg { 0xF0, kAkaiId, 0x00, dump[3], 0x31, (uint8_t) (((n + 3) >> 7) & 0x7F), (uint8_t) ((n + 3) & 0x7F),
                    (uint8_t) n, (uint8_t) ((start >> 7) & 0x7F), (uint8_t) (start & 0x7F) };
        msg.insert (msg.end(), data.begin(), data.end());
        msg.push_back (0xF7);
        msgs.push_back (std::move (msg));
    }
    return msgs;
}

int port4Score (const std::string& name)
{
    std::string up = upper (name), compact;
    for (char c : up) if (c != ' ') compact += c;
    if (compact.find ("MPK249") == std::string::npos && compact.find ("MPK261") == std::string::npos
        && compact.find ("MPK225") == std::string::npos)
        return 0;
    static const std::regex win ("MIDI(IN|OUT)4\\b"), mac ("\\bREMOTE\\b"), alsa ("\\b(MIDI|PORT)\\s*4\\b"), d ("\\bPORT\\s*D\\b");
    if (std::regex_search (up, win) || std::regex_search (up, mac)) return 3;
    if (std::regex_search (up, alsa)) return 2;
    if (std::regex_search (up, d)) return 1;
    return 0;
}

const std::vector<Scale>& scales()
{
    static const std::vector<Scale> s {
        { "Major", { 0, 2, 4, 5, 7, 9, 11 } },
        { "Natural minor", { 0, 2, 3, 5, 7, 8, 10 } },
        { "Harmonic minor", { 0, 2, 3, 5, 7, 8, 11 } },
        { "Melodic minor", { 0, 2, 3, 5, 7, 9, 11 } },
        { "Dorian", { 0, 2, 3, 5, 7, 9, 10 } },
        { "Phrygian", { 0, 1, 3, 5, 7, 8, 10 } },
        { "Lydian", { 0, 2, 4, 6, 7, 9, 11 } },
        { "Mixolydian", { 0, 2, 4, 5, 7, 9, 10 } },
        { "Locrian", { 0, 1, 3, 5, 6, 8, 10 } },
        { "Major pentatonic", { 0, 2, 4, 7, 9 } },
        { "Minor pentatonic", { 0, 3, 5, 7, 10 } },
        { "Blues", { 0, 3, 5, 6, 7, 10 } },
        { "Chromatic", { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11 } },
    };
    return s;
}

const char* const kNoteNames[12] = { "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B" };
const char* const kPadColours[17] = { "Off", "Red", "Orange", "Amber", "Yellow", "Green", "Green-blue", "Aqua", "Light blue",
                                      "Blue", "Purple", "Pink", "Hot pink", "Pastel purple", "Pastel green", "Pastel pink", "Grey" };

std::vector<int> scaleNotes (int root, int scaleIndex, int octave, int count)
{
    return scaleNotes (root, scales()[(size_t) std::clamp (scaleIndex, 0, (int) scales().size() - 1)].steps, octave, count);
}

std::vector<int> scaleNotes (int root, const std::vector<int>& stepsIn, int octave, int count)
{
    const std::vector<int> steps = stepsIn.empty() ? std::vector<int> { 0 } : stepsIn;
    const int base = 12 * (octave + 1) + std::clamp (root, 0, 11);
    std::vector<int> notes;
    for (int i = 0; i < count; ++i)
    {
        const int n = base + 12 * (i / (int) steps.size()) + steps[(size_t) i % steps.size()];
        notes.push_back (std::clamp (n, 0, 127));
    }
    return notes;
}

static Bytes ramWrite (uint8_t model, int addr, const Bytes& data)
{
    const int n = (int) data.size();
    Bytes m { 0xF0, kAkaiId, 0x00, model, 0x31, (uint8_t) (((n + 3) >> 7) & 0x7F), (uint8_t) ((n + 3) & 0x7F), (uint8_t) n,
              (uint8_t) ((addr >> 7) & 0x7F), (uint8_t) (addr & 0x7F) };
    m.insert (m.end(), data.begin(), data.end());
    m.push_back (0xF7);
    return m;
}

Bytes ramWriteMessage (uint8_t model, int addr, const Bytes& data) { return ramWrite (model, addr, data); }

Bytes keysMessage (const Bytes& dump)
{
    if (dump.size() < kDumpSize) return {};
    return ramWrite (dump[3], 0x016, { dump[0x1D], dump[0x1E] });
}

std::vector<int> chordPadNotes (int root, const std::vector<int>& stepsIn)
{
    const std::vector<int> steps = stepsIn.empty() ? std::vector<int> { 0 } : stepsIn;
    std::vector<int> notes;
    for (int zone : { kTriadZoneLow, kSeventhZoneLow })
    {
        for (int i = 0; i < 7; ++i)
            notes.push_back (zone + (std::clamp (root, 0, 11) + steps[(size_t) i % steps.size()]) % 12);
        notes.push_back (notes[notes.size() - 7]);
    }
    return notes;
}

std::vector<Bytes> padScaleMessages (const PadScale& p, uint8_t model)
{
    // Pad fields in RAM, one array of 64 per field (see mpk2_rammap.py).
    constexpr int TYPE = 0x33C, NOTE = 0x3BC, OFF_COLOUR = 0x57C, ON_COLOUR = 0x5BC;
    const bool all = p.bank >= 4;
    const int first = all ? 0 : 16 * std::clamp (p.bank, 0, 3), count = all ? 64 : 16;
    const auto notes = p.steps.empty() ? scaleNotes (p.root, p.scale, p.octave, count)
                                       : scaleNotes (p.root, p.steps, p.octave, count);
    Bytes type ((size_t) count, 0), note, off, on ((size_t) count, (uint8_t) std::clamp (p.onColour, 0, 16));
    for (int i = 0; i < count; ++i)
    {
        note.push_back ((uint8_t) notes[(size_t) i]);
        const bool isRoot = (notes[(size_t) i] - std::clamp (p.root, 0, 11)) % 12 == 0;
        off.push_back ((uint8_t) std::clamp (isRoot ? p.rootColour : p.scaleColour, 0, 16));
    }
    std::vector<Bytes> msgs { ramWrite (model, TYPE + first, type), ramWrite (model, NOTE + first, note) };
    if (p.colours)
    {
        msgs.push_back (ramWrite (model, OFF_COLOUR + first, off));
        msgs.push_back (ramWrite (model, ON_COLOUR + first, on));
    }
    if (p.chordBank >= 0 && p.chordBank <= 3 && (all ? false : p.chordBank != p.bank))
    {
        const int cfirst = 16 * p.chordBank;
        const auto& steps = p.steps.empty() ? scales()[(size_t) std::clamp (p.scale, 0, (int) scales().size() - 1)].steps : p.steps;
        const auto cnotes = chordPadNotes (p.root, steps);
        Bytes ctype (16, 0), cnote, coff, con (16, (uint8_t) std::clamp (p.onColour, 0, 16));
        for (int i = 0; i < 16; ++i)
        {
            cnote.push_back ((uint8_t) cnotes[(size_t) i]);
            const bool isRoot = i % 8 == 0 || i % 8 == 7;
            coff.push_back ((uint8_t) std::clamp (isRoot ? p.rootColour : (i < 8 ? p.scaleColour : p.chordColour), 0, 16));
        }
        msgs.push_back (ramWrite (model, TYPE + cfirst, ctype));
        msgs.push_back (ramWrite (model, NOTE + cfirst, cnote));
        if (p.colours)
        {
            msgs.push_back (ramWrite (model, OFF_COLOUR + cfirst, coff));
            msgs.push_back (ramWrite (model, ON_COLOUR + cfirst, con));
        }
    }
    return msgs;
}

std::vector<Bytes> padBankMessages (const Bytes& dump, int bank)
{
    // RAM arrays of 64 (one byte per pad): type, channel, note, off colour, on colour.
    constexpr int fields[] = { 0x33C, 0x37C, 0x3BC, 0x57C, 0x5BC };
    std::vector<Bytes> msgs;
    if (dump.size() < 8) return msgs;
    const int first = 16 * std::clamp (bank, 0, 3);
    const auto& m = ramMap();
    for (int field : fields)
    {
        Bytes data;
        for (int i = 0; i < 16; ++i)
        {
            const auto it = m.find (field + first + i);
            if (it == m.end() || (size_t) it->second >= dump.size()) return {};
            data.push_back ((uint8_t) (dump[(size_t) it->second] & 0x7F));
        }
        msgs.push_back (ramWrite (dump[3], field + first, data));
    }
    return msgs;
}

std::string rolesPacket (const int roles[4], const int octaves[4])
{
    std::string text = "MPK249ROLES\t";
    for (int b = 0; b < 4; ++b) text += (b ? "," : "") + std::to_string (std::clamp (roles[b], 0, kRoleCount - 1));
    text += "\t";
    for (int b = 0; b < 4; ++b) text += (b ? "," : "") + std::to_string (std::clamp (octaves[b], -1, 8));
    return text;
}

const std::vector<ColourKey>& colourKeys()
{
    // Same defaults as the colours the script used before (MPKReborn.py).
    static const std::vector<ColourKey> k = {
        { "scale_root", "Root notes", "Scale", 1, false },
        { "scale_note", "Other notes", "Scale", 9, false },
        { "scale_hit", "Pad hit", "Scale", 16, false },
        { "chord_root", "Root chord", "Chords", 1, false },
        { "chord_triad", "Triads", "Chords", 9, false },
        { "chord_seventh", "Sevenths", "Chords", 10, false },
        { "chord_hit", "Pad hit", "Chords", 16, false },
        { "drum_kick", "Kick", "Drums", 1, false },
        { "drum_snare", "Snare / rim", "Drums", 2, false },
        { "drum_clap", "Clap / snap", "Drums", 3, false },
        { "drum_hat_closed", "Closed hat", "Drums", 4, false },
        { "drum_hat_open", "Open hat", "Drums", 7, false },
        { "drum_cymbal", "Crash / ride", "Drums", 9, false },
        { "drum_tom", "Toms", "Drums", 5, false },
        { "drum_perc", "Perc", "Drums", 8, false },
        { "drum_bell", "Cowbell / bell", "Drums", 11, false },
        { "drum_shaker", "Shaker / maraca", "Drums", 14, false },
        { "drum_hand", "Conga / bongo", "Drums", 6, false },
        { "drum_tamb", "Tambourine", "Drums", 12, false },
        { "drum_wood", "Clave / block", "Drums", 13, false },
        { "drum_other", "Other (fx...)", "Drums", 10, false },
        { "drum_empty", "Empty pad", "Drums", 0, false },
        { "drum_hit", "Pad hit", "Drums", 16, false },
        { "clip_stopped", "Stopped clip", "Clips", kClipColour, true },
        { "clip_playing", "Playing", "Clips", 5, true },
        { "clip_recording", "Recording", "Clips", 1, true },
        { "clip_empty", "Empty slot", "Clips", 0, false },
        { "clip_hit", "Pad hit", "Clips", kClipColour, true },
    };
    return k;
}

std::vector<int> defaultColours()
{
    std::vector<int> v;
    for (const auto& k : colourKeys()) v.push_back (k.def);
    return v;
}

std::string coloursPacket (const std::vector<int>& values)
{
    std::string text = "MPK249COLOURS\t";
    const auto& keys = colourKeys();
    for (size_t i = 0; i < keys.size(); ++i)
    {
        int v = i < values.size() ? values[i] : keys[i].def;
        v = std::clamp (v, keys[i].clipColour ? kClipColour : 0, 16);
        text += (i ? "," : "") + std::string (keys[i].key) + "=" + std::to_string (v);
    }
    return text;
}

// --- Preset editing ----------------------------------------------------------
const char* const kDawNames[5] = { "Enter", "Left", "Right", "Up", "Down" };

std::string noteName (int note)
{
    note = std::clamp (note, 0, 127);
    return std::string (kNoteNames[note % 12]) + std::to_string (note / 12 - 1);
}

std::string octaveLabel (int note)
{
    note = std::clamp (note, 0, 127);
    return noteName (note) + "  (note " + std::to_string (note) + ", Live " + kNoteNames[note % 12]
           + std::to_string (note / 12 - 2) + ")";
}

namespace
{
std::vector<Option> opts (std::initializer_list<const char*> labels)
{
    std::vector<Option> o;
    int v = 0;
    for (auto* l : labels) o.push_back ({ v++, l });
    return o;
}

const std::vector<Option>& channelOptions()
{
    static const std::vector<Option> o = [] {
        std::vector<Option> r { { 0, "Common" } };
        for (int i = 1; i <= 16; ++i) r.push_back ({ i, "USB A " + std::to_string (i) });
        for (int i = 1; i <= 16; ++i) r.push_back ({ 0x10 + i, "USB B " + std::to_string (i) });
        return r;
    }();
    return o;
}

const std::vector<Option>& noteOptions()
{
    static const std::vector<Option> o = [] {
        std::vector<Option> r;
        for (int n = 0; n < 128; ++n) r.push_back ({ n, noteName (n) + " (" + std::to_string (n) + ")" });
        return r;
    }();
    return o;
}

const std::vector<Option>& colourOptions()
{
    static const std::vector<Option> o = [] {
        std::vector<Option> r;
        for (int i = 0; i < 17; ++i) r.push_back ({ i, kPadColours[i] });
        return r;
    }();
    return o;
}

const std::vector<Option>& keyOptions()
{
    static const std::vector<Option> o = [] {
        const char* names[] = { "1","2","3","4","5","6","7","8","9","0","A","B","C","D","E","F","G","H","I","J","K","L","M",
                                "N","O","P","Q","R","S","T","U","V","W","X","Y","Z","F1","F2","F3","F4","F5","F6","F7","F8",
                                "F9","F10","F11","F12","Backspace","Return","Up","Down","Left","Right","Tab",",",".","/","[",
                                "]","\\","'",";","-","=","Esc","Insert","Home","Page Up","Delete","End","Page Down","Num 1",
                                "Num 2","Num 3","Num 4","Num 5","Num 6","Num 7","Num 8","Num 9","Num 0","(","Space" };
        std::vector<Option> r;
        int v = 0;
        for (auto* n : names) r.push_back ({ v++, n });
        return r;
    }();
    return o;
}

const std::vector<Option>& offOn() { static const auto o = opts ({ "Off", "On" }); return o; }
} // namespace

int controlCount (Control c)
{
    switch (c) { case Control::Pad: return 64; case Control::Daw: return 5; case Control::Keys: return 1; default: return 24; }
}

int controlOffset (Control c, int index)
{
    switch (c)
    {
        case Control::Pad:    return PAD_OFFSET + index * PAD_SIZE;
        case Control::Knob:   return KNOB_OFFSET + index * KNOB_SIZE;
        case Control::Fader:  return FADER_OFFSET + index * FADER_SIZE;
        case Control::Switch: return SWITCH_OFFSET + index * CONTROL_SIZE;
        case Control::Daw:    return DAW_OFFSET + index * CONTROL_SIZE;
        case Control::Keys:   return 0;
    }
    return 0;
}

const std::vector<Field>& controlFields (Control c)
{
    static const std::vector<Field> pad {
        { "Type", 0, 0, 2, opts ({ "Note", "Program Change", "Program Bank" }), {} },
        { "Channel", 1, 0, 0, channelOptions(), {} },
        { "Note", 2, 0, 0, noteOptions(), { 0 } },
        { "Program", 6, 0, 127, {}, { 1 } },   // Program Change and Program Bank share byte 6
        { "Program", 6, 0, 127, {}, { 2 } },
        { "Bank MSB", 7, 0, 127, {}, { 2 } },
        { "Bank LSB", 8, 0, 127, {}, { 2 } },
        { "Mode", 4, 0, 1, opts ({ "Momentary", "Toggle" }), {} },
        { "Aftertouch", 5, 0, 2, opts ({ "Off", "Channel", "Poly" }), {} },
        { "Colour off", 9, 0, 0, colourOptions(), {} },
        { "Colour on", 10, 0, 0, colourOptions(), {} },
        { "MIDI to DIN", 3, 0, 1, offOn(), {} },
    };
    static const std::vector<Field> knob {
        { "Type", 0, 0, 3, opts ({ "MIDI CC", "Aftertouch", "Inc/Dec 1", "Inc/Dec 2" }), {} },
        { "Channel", 1, 0, 0, channelOptions(), {} },
        { "CC", 2, 0, 127, {}, { 0, 3 } },
        { "Min", 3, 0, 127, {}, { 0, 1 } },
        { "Max", 4, 0, 127, {}, { 0, 1 } },
        { "MSB", 6, 0, 127, {}, { 2 } },
        { "LSB", 7, 0, 127, {}, { 2 } },
        { "MIDI to DIN", 5, 0, 1, offOn(), {} },
    };
    static const std::vector<Field> fader {
        { "Type", 0, 0, 1, opts ({ "MIDI CC", "Aftertouch" }), {} },
        { "Channel", 1, 0, 0, channelOptions(), {} },
        { "CC", 2, 0, 127, {}, { 0 } },
        { "Min", 3, 0, 127, {}, {} },
        { "Max", 4, 0, 127, {}, {} },
        { "MIDI to DIN", 5, 0, 1, offOn(), {} },
    };
    static const std::vector<Field> sw {
        { "Type", 0, 0, 4, opts ({ "CC", "Note", "Program Change", "Program Bank", "Keystroke" }), {} },
        { "Channel", 1, 0, 0, channelOptions(), { 0, 1, 2, 3 } },
        { "CC", 2, 0, 127, {}, { 0 } },
        { "Invert", 5, 0, 1, offOn(), { 0 } },
        { "Note", 8, 0, 0, noteOptions(), { 1 } },
        { "Velocity", 9, 0, 127, {}, { 1 } },
        { "Program", 4, 0, 127, {}, { 2 } },   // Program Change and Program Bank share byte 4
        { "Program", 4, 0, 127, {}, { 3 } },
        { "Bank MSB", 5, 0, 127, {}, { 3 } },
        { "Bank LSB", 6, 0, 127, {}, { 3 } },
        { "Key", 11, 0, 0, keyOptions(), { 4 } },
        { "Modifier", 12, 0, 14, opts ({ "None", "Control", "Shift", "Alt", "Option", "Control-Shift", "Control-Alt",
                                         "Control-Option", "Shift-Alt", "Shift-Option", "Alt-Option", "Control-Shift-Alt",
                                         "Control-Option-Alt", "Control-Shift-Option", "Control-Shift-Alt-Option" }), { 4 } },
        { "Mode", 3, 0, 1, opts ({ "Momentary", "Toggle" }), { 0, 1, 2, 3 } },
        { "MIDI to DIN", 7, 0, 1, offOn(), { 0, 1, 2, 3 } },
    };
    static const std::vector<Field> keys {
        { "Channel", 0x1D, 0, 0, channelOptions(), {} },
        { "Octave", 0x1E, 0, 0, { { 0, "-4" }, { 1, "-3" }, { 2, "-2" }, { 3, "-1" }, { 4, "0" }, { 5, "+1" }, { 6, "+2" }, { 7, "+3" }, { 8, "+4" } }, {} },
    };
    switch (c)
    {
        case Control::Keys:  return keys;
        case Control::Pad:   return pad;
        case Control::Knob:  return knob;
        case Control::Fader: return fader;
        default:             return sw;
    }
}

bool fieldShown (const Field& f, int type)
{
    return f.types.empty() || std::find (f.types.begin(), f.types.end(), type) != f.types.end();
}

int fieldValue (const Bytes& dump, Control c, int index, const Field& f)
{
    const size_t at = (size_t) (controlOffset (c, index) + f.offset);
    return at < dump.size() ? dump[at] : 0;
}

LiveRole liveRole (const Bytes& dump, Control c, int index)
{
    if (dump.size() < kDumpSize || c == Control::Pad || c == Control::Keys) return {};
    const auto& f = controlFields (c);
    const int type = fieldValue (dump, c, index, f[0]);
    int channelField = -1, cc = -1;
    for (const auto& field : f)
    {
        if (! fieldShown (field, type)) continue;
        if (field.label == "Channel") channelField = fieldValue (dump, c, index, field);
        if (field.label == "CC") cc = fieldValue (dump, c, index, field);
    }
    if (cc < 0 || channelField < 0 || channelField > 16) return {};   // not a CC on USB A (or Common)
    const int ch = channelField == 0 ? 0 : channelField - 1;            // MIDI channel 0-15 (Common = 1)
    const auto n = [] (int i) { return std::to_string (i); };
    if (c == Control::Knob && cc >= 22 && cc <= 29)
    {
        const int k = cc - 22;
        if (ch == 0) return { "Dev " + n (k + 1), "Parameter " + n (k + 1) + " of the selected device (a rack: macro " + n (k + 1) + ")." };
        if (ch == 1) return { "Mac " + n (k + 9), "Macro " + n (k + 9) + " of the selected rack (other devices: parameter " + n (k + 9) + ")." };
        if (ch == 2)
        {
            static const LiveRole roles[8] = {
                { "Pan", "Pan of the selected track." },
                { "Send A", "Send A of the selected track." },
                { "Send B", "Send B of the selected track." },
                { "Groove", "Groove amount of the Live set." },
                { "Root", "Root note of Live's scale (the pads and the Scale devices follow it)." },
                { "Scale", "Kind of Live's scale: Major, Minor, Dorian..." },
                { "Pads", "On a track with a Drum Rack: pages of 16 drum pads. Elsewhere: moves the clip grid by 4 scenes (when a pad bank shows clips)." },
                { "Preset", "Presets of the selected track's instrument: turn to read the names, stop to load." } };
            return roles[k];
        }
    }
    if (c == Control::Fader && cc >= 12 && cc <= 19 && ch <= 2)
    {
        const int t = cc - 11;
        if (ch == 0) return { "Vol " + n (t), "Volume of track " + n (t) + "." };
        if (ch == 1) return { "SndA " + n (t), "Send A of track " + n (t) + "." };
        return { "SndB " + n (t), "Send B of track " + n (t) + "." };
    }
    if (c == Control::Switch && type == 0)
    {
        if (cc >= 32 && cc <= 39 && ch == 1) return { "Trk " + n (cc - 31), "Selects track " + n (cc - 31) + "; press again: record arm on / off." };
        if (cc >= 32 && cc <= 39 && ch == 2) return { "Mute " + n (cc - 31), "Mute of track " + n (cc - 31) + "." };
        if (ch == 3)
            switch (cc)
            {
                case 32: return { "Undo", "Undo." };
                case 33: return { "Quant", "Quantizes the selected clip." };
                case 34: return { "Dupl", "Duplicates the loop of the selected clip." };
                case 35: return { "New", "New scene with the clips that are playing; the selected track's slot stays empty for a new take." };
                case 36: return { "Scale", "Live's Scale mode on / off (and the keys' Scale device)." };
                case 37: return { "Length", "Length of the next recording: 1, 2, 4, 8, 16 bars or free." };
                case 112: return { "Prev", "Previous preset of the instrument (a rack with variations: previous variation)." };
                case 113: return { "Next", "Next preset of the instrument (a rack with variations: next variation)." };
                default: break;
            }
    }
    if (c == Control::Daw && type == 0 && ch == 0)
        switch (cc)
        {
            case 90: return { "Enter", "Records like REC; while browsing (knob C8, or an empty track) loads the selected item." };
            case 119: return { "Rec", "Records a clip of the chosen length in the first free slot of the selected track." };
            case 20: return { "Left", "Previous track; while browsing: back (or cancel)." };
            case 21: return { "Right", "Next track; while browsing: open the folder." };
            case 88: return { "Up", "Previous scene; while browsing: previous item." };
            case 89: return { "Down", "Next scene; while browsing: next item." };
            default: break;
        }
    return {};
}

std::vector<std::string> changedControls (const Bytes& dump, const Bytes& reference)
{
    std::vector<std::string> changed;
    const std::pair<Control, const char*> kinds[] = { { Control::Knob, "knob" }, { Control::Fader, "fader" },
                                                      { Control::Switch, "switch" }, { Control::Daw, "DAW button" } };
    for (const auto& [c, word] : kinds)
        for (int i = 0; i < controlCount (c); ++i)
            for (const auto& f : controlFields (c))
                if (fieldValue (dump, c, i, f) != fieldValue (reference, c, i, f))
                {
                    changed.push_back (std::string (word) + " " + std::to_string (i + 1));
                    break;
                }
    return changed;
}

void setFieldValue (Bytes& dump, Control c, int index, const Field& f, int value)
{
    const size_t at = (size_t) (controlOffset (c, index) + f.offset);
    if (at < dump.size()) dump[at] = (uint8_t) std::clamp (value, 0, 127);
}

std::string optionLabel (const Field& f, int value)
{
    for (const auto& o : f.options) if (o.value == value) return o.label;
    return std::to_string (value);
}

int ramAddress (int dumpOffset)
{
    static const std::map<int, int> reverse = [] {
        std::map<int, int> r;
        for (const auto& [ram, dump] : ramMap()) r[dump] = ram;
        r[0x1D] = 0x016;   // keyboard channel and octave (read from RAM; writing them is new)
        r[0x1E] = 0x017;
        r[0x14] = 0x00D;   // arpeggiator time division (the red band under the switches)
        return r;
    }();
    const auto it = reverse.find (dumpOffset);
    return it == reverse.end() ? -1 : it->second;
}

Bytes repairTail (const Bytes& dump)
{
    constexpr size_t TAIL = 0x5FA;
    if (dump.size() != kDumpSize || dump[3] != kMpk249) return dump;
    for (size_t i = 0; i < 24; ++i) if (dump[TAIL + i] != 0) return dump;
    Bytes d = dump;
    for (size_t n = 0; n < 8; ++n) { d[TAIL + 3 * n] = 0x04; d[TAIL + 3 * n + 1] = 0x00; d[TAIL + 3 * n + 2] = (uint8_t) n; }
    return d;
}

Bytes readRequest (int a, int n, uint8_t model)
{
    return { 0xF0, kAkaiId, 0x00, model, 0x21, 0x00, 0x03, (uint8_t) n, (uint8_t) ((a >> 7) & 0x7F), (uint8_t) (a & 0x7F), 0xF7 };
}

Bytes readGlobalRequest (int a, int n, uint8_t model)
{
    return { 0xF0, kAkaiId, 0x00, model, 0x20, 0x00, 0x03, (uint8_t) n, (uint8_t) ((a >> 7) & 0x7F), (uint8_t) (a & 0x7F), 0xF7 };
}

bool parseReadAnswer (const Bytes& m, int& address, Bytes& data)
{
    if (m.size() < 11 || m[0] != 0xF0 || m[1] != kAkaiId || (m[4] != 0x30 && m[4] != 0x31) || m.back() != 0xF7) return false;
    const size_t n = m[7];
    if (m.size() != n + 11) return false;
    address = (m[8] << 7) | m[9];
    data.assign (m.begin() + 10, m.end() - 1);
    return true;
}

Bytes ramToDump (const Bytes& ram, const Bytes& templateDump, int slot)
{
    // Preset-wide settings found in RAM (mpk2_rammap.HEADER_MAP, measured on all 30 presets).
    static const std::vector<std::pair<int, std::vector<int>>> header {
        { 0x008, { 0x11 } }, { 0x009, { 0x12 } }, { 0x00D, { 0x14 } }, { 0x00F, { 0x16, 0x5E1 } }, { 0x010, { 0x17, 0x5E2 } },
        { 0x012, { 0x5DE } }, { 0x013, { 0x5E0 } }, { 0x016, { 0x1D } }, { 0x017, { 0x1E } }, { 0x01B, { 0x23 } },
        { 0x01D, { 0x5F7 } }, { 0x01A, { 0x21 } }, { 0x02E, { 0x28 } }, { 0x036, { 0x2A } }, { 0x03E, { 0x30 } },
        { 0x049, { 0x36 } }, { 0x04A, { 0x3C } }, { 0x028, { 0x24 } }, { 0x030, { 0x29 } }, { 0x038, { 0x2C } },
        { 0x041, { 0x32 } }, { 0x042, { 0x38 } },
    };
    Bytes d = repairTail (templateDump);
    if (ram.size() < (size_t) kRamSize || d.size() < kDumpSize) return d;
    for (const auto& [a, p] : ramMap()) d[(size_t) p] = ram[(size_t) a];
    for (const auto& [a, offsets] : header)
        for (int p : offsets) d[(size_t) p] = ram[(size_t) a];
    d[7] = (uint8_t) std::clamp (slot, 1, 30);
    return d;
}

static bool isRamWrite (const Bytes& m)
{
    return m.size() >= 11 && m[4] == 0x31 && (size_t) m[7] + 11 == m.size();
}

std::vector<Bytes> mergeRamWrites (std::vector<Bytes> base, const std::vector<Bytes>& extra)
{
    for (const auto& e : extra)
    {
        if (! isRamWrite (e)) { base.push_back (e); continue; }
        const int addr = (e[8] << 7) | e[9], n = e[7];
        Bytes rest;          // bytes no base message covers
        int restStart = -1;
        bool split = false;
        for (int i = 0; i < n; ++i)
        {
            bool done = false;
            for (auto& b : base)
            {
                if (! isRamWrite (b)) continue;
                const int start = (b[8] << 7) | b[9];
                if (addr + i >= start && addr + i < start + b[7]) { b[(size_t) (10 + addr + i - start)] = e[(size_t) (10 + i)]; done = true; break; }
            }
            if (done) { if (restStart >= 0) split = true; continue; }
            if (restStart < 0) restStart = addr + i;
            if (split) { base.push_back (e); rest.clear(); restStart = -1; break; }   // odd gaps: just send it whole
            rest.push_back (e[(size_t) (10 + i)]);
        }
        if (restStart >= 0) base.push_back (ramWrite (e[3], restStart, rest));
    }
    return base;
}

int programChange (const uint8_t* msg, size_t size, int channel)
{
    if (size != 2 || (msg[0] & 0xF0) != 0xC0) return 0;
    if (channel != 0 && (msg[0] & 0x0F) + 1 != channel) return 0;
    return msg[1] + 1;
}

// ---------------------------------------------------------------- parameter display

bool parseParameterPacket (const std::string& packet, std::string& name, std::string& valueText, int& value127)
{
    std::vector<std::string> parts;
    size_t start = 0;
    for (;;)
    {
        const auto tab = packet.find ('\t', start);
        parts.push_back (packet.substr (start, tab == std::string::npos ? std::string::npos : tab - start));
        if (tab == std::string::npos) break;
        start = tab + 1;
    }
    if (parts.size() < 4 || parts[0] != "MPK249PARAM") return false;
    name = parts[1];
    valueText = parts[2];
    try { value127 = std::stoi (parts[3]); } catch (...) { return false; }
    value127 = value127 < 0 ? 0 : (value127 > 127 ? 127 : value127);
    return true;
}

bool parseScalePacket (const std::string& packet, int& root, std::vector<int>& steps, std::string& name)
{
    static const std::string head = "MPK249SCALE\t";
    if (packet.compare (0, head.size(), head) != 0) return false;
    std::vector<std::string> parts;
    size_t start = head.size();
    while (true)
    {
        const size_t tab = packet.find ('\t', start);
        parts.push_back (packet.substr (start, tab == std::string::npos ? std::string::npos : tab - start));
        if (tab == std::string::npos) break;
        start = tab + 1;
    }
    if (parts.size() < 2 || parts[0].empty()) return false;
    int r = 0;
    std::vector<int> st;
    try
    {
        r = std::stoi (parts[0]);
        size_t pos = 0;
        while (pos < parts[1].size())
        {
            const size_t comma = parts[1].find (',', pos);
            const auto item = parts[1].substr (pos, comma == std::string::npos ? std::string::npos : comma - pos);
            if (! item.empty()) st.push_back (std::stoi (item));
            if (comma == std::string::npos) break;
            pos = comma + 1;
        }
    }
    catch (...) { return false; }
    if (r < 0 || r > 11 || st.empty() || st.size() > 12) return false;
    for (int x : st)
        if (x < 0 || x > 11) return false;
    root = r;
    steps = st;
    name = parts.size() > 2 ? parts[2] : std::string();
    return true;
}

bool parseTextPacket (const std::string& packet, std::string& text)
{
    static const std::string head = "MPK249TEXT\t";
    if (packet.compare (0, head.size(), head) != 0) return false;
    text = packet.substr (head.size());
    return ! text.empty();
}

std::string screenText8 (const std::string& name)
{
    std::string clean;
    for (char c : name)
        clean += ((unsigned char) c < 0x20 || (unsigned char) c > 0x7E) ? ' ' : c;
    while (! clean.empty() && clean.back() == ' ') clean.pop_back();
    while (! clean.empty() && clean.front() == ' ') clean.erase (clean.begin());
    if (clean.size() <= 8)
        return clean + std::string (8 - clean.size(), ' ');
    auto isVowel = [] (char c) { return std::string ("aeiouAEIOU").find (c) != std::string::npos; };
    std::string compact;
    bool wordStart = true;
    for (char c : clean)
    {
        if (c == ' ' || c == '_' || c == '-') { wordStart = true; continue; }
        if (wordStart || ! isVowel (c)) compact += c;
        wordStart = false;
    }
    compact = compact.substr (0, 8);
    return compact + std::string (8 - compact.size(), ' ');
}

std::string parameterScreenText (const std::string& name, int value127)
{
    // "Filter 1 Freq" -> "Fltr1": the first letter of each word, then its consonants and digits.
    auto isVowel = [] (char c) { return std::string ("aeiouAEIOU").find (c) != std::string::npos; };
    std::string full, compact;
    bool wordStart = true;
    for (char c : name)
    {
        if ((unsigned char) c < 0x20 || (unsigned char) c > 0x7E) c = ' ';
        if (c == ' ' || c == '_' || c == '-') { wordStart = true; continue; }
        full += c;
        if (wordStart || ! isVowel (c)) compact += c;
        wordStart = false;
    }
    std::string shortName = (full.size() <= 5 ? full : compact).substr (0, 5);
    while (shortName.size() < 5) shortName += ' ';
    std::string value = std::to_string (value127 < 0 ? 0 : (value127 > 127 ? 127 : value127));
    while (value.size() < 3) value = " " + value;
    return shortName + value;
}

Bytes screenTextMessage (const std::string& text, uint8_t modelId)
{
    Bytes data;
    for (int i = 0; i < kNameLen; ++i)
    {
        char c = i < (int) text.size() ? text[(size_t) i] : ' ';
        if ((unsigned char) c < 0x20 || (unsigned char) c > 0x7E) c = ' ';
        data.push_back ((uint8_t) c);
    }
    return ramWriteMessage (modelId, 0x000, data);
}

static std::vector<std::string> splitString (const std::string& text, char sep)
{
    std::vector<std::string> parts;
    size_t start = 0;
    for (;;)
    {
        const auto at = text.find (sep, start);
        parts.push_back (text.substr (start, at == std::string::npos ? std::string::npos : at - start));
        if (at == std::string::npos) return parts;
        start = at + 1;
    }
}

bool parseTrackPacket (const std::string& packet, SelectedTrack& track)
{
    const auto parts = splitString (packet, '\t');
    if (parts.size() < 4 || parts[0] != "MPK249TRACK") return false;
    if (parts[1].empty() && parts[2].empty()) return false;
    track.id = parts[1];
    track.name = parts[2];
    track.own = parts[3] == "1";
    track.copyOf = parts.size() > 4 ? parts[4] : std::string();
    return true;
}

bool parseKnobsPacket (const std::string& packet, KnobsState& state)
{
    const auto parts = splitString (packet, '\t');
    if (parts.size() < 8 + 16 || parts[0] != "MPK249KNOBS") return false;
    KnobsState s;
    try
    {
        s.seq = std::stoi (parts[1]);
        s.page = std::stoi (parts[3]);
        s.pages = std::stoi (parts[4]);
        s.touched = std::stoi (parts[7]);
    }
    catch (...) { return false; }
    s.device = parts[2];
    s.pageA = parts[5];
    s.pageB = parts[6];
    if (s.touched < -1 || s.touched > 15) s.touched = -1;
    for (int i = 0; i < 16; ++i)
    {
        const auto cell = splitString (parts[(size_t) (8 + i)], '\x1f');
        if (cell.size() < 3) return false;
        s.cells[(size_t) i].name = cell[0];
        s.cells[(size_t) i].text = cell[1];
        int v = 0;
        try { v = std::stoi (cell[2]); } catch (...) { v = 0; }
        s.cells[(size_t) i].value = v < 0 ? 0 : (v > 127 ? 127 : v);
    }
    state = s;
    return true;
}

bool parsePagesPacket (const std::string& packet, std::string& device, std::vector<std::string>& names)
{
    const auto parts = splitString (packet, '\t');
    if (parts.size() < 3 || parts[0] != "MPK249PAGES") return false;
    device = parts[1];
    names = splitString (parts[2], '\x1f');
    return true;
}

bool parseTrackListPacket (const std::string& packet, int& index, int& count, SelectedTrack& track)
{
    const auto parts = splitString (packet, '\t');
    if (parts.size() < 6 || parts[0] != "MPK249TRACKLIST") return false;
    try { index = std::stoi (parts[1]); count = std::stoi (parts[2]); }
    catch (...) { return false; }
    if (count < 1 || count > 1000 || index < 0 || index >= count) return false;
    track.id = parts[3];
    track.name = parts[4];
    track.own = parts[5] == "1";
    track.copyOf.clear();
    return true;
}

bool parsePadColoursPacket (const std::string& packet, int& first, Bytes& off, Bytes& on)
{
    const auto parts = splitString (packet, '\t');
    if (parts.size() < 4 || parts[0] != "MPK249PADS") return false;
    auto colours = [] (const std::string& list, Bytes& out) {
        out.clear();
        for (const auto& item : splitString (list, ','))
        {
            int v = 0;
            if (item == "x") { out.push_back (kForgetPadColour); continue; }
            try { v = std::stoi (item); } catch (...) { return false; }
            if (v < 0 || v > 16) return false;
            out.push_back ((uint8_t) v);
        }
        return true;
    };
    try { first = std::stoi (parts[1]); } catch (...) { return false; }
    if (! colours (parts[2], off) || ! colours (parts[3], on)) return false;
    // "x" means "forget": all of a packet or none of it.
    if (off.empty() || off.size() != on.size()) return false;
    const bool forget = off[0] == kForgetPadColour;
    for (size_t i = 0; i < off.size() && i < on.size(); ++i)
        if ((off[i] == kForgetPadColour) != forget || (on[i] == kForgetPadColour) != forget) return false;
    return first >= 0 && ! off.empty() && off.size() == on.size() && first + (int) off.size() <= 64;
}

std::vector<Bytes> padColourMessages (int first, const Bytes& off, const Bytes& on, uint8_t modelId)
{
    return { ramWriteMessage (modelId, 0x57C + first, off), ramWriteMessage (modelId, 0x5BC + first, on) };
}

// ---------------------------------------------------------------- arpeggiator

const std::vector<std::string>& arpDivisionNames()
{
    static const std::vector<std::string> n { "1/4", "1/4T", "1/8", "1/8T", "1/16", "1/16T", "1/32", "1/32T" };
    return n;
}

const std::vector<std::string>& arpTypeNames()
{
    static const std::vector<std::string> n { "Up", "Up Double", "Down", "Down Double", "Inclusive", "Inclusive Double",
                                              "Exclusive", "Exclusive Double", "Random", "Random Double", "Chord" };
    return n;
}

static int clampInt (int v, int lo, int hi) { return v < lo ? lo : (v > hi ? hi : v); }

Arp arpFromRam (const Bytes& ram)
{
    Arp a;
    if (ram.size() < 0x5B) return a;
    a.division = clampInt (ram[0x0D], 0, 7);
    a.gate = clampInt (ram[0x0F], 0, 99);
    a.swing = clampInt (ram[0x10], 50, 75);
    a.type = clampInt (ram[0x12], 0, 10);
    a.range = clampInt (ram[0x13], 0, 3);
    a.pattern = ram[0x14] != 0;
    a.length = clampInt (ram[0x15], 1, 16);
    for (int i = 0; i < 16; ++i) a.steps[(size_t) i] = ram[(size_t) (0x4B + i)] != 0;
    return a;
}

std::vector<Bytes> arpMessages (const Arp& a, uint8_t modelId)
{
    Bytes steps;
    for (bool on : a.steps) steps.push_back (on ? 1 : 0);
    return {
        ramWrite (modelId, 0x0D, { (uint8_t) clampInt (a.division, 0, 7) }),
        ramWrite (modelId, 0x0F, { (uint8_t) clampInt (a.gate, 0, 99), (uint8_t) clampInt (a.swing, 50, 75) }),
        ramWrite (modelId, 0x12, { (uint8_t) clampInt (a.type, 0, 10), (uint8_t) clampInt (a.range, 0, 3),
                                   (uint8_t) (a.pattern ? 1 : 0), (uint8_t) clampInt (a.length, 1, 16) }),
        ramWrite (modelId, 0x4B, steps),
    };
}

Bytes tempoMessage (int bpm, uint8_t modelId)
{
    bpm = clampInt (bpm, 30, 300);
    return ramWrite (modelId, 0x08, { (uint8_t) ((bpm >> 7) & 0x7F), (uint8_t) (bpm & 0x7F) });
}

Bytes clockSourceMessage (bool external, uint8_t modelId)
{
    // Same layout as a program RAM write, with cmd 0x30 (global RAM).
    Bytes m = ramWrite (modelId, 0x0C, { (uint8_t) (external ? 1 : 0) });
    m[4] = 0x30;
    return m;
}
} // namespace mpk
