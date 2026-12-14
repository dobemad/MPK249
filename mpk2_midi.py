# File: mpk2_midi.py
"""MIDI helpers for the MPK2 editor: port auto-detection and SysEx assembly.

Nothing in this file imports tkinter, so it can be unit-tested anywhere.

The MPK2 series only exchanges SysEx on its 4th USB port:
  Windows : "MIDIIN4 (MPK249)" / "MIDIOUT4 (MPK249)"  (rtmidi may append " 3")
  macOS   : "MPK249 Remote"
  Linux   : "MPK249:MPK249 MIDI 4 20:3" (ALSA)
"""
import re
import threading
from concurrent.futures import ThreadPoolExecutor

MODELS = ("MPK249", "MPK261", "MPK225")
MODEL_IDS = {0x24: "MPK249", 0x25: "MPK261", 0x23: "MPK225"}

AKAI_ID = 0x47
CMD_PRESET_DUMP = 0x10
MIN_PRESET_DUMP = 500   # a single-preset dump is ~1555 bytes; shorter SysEx is something else

_PORT4_PATTERNS = [
    (re.compile(r"MIDI(IN|OUT)4\b"), 3),         # Windows WinMM
    (re.compile(r"\bREMOTE\b"), 3),              # macOS CoreMIDI
    (re.compile(r"\b(MIDI|PORT)\s*4\b"), 2),     # ALSA / Windows MIDI Services
    (re.compile(r"\bPORT\s*D\b"), 1),            # some drivers name ports A-D
]


def port_model(name):
    """Return the MPK2 model named in a port name (spaces ignored), or None."""
    compact = name.upper().replace(" ", "")
    for model in MODELS:
        if model in compact:
            return model
    return None


def port4_score(name):
    """How sure we are that this port is the MPK2 SysEx port (0 = not it)."""
    if not port_model(name):
        return 0
    upper = name.upper()
    return max((score for rx, score in _PORT4_PATTERNS if rx.search(upper)), default=0)


def _best(names, model=None):
    best, best_score = None, 0
    for name in names:
        if model and port_model(name) != model:
            continue
        score = port4_score(name)
        if score > best_score:
            best, best_score = name, score
    return best


def find_mpk_ports(in_names, out_names):
    """Pick the SysEx input and output port of the first MPK2 keyboard found.

    Returns (in_name, out_name, model); each may be None when not found.
    Input and output are taken from the same model when possible.
    """
    for model in MODELS:
        in_name, out_name = _best(in_names, model), _best(out_names, model)
        if in_name or out_name:
            return in_name, out_name, model
    return None, None, None


def select_preset_message(number, model_id=0x24):
    """SysEx that makes preset `number` (1-30) the active one, like turning the encoder.

    Writes the active preset index into the keyboard's global RAM (cmd 0x30,
    address 0x0001): nothing is saved. Tested on an MPK249, Dec 2026.
    """
    if not 1 <= number <= 30:
        raise ValueError("preset number must be 1-30")
    return [0xF0, AKAI_ID, 0x00, model_id, 0x30, 0x00, 0x04, 0x01, 0x00, 0x01, number - 1, 0xF7]


def is_preset_dump(data):
    """True when data looks like a single-preset dump from an MPK2 keyboard."""
    return (len(data) > MIN_PRESET_DUMP and data[0] == 0xF0 and data[-1] == 0xF7
            and data[1] == AKAI_ID and data[3] in MODEL_IDS and data[4] == CMD_PRESET_DUMP)


class SysexAssembler:
    """Joins SysEx chunks back together.

    On Windows rtmidi can deliver a long SysEx (the ~1.5 KB preset dump) in
    several pieces; on macOS/Linux it usually arrives whole. Feed every
    incoming message and get back the complete F0 ... F7 messages.
    """

    def __init__(self, max_len=8192):
        self.buffer = None
        self.max_len = max_len

    def reset(self):
        self.buffer = None

    def feed(self, chunk):
        done = []
        for byte in chunk:
            if byte == 0xF0:
                self.buffer = bytearray([byte])
            elif self.buffer is not None:
                if byte >= 0xF8:        # real-time bytes may be interleaved: skip them
                    continue
                if byte & 0x80 and byte != 0xF7:   # any other status byte aborts the SysEx
                    self.buffer = None
                    continue
                self.buffer.append(byte)
                if byte == 0xF7:
                    done.append(bytes(self.buffer))
                    self.buffer = None
                elif len(self.buffer) > self.max_len:
                    self.buffer = None
        return done


# --- macOS: keep CoreMIDI's run loop off the Tk main thread --------------------
# On macOS RtMidi spins the calling thread's CFRunLoop (CFRunLoopRunInMode) when it
# counts ports, reads a port name or opens a port, i.e. in MidiIn()/MidiOut(),
# get_ports(), open_port(). Done on the main thread, that lets AppKit update the
# menu bar (menuNeedsUpdate: -> Tk -postcommand -> Python) while Python is still
# inside the rtmidi call, and Python aborts ("PyEval_RestoreThread" fatal error).
# Seen on macOS 26 at launch (dobemad, Dec 2026). The wrapper below runs those
# calls on one worker thread with its own run loop; everything else is unchanged.
_RUNLOOP_METHODS = frozenset({"get_ports", "get_port_count", "get_port_name", "open_port", "open_virtual_port"})


class _OffMainThread:
    def __init__(self):
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="coremidi")
        self._worker = None

    def run(self, fn, *args, **kwargs):
        if threading.current_thread() is self._worker:
            return fn(*args, **kwargs)
        return self._pool.submit(self._call, fn, args, kwargs).result()

    def _call(self, fn, args, kwargs):
        self._worker = threading.current_thread()
        return fn(*args, **kwargs)


class _SafePort:
    """A MidiIn/MidiOut whose run-loop calls happen on the worker thread."""

    def __init__(self, port, runner):
        self._port, self._runner = port, runner

    def __getattr__(self, name):
        attr = getattr(self._port, name)
        if name in _RUNLOOP_METHODS and callable(attr):
            return lambda *a, **k: self._runner.run(attr, *a, **k)
        return attr

    def __enter__(self):
        self._port.__enter__()
        return self

    def __exit__(self, *exc):
        return self._port.__exit__(*exc)


class _SafeRtmidi:
    """Stands in for the rtmidi module; only MidiIn and MidiOut are wrapped."""

    def __init__(self, module):
        self._module, self._runner = module, _OffMainThread()

    def MidiIn(self, *a, **k):
        return _SafePort(self._runner.run(self._module.MidiIn, *a, **k), self._runner)

    def MidiOut(self, *a, **k):
        return _SafePort(self._runner.run(self._module.MidiOut, *a, **k), self._runner)

    def __getattr__(self, name):
        return getattr(self._module, name)


def mac_safe_rtmidi(module, platform):
    """On macOS return a wrapper of the rtmidi module (see above); elsewhere the module itself."""
    if module is None or platform != "darwin":
        return module
    return _SafeRtmidi(module)
