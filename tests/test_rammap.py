import os

from mpk2_rammap import RAM_MAP, RAM_SIZE, dump_to_ram, live_messages

DATA = os.path.join(os.path.dirname(__file__), "data")


def load(name):
    with open(os.path.join(DATA, name), "rb") as fh:
        return fh.read()


def test_map_is_one_to_one_and_in_range():
    assert len(set(RAM_MAP.values())) == len(RAM_MAP) == 8 + 1441
    assert all(0 <= a < RAM_SIZE for a in RAM_MAP)


def test_settings_match_ram_read_from_keyboard():
    """The preset-wide settings land where an MPK249 keeps them (two RAM reads, 3 Dec 2026)."""
    for name in ("preset30", "preset01"):
        dump, ram = load(name + ".syx"), load(name + "_ram.bin")
        assert all(ram[a] == v for a, v in dump_to_ram(dump).items()), name
    assert not set(dump_to_ram(load("preset01.syx"), settings=False)) - set(RAM_MAP)


def test_dump_matches_ram_read_from_keyboard():
    # RAM read from an MPK249 with this preset active (3 Dec 2026)
    dump, ram = load("preset30.syx"), load("preset30_ram.bin")
    values = dump_to_ram(dump)
    assert all(ram[a] == v for a, v in values.items())


def test_live_messages():
    dump = load("preset30.syx")
    msgs = live_messages(dump)
    assert all(m[:5] == [0xF0, 0x47, 0x00, 0x24, 0x31] and m[-1] == 0xF7 for m in msgs)
    assert all(len(m) - 11 == m[7] <= 64 for m in msgs)
    assert sum(m[7] for m in msgs) == len(dump_to_ram(dump)) == len(RAM_MAP) + 36 + 16
    assert all(b <= 0x7F for m in msgs for b in m[1:-1])


def test_ram_to_dump_round_trip():
    from mpk2_rammap import ram_to_dump
    dump, ram = load("preset30.syx"), load("preset30_ram.bin")
    assert ram_to_dump(ram, dump) == dump
    other = bytearray(dump)
    for p in range(0x3D, 0x3D + 64 * 11):
        other[p] = 0
    assert ram_to_dump(ram, bytes(other), slot=30) == dump


def test_parse_read_answer():
    from mpk2_rammap import parse_read_answer, read_request
    assert read_request(0x40) == [0xF0, 0x47, 0x00, 0x24, 0x21, 0x00, 0x03, 0x40, 0x00, 0x40, 0xF7]
    ans = [0xF0, 0x47, 0x00, 0x24, 0x31, 0x00, 0x43, 0x40, 0x00, 0x40] + list(range(64)) + [0xF7]
    assert parse_read_answer(ans) == (0x40, bytes(range(64)))
    assert parse_read_answer([0xF0, 0x47, 0x00, 0x24, 0x31, 0x00, 0x03, 0x00, 0x0C, 0x00, 0xF7]) == (0x600, b"")


def test_default_template_rebuilds_real_preset():
    from mpk2_rammap import default_template, ram_to_dump
    from mpk2_midi import is_preset_dump
    t = default_template()
    assert len(t) == 1555 and is_preset_dump(t)
    assert ram_to_dump(load("preset30_ram.bin"), t, 30) == load("preset30.syx")


def test_preset_wide_settings_from_ram():
    # preset 1 differs from the default template in several preset-wide settings
    from mpk2_rammap import HEADER_MAP, default_template, ram_to_dump
    dump, ram = load("preset01.syx"), load("preset01_ram.bin")
    rebuilt = ram_to_dump(ram, default_template(), 1)
    for offsets in HEADER_MAP.values():
        for p in offsets:
            assert rebuilt[p] == dump[p]


def test_arp_steps_from_ram():
    from mpk2_rammap import ram_to_dump
    dump, ram = load("preset30.syx"), bytearray(load("preset30_ram.bin"))
    ram[0x4B] = 0; ram[0x4B + 9] = 0          # steps 1 and 10 off
    ram[0x14], ram[0x15] = 1, 12              # pattern on, length 12
    out = ram_to_dump(bytes(ram), dump)
    assert out[0x5E5:0x5E9] == bytes([0x0E, 0x0F, 0x0D, 0x0F])
    assert out[0x5E3] == 1 and out[0x5E4] == 12
