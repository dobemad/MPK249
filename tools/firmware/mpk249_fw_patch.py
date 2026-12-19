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
  --full      + 17 brightness levels for every LED; a base palette with names: pad colours
              17-86 = Live's 70 clip colours, 87-111 extra colours, in the Edit menu
              by name also without Live; the script can change them (127 = its own). The default.

Option:
  --relative  the data knob sends +1 / -1 instead of a position (no dead first click).
              Not yet tried on a keyboard. Set KNOB_RELATIVE = True in MPKReborn.py with it.

Recovery: switch the keyboard on while holding the data knob pressed (Push to Enter):
"Emergency Updater" appears; start the Akai updater, release the knob when it is ready and
flash the original .upd (or a patched one).

What the patch changes: a few bytes in the handlers of SysEx 02/03, in the panel button and
knob handlers and in the LED driver, plus new routines in unused flash (0x08032700-0x080333FF).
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
# The page draws the string one character per column (0x0800D2B0: ldrsb r0, [r0, r4]), never as a C string,
# so all 20 columns are text: a 0x00 at column 19 showed custom character 0 (the script's bar) after R9.
VERSION_STR = (0x0800A5B0, b"  Version: Vv.vv\x00\x00\x00\x00", b"  Version: Vv.vv R9 ")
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


# --fine (needs --palette): 33 levels per LED (0-32) instead of 9 (0-8).
# The firmware sends the state of all LEDs to the keyboard's shift registers over SPI2 with DMA, one frame (11 bytes)
# after the other (IRQ DMA1 ch5 0x080077A4, frame pointer from f_800D5CC); each LED is on in N frames out of 8.
# Here: 32 frames (buffer in free RAM at 0x20008200, 352 bytes) and SPI2 at 1/64 instead of 1/256 (0x0801A100
# movs r0,#0x38 -> #0x28), so the cycle stays at ~220 Hz (~4.5% CPU for the IRQ). The same SPI transfer reads only
# the panel buttons (DMA1 ch4); keys and pads are read elsewhere. Routines from 0x08033200 (source: fine_asm.py):
#  - f_80122A8(led, level) -> fine: levels 0-32 (32-frame patterns, rotated per LED like the original);
#  - the redraw f_800EF90 calls shim: buttons (LED <32 and >=80) level x4, pads already 0-32;
#  - f_801233C(led, on, first) (bit 03 and 7-bit lights) -> win: windows x4 over 32 frames;
#  - f_800D5CC -> frame: counter mod 32; f_8006EB4 (all off) -> clear on the new buffer;
#  - the 17 factory colours at 0x080321D3 x4 (0-32); palette and level 03 accept 0-32.
# (Up to 13 Dec 2026, sblocco11-13: 16 frames, levels 0-16, SPI 1/128, routines at 0x08032940.)
FINE_STUB = 0x08033200
FINE_FRAMES = 32
FINE_CODE = "0000000000000080008000800004208080808080401008822084208410224488888888888844229148924892244992a4a4a4a4a494524aa954aa54aa5455aaaaaaaaaaaaaaaa55d5aad5aad56aadb5d6dadadadadab66ddbb6edb6ed76bbddeeeeeeeeeeeeddbbf7defbdefbbeeff7fdfefefefefefbdffffefffefffefffffffffffffff0b50d46daf756f8041e27dbdaf769f9a04223dd202d00d92025384850f8250004f01f0360fa03f6354800ebd40004f00703012202fa03f20021037826fa01f717f0010f01d0934300e0134300f80b3b01312029f1d32b4801218170f0bd202801d3502803d38900202900d92021c7e7f0b50d461646daf71df8041e22dbdaf730f9a0421eddaf19082f18d8ad00b600af191b4800ebd40004f00703012202fa03f200210378b14203d3b94201d2934300e0134300f80b3b01312029f2d3114801218170f0bd0f49c878013000f01f00c8700b220a4900fb0210704710b5ff224ff4b0710648d2f74bff56210648d2f74eff04490120887010bd00bf0032030800820020f00b0020301a0020"
FINE_SYMS = {'pat': 134427136, 'fine': 134427268, 'shim': 134427362, 'win': 134427380, 'frame': 134427466, 'clear': 134427488}
FINE_SPI = (0x0801A100, bytes.fromhex("3820"), bytes.fromhex("2820"))
FINE_COLOURS = 0x080321D3


