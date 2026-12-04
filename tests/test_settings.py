import os

import pytest

from mpk2_preset import MPK2Preset, fields_for, SETTINGS_BY_KEY

DATA = os.path.join(os.path.dirname(__file__), "data", "preset01.syx")


def preset():
    return MPK2Preset(DATA)


def test_read_factory_settings():
    s = preset().get_settings()
    assert s["mw_cc"] == 1 and s["exp_cc"] == 11
    assert s["fs1_cc"] == 64 and s["fs2_cc"] == 65
    assert s["kb_octave"] == 0 and s["kb_transpose"] == 0
    assert s["time_division"] == "1/16" and s["arp_swing"] == 50 and s["arp_gate"] == 50
    assert s["transport"] == "MIDI CC"
    assert s["arp_steps"] == "x" * 16


def test_round_trip_changes_nothing():
    p = preset(); before = bytes(p.sysex_data)
    p.set_settings(**p.get_settings())
    assert bytes(p.sysex_data) == before


def test_write_settings():
    p = preset(); before = bytes(p.sysex_data)
    p.set_settings(tempo=300, kb_octave=-3, kb_transpose=12, arp_steps="x-x-xxxx--------")
    s = p.get_settings()
    assert (s["tempo"], s["kb_octave"], s["kb_transpose"]) == (300, -3, 12)
    assert s["arp_steps"] == "x-x-xxxx--------"
    assert p.sysex_data[0x11:0x13] == bytes([2, 44])
    changed = [i for i in range(len(before)) if before[i] != p.sysex_data[i]]
    assert all(0x10 <= i < 0x3D or 0x5DE <= i < 0x5FA for i in changed)


def test_bad_value_changes_nothing():
    p = preset(); before = bytes(p.sysex_data)
    with pytest.raises(ValueError):
        p.set_settings(mw_cc=5, tempo=20)
    assert bytes(p.sysex_data) == before


def test_settings_stay_out_of_controls_and_tail():
    for f in SETTINGS_BY_KEY.values():
        size = {"tempo": 2, "steps": 4, "zone": 8}.get(f["kind"], 1)
        span = range(f["offset"], f["offset"] + size)
        assert all(0x10 <= i < 0x3D or 0x5DE <= i < 0x5FA for i in span), f["key"]


def test_fields_for_type():
    assert "key1" in fields_for("daw", "Keystroke") and "channel" not in fields_for("switch", "Keystroke")
    assert "cc" not in fields_for("knob", "AFTERTOUCH")
    assert set(fields_for("knob", "INC_DEC1")) >= {"msb", "lsb", "value"}
    assert "note" not in fields_for("pad", "ProgramChange")


def test_arp_test_on_keyboard():
    """Bytes the keyboard wrote after Arp Type Down, Range 3, Gate 51 (MPK249, 4 Dec 2026)."""
    p = preset()
    p.set_settings(arp_type="Down", arp_range=3, arp_gate=51)
    assert (p.sysex_data[0x5DE], p.sysex_data[0x5E0]) == (2, 3)
    assert p.sysex_data[0x16] == p.sysex_data[0x5E1] == 51


def test_split_only_for_mpk261():
    """No split on an MPK249 (tested 4 Dec 2026: notes above the split stayed on channel 1)."""
    assert not any(k.startswith("split") for k in preset().get_settings())
    p = preset(); p.sysex_data[3] = 0x25
    p.set_settings(split="On", split_1="B")
    s = p.get_settings()
    assert s["split"] == "On" and s["split_1"] == "B"


def test_modes_from_the_mpk261_map():
    s = preset().get_settings()
    assert s["kb_aftertouch"] == "Channel" and s["nr_mode"] == "Toggle"
    assert s["fs1_mode"] == "Momentary" and s["fs2_mode"] == "Momentary"
    p = preset(); p.set_settings(kb_aftertouch="Off", fs2_mode="Toggle")
    assert p.sysex_data[0x1F] == 0 and p.sysex_data[0x3A] == 1
