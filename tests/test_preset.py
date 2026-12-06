from conftest import make_dump
from mpk2_preset import MPK2Preset


def test_untouched_preset_roundtrip(tmp_path):
    dump = make_dump()
    p = MPK2Preset(data=dump)
    path = tmp_path / "p.syx"
    p.save_to_file(str(path))
    assert path.read_bytes() == dump


def test_number_and_name():
    p = MPK2Preset(data=make_dump(number=5))
    assert p.get_preset_number() == 5 and p.get_preset_name() == "TEST" and p.get_model() == "MPK249"
    assert p.set_preset_number(30) and p.sysex_data[7] == 30
    assert not p.set_preset_number(0) and p.sysex_data[7] == 30
    p.set_preset_name("LongName99")
    assert p.get_preset_name() == "LongName"


def test_edit_only_touches_its_bytes():
    dump = make_dump()
    p = MPK2Preset(data=dump)
    p.set_pad(1, type="Note", note="C3", off_color="Red", on_color="Blue")
    p.set_knob(24, cc=74)
    changed = [i for i, (a, b) in enumerate(zip(dump, p.sysex_data)) if a != b]
    assert len(p.sysex_data) == len(dump)
    assert all(0x3D <= i < 0x3D + 11 or 0x2FD + 23 * 9 <= i < 0x2FD + 24 * 9 for i in changed)
    assert p.get_pad(1)["off_color"] == "Red" and p.get_knob(24)["cc"] == 74


def test_blank_end_table_is_repaired():
    import os
    from mpk2_preset import tail_is_blank, repair_tail, STANDARD_TAIL, TAIL_OFFSET
    here = os.path.join(os.path.dirname(__file__), "data")
    old = open(os.path.join(here, "preset01.syx"), "rb").read()      # written by an early editor
    good = open(os.path.join(here, "preset30.syx"), "rb").read()     # factory-shaped table
    assert tail_is_blank(old) and not tail_is_blank(good)
    fixed = repair_tail(old)
    assert len(fixed) == len(old) and not tail_is_blank(fixed)
    assert fixed[TAIL_OFFSET:TAIL_OFFSET + 24] == STANDARD_TAIL == good[TAIL_OFFSET:TAIL_OFFSET + 24]
    assert fixed[:TAIL_OFFSET] == old[:TAIL_OFFSET] and fixed[TAIL_OFFSET + 24:] == old[TAIL_OFFSET + 24:]
    assert repair_tail(good) == good
    other_model = bytearray(old); other_model[3] = 0x25
    assert not tail_is_blank(other_model)


def test_program_change_bytes():
    # Program Change keeps its number where Program Bank does (pads byte 6, switches/DAW byte 4),
    # not in the note/CC byte: verified on the keyboard (6 Dec 2026, pads showed 000 before).
    p = MPK2Preset(data=make_dump())
    p.set_pad(49, type="ProgramChange", program=5)
    block = p.sysex_data[0x3D + 48 * 11:0x3D + 49 * 11]
    assert block[0] == 1 and block[6] == 5 and p.get_pad(49)["program"] == 5
    p.set_switch(3, type="ProgChange", program=7)
    block = p.sysex_data[0x465 + 2 * 13:0x465 + 3 * 13]
    assert block[0] == 2 and block[4] == 7 and p.get_switch(3)["program"] == 7
