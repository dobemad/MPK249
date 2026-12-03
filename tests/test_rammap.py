import os

from mpk2_rammap import RAM_MAP, RAM_SIZE, dump_to_ram, live_messages

DATA = os.path.join(os.path.dirname(__file__), "data")


def load(name):
    with open(os.path.join(DATA, name), "rb") as fh:
        return fh.read()


def test_map_is_one_to_one_and_in_range():
    assert len(set(RAM_MAP.values())) == len(RAM_MAP) == 8 + 1441
    assert all(0 <= a < RAM_SIZE for a in RAM_MAP)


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
    assert sum(m[7] for m in msgs) == len(RAM_MAP)
    assert len(msgs) == 24
    assert all(b <= 0x7F for m in msgs for b in m[1:-1])
