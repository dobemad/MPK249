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
