import json
import os
import threading

import pytest

from conftest import make_dump
from mpk2_setlist import (Entry, Setlist, SetlistError, SetlistPlayer, parse_program_change, with_display_name,
                          is_sysex_port)

DATA = os.path.join(os.path.dirname(__file__), "data")


def test_program_change_any_channel():
    assert parse_program_change([0xC0, 0]) == 1
    assert parse_program_change([0xCF, 127]) == 128


def test_program_change_filtered_by_channel():
    assert parse_program_change([0xC2, 4], channel=3) == 5
    assert parse_program_change([0xC2, 4], channel=1) is None


def test_other_messages_ignored():
    assert parse_program_change([0x90, 60, 100]) is None
    assert parse_program_change([0xB0, 7]) is None
    assert parse_program_change([0xF8]) is None


def test_display_name():
    d = with_display_name(make_dump(name=b"OLDNAME "), "Drop")
    assert d[8:16] == b"Drop    "
    assert len(d) == 1555
    assert with_display_name(make_dump(), "TOOLONGNAME")[8:16] == b"TOOLONGN"


def test_sysex_port_never_used_as_input():
    assert is_sysex_port("MIDIIN4 (MPK249) 3")
    assert is_sysex_port("MPK249 Remote")
    assert not is_sysex_port("loopMIDI Port 1")
    assert not is_sysex_port("IAC Driver Bus 1")
    assert not is_sysex_port("MPK249 0")


def test_entry_validation():
    with pytest.raises(SetlistError): Entry(0, mode="slot", slot=1)
    with pytest.raises(SetlistError): Entry(1, mode="slot", slot=31)
    with pytest.raises(SetlistError): Entry(1, mode="live")
    with pytest.raises(SetlistError): Entry(1, mode="live", file="a.syx", display="123456789")
    with pytest.raises(SetlistError): Entry(1, mode="other")


def test_slot_entry_selects_preset():
    s = Setlist([Entry(3, "Drop", "slot", slot=12)])
    assert s.messages_for(s.entry_for(3)) == [[0xF0, 0x47, 0x00, 0x24, 0x30, 0x00, 0x04, 0x01, 0x00, 0x01, 11, 0xF7]]


def write_setlist(tmp_path, entries, channel=0):
    p = tmp_path / "show.json"
    p.write_text(json.dumps({"version": 1, "channel": channel, "entries": entries}))
    return str(p)


def test_live_entry_writes_ram_with_display_name(tmp_path):
    (tmp_path / "presets").mkdir()
    with open(os.path.join(DATA, "preset01.syx"), "rb") as f:
        (tmp_path / "presets" / "verse.syx").write_bytes(f.read())
    s = Setlist.load(write_setlist(tmp_path, [{"program": 1, "mode": "live", "file": "presets/verse.syx", "display": "VERSE"}]))
    msgs = s.messages_for(s.entry_for(1))
    assert all(m[4] == 0x31 and m[0] == 0xF0 and m[-1] == 0xF7 for m in msgs)
    first = msgs[0]
    assert (first[8] << 7 | first[9]) == 0x000          # the name is at RAM 0x000
    assert bytes(first[10:18]) == b"VERSE   "
    assert s.check_files() == []


def test_load_rejects_duplicates_and_bad_files(tmp_path):
    with pytest.raises(SetlistError):
        Setlist.load(write_setlist(tmp_path, [{"program": 1, "mode": "slot", "slot": 1}, {"program": 1, "mode": "slot", "slot": 2}]))
    s = Setlist.load(write_setlist(tmp_path, [{"program": 1, "mode": "live", "file": "missing.syx"}]))
    assert len(s.check_files()) == 1
    (tmp_path / "bad.syx").write_bytes(b"\xF0\x01\xF7")
    s = Setlist.load(write_setlist(tmp_path, [{"program": 1, "mode": "live", "file": "bad.syx"}]))
    assert "not a single-preset dump" in s.check_files()[0]


def test_save_keeps_files_relative(tmp_path):
    (tmp_path / "a").mkdir(); (tmp_path / "b").mkdir()
    syx = tmp_path / "a" / "x.syx"; syx.write_bytes(make_dump())
    s = Setlist(path=str(tmp_path / "a" / "show.json"))
    s.add(Entry(5, "X", "live", file="x.syx"))
    s.add(Entry(2, "Y", "slot", slot=4))
    s.save(str(tmp_path / "b" / "show.json"))
    again = Setlist.load(str(tmp_path / "b" / "show.json"))
    assert [e.program for e in again.entries] == [2, 5]
    assert again.entry_for(5).file == "../a/x.syx"
    assert again.read_dump(again.entry_for(5)) == make_dump()
    assert again.next_free_program() == 1


def test_player_applies_last_request_and_survives_errors():
    s = Setlist([Entry(1, mode="slot", slot=1), Entry(2, mode="slot", slot=2), Entry(3, mode="slot", slot=3)])
    gate, sent, events, done = threading.Event(), [], [], threading.Event()

    def send(msgs):
        gate.wait(2); sent.append(msgs[0][10] + 1)

    def on_event(kind, what, detail):
        events.append((kind, getattr(what, "program", what)))
        if kind == "applied" and getattr(what, "program", None) == 3: done.set()

    p = SetlistPlayer(s, send, on_event)
    assert p.handle_midi([0xC0, 0]) == 1      # program 1 starts sending
    p.handle_midi([0xC0, 1]); p.handle_midi([0xC0, 2])   # 2 is replaced by 3 while 1 is busy
    p.handle_midi([0xC0, 9])                  # not in the setlist
    gate.set()
    assert done.wait(2)
    assert sent == [1, 3]
    assert ("unknown", 10) in events
    assert p.current.program == 3


def test_player_reports_send_errors():
    s = Setlist([Entry(1, mode="slot", slot=1)])
    got = threading.Event(); events = []

    def send(msgs): raise OSError("port gone")

    def on_event(kind, what, detail):
        events.append((kind, detail)); got.set()

    SetlistPlayer(s, send, on_event).request(1)
    assert got.wait(2)
    assert events == [("error", "port gone")]
