#!/usr/bin/env python3
"""MPK249 / MPK261 firmware 1.02 patcher (MPK Reborn).

Patches the official Akai firmware 1.02 update so the MPKReborn Ableton script can use the
keyboard's display, LEDs and data knob, and gives the keyboard back to you when you press
Preset, Edit, Global, Program Change or Preview. The Akai firmware is NOT included: you
need the official update file (MPK249 & MPK261 PC 1.02 Update, from akaipro.com). Only a
file that is exactly version 1.02 is accepted (its SHA-256 is checked).

Usage:
  python mpk249_fw_patch.py [level] [--relative]  <Akai .upd>  <patched .upd>
  python mpk249_fw_patch.py [level] [--relative]  <Akai .syx>  <patched .syx>  [<Akai .upd> <patched .upd>]

Open the patched .upd with the official Akai updater (MPK249/MPK261 MIDI Updater) to flash it.

Levels (each one has everything of the one before):
  --basic     SysEx 02 gives the display and the LEDs back to the keyboard (with the original
              firmware, once a program writes them they stay taken until power off); while the
              script owns the display, the data knob, its click and the four arrows go to the
              computer (the script's menu); Preset, Edit, Global, Program Change and Preview
              always give everything back. Global reads "Version: V1.02 R9".
  --advanced  + the 8 custom characters of the display (the script's bars and curves)
              + two keyboard zones like the MPK261: keyboard split and its menu pages
              (factory presets 1 and 7 have the split on at B3).
  --full      + 17 brightness levels for every LED and pad colours 17-127 loaded by the
              script (Live's clip colours). The default.

Option:
  --relative  the data knob sends +1 / -1 instead of a position (no dead first click).
              Not yet tried on a keyboard. Set KNOB_RELATIVE = True in MPKReborn.py with it.

Recovery: switch the keyboard on while holding the data knob pressed (Push to Enter):
"Emergency Updater" appears; start the Akai updater, release the knob when it is ready and
flash the original .upd (or a patched one).

What the patch changes: a few bytes in the handlers of SysEx 02/03, in the panel button and
knob handlers and in the LED driver, plus new routines in unused flash (0x08032700-0x080329FF).
The bootloader, the update flag page 0x08033800 and the marker at 0x08033FFC are untouched.
"""
import hashlib
import struct
import sys

HDR = bytes.fromhex("F047002470")
STUB = 0x08032700
CMD02 = 0x0800E1E6


def bl(src, dst):
    off = dst - (src + 4)
    assert -(1 << 24) <= off < (1 << 24) and off % 2 == 0
    s = 1 if off < 0 else 0
    imm = off & 0x1FFFFFF
    i1 = (imm >> 23) & 1
    i2 = (imm >> 22) & 1
    imm10 = (imm >> 12) & 0x3FF
    imm11 = (imm >> 1) & 0x7FF
    j1 = (1 - (i1 ^ s)) & 1
    j2 = (1 - (i2 ^ s)) & 1
    h1 = 0xF000 | (s << 10) | imm10
    h2 = 0xD000 | (j1 << 13) | (j2 << 11) | imm11
    return struct.pack("<HH", h1, h2)


def b_n(src, dst):
    off = dst - (src + 4)
    assert -2048 <= off < 2048 and off % 2 == 0
    return struct.pack("<H", 0xE000 | ((off >> 1) & 0x7FF))


