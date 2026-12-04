"""Map between a preset dump (cmd 0x10, 1555 bytes) and the active preset's RAM on an MPK249.

The keyboard keeps the active preset in RAM as one array per field ("structure of
arrays"): e.g. the note of pads 1..64 at 0x3BC..0x3FB. Writing that RAM with SysEx
cmd 0x31 changes the keyboard at once and saves nothing (re-selecting the preset or
switching off brings back the stored copy). Map measured on an MPK249 on 3 Dec 2026;
the MPK261 and MPK225 may differ, so the app only offers Send live for the MPK249.

The preset-wide settings (keyboard, wheels, pedals, tempo, arp) are written too, see
SETTINGS_RAM.
"""
from mpk2_preset import PAD_OFFSET, PAD_SIZE, KNOB_OFFSET, KNOB_SIZE, FADER_OFFSET, FADER_SIZE, \
    SWITCH_OFFSET, DAW_OFFSET, CONTROL_SIZE

RAM_SIZE = 0x600
NAME_RAM, NAME_DUMP, NAME_LEN = 0x000, 0x08, 8

# (dump offset of control 1, record size, number of controls, RAM address of field 0, 1, 2 ...)
GROUPS = (
    (PAD_OFFSET, PAD_SIZE, 64, (0x33C, 0x37C, 0x3BC, 0x53C, 0x3FC, 0x43C, 0x47C, 0x4BC, 0x4FC, 0x57C, 0x5BC)),
    (KNOB_OFFSET, KNOB_SIZE, 24, (0x264, 0x27C, 0x294, 0x2AC, 0x2C4, 0x324, 0x2DC, 0x2F4, 0x30C)),
    (FADER_OFFSET, FADER_SIZE, 24, (0x1D4, 0x1EC, 0x204, 0x21C, 0x234, 0x24C)),
    (SWITCH_OFFSET, CONTROL_SIZE, 24, (0x09C, 0x0B4, 0x0CC, 0x0E4, 0x0FC, 0x114, 0x12C, 0x15C, 0x144,
                                       0x174, 0x18C, 0x1A4, 0x1BC)),
    (DAW_OFFSET, CONTROL_SIZE, 5, (0x05B, 0x060, 0x065, 0x06A, 0x06F, 0x074, 0x079, 0x083, 0x07E,
                                   0x088, 0x08D, 0x092, 0x097)),
)


def ram_to_dump_offsets():
    """{RAM address: dump offset} for every mapped byte."""
    m = {NAME_RAM + i: NAME_DUMP + i for i in range(NAME_LEN)}
    for dump_off, size, count, fields in GROUPS:
        for f, base in enumerate(fields):
            for i in range(count):
                m[base + i] = dump_off + i * size + f
    return m


RAM_MAP = ram_to_dump_offsets()


# Preset-wide settings in the active preset's RAM: RAM address -> dump offset. Layout of the
# MPK261 preset edit buffer (hypercube-software/Audio-Workshops, MPK-261.mmap), same on the
# MPK249: checked against a RAM read of an MPK249 (tests/data/preset01_ram.bin) and against
# HEADER_MAP. Left out: split (an MPK249 ignores it), the unknown flags, and MIDI to DIN of
# mod wheel and pitch bend (the two sources disagree on their RAM address).
SETTINGS_RAM = {
    0x008: 0x11, 0x009: 0x12,                               # tempo (2 x 7 bits)
    0x00D: 0x14, 0x00E: 0x15, 0x00F: 0x16, 0x010: 0x17,     # time division, note repeat mode, gate, swing
    0x012: 0x5DE, 0x013: 0x5E0, 0x014: 0x5E3, 0x015: 0x5E4, # arp type, range, pattern, length
    0x016: 0x1D, 0x017: 0x1E, 0x018: 0x1F, 0x01A: 0x21, 0x01B: 0x23, 0x01C: 0x22,  # keyboard, transport
    0x028: 0x24, 0x029: 0x25, 0x02A: 0x26, 0x02B: 0x27,     # mod wheel
    0x030: 0x29,                                            # pitch bend channel
    0x038: 0x2C, 0x039: 0x2D, 0x03A: 0x2E, 0x03B: 0x2F, 0x03E: 0x30,  # expression pedal
    0x03F: 0x31, 0x040: 0x37, 0x041: 0x32, 0x042: 0x38, 0x043: 0x33, 0x044: 0x39,  # footswitches
    0x045: 0x34, 0x046: 0x3A, 0x049: 0x36, 0x04A: 0x3C,
}
RAM_STEPS, DUMP_STEPS = 0x04B, 0x5E5   # arp steps: 1 byte per step in RAM, 4 bits per byte in the dump


