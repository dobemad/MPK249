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

    // Pad scales: C major from C2 (36) on bank B, root pads red.
    const auto cmaj = mpk::scaleNotes (0, 0, 2, 9);
    CHECK ((cmaj == std::vector<int> { 36, 38, 40, 41, 43, 45, 47, 48, 50 }));
    CHECK ((mpk::scaleNotes (9, 10, 3, 6) == std::vector<int> { 57, 60, 62, 64, 67, 69 }));   // A3 minor pentatonic
    mpk::PadScale ps;
    ps.bank = 1;
    const auto msgs = mpk::padScaleMessages (ps);
    CHECK (msgs.size() == 4);
    const auto& notesMsg = msgs[1];
    CHECK (notesMsg.size() == 10 + 16 + 1 && notesMsg[4] == 0x31 && notesMsg[7] == 16);
    CHECK (((notesMsg[8] << 7) | notesMsg[9]) == 0x3BC + 16);
    CHECK (notesMsg[10] == 36 && notesMsg[11] == 38 && notesMsg[17] == 48);
    const auto& offMsg = msgs[2];
    CHECK (((offMsg[8] << 7) | offMsg[9]) == 0x57C + 16);
    CHECK (offMsg[10] == 1 && offMsg[11] == 9 && offMsg[17] == 1);   // C red, D blue, next C red
    ps.bank = 4; ps.colours = false;
    const auto allMsgs = mpk::padScaleMessages (ps);
    CHECK (allMsgs.size() == 2 && allMsgs[1][7] == 64 && ((allMsgs[1][8] << 7) | allMsgs[1][9]) == 0x3BC);
    CHECK (allMsgs[0][7] == 64 && allMsgs[0][10] == 0);   // type Note

    // A scale folded into a live layout: same message count, notes changed in place.
    ps.bank = 4; ps.colours = true;
    const auto live = mpk::liveMessages (dump);
    const auto merged = mpk::mergeRamWrites (live, mpk::padScaleMessages (ps));
    CHECK (merged.size() == live.size());
    int checkedNotes = 0;
    for (const auto& m : merged)
    {
        const int start = (m[8] << 7) | m[9];
        for (int i = 0; i < m[7]; ++i)
            if (start + i >= 0x3BC && start + i < 0x3BC + 64)
            { CHECK (m[(size_t) (10 + i)] == mpk::scaleNotes (0, 0, 2, 64)[(size_t) (start + i - 0x3BC)]); ++checkedNotes; }
    }
    CHECK (checkedNotes == 64);
    // Not covered at all: appended unchanged.
    CHECK (mpk::mergeRamWrites ({}, mpk::padScaleMessages (ps)).size() == 4);

    // Live's scale (steps from the script) and chord pads on bank C.
    {
        int root = -1; std::vector<int> steps; std::string name;
        CHECK (mpk::parseScalePacket ("MPK249SCALE\t2\t0,2,3,5,7,9,10\tDorian", root, steps, name));
        CHECK (root == 2 && steps.size() == 7 && steps[2] == 3 && name == "Dorian");
        CHECK (! mpk::parseScalePacket ("MPK249SCALE\t12\t0,2", root, steps, name));
        CHECK (! mpk::parseScalePacket ("MPK249SCALE\t0\t", root, steps, name));
        CHECK (! mpk::parseScalePacket ("MPK249TEXT\tabc", root, steps, name));
        CHECK ((mpk::scaleNotes (2, { 0, 2, 3, 5, 7, 9, 10 }, 3, 8) == std::vector<int> { 50, 52, 53, 55, 57, 59, 60, 62 }));   // D3 Dorian
        // A minor: degrees A B C D E F G -> pitch classes 9 11 0 2 4 5 7.
        const auto chords = mpk::chordPadNotes (9, { 0, 2, 3, 5, 7, 8, 10 });
        CHECK (chords.size() == 16);
        CHECK ((std::vector<int> (chords.begin(), chords.begin() + 8) == std::vector<int> { 105, 107, 96, 98, 100, 101, 103, 105 }));
        CHECK (chords[8] == 117 && chords[10] == 108 && chords[15] == 117);
        mpk::PadScale lp;
        lp.bank = 1; lp.root = 9; lp.steps = { 0, 2, 3, 5, 7, 8, 10 }; lp.chordBank = 2;
        const auto lmsgs = mpk::padScaleMessages (lp);
        CHECK (lmsgs.size() == 8);
        CHECK (lmsgs[1][10] == 45 && lmsgs[1][11] == 47);                       // A2, B2 on bank B
        CHECK (((lmsgs[5][8] << 7) | lmsgs[5][9]) == 0x3BC + 32 && lmsgs[5][10] == 105);   // chord pads on bank C
        CHECK (lmsgs[6][10] == 1 && lmsgs[6][11] == 9 && lmsgs[6][19] == 10);   // colours: root, triad, seventh
        lp.chordBank = 1;   // same bank as the scale: no chord pads
        CHECK (mpk::padScaleMessages (lp).size() == 4);
    }

    // Preset fields: same values as mpk2_preset.py on preset01.syx.
    using mpk::Control;
    auto field = [] (Control c, const std::string& label, int type) -> const mpk::Field& {
        for (const auto& f : mpk::controlFields (c)) if (f.label == label && mpk::fieldShown (f, type)) return f;
        static mpk::Field none; return none;
    };
    auto value = [&] (Control c, int idx, const std::string& label) {
        const int type = mpk::fieldValue (dump, c, idx, mpk::controlFields (c)[0]);
        return mpk::fieldValue (dump, c, idx, field (c, label, type));
    };
    CHECK (value (Control::Pad, 0, "Type") == 0 && value (Control::Pad, 0, "Channel") == 2 && value (Control::Pad, 0, "Note") == 60);
    CHECK (value (Control::Pad, 0, "Aftertouch") == 1 && mpk::optionLabel (field (Control::Pad, "Colour off", 0), value (Control::Pad, 0, "Colour off")) == "Aqua");
    CHECK (value (Control::Pad, 19, "Note") == 65 && value (Control::Pad, 19, "Channel") == 3);
    CHECK (value (Control::Knob, 0, "CC") == 22 && value (Control::Knob, 9, "CC") == 23 && value (Control::Knob, 9, "Channel") == 2);
    CHECK (value (Control::Fader, 2, "CC") == 14 && value (Control::Fader, 2, "Max") == 127);
    CHECK (value (Control::Switch, 1, "CC") == 33 && value (Control::Switch, 1, "Mode") == 1);
    CHECK (value (Control::Daw, 0, "Type") == 4 && value (Control::Daw, 0, "Key") == 0x31);
    CHECK (mpk::noteName (60) == "C4" && mpk::noteName (36) == "C2");
    // Program Change: pads byte 6, switches/DAW byte 4 (shared with Program Bank), checked on the keyboard.
    CHECK (field (Control::Pad, "Program", 1).offset == 6 && field (Control::Pad, "Program", 2).offset == 6);
    CHECK (field (Control::Switch, "Program", 2).offset == 4 && field (Control::Switch, "Program", 3).offset == 4);
    // Editing a field and its one-byte RAM write.
    auto edited = dump;
    mpk::setFieldValue (edited, Control::Knob, 0, field (Control::Knob, "CC", 0), 70);
    CHECK (mpk::fieldValue (edited, Control::Knob, 0, field (Control::Knob, "CC", 0)) == 70);
    CHECK (mpk::ramAddress (mpk::controlOffset (Control::Knob, 0) + 2) == 0x294);
    CHECK (mpk::ramAddress (mpk::controlOffset (Control::Pad, 5) + 9) == 0x57C + 5);
    CHECK (mpk::ramAddress (0x10) == -1);   // preset header: not in RAM
    CHECK (mpk::repairTail (dump)[0x5FA] == 0x04 && mpk::repairTail (dump)[0x5FA + 23] == 7);

    // RAM read -> dump, against the RAM image read from the keyboard (tests/data/preset30_ram.bin).
    {
        const auto ram = readFile (root + "/tests/data/preset30_ram.bin");
        const auto real = readFile (root + "/tests/data/preset30.syx");
        CHECK (ram.size() == (size_t) mpk::kRamSize);
        const auto rebuilt = mpk::ramToDump (ram, dump, 30);
        CHECK (rebuilt.size() == mpk::kDumpSize && rebuilt[7] == 30);
        int differ = 0;
        for (size_t i = 0x3D; i < 0x5DE; ++i) differ += rebuilt[i] != real[i];
        CHECK (differ == 0);                      // every control byte comes back
        CHECK (mpk::presetName (rebuilt) == mpk::presetName (real));
        CHECK ((mpk::readRequest (0x40) == mpk::Bytes { 0xF0, 0x47, 0x00, 0x24, 0x21, 0x00, 0x03, 0x40, 0x00, 0x40, 0xF7 }));
        mpk::Bytes answer { 0xF0, 0x47, 0x00, 0x24, 0x31, 0x00, 0x05, 0x02, 0x00, 0x08, 0x11, 0x22, 0xF7 };
        int addr = -1; mpk::Bytes data;
        CHECK (mpk::parseReadAnswer (answer, addr, data) && addr == 8 && data == (mpk::Bytes { 0x11, 0x22 }));
    }

    // Keys channel / octave.
    CHECK (mpk::ramAddress (0x1D) == 0x016 && mpk::ramAddress (0x1E) == 0x017);
    CHECK ((mpk::keysMessage (dump) == mpk::Bytes { 0xF0, 0x47, 0x00, 0x24, 0x31, 0x00, 0x05, 0x02, 0x00, 0x16, dump[0x1D], dump[0x1E], 0xF7 }));
    CHECK (mpk::controlFields (mpk::Control::Keys)[0].offset == 0x1D);

    {   // knobs view (Knobs tab and overlay)
        std::string packet = "MPK249KNOBS\t7\tSylenth1\t2\t18\tOsc A1 / A2\tOsc A2\t3";
        for (int i = 0; i < 16; ++i) packet += "\tP" + std::to_string (i) + "\x1f" + std::to_string (i) + " dB\x1f" + std::to_string (i * 9);
        mpk::KnobsState k;
        CHECK (mpk::parseKnobsPacket (packet, k));
        CHECK (k.seq == 7 && k.device == "Sylenth1" && k.page == 2 && k.pages == 18 && k.pageA == "Osc A1 / A2" && k.touched == 3);
        CHECK (k.cells[15].name == "P15" && k.cells[15].text == "15 dB" && k.cells[15].value == 127);
        CHECK (! mpk::parseKnobsPacket ("MPK249KNOBS\t1\tx", k));
        std::string device; std::vector<std::string> pages;
        CHECK (mpk::parsePagesPacket ("MPK249PAGES\tSylenth1\tOsc A1\x1fOsc A1 / A2", device, pages));
        CHECK (device == "Sylenth1" && pages.size() == 2 && pages[1] == "Osc A1 / A2");
    }
    {   // parameter display
        std::string name, value; int v = 0;
        CHECK (mpk::parseParameterPacket ("MPK249PARAM\tFilter 1 Freq\t1.20 kHz\t64", name, value, v));
        CHECK (name == "Filter 1 Freq" && value == "1.20 kHz" && v == 64);
        CHECK (! mpk::parseParameterPacket ("hello\tx\ty\t1", name, value, v));
        CHECK (mpk::parameterScreenText ("Filter 1 Freq", 64) == "Fltr1 64");
        CHECK (mpk::parameterScreenText ("Pan", 127) == "Pan  127");
        CHECK (mpk::parameterScreenText ("Resonance", 0) == "Rsnnc  0");
        std::string text;
        CHECK (mpk::parseTextPacket ("MPK249TEXT\tA Model D Ford", text) && text == "A Model D Ford");
        CHECK (! mpk::parseTextPacket ("MPK249PARAM\tx\ty\t1", text));
        CHECK (mpk::screenText8 ("A Model D Ford") == "AMdlDFrd");
        CHECK (mpk::screenText8 ("Bass") == "Bass    ");
        CHECK (mpk::screenText8 ("Var 3/8") == "Var 3/8 ");
        const auto m = mpk::screenTextMessage ("AB");
        CHECK (m.size() == 19 && m[4] == 0x31 && m[7] == 8 && m[8] == 0 && m[9] == 0 && m[10] == 'A' && m[12] == ' ');
    }

    {   // pad colours
        int first = 0; mpk::Bytes off, on;
        CHECK (mpk::parsePadColoursPacket ("MPK249PADS\t48\t1,2,3\t4,5,16", first, off, on));
        CHECK (first == 48 && off == mpk::Bytes ({ 1, 2, 3 }) && on == mpk::Bytes ({ 4, 5, 16 }));
        CHECK (! mpk::parsePadColoursPacket ("MPK249PADS\t62\t1,2,3\t4,5,6", first, off, on));   // past pad 64
        CHECK (! mpk::parsePadColoursPacket ("MPK249PADS\t0\t1,2\t4", first, off, on));         // lengths differ
        CHECK (! mpk::parsePadColoursPacket ("MPK249PADS\t0\t17\t4", first, off, on));          // colour > 16
        CHECK (mpk::parsePadColoursPacket ("MPK249PADS\t0\tx,x\tx,x", first, off, on));           // forget
        CHECK (first == 0 && off.size() == 2 && off[0] == mpk::kForgetPadColour && on[1] == mpk::kForgetPadColour);
        CHECK (! mpk::parsePadColoursPacket ("MPK249PADS\t0\tx,1\tx,x", first, off, on));         // all or none
        CHECK (mpk::parsePadColoursPacket ("MPK249PADS\t48\t1,2,3\t4,5,16", first, off, on));
        const auto m = mpk::padColourMessages (48, off, on);
        CHECK (m.size() == 2 && m[0][4] == 0x31);
        CHECK ((((int) m[0][8] << 7) | m[0][9]) == 0x57C + 48 && (((int) m[1][8] << 7) | m[1][9]) == 0x5BC + 48);
    }

    {   // selected track
        mpk::SelectedTrack t;
        CHECK (mpk::parseTrackPacket ("MPK249TRACK\tT1\tBass\t0\t", t) && t.id == "T1" && t.name == "Bass" && ! t.own && t.copyOf.empty());
        CHECK (mpk::parseTrackPacket ("MPK249TRACK\tT2\tBass 2\t1\tT1", t) && t.own && t.copyOf == "T1");
        CHECK (mpk::parseTrackPacket ("MPK249TRACK\t\tDrums\t0", t) && t.id.empty() && t.name == "Drums");
        CHECK (! mpk::parseTrackPacket ("MPK249TRACK\tT1\tBass", t));
        CHECK (! mpk::parseTrackPacket ("MPK249PADS\t0\t1\t1", t));
    }

    {   // arpeggiator
        mpk::Bytes ram (0x600, 0);
        ram[0x0D] = 4; ram[0x0F] = 60; ram[0x10] = 55; ram[0x12] = 10; ram[0x13] = 2; ram[0x14] = 1; ram[0x15] = 8;
        ram[0x4B] = 1; ram[0x4D] = 1;
        auto a = mpk::arpFromRam (ram);
        CHECK (a.division == 4 && a.gate == 60 && a.swing == 55 && a.type == 10 && a.range == 2 && a.pattern && a.length == 8);
        CHECK (a.steps[0] && ! a.steps[1] && a.steps[2] && ! a.steps[15]);
        CHECK (mpk::arpTypeNames().size() == 11 && mpk::arpTypeNames()[10] == "Chord");
        const auto m = mpk::arpMessages (a);
        CHECK (m.size() == 4 && m[3][7] == 16 && m[3][9] == 0x4B && m[3][10] == 1 && m[3][11] == 0);
        CHECK (m[2][10] == 10 && m[2][12] == 1 && m[2][13] == 8);
        const auto t = mpk::tempoMessage (140);
        CHECK (t[9] == 0x08 && t[10] == 1 && t[11] == 140 - 128);
        const auto c = mpk::clockSourceMessage (false);
        CHECK (c[4] == 0x30 && c[9] == 0x0C && c[10] == 0);
    }

    {
        // Controls that differ from the Ableton preset (conflict 1): same file none, a moved knob one.
        const auto live = readFile (root + "/plugin/templates/Ableton_MPKReborn.syx");
        CHECK (mpk::changedControls (live, live).empty());
        auto moved = live;
        const auto& f = mpk::controlFields (mpk::Control::Knob);
        mpk::setFieldValue (moved, mpk::Control::Knob, 2, f[1], mpk::fieldValue (live, mpk::Control::Knob, 2, f[1]) ^ 1);
        const auto changed = mpk::changedControls (moved, live);
        CHECK (changed.size() == 1 && changed[0] == "knob 3");

        // Live roles come from the message: knob C5 is the root; given knob C8's CC it browses presets.
        CHECK (mpk::liveRole (live, mpk::Control::Knob, 20).label == "Root");
        CHECK (mpk::liveRole (live, mpk::Control::Switch, 22).label == "Prev");
        CHECK (mpk::liveRole (live, mpk::Control::Daw, 0).label == "Enter");
        auto swapped = live;
        const auto& kf = mpk::controlFields (mpk::Control::Knob);
        mpk::setFieldValue (swapped, mpk::Control::Knob, 20, kf[2], 29);
        CHECK (mpk::liveRole (swapped, mpk::Control::Knob, 20).label == "Preset");
        mpk::setFieldValue (swapped, mpk::Control::Knob, 20, kf[2], 90);
        CHECK (mpk::liveRole (swapped, mpk::Control::Knob, 20).label.empty());
    }

    {
        // A bank put back from the Ableton preset: 5 writes of 16 bytes, bank B notes 60.. on channel 3 (index 2).
        const auto live = readFile (root + "/plugin/templates/Ableton_MPKReborn.syx");
        const auto m = mpk::padBankMessages (live, 1);
        CHECK (m.size() == 5);
        CHECK (m.size() == 5 && m[2].size() == 10 + 16 + 1 && m[2][10] == 60 && m[2][11] == 62);
        CHECK (m.size() == 5 && m[1][10] == 3);   // channel 3 = USB A3
        const int roles[4] = { 0, 1, 2, 3 }, octaves[4] = { 2, 1, 1, 1 };
        CHECK (mpk::rolesPacket (roles, octaves) == "MPK249ROLES\t0,1,2,3\t2,1,1,1");
        auto colours = mpk::defaultColours();
        CHECK (colours.size() == mpk::colourKeys().size());
        const auto packet = mpk::coloursPacket (colours);
        CHECK (packet.rfind ("MPK249COLOURS\tscale_root=1,scale_note=9,", 0) == 0);
        CHECK (packet.find ("clip_stopped=-1") != std::string::npos);
        colours[0] = -1;   // not allowed on a scale key: clamped to Off
        CHECK (mpk::coloursPacket (colours).rfind ("MPK249COLOURS\tscale_root=0,", 0) == 0);
        CHECK (packet.size() < 1024);
    }

    {
        int index = -1, count = 0;
        mpk::SelectedTrack t;
        CHECK (mpk::parseTrackListPacket ("MPK249TRACKLIST\t1\t3\tT1\t2-Bass\t1", index, count, t));
        CHECK (index == 1 && count == 3 && t.id == "T1" && t.name == "2-Bass" && t.own);
        CHECK (! mpk::parseTrackListPacket ("MPK249TRACKLIST\t3\t3\tT1\tx\t0", index, count, t));
    }

    std::printf (failures ? "%d failures\n" : "all core tests passed\n", failures);
    return failures ? 1 : 0;
}