def stub_code():
    a = STUB
    c = b""
    c += struct.pack("<H", 0xB510)            # push {r4, lr}
    c += struct.pack("<H", 0x2001)            # movs r0, #1
    c += bl(a + len(c), 0x08007CDC)           # bl f_7CDC  -> [0x20000E0D] = 1
    lit_at = len(c)
    c += b"\x00\x00"                          # ldr r1, [pc, #x] (below)
    c += struct.pack("<H", 0x2000)            # movs r0, #0
    c += struct.pack("<H", 0x7008)            # strb r0, [r1]      -> BF0 = 0
    c += struct.pack("<H", 0x2001)            # movs r0, #1
    c += struct.pack("<H", 0x7088)            # strb r0, [r1, #2]  -> BF2 = 1
    c += bl(a + len(c), 0x0800E91C)           # bl f_E91C -> [0x20000E2A] = 1
    c += struct.pack("<H", 0xBD10)            # pop {r4, pc}
    while (a + len(c)) % 4:
        c += struct.pack("<H", 0xBF00)        # nop
    lit = len(c)
    c += struct.pack("<I", 0x20000BF0)
    pc = ((a + lit_at + 4) & ~3)
    c = c[:lit_at] + struct.pack("<H", 0x4900 | ((a + lit - pc) // 4)) + c[lit_at + 2:]
    return c


# --knob (patch 2): while the display is remote (after 01) arrows, click and data knob go to the computer.
#  buttons id 0 (click), 4-7 (arrows), 0x30 (click, second contact) -> F0 47 00 24 40 00 02 id val F7 on port 4, no local effect
#  buttons id 8-11 (Preset, Edit, Global, Program Change) and 0x16 (Preview) -> unlock (like 02), then their normal job
#  data knob (id 0x14) -> F0 47 00 24 41 00 02 14 pos F7 (pos +1 right, -1 left, modulo 128), no local effect
HOOKS = [
    (0x08032720, "2de9f0410e4a1278c2b9082806d30b280ed916280cd0302805d00fe0002802d0042800d20ae0def74fff0020bde8f08106460f46fff7d4ff30463946d5f7dabc0d0e0020"),
    (0x08032770, "2de9f041142808d1054b1b782bb94942def760ff0020bde8f081d5f7e6bc00bf0d0e0020"),
]
JUMPS = [
    (0x08008110, "2de9f041", "2af006bb"),  # f_8110 panel buttons -> hook
    (0x08008156, "2de9f041", "2af00bbb"),  # f_8156 knob/encoder -> hook
]


# --chars (patch 5): command 02 with data writes the display's CGRAM (custom characters 0-7)
# with the firmware's own f_1A4D4(address, byte) (LCD command 0x40|addr, then the data); 64 bytes at most.
# Without data it jumps to the unlock routine (0x08032700).
CGRAM_STUB = 0x080327A0
CGRAM_CODE = "65b1402d09d870b50026a15df0b2e7f791fe0136ae42f8d370bd7047fff7a0bf"


# --levels (patch 7): command 03 with 86 bytes = a level 0-8 per LED. The 03 handler (0x0800E1F4) jumps here:
# with length 86 it calls f_80122A8(led, level) for each LED (the function the firmware uses for the
# preset colours: 8-frame patterns from the table at 0x080321CA), then the LEDs belong to the computer (0x20000BF0 = 1).
# Other lengths: the original code (mov r0, sp; movs r1, #0; mov r3, r8; b 0x0800E21C).
LEVELS_STUB = 0x080327C0
LEVELS_CODE = ("562d0fd10026a15d082900d908213046dff76afd0136562ef5d3054801210170dbf7f9bc"
               "684600214346dbf717bd00bff00b0020")
CMD03 = (0x0800E1F4, "68460021", "24f0e4ba")   # mov r0, sp; movs r1, #0 -> b.w 0x080327C0

# --palette (patch 8): same place (0x080327C0), a longer routine (256 bytes):
#  - command 03 whose first byte is 0x70: palette. Byte 2 = first index (17-127), then r g b triplets (0-8).
#    The palette lives in free RAM at 0x20008000 (the firmware's RAM ends at 0x20004FE0, stack included):
#    signature 'MPKP' (0x504B504D), byte 4 = colour count, 3 bytes per colour from 0x20008008. Then it raises
#    the limit of the pad colour parameters (type 59, min/max pair at 0x2000082C) from 16 to 127 and asks
#    for an LED redraw (0x20000BF2 = 1).
#  - 03 with 86 bytes (levels) and the plain 03: as in patch 7.
#  - f_800D8F8 (colour index -> r, g, b levels) jumps to 0x08032862: 0-16 factory table at 0x080321D3,
#    17+ the palette (when signed and loaded), otherwise off as before.
PALETTE_CODE = "2078702816d0562d0fd10026a15d082900d908213046dff767fd0136562ef5d32f4801210170dbf7f6bc684600214346dbf714bd6178112931d31139294b1a682948824202d0186000201871a61caa1e032a1cdb6f291ad201eb4100184408303778082f00d9082707707778082f00d908274770b778082f00d9082787700336033a013118798142e2d91971e0e71748002101707f214170154801218170dbf7babc112804d2134900eb400001440ce011490a68114b9a420fd111380a7990420bd200eb40000144083108784a788b7840ea022040ea034070470020704700bff00b0020008000204d504b502c080020f00b0020d3210308008000204d504b50"
COLOUR_FN = (0x0800D8F8, "0e4908b5", "24f0b3bf")   # ldr r1, [pc, #0x38]; push {r3, lr} -> b.w 0x08032862
VERSION_STR = (0x0800A5B0, b"  Version: Vv.vv\x00\x00\x00\x00", b"  Version: Vv.vv R9\x00")
# --label: the Global page draws one character per column and only up to column 15: limit 16 -> 20
VERSION_COLS = (0x0800A2B8, bytes.fromhex("102c"), bytes.fromhex("142c"))   # cmp r4, #0x10 -> #0x14
# Names in the Edit menu (pad On/Off Color pages): for colours 17+ the menu showed an empty field.
# Jumps from 0x0800C044 (On Color) and 0x0800C096 (Off Color) to 0x080328C0: colours 0-16 as before,
# 17+ = "Custom NNN".
NAMES_CODE = "112801d2d9f7c0bb00f00af8d9f7c7bb112801d2d9f7e1bb00f002f8d9f7e8bbb4f10b010a2903d2062902d210a2555c7047092919d00a23062904d16422b0fbf2f292b10ee0072908d10a280dd3b0fbf3f2b2fbf3f101fb132203e0b0fbf3f202fb13023032154670472025704700bf437573746f6d0000"
NAMES_STUB = 0x080328C0
# (An earlier build jumped to 0x080328CE, 2 bytes before the entry, and the keyboard froze in the Edit
#  menu's colour page. The jumps are now computed with b_w().)
NAMES_ENTRIES = ((0x0800C044, 0x080328C0), (0x0800C096, 0x080328D0))   # On Color, Off Color


# --fine (patch 10, needs --palette): 17 levels per LED instead of 9.
# The firmware sends the state of all LEDs to the keyboard's shift registers over SPI2 with DMA, one frame (11 bytes)
# after the other (IRQ DMA1 ch5 0x080077A4, frame pointer from f_800D5CC); each LED is on in N frames out of 8.
# Here: 16 frames (buffer in free RAM at 0x20008200, 176 bytes) and SPI2 at 1/128 instead of 1/256 (0x0801A100
# movs r0,#0x38 -> #0x30), so the cycle stays at ~220 Hz. Routines from 0x08032940:
#  - f_80122A8(led, level) -> fine: levels 0-16 (16-frame patterns, rotated per LED like the original);
#  - the redraw f_800EF90 calls shim: buttons (LED <32 and >=80) level x2, pads already 0-16;
#  - f_801233C(led, on, first) (bit 03 and 7-bit lights) -> win: windows x2 over 16 frames;
#  - f_800D5CC -> frame: counter mod 16; f_8006EB4 (all off) -> clear on the new buffer;
#  - the 17 factory colours at 0x080321D3 doubled (0-16); palette and level 03 accept 0-16.
FINE_STUB = 0x8032940
FINE_CODE = "000000808080208488884892a4a454aaaaaaaad5dadab6edeeeedefbfefefeffffff0000f0b50d46daf7e6fc041e2adbdaf7f9fda04226dd102d00d91025124830f8150004f00f0300fa03f242ea124296b20e4800ebd40004f00703012202fa03f20021037826fa01f717f0010f01d0934300e0134300f80b3b01311029f1d3034801218170f0bd4029030800820020f00b0020202801d3502803d34900102900d91021fff7bebff0b50d461646daf7a3fc041e22dbdaf7b6fda0421eddaf19082f18d86d007600af190d4800ebd40004f00703012202fa03f200210378b14203d3b94201d2934300e0134300f80b3b01311029f2d3034801218170f0bd00bf00820020f00b00200549c878013000f00f00c8700b22034900fb0210704700bff00b00200082002010b5ff22b0210548d3f7c8fb56210448d3f7cbfb03490120887010bd00820020301a0020f00b0020"
FINE_SYMS = {"pat": 134424896, "fine": 134424932, "shim": 134425044, "win": 134425064, "frame": 134425160, "clear": 134425192}
FINE_SPI = (0x0801A100, bytes.fromhex("3820"), bytes.fromhex("3020"))
FINE_COLOURS = 0x080321D3


def b_w(src, dst):
    h1, h2 = struct.unpack("<HH", bl(src, dst))
    return struct.pack("<HH", h1, h2 & ~0x4000)   # B.W (T4): bit 14 of the second half cleared


def cmd02_code(target=STUB):
    c = bl(CMD02, target)                     # bl stub
    c += b_n(CMD02 + 4, 0x0800E1D6)           # b end of command (as before)
    return c


def parse(d):
    assert d[:5] == HDR and d[-1] == 0xF7, "this does not look like the firmware .syx"
    return d[5:-1].decode("ascii").split("\r\n")


def rec(n_addr, t, data):
    body = bytes([len(data), (n_addr >> 8) & 0xFF, n_addr & 0xFF, t]) + data
    ck = (-sum(body)) & 0xFF
    return ":" + (body + bytes([ck])).hex().upper()


SPLIT = (0x0800EAD8, "06d9", "00bf")  # f_EAD0 "split on": drops the model check (MPK261 only), so it works on the MPK249 too


SPLIT261 = (0x0800D48E, "0124", "0224")  # f_D48C: movs r4,#1 -> #2 = two keyboard zones like the MPK261: split and its menu pages


ORIGINAL_SYX_SHA256 = "1b3af40f844e040854375f28df0ff587a80ebcbff47714f0eba548d1abe6510b"
LEVELS = {
    "basic": ("knob", "label"),
    "advanced": ("knob", "chars", "split261", "label"),
    "full": ("knob", "chars", "split261", "levels", "palette", "label", "fine"),
}
FULL = LEVELS["full"]


def load_image(d):
    img, base = {}, 0
    for l in parse(d):
        if not l:
            continue
        raw = bytes.fromhex(l[1:])
        assert sum(raw) & 0xFF == 0, "bad line checksum in the original file"
        n, a, t = raw[0], (raw[1] << 8) | raw[2], raw[3]
        if t == 4:
            base = ((raw[4] << 8) | raw[5]) << 16
        elif t == 0:
            for i in range(n):
                img[base + a + i] = raw[4 + i]
    return img


def patch_image(img, knob=False, relative=False, split=False, chars=False, split261=False, levels=False,
                palette=False, label=False, fine=False, nonames=False):
    """Patches the image in place and returns the bytes of the new routines (from STUB)."""
    knob = knob or relative
    old = bytes(img[CMD02 + i] for i in range(6))
    assert old == bytes.fromhex("0020F9F778FD"), "not the expected firmware 1.02 (command 02): %s" % old.hex()
    assert all((STUB + i) not in img for i in range(64)), "the routine area is already used"
    assert not chars or knob, "--chars needs --knob (or --relative)"
    assert not levels or chars, "--levels needs --chars"
    assert not palette or levels, "--palette needs --levels"
    assert not fine or palette, "--fine needs --palette"
    assert not (split and split261), "--split261 replaces --split"
    patches = []
    if palette:
        a, old_hex, new_hex = COLOUR_FN
        patches.append((a, bytes.fromhex(old_hex), bytes.fromhex(new_hex)))
        if not nonames:
            patches += [(src, bytes.fromhex("11280ad2"), b_w(src, dst)) for src, dst in NAMES_ENTRIES]
    if label:
        patches += [VERSION_STR, VERSION_COLS]
    if fine:
        ys = FINE_SYMS
        patches += [(0x080122A8, bytes.fromhex("70b50d46"), b_w(0x080122A8, ys["fine"])),
                    (0x0801233C, bytes.fromhex("2de9f041"), b_w(0x0801233C, ys["win"])),
                    (0x0800D5CC, bytes.fromhex("0949084a"), b_w(0x0800D5CC, ys["frame"])),
                    (0x08006EB4, bytes.fromhex("10b5ff22"), b_w(0x08006EB4, ys["clear"])),
                    (0x0800EFA8, bl(0x0800EFA8, 0x080122A8), bl(0x0800EFA8, ys["shim"])),
                    FINE_SPI]
        old_tab = bytes(img[FINE_COLOURS + i] for i in range(51))
        assert max(old_tab) <= 8, "unexpected colour table"
        patches.append((FINE_COLOURS, old_tab, bytes(2 * v for v in old_tab)))
    if levels:
        a, old_hex, new_hex = CMD03
        patches.append((a, bytes.fromhex(old_hex), bytes.fromhex(new_hex)))
    for on, (a, old_hex, new_hex) in ((split, SPLIT), (split261, SPLIT261)):
        if on:
            patches.append((a, bytes.fromhex(old_hex), bytes.fromhex(new_hex)))
    if knob:
        patches += [(a, bytes.fromhex(o), bytes.fromhex(n)) for a, o, n in JUMPS]
    for a, old, new in patches:
        assert len(old) == len(new)
        cur = bytes(img[a + i] for i in range(len(old)))
        assert cur == old, "unexpected bytes at %08X: %s" % (a, cur.hex())
        for i, b in enumerate(new):
            img[a + i] = b
    new02 = cmd02_code(CGRAM_STUB if chars else STUB)
    for i, b in enumerate(new02):
        img[CMD02 + i] = b
    blob = bytearray(stub_code())
    if knob:
        for a, h in HOOKS:
            if relative and a == 0x08032770:
                assert h[28:32] == "4942"            # negs r1, r1 -> negs r1, r2: the delta instead of the position
                h = h[:28] + "5142" + h[32:]
            code = bytes.fromhex(h)
            off = a - STUB
            blob += b"\xFF" * (off - len(blob))
            blob[off:off + len(code)] = code

    def put(at, code):
        nonlocal blob
        off = at - STUB
        assert len(blob) <= off
        blob += b"\xFF" * (off - len(blob))
        blob += code
    if chars:
        put(CGRAM_STUB, bytes.fromhex(CGRAM_CODE))
    if levels:
        code = bytes.fromhex(PALETTE_CODE if palette else LEVELS_CODE)
        if fine:
            h = code.hex()                           # levels and palette: limit 16 instead of 8
            assert h.count("082900d90821") == 1 and h.count("082f00d90827") == 3
            code = bytes.fromhex(h.replace("082900d90821", "102900d91021").replace("082f00d90827", "102f00d91027"))
        put(LEVELS_STUB, code)
    if palette and not nonames:
        put(NAMES_STUB, bytes.fromhex(NAMES_CODE))
    if fine:
        put(FINE_STUB, bytes.fromhex(FINE_CODE))
    for i in range(len(blob)):
        assert (STUB + i) not in img
    return bytes(blob)


def write_syx(d, img, stub):
    out, base = [], 0
    for l in parse(d):
        if not l:
            out.append(l)
            continue
        raw = bytes.fromhex(l[1:])
        n, a, t = raw[0], (raw[1] << 8) | raw[2], raw[3]
        if t == 4:
            base = ((raw[4] << 8) | raw[5]) << 16
        if t == 0:
            l = rec(a, 0, bytes(img[base + a + i] for i in range(n)))
        out.append(l)
        if t == 0 and base + a + n == 0x080326D0:    # after the last line of the main block: the new routines
            for k in range(0, len(stub), 16):
                addr = STUB + k
                assert addr >> 16 == base >> 16
                out.append(rec(addr & 0xFFFF, 0, stub[k:k + 16]))
    res = HDR + "\r\n".join(out).encode("ascii") + b"\xF7"
    assert all(b < 0x80 for b in res[1:-1])
    return res


def syx_from_upd(u):
    """The firmware .syx inside an Akai .upd: blocks of [32-bit length][data]."""
    i = u.find(HDR)
    assert i > 4, "no firmware inside this .upd"
    n = struct.unpack("<I", u[i - 4:i])[0]
    assert u[i + n - 1] == 0xF7, "unexpected .upd layout"
    return u[i:i + n]


def make_upd(u, orig_syx, new_syx):
    i = u.find(orig_syx)
    assert i > 4 and struct.unpack("<I", u[i - 4:i])[0] == len(orig_syx), "unexpected .upd"
    return u[:i - 4] + struct.pack("<I", len(new_syx)) + new_syx + u[i + len(orig_syx):]


def patch_syx(d, **flags):
    sha = hashlib.sha256(d).hexdigest()
    assert sha == ORIGINAL_SYX_SHA256, ("this is not the original Akai firmware 1.02 (SHA-256 %s). Start from the "
                                        "official file, not from an already patched one." % sha)
    img = load_image(d)
    stub = patch_image(img, **flags)
    return write_syx(d, img, stub)


def changed_runs(d, flags):
    orig = load_image(d)
    img = dict(orig)
    stub = patch_image(img, **flags)
    for i, b in enumerate(stub):
        img[STUB + i] = b
    runs, cur = [], None
    for a in sorted(img):
        if orig.get(a) == img[a]:
            cur = None
            continue
        if cur is not None and a == cur[0] + len(cur[1]):
            cur[1].append(img[a])
        else:
            cur = (a, bytearray([img[a]]))
            runs.append(cur)
    return runs, hashlib.sha256(write_syx(d, img, stub)).hexdigest()


def export_changes(d, path):
    """C++ header for the plugin: the bytes each level writes (address, data), no Akai code."""
    with open(path, "w") as f:
        f.write("// Generated by tools/firmware/mpk249_fw_patch.py --export. Do not edit.\n")
        f.write("#pragma once\n#include <cstdint>\n\nnamespace fwpatch\n{\n")
        f.write('constexpr const char* kOriginalSha256 = "%s";\n' % ORIGINAL_SYX_SHA256)
        f.write("constexpr uint32_t kStub = 0x%08X, kStubAfter = 0x080326D0;\n" % STUB)
        f.write("struct Run { uint32_t address; const char* hex; };\n")
        names = []
        for level, parts in LEVELS.items():
            runs, sha = changed_runs(d, {k: True for k in parts})
            f.write("constexpr Run kRuns_%s[] = {\n" % level)
            for a, data in runs:
                f.write('    { 0x%08X, "%s" },\n' % (a, bytes(data).hex()))
            f.write("};\n")
            names.append((level, sha, len(runs)))
            print("%s: %d runs, %d bytes" % (level, len(runs), sum(len(r[1]) for r in runs)))
        f.write("struct Level { const char* name; const char* patchedSha256; const Run* runs; int count; };\n")
        f.write("constexpr Level kLevels[] = {\n")
        for level, sha, n in names:
            f.write('    { "%s", "%s", kRuns_%s, %d },\n' % (level, sha, level, n))
        f.write("};\n}\n")
    print("Wrote", path)


FLAG_NAMES = {"knob": ("--knob", "--manopola"), "relative": ("--relative", "--relativa"), 
              "chars": ("--chars", "--caratteri"), "split261": ("--split261",), "levels": ("--levels", "--luci"),
              "palette": ("--palette", "--tavolozza"), "label": ("--label", "--etichetta"), "fine": ("--fine",),
              "nonames": ("--nonames", "--senzanomi")}


def main(argv):
    if "--help" in argv or "-h" in argv:
        print(__doc__)
        return 0
    flags = {k: any(n in argv for n in names) for k, names in FLAG_NAMES.items()}
    # A level (--basic, --advanced, --full; --full when nothing is given), or single parts
    # for development (--knob, --chars, --levels, --palette, --fine, --label, --nonames, --split261).
    level = next((l for l in LEVELS if "--" + l in argv), None)
    parts = [k for k in flags if flags[k] and k != "relative"]
    if level or not parts:
        for k in LEVELS[level or "full"]:
            flags[k] = True
    export = "--export" in argv
    known = {n for names in FLAG_NAMES.values() for n in names} | {"--" + l for l in LEVELS} | {"--export"}
    unknown = [a for a in argv if a.startswith("--") and a not in known]
    args = [a for a in argv if not a.startswith("--")]
    if unknown or len(args) not in (2, 4) or (export and len(args) != 2):
        print(__doc__)
        if unknown:
            print("Unknown option:", " ".join(unknown))
        return 1
    src = open(args[0], "rb").read()
    is_upd = not src.startswith(HDR)
    d = syx_from_upd(src) if is_upd else src
    if export:
        export_changes(d, args[1])
        return 0
    try:
        res = patch_syx(d, **flags)
    except AssertionError as e:
        print("Error:", e)
        return 1
    on = [k for k, v in flags.items() if v]
    if is_upd:
        open(args[1], "wb").write(make_upd(src, d, res))
    else:
        open(args[1], "wb").write(res)
        if len(args) == 4:
            open(args[3], "wb").write(make_upd(open(args[2], "rb").read(), d, res))
            print("Wrote", args[3])
    print("Wrote %s with: %s" % (args[1], ", ".join(["unlock"] + on)))
    print("SHA-256 of the patched firmware:", hashlib.sha256(res).hexdigest())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
