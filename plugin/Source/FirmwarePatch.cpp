#include "FirmwarePatch.h"
#include "FirmwarePatchData.h"
#include <juce_cryptography/juce_cryptography.h>
#include <iterator>
#include <map>
#include <vector>

namespace
{
    const uint8_t kHeader[] = { 0xF0, 0x47, 0x00, 0x24, 0x70 };

    int hexValue (char c)
    {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        if (c >= 'A' && c <= 'F') return c - 'A' + 10;
        return -1;
    }

    bool fromHex (const std::string& text, std::vector<uint8_t>& out)
    {
        out.clear();
        if (text.size() % 2 != 0) return false;
        for (size_t i = 0; i < text.size(); i += 2)
        {
            const int h = hexValue (text[i]), l = hexValue (text[i + 1]);
            if (h < 0 || l < 0) return false;
            out.push_back ((uint8_t) (h * 16 + l));
        }
        return true;
    }

    std::string record (uint32_t address16, const uint8_t* data, size_t n)
    {
        std::vector<uint8_t> body { (uint8_t) n, (uint8_t) (address16 >> 8), (uint8_t) address16, 0 };
        body.insert (body.end(), data, data + n);
        int sum = 0;
        for (auto b : body) sum += b;
        body.push_back ((uint8_t) (-sum & 0xFF));
        static const char* digits = "0123456789ABCDEF";
        std::string s = ":";
        for (auto b : body) { s += digits[b >> 4]; s += digits[b & 15]; }
        return s;
    }

    std::string sha256 (const uint8_t* data, size_t n)
    {
        return juce::SHA256 (data, n).toHexString().toStdString();
    }

    size_t find (const std::vector<uint8_t>& hay, const uint8_t* needle, size_t n)
    {
        if (hay.size() < n) return std::string::npos;
        for (size_t i = 0; i + n <= hay.size(); ++i)
            if (std::equal (needle, needle + n, hay.begin() + (std::ptrdiff_t) i)) return i;
        return std::string::npos;
    }
}

juce::StringArray FirmwarePatch::levelNames()
{
    juce::StringArray names;
    for (const auto& l : fwpatch::kLevels) names.add (l.name);
    return names;
}

juce::String FirmwarePatch::patchFile (const juce::File& in, const juce::File& out, int level)
{
    juce::MemoryBlock mb;
    if (! in.loadFileAsData (mb)) return "Can't read " + in.getFullPathName();
    const std::vector<uint8_t> file ((const uint8_t*) mb.getData(), (const uint8_t*) mb.getData() + mb.getSize());

    // The firmware .syx: the file itself, or a block [32-bit length][data] inside the Akai .upd.
    const size_t at = find (file, kHeader, sizeof (kHeader));
    if (at == std::string::npos) return "This is not an MPK249/MPK261 firmware file (.upd or .syx).";
    size_t length = file.size();
    if (at > 0)
    {
        if (at < 4) return "Unexpected .upd layout.";
        length = (size_t) file[at - 4] | ((size_t) file[at - 3] << 8) | ((size_t) file[at - 2] << 16) | ((size_t) file[at - 1] << 24);
        if (at + length > file.size()) return "Unexpected .upd layout.";
    }
    const std::vector<uint8_t> syx (file.begin() + (std::ptrdiff_t) at, file.begin() + (std::ptrdiff_t) (at + length));
    if (syx.size() < 7 || syx.back() != 0xF7) return "Unexpected firmware layout.";
    if (sha256 (syx.data(), syx.size()) != fwpatch::kOriginalSha256)
        return "This is not the original Akai firmware 1.02 (or it is already patched). Start from the official update file.";

    // The bytes the patch writes; the ones past the end of the firmware are the new routines.
    std::map<uint32_t, uint8_t> patch;
    if (level < 0 || level >= (int) std::size (fwpatch::kLevels)) return "Unknown patch level.";
    const auto& lv = fwpatch::kLevels[level];
    for (int r = 0; r < lv.count; ++r)
    {
        const auto& run = lv.runs[r];
        std::vector<uint8_t> bytes;
        if (! fromHex (run.hex, bytes)) return "Internal error (patch data).";
        for (size_t i = 0; i < bytes.size(); ++i) patch[run.address + (uint32_t) i] = bytes[i];
    }
    std::vector<uint8_t> stub;
    for (auto it = patch.lower_bound (fwpatch::kStub); it != patch.end(); ++it)
    {
        const size_t off = it->first - fwpatch::kStub;
        if (stub.size() < off) stub.resize (off, 0xFF);
        stub.push_back (it->second);
    }

    const std::string text (syx.begin() + 5, syx.end() - 1);
    std::vector<std::string> lines;
    for (size_t pos = 0;;)
    {
        const size_t end = text.find ("\r\n", pos);
        lines.push_back (text.substr (pos, end == std::string::npos ? std::string::npos : end - pos));
        if (end == std::string::npos) break;
        pos = end + 2;
    }
    std::string result;
    uint32_t base = 0;
    size_t used = 0, appended = 0;
    for (size_t li = 0; li < lines.size(); ++li)
    {
        std::string line = lines[li];
        if (! line.empty())
        {
            std::vector<uint8_t> raw;
            if (line[0] != ':' || ! fromHex (line.substr (1), raw) || raw.size() < 5) return "Unexpected firmware line.";
            const size_t n = raw[0];
            const uint32_t address = ((uint32_t) raw[1] << 8) | raw[2];
            const int type = raw[3];
            if (raw.size() != n + 5) return "Unexpected firmware line.";
            if (type == 4) base = (((uint32_t) raw[4] << 8) | raw[5]) << 16;
            if (type == 0)
            {
                std::vector<uint8_t> data (raw.begin() + 4, raw.begin() + 4 + (std::ptrdiff_t) n);
                for (size_t i = 0; i < n; ++i)
                {
                    const auto it = patch.find (base + address + (uint32_t) i);
                    if (it != patch.end()) { data[i] = it->second; ++used; }
                }
                line = record (address, data.data(), n);
            }
            if (li > 0) result += "\r\n";
            result += line;
            if (type == 0 && base + address + n == fwpatch::kStubAfter)
                for (size_t k = 0; k < stub.size(); k += 16, ++appended)
                {
                    const uint32_t a = fwpatch::kStub + (uint32_t) k;
                    result += "\r\n" + record (a & 0xFFFF, stub.data() + k, std::min<size_t> (16, stub.size() - k));
                }
            continue;
        }
        if (li > 0) result += "\r\n";
    }
    if (used + stub.size() != patch.size() || appended == 0) return "Internal error: the patch did not apply.";

    std::vector<uint8_t> patched (kHeader, kHeader + sizeof (kHeader));
    patched.insert (patched.end(), result.begin(), result.end());
    patched.push_back (0xF7);
    if (sha256 (patched.data(), patched.size()) != lv.patchedSha256)
        return "Internal error: the patched firmware is not the expected one. Nothing was written.";

    std::vector<uint8_t> output;
    if (at == 0)
        output = patched;
    else
    {
        output.assign (file.begin(), file.begin() + (std::ptrdiff_t) (at - 4));
        const uint32_t n = (uint32_t) patched.size();
        for (int i = 0; i < 4; ++i) output.push_back ((uint8_t) (n >> (8 * i)));
        output.insert (output.end(), patched.begin(), patched.end());
        output.insert (output.end(), file.begin() + (std::ptrdiff_t) (at + length), file.end());
    }
    if (! out.replaceWithData (output.data(), output.size())) return "Can't write " + out.getFullPathName();
    return {};
}