# --colours (full): a base palette and colour names in flash, so the keyboard has colours 17+ from power on,
# without Live. 17-86 = Live's 70 clip colours (color_index 0-69) as tuned on the pads by eye (taratura_colori.py,
# levels 0-16); 87+ = extra colours chosen to look clearly different from all the others (computed on a model of
# the pad LEDs fitted to the tuning). Each colour has a name (9 letters at most) shown in the Edit menu
# (pad On / Off Color). Colours after the last one (up to 127) stay free for the script (127 = its dynamic colour).
#  - f_800D714 (max of a parameter) -> maxfn: pad colours (type 59) 0-127 from boot (SysEx, RAM writes);
#  - the Edit menu (0x0801926C) -> menumax: pad colours stop at the last colour with a name;
#  - f_800D8F8 (colour -> r, g, b) -> look: 0-16 factory, 17+ the palette loaded by the script (if any) else flash;
#  - the first palette command (03 70) copies the flash palette to RAM first (sign), so the script changes only
#    the colours it sends;
#  - the Edit menu's name of 17+ -> name: the table, else "Custom NNN" as before.
BASE_COLOURS = [
    ('Rose',      15,  4,  4),   # 17 Live 0
    ('Apricot',   11,  5,  1),   # 18 Live 1
    ('Mustard',    9,  4,  0),   # 19 Live 2
    ('Lemon',     12, 10,  2),   # 20 Live 3
    ('Lime',       8, 12,  0),   # 21 Live 4
    ('Neon Grn',   0, 12,  0),   # 22 Live 5
    ('Mint',       0, 12,  4),   # 23 Live 6
    ('Turquoise',  2, 12,  8),   # 24 Live 7
    ('Sky',        6,  7, 10),   # 25 Live 8
    ('Cornflowr',  2,  4, 10),   # 26 Live 9
    ('Periwinkl',  6,  3, 10),   # 27 Live 10
    ('Orchid',    10,  2, 12),   # 28 Live 11
    ('Raspberry', 10,  1,  5),   # 29 Live 12
    ('White',     13, 12, 10),   # 30 Live 13
    ('Scarlet',   12,  0,  0),   # 31 Live 14
    ('Tangerine', 12,  3,  0),   # 32 Live 15
    ('Walnut',     5,  4,  0),   # 33 Live 16
    ('Canary',    14, 11,  0),   # 34 Live 17
    ('Spring',     4, 12,  2),   # 35 Live 18
    ('Grass',      3,  8,  0),   # 36 Live 19
    ('Teal',       2,  8,  4),   # 37 Live 20
    ('Cyan',       2,  6,  8),   # 38 Live 21
    ('Azure',      0,  4,  8),   # 39 Live 22
    ('Ocean',      0,  2,  5),   # 40 Live 23
    ('Violet',     8,  2, 14),   # 41 Live 24
    ('Mauve',     10,  2,  8),   # 42 Live 25
    ('Fuchsia',   12,  0,  6),   # 43 Live 26
    ('Silver',     8,  8,  7),   # 44 Live 27
    ('Coral',     11,  2,  2),   # 45 Live 28
    ('Peach',     12,  5,  3),   # 46 Live 29
    ('Sand',      10,  6,  3),   # 47 Live 30
    ('Cream',     10, 12,  5),   # 48 Live 31
    ('Pistachio',  8, 10,  3),   # 49 Live 32
    ('Celery',    10, 12,  1),   # 50 Live 33
    ('Sage',       8, 12,  4),   # 51 Live 34
    ('Pale Mint', 10, 11,  8),   # 52 Live 35
    ('Pale Sky',   9, 12, 10),   # 53 Live 36
    ('Pale Blue',  8,  6,  8),   # 54 Live 37
    ('Lilac',      9,  6, 11),   # 55 Live 38
    ('Lavender',  10,  4, 10),   # 56 Live 39
    ('Pearl',     10,  8,  8),   # 57 Live 40
    ('Lt Grey',    6,  7,  5),   # 58 Live 41
    ('Dusty Pnk',  8,  3,  4),   # 59 Live 42
    ('Caramel',    9,  4,  3),   # 60 Live 43
    ('Taupe',      6,  4,  3),   # 61 Live 44
    ('Khaki',      8,  8,  2),   # 62 Live 45
    ('Apple',      7,  8,  0),   # 63 Live 46
    ('Fern',       6, 10,  2),   # 64 Live 47
    ('Seafoam',    6, 11,  8),   # 65 Live 48
    ('Steel',      5,  6,  7),   # 66 Live 49
    ('Denim',      2,  4,  5),   # 67 Live 50
    ('Slate Blu',  4,  4,  8),   # 68 Live 51
    ('Heather',    6,  3,  6),   # 69 Live 52
    ('Dusty Lil',  8,  4,  6),   # 70 Live 53
    ('Mulberry',   6,  1,  2),   # 71 Live 54
    ('Mid Grey',   3,  3,  2),   # 72 Live 55
    ('Crimson',    5,  0,  0),   # 73 Live 56
    ('Rust',       7,  1,  0),   # 74 Live 57
    ('Cocoa',      3,  1,  0),   # 75 Live 58
    ('Gold',      10,  6,  0),   # 76 Live 59
    ('Olive',      6,  6,  0),   # 77 Live 60
    ('Leaf',       3,  6,  1),   # 78 Live 61
    ('Jade',       0,  5,  4),   # 79 Live 62
    ('Petrol',     1,  3,  3),   # 80 Live 63
    ('Navy',       0,  0,  6),   # 81 Live 64
    ('Cobalt',     2,  2,  6),   # 82 Live 65
    ('Indigo',     2,  0,  7),   # 83 Live 66
    ('Plum',       6,  0,  7),   # 84 Live 67
    ('Cerise',    10,  0,  2),   # 85 Live 68
    ('Dk Grey',    1,  1,  1),   # 86 Live 69
    ('Deep Blue',  0,  1,  8),   # 87
    ('Ruby',      15,  0,  1),   # 88
    ('Magenta',   16,  0, 16),   # 89
    ('Royal Blu',  0,  1, 16),   # 90
    ('Tomato',    16,  2,  1),   # 91
    ('Emerald',    0, 16,  3),   # 92
    ('Cerulean',   0, 11, 16),   # 93
    ('Ice',        4, 16, 16),   # 94
    ('Acid',       5, 16,  0),   # 95
    ('Bubblegum', 16,  3,  6),   # 96
    ('Bluebell',   3,  4, 16),   # 97
    ('Forest',     0,  6,  1),   # 98
    ('Iris',       2,  2, 15),   # 99
    ('Thistle',   16, 12, 16),   # 100
    ('Pale Jade',  5, 16,  7),   # 101
    ('Dk Green',   0,  7,  0),   # 102
    ('Glacier',    3,  9, 16),   # 103
    ('Flame',     16,  2,  0),   # 104
    ('Amethyst',  10,  1, 16),   # 105
    ('Dk Violet',  3,  1,  7),   # 106
    ('Terracota', 12,  3,  1),   # 107
    ('Baby Blue',  7, 13, 16),   # 108
    ('Aquamarin',  0, 16,  9),   # 109
    ('Peony',     16,  5, 16),   # 110
    ('Blush',     16,  7,  8),   # 111
]
COLOURS_AT = 0x08032AA0
# made with tools/firmware/colours_asm.py (Keystone) for len(BASE_COLOURS) colours; run it again if the count changes
COLOURS_CODE = "304951f830003b2804d02f4901eb4000407870477f2070472a4951f830003b2804d0294901eb4000407870476f207047112804d2254900eb4000014413e0113823490a68234b9a4207d10a79904204d200eb40000144083105e05f280bd21e4900eb4000014408784a788b7840ea022040ea03407047002070470eb518600833154940f24d1240f21d1c013a0020624500d2885c9854002af7d10ebc5f20187100bda4f10b010a2909d2a0f111025f2a06d202eb8202094b03eb42035d5c7047fff7bebe9ca60108b6070020d3210308008000204d504b50942b0308b42c0308a02a0308b82a0308d02a03081a2b0308422b0308"
COLOURS_SYMS = {'maxfn': 134425248, 'menumax': 134425272, 'look': 134425296, 'sign': 134425370, 'name': 134425410}
COLOURS_PAL, COLOURS_NAMES = 0x08032B94, 0x08032CB4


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
    "full": ("knob", "chars", "split261", "levels", "palette", "label", "fine", "colours"),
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
                palette=False, label=False, fine=False, nonames=False, colours=False):
    """Patches the image in place and returns the bytes of the new routines (from STUB)."""
    knob = knob or relative
    old = bytes(img[CMD02 + i] for i in range(6))
    assert old == bytes.fromhex("0020F9F778FD"), "not the expected firmware 1.02 (command 02): %s" % old.hex()
    assert all((STUB + i) not in img for i in range(64)), "the routine area is already used"
    assert not chars or knob, "--chars needs --knob (or --relative)"
    assert not levels or chars, "--levels needs --chars"
    assert not palette or levels, "--palette needs --levels"
    assert not fine or palette, "--fine needs --palette"
    assert not colours or (fine and not nonames), "--colours needs --fine and the names"
    assert not (split and split261), "--split261 replaces --split"
    patches = []
    if palette:
        a, old_hex, new_hex = COLOUR_FN
        new = b_w(a, COLOURS_SYMS["look"]) if colours else bytes.fromhex(new_hex)
        patches.append((a, bytes.fromhex(old_hex), new))
    if colours:
        patches += [(0x0800D714, bytes.fromhex("034951f8"), b_w(0x0800D714, COLOURS_SYMS["maxfn"])),
                    (0x0801926C, bl(0x0801926C, 0x0800D714), bl(0x0801926C, COLOURS_SYMS["menumax"]))]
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
        patches.append((FINE_COLOURS, old_tab, bytes(FINE_FRAMES // 8 * v for v in old_tab)))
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
            h = code.hex()                           # levels and palette: limit 32 instead of 8
            assert h.count("082900d90821") == 1 and h.count("082f00d90827") == 3
            m = "%02x" % FINE_FRAMES
            code = bytes.fromhex(h.replace("082900d90821", m + "2900d9" + m + "21")
                                 .replace("082f00d90827", m + "2f00d9" + m + "27"))
        if colours:                              # the first palette command copies the flash palette (sign)
            at = 0x08032806 - LEVELS_STUB
            assert code[at:at + 6] == bytes.fromhex("186000201871")
            code = code[:at] + bl(0x08032806, COLOURS_SYMS["sign"]) + bytes.fromhex("00bf") + code[at + 6:]
        put(LEVELS_STUB, code)
    if palette and not nonames:
        code = bytes.fromhex(NAMES_CODE)
        if colours:                              # names of 17+ from the table
            for at in (0x080328C8, 0x080328D8):
                o = at - NAMES_STUB
                assert code[o:o + 4] == bl(at, 0x080328E0)
                code = code[:o] + bl(at, COLOURS_SYMS["name"]) + code[o + 4:]
        put(NAMES_STUB, code)
    if colours:
        n = len(BASE_COLOURS)
        assert all(len(name) <= 9 and max(rgb) <= 16 for name, *rgb in BASE_COLOURS)
        put(COLOURS_AT, bytes.fromhex(COLOURS_CODE))
        assert 16 + n <= 126 and COLOURS_SYMS["menumax"] and COLOURS_NAMES + 10 * n < 0x08033800
        put(COLOURS_PAL, bytes(FINE_FRAMES // 16 * v for name, *rgb in BASE_COLOURS for v in rgb))   # 0-16 -> 0-32
        put(COLOURS_NAMES, b"".join(name.ljust(10).encode("ascii") for name, *rgb in BASE_COLOURS))
        assert COLOURS_NAMES + 10 * n <= FINE_STUB
    if fine:
        put(FINE_STUB, bytes.fromhex(FINE_CODE))
        assert FINE_STUB + len(bytes.fromhex(FINE_CODE)) < 0x08033800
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
              "nonames": ("--nonames", "--senzanomi"), "colours": ("--colours",)}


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
