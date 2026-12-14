import threading

from conftest import make_dump
from mpk2_midi import SysexAssembler, find_mpk_ports, is_preset_dump, mac_safe_rtmidi, port4_score

WINDOWS_IN = ["MPK249 0", "MIDIIN2 (MPK249) 1", "MIDIIN3 (MPK249) 2", "MIDIIN4 (MPK249) 3"]
WINDOWS_OUT = ["Microsoft GS Wavetable Synth 0", "MPK249 1", "MIDIOUT2 (MPK249) 2", "MIDIOUT3 (MPK249) 3", "MIDIOUT4 (MPK249) 4"]
MAC_IN = ["MPK249 Port A", "MPK249 Port B", "MPK249 MIDI", "MPK249 Remote"]
MAC_OUT = ["MPK249 Port A", "MPK249 Port B", "MPK249 MIDI", "MPK249 Remote"]
LINUX_IN = ["Midi Through:Midi Through Port-0 14:0", "MPK249:MPK249 MIDI 1 20:0", "MPK249:MPK249 MIDI 2 20:1",
            "MPK249:MPK249 MIDI 3 20:2", "MPK249:MPK249 MIDI 4 20:3"]


def test_windows_ports():
    assert find_mpk_ports(WINDOWS_IN, WINDOWS_OUT) == ("MIDIIN4 (MPK249) 3", "MIDIOUT4 (MPK249) 4", "MPK249")


def test_windows_ports_without_rtmidi_index():
    ins = ["MPK249", "MIDIIN2 (MPK249)", "MIDIIN3 (MPK249)", "MIDIIN4 (MPK249)"]
    outs = ["MPK249", "MIDIOUT2 (MPK249)", "MIDIOUT3 (MPK249)", "MIDIOUT4 (MPK249)"]
    assert find_mpk_ports(ins, outs)[:2] == ("MIDIIN4 (MPK249)", "MIDIOUT4 (MPK249)")


def test_mac_ports():
    assert find_mpk_ports(MAC_IN, MAC_OUT) == ("MPK249 Remote", "MPK249 Remote", "MPK249")


def test_linux_ports():
    outs = [n for n in LINUX_IN if "MPK" in n]
    assert find_mpk_ports(LINUX_IN, outs)[:2] == ("MPK249:MPK249 MIDI 4 20:3", "MPK249:MPK249 MIDI 4 20:3")


def test_other_models():
    ins = ["MIDIIN4 (MPK261) 3"]; outs = ["MIDIOUT4 (MPK261) 3"]
    assert find_mpk_ports(ins, outs) == ("MIDIIN4 (MPK261) 3", "MIDIOUT4 (MPK261) 3", "MPK261")


def test_not_found():
    assert find_mpk_ports(["Some Synth"], ["Microsoft GS Wavetable Synth 0"]) == (None, None, None)
    # Only the keyboard's playing port: do not pick it, it cannot do SysEx.
    assert find_mpk_ports(["MPK249 0"], ["MPK249 1"]) == (None, None, None)


def test_non_mpk_port_4_is_ignored():
    assert port4_score("MIDIIN4 (Launchkey)") == 0


def test_dump_validation():
    assert is_preset_dump(make_dump())
    assert not is_preset_dump(bytes([0xF0, 0x47, 0x00, 0x24, 0x31, 0x00, 0x01, 0x00, 0xF7]))
    bad = bytearray(make_dump()); bad[1] = 0x41
    assert not is_preset_dump(bytes(bad))


def test_assembler_whole_message():
    dump = make_dump()
    assert SysexAssembler().feed(list(dump)) == [dump]


def test_assembler_chunks_and_realtime():
    dump = make_dump()
    a = SysexAssembler()
    out = []
    for i in range(0, len(dump), 256):           # Windows-style 256/1024 byte pieces
        chunk = list(dump[i:i + 256])
        if i == 512: chunk.insert(10, 0xF8)       # clock byte in the middle
        out += a.feed(chunk)
    assert out == [dump]


def test_assembler_ignores_noise():
    a = SysexAssembler()
    assert a.feed([0x90, 60, 100]) == []
    assert a.feed([0xF0, 0x47, 0x00]) == []
    assert a.feed([0x90]) == []                   # aborted
    assert a.feed([0x01, 0xF7]) == []


def test_select_preset_message():
    from mpk2_midi import select_preset_message
    assert select_preset_message(1) == [0xF0, 0x47, 0x00, 0x24, 0x30, 0x00, 0x04, 0x01, 0x00, 0x01, 0x00, 0xF7]
    assert select_preset_message(30, 0x25)[3] == 0x25
    assert select_preset_message(30)[10] == 0x1D
    import pytest
    with pytest.raises(ValueError):
        select_preset_message(0)


class _FakePort:
    def __init__(self):
        self.created_on = threading.current_thread()
        self.calls = {}

    def get_ports(self):
        self.calls["get_ports"] = threading.current_thread()
        return ["MPK249 Remote"]

    def open_port(self, n):
        self.calls["open_port"] = threading.current_thread()

    def send_message(self, msg):
        self.calls["send_message"] = threading.current_thread()


class _FakeRtmidi:
    __version__ = "fake"
    MidiIn = MidiOut = _FakePort


def test_mac_safe_rtmidi_only_wraps_on_mac():
    fake = _FakeRtmidi()
    assert mac_safe_rtmidi(fake, "win32") is fake
    assert mac_safe_rtmidi(fake, "linux") is fake
    assert mac_safe_rtmidi(None, "darwin") is None


def test_mac_safe_rtmidi_moves_runloop_calls_off_the_calling_thread():
    safe = mac_safe_rtmidi(_FakeRtmidi(), "darwin")
    assert safe.__version__ == "fake"
    me = threading.current_thread()
    for port in (safe.MidiIn(), safe.MidiOut()):
        assert port._port.created_on is not me
        assert port.get_ports() == ["MPK249 Remote"]
        port.open_port(0)
        port.send_message([0xF0, 0xF7])
        assert port._port.calls["get_ports"] is not me
        assert port._port.calls["open_port"] is not me
        assert port._port.calls["send_message"] is me   # no run loop involved: stays where it is