def dump_to_ram(dump, settings=True):
    """{RAM address: value} for the mapped bytes of a preset dump (controls, name and,
    with settings=True, the preset-wide settings)."""
    values = {a: dump[p] for a, p in RAM_MAP.items()}
    if settings:
        values.update({a: dump[p] for a, p in SETTINGS_RAM.items()})
        values.update({RAM_STEPS + i: (dump[DUMP_STEPS + i // 4] >> (i % 4)) & 1 for i in range(16)})
    return values


def live_messages(dump, model_id=0x24, chunk=64):
    """SysEx cmd 0x31 messages that write the dump into the active preset's RAM."""
    values = dump_to_ram(dump)
    addrs = sorted(values)
    msgs, i = [], 0
    while i < len(addrs):
        start, data = addrs[i], []
        while i < len(addrs) and addrs[i] == start + len(data) and len(data) < chunk:
            data.append(values[addrs[i]]); i += 1
        n = len(data)
        msgs.append([0xF0, 0x47, 0x00, model_id, 0x31, ((n + 3) >> 7) & 0x7F, (n + 3) & 0x7F, n,
                     (start >> 7) & 0x7F, start & 0x7F] + data + [0xF7])
    return msgs


# Preset-wide settings: RAM address -> dump offset(s). Found by reading the RAM of all 30
# presets of an MPK249 and comparing it with their dumps (3 Dec 2026). Only bytes that
# differ between presets could be placed; the two groups in brackets always had equal
# values, so their order is the probable one (same order in RAM and dump).
# Used only to read (Get live); Send live does not write these.
HEADER_MAP = {
    0x008: (0x11,), 0x009: (0x12,), 0x00D: (0x14,), 0x00F: (0x16, 0x5E1), 0x010: (0x17, 0x5E2),
    0x012: (0x5DE,), 0x013: (0x5E0,), 0x016: (0x1D,), 0x017: (0x1E,), 0x01B: (0x23,), 0x01D: (0x5F7,),
    # [probable order]
    0x01A: (0x21,), 0x02E: (0x28,), 0x036: (0x2A,), 0x03E: (0x30,), 0x049: (0x36,), 0x04A: (0x3C,),
    0x028: (0x24,), 0x030: (0x29,), 0x038: (0x2C,), 0x041: (0x32,), 0x042: (0x38,),
}
# From the MPK261 memory map (hypercube-software/Audio-Workshops), same layout on the MPK249:
# note repeat mode, arp pattern on/off and length, keyboard aftertouch, footswitch modes.
HEADER_MAP.update({0x00E: (0x15,), 0x014: (0x5E3,), 0x015: (0x5E4,), 0x018: (0x1F,),
                   0x045: (0x34,), 0x046: (0x3A,)})
# Arp pattern steps: 1 byte per step in RAM (0x04B-0x05A), 1 bit per step in the dump
# (0x5E5-0x5E8, 4 steps in the low bits of each byte, step 1 = bit 0 as in mpk2_preset).
RAM_ARP_STEPS = 0x04B
DUMP_ARP_STEPS = 0x5E5


def ram_to_dump(ram, template, slot=None):
    """Rebuild a preset dump from the active preset's RAM (bytes 0x000-0x5FF).

    Name and controls come from the RAM; everything not mapped (header, preset-wide
    settings) comes from `template`, a real dump. `slot` (1-30) sets byte 7.
    """
    dump = bytearray(template)
    for a, p in RAM_MAP.items():
        dump[p] = ram[a]
    for a, offsets in HEADER_MAP.items():
        for p in offsets:
            dump[p] = ram[a]
    for b in range(4):
        dump[DUMP_ARP_STEPS + b] = sum(1 << i for i in range(4) if ram[RAM_ARP_STEPS + b * 4 + i])
    if slot is not None:
        dump[7] = slot
    return bytes(dump)


def read_request(addr, n=64, model_id=0x24):
    """SysEx cmd 0x21: read n bytes of the active preset's RAM. Answer: cmd 0x31 + data."""
    return [0xF0, 0x47, 0x00, model_id, 0x21, 0x00, 0x03, n, (addr >> 7) & 0x7F, addr & 0x7F, 0xF7]


def read_global_request(addr, n=64, model_id=0x24):
    """SysEx cmd 0x20: read global RAM. Byte 0x0001 = active preset (0 = preset 1)."""
    return [0xF0, 0x47, 0x00, model_id, 0x20, 0x00, 0x03, n, (addr >> 7) & 0x7F, addr & 0x7F, 0xF7]


def parse_read_answer(msg):
    """(address, data) from a RAM read answer F0 47 00 mm 30/31 hh ll nn ah al data F7, or None."""
    if len(msg) < 11 or msg[0] != 0xF0 or msg[1] != 0x47 or msg[4] not in (0x30, 0x31) or msg[-1] != 0xF7:
        return None
    n = msg[7]
    data = bytes(msg[10:-1])
    if len(data) != n:
        return None
    return (msg[8] << 7) | msg[9], data


# Bytes outside the controls block of a real MPK249 preset (header, preset-wide settings,
# trailer). Used by Get live when no real dump of the active slot is known yet.
_DEFAULT_HEAD = bytes.fromhex(
    "f0470024100c0b1e546573742020202000007801040132320000000000000401010024010001007f"
    "00000000000b007f00000040000000000041000000")
_DEFAULT_TAIL = bytes.fromhex(
    "080101323200100f0f0f0f0101010101010101010101010101003b0104000004000104000204000304"
    "0004040005040006040007f7")


def default_template(model_id=0x24):
    """A full 1555-byte dump with default preset-wide settings (controls all zero)."""
    t = bytearray(_DEFAULT_HEAD + bytes(1555 - len(_DEFAULT_HEAD) - len(_DEFAULT_TAIL)) + _DEFAULT_TAIL)
    t[3] = model_id
    return bytes(t)
