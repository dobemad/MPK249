// Checks that the C++ core makes the same bytes as the Python editor.
// Build: g++ -std=c++17 -I../Source core_test.cpp ../Source/MpkCore.cpp && ./a.out <repo root>
#include "MpkCore.h"
#include <cstdio>
#include <fstream>
#include <iterator>

static int failures = 0;
#define CHECK(x) do { if (! (x)) { std::printf ("FAIL %s:%d  %s\n", __FILE__, __LINE__, #x); ++failures; } } while (0)

static mpk::Bytes readFile (const std::string& path)
{
    std::ifstream f (path, std::ios::binary);
    return mpk::Bytes ((std::istreambuf_iterator<char> (f)), std::istreambuf_iterator<char>());
}

int main (int argc, char** argv)
{
    const std::string root = argc > 1 ? argv[1] : "../..";
    const auto dump = readFile (root + "/tests/data/preset01.syx");
    const auto golden = readFile (root + "/plugin/tests/preset01_live_VERSE.bin");
    CHECK (mpk::isPresetDump (dump));
    CHECK (! golden.empty());

    mpk::Bytes all;
    for (const auto& m : mpk::liveMessages (mpk::withDisplayName (dump, "VERSE")))
        all.insert (all.end(), m.begin(), m.end());
    CHECK (all == golden);
    CHECK (mpk::liveMessages (dump).size() == 24);
    CHECK (mpk::presetName (mpk::withDisplayName (dump, "Drop")) == "Drop");

    CHECK ((mpk::selectPresetMessage (12) == mpk::Bytes { 0xF0, 0x47, 0x00, 0x24, 0x30, 0x00, 0x04, 0x01, 0x00, 0x01, 11, 0xF7 }));

    CHECK (mpk::port4Score ("MIDIOUT4 (MPK249) 4") == 3);
    CHECK (mpk::port4Score ("MPK249 Remote") == 3);
    CHECK (mpk::port4Score ("MPK249:MPK249 MIDI 4 20:3") == 2);
    CHECK (mpk::port4Score ("MPK249 1") == 0);
    CHECK (mpk::port4Score ("loopMIDI Port 4") == 0);

    const uint8_t pc[] = { 0xC2, 4 }, note[] = { 0x90, 60 };
    CHECK (mpk::programChange (pc, 2) == 5);
    CHECK (mpk::programChange (pc, 2, 3) == 5);
    CHECK (mpk::programChange (pc, 2, 1) == 0);
    CHECK (mpk::programChange (note, 2) == 0);

    std::printf (failures ? "%d failures\n" : "all core tests passed\n", failures);
    return failures ? 1 : 0;
}
