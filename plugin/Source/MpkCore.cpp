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

int programChange (const uint8_t* msg, size_t size, int channel)
{
    if (size != 2 || (msg[0] & 0xF0) != 0xC0) return 0;
    if (channel != 0 && (msg[0] & 0x0F) + 1 != channel) return 0;
    return msg[1] + 1;
}
} // namespace mpk
