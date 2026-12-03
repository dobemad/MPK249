# File: mpk2_setlist.py
"""Setlist mode: change the keyboard's layout on the fly when a Program Change arrives.

A DAW (Ableton, Bitwig, Logic, Reaper, Gig Performer, MainStage...) sends a Program
Change on a MIDI port the app listens to - a virtual port, loopMIDI on Windows, the IAC
bus on macOS. The app looks the program up in the setlist and:

  * "live" entries: writes a preset file (.syx) into the RAM of the keyboard's active
    preset (SysEx cmd 0x31). Instant, nothing is saved on the keyboard.
  * "slot" entries: makes one of the 30 stored presets the active one (cmd 0x30).

The setlist is a JSON file:

    {"version": 1, "channel": 0,
     "entries": [{"program": 1, "label": "Verse", "mode": "live", "file": "verse.syx", "display": "VERSE"},
                 {"program": 2, "label": "Drop",  "mode": "slot", "slot": 12}]}

program = 1-128 as DAWs show it (0-127 on the wire). channel = 0 for any channel, else
1-16. "file" is relative to the setlist file. "display" (optional, 8 characters) replaces
the preset name shown on the keyboard's screen.

Nothing in this file imports tkinter or rtmidi, so it can be unit-tested anywhere.
"""
import json
import os
import threading

from mpk2_midi import is_preset_dump, select_preset_message, port4_score
from mpk2_rammap import live_messages, NAME_DUMP, NAME_LEN

SETLIST_VERSION = 1
VIRTUAL_PORT_NAME = "MPK249 Setlist"
MODES = ("live", "slot")


class SetlistError(ValueError):
    pass


def parse_program_change(msg, channel=0):
    """Program (1-128) of a Program Change message, or None.

    channel = 0 accepts every channel, 1-16 only that one. Other messages
    (notes, clock, SysEx...) give None.
    """
    if len(msg) != 2 or msg[0] & 0xF0 != 0xC0:
        return None
    if channel and (msg[0] & 0x0F) + 1 != channel:
        return None
    return msg[1] + 1


def with_display_name(dump, text):
    """A copy of the dump with the 8-character name shown on the keyboard's screen replaced."""
    name = text.encode("ascii", errors="replace").replace(b"?", b" ")[:NAME_LEN].ljust(NAME_LEN, b" ")
    data = bytearray(dump)
    data[NAME_DUMP:NAME_DUMP + NAME_LEN] = name
    return bytes(data)


def is_sysex_port(name):
    """True when the port is an MPK2 keyboard's 4th (SysEx) port.

    The setlist must never listen on it: on Windows the keyboard stops responding when
    the input and the output of that port are open together, and the output is the one
    the setlist keeps open to send the layouts.
    """
    return port4_score(name) > 0


class Entry:
    def __init__(self, program, label="", mode="live", file=None, slot=None, display=""):
        self.program = int(program)
        self.label = label or ""
        self.mode = mode
        self.file = file
        self.slot = None if slot is None else int(slot)
        self.display = display or ""
        self.validate()

    def validate(self):
        if not 1 <= self.program <= 128:
            raise SetlistError(f"program {self.program}: must be 1-128")
        if self.mode not in MODES:
            raise SetlistError(f"program {self.program}: mode must be 'live' or 'slot'")
        if self.mode == "live" and not self.file:
            raise SetlistError(f"program {self.program}: a live entry needs a preset file")
        if self.mode == "slot" and not (self.slot and 1 <= self.slot <= 30):
            raise SetlistError(f"program {self.program}: slot must be 1-30")
        if len(self.display) > NAME_LEN:
            raise SetlistError(f"program {self.program}: the screen name has at most {NAME_LEN} characters")

    def to_json(self):
        d = {"program": self.program, "label": self.label, "mode": self.mode}
        if self.mode == "live":
            d["file"] = self.file
            if self.display:
                d["display"] = self.display
        else:
            d["slot"] = self.slot
        return d

    def describe(self):
        if self.mode == "slot":
            return f"preset #{self.slot}"
        return os.path.basename(self.file) + (f"  [{self.display}]" if self.display else "")


class Setlist:
    def __init__(self, entries=(), channel=0, path=None):
        self.entries = list(entries)
        self.channel = channel
        self.path = path            # where it was loaded from / saved to: base of relative files
        self._cache = {}

    # --- file ------------------------------------------------------------------
    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict) or not isinstance(raw.get("entries"), list):
            raise SetlistError("not a setlist file (no 'entries' list)")
        try:
            entries = [Entry(e["program"], e.get("label", ""), e.get("mode", "live"), e.get("file"),
                             e.get("slot"), e.get("display", "")) for e in raw["entries"]]
        except (KeyError, TypeError) as e:
            raise SetlistError(f"bad entry: {e}") from None
        channel = int(raw.get("channel", 0))
        if not 0 <= channel <= 16:
            raise SetlistError("channel must be 0 (any) or 1-16")
        s = cls(entries, channel, os.path.abspath(path))
        s.check_duplicates()
        return s

    def save(self, path):
        path = os.path.abspath(path)
        old_base = self.base_dir()
        self.path = path
        for e in self.entries:        # keep files reachable when the setlist moves
            if e.mode == "live" and e.file:
                e.file = self.relative(os.path.join(old_base, e.file))
        data = {"version": SETLIST_VERSION, "channel": self.channel, "entries": [e.to_json() for e in self.entries]}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        self._cache.clear()

    def base_dir(self):
        return os.path.dirname(self.path) if self.path else os.getcwd()

    def relative(self, file_path):
        """Path stored in the setlist: relative to it when possible (portable between PCs)."""
        try:
            return os.path.relpath(os.path.abspath(file_path), self.base_dir()).replace("\\", "/")
        except ValueError:            # Windows: another drive
            return os.path.abspath(file_path)

    def check_duplicates(self):
        seen = set()
        for e in self.entries:
            if e.program in seen:
                raise SetlistError(f"program {e.program} is used twice")
            seen.add(e.program)

    # --- lookup ------------------------------------------------------------------
    def entry_for(self, program):
        return next((e for e in self.entries if e.program == program), None)

    def add(self, entry):
        if self.entry_for(entry.program):
            raise SetlistError(f"program {entry.program} is already in the setlist")
        self.entries.append(entry)
        self.entries.sort(key=lambda e: e.program)

    def remove(self, program):
        self.entries = [e for e in self.entries if e.program != program]

    def next_free_program(self):
        used = {e.program for e in self.entries}
        return next((p for p in range(1, 129) if p not in used), None)

    def read_dump(self, entry):
        path = entry.file if os.path.isabs(entry.file) else os.path.join(self.base_dir(), entry.file)
        key = (path, os.path.getmtime(path) if os.path.exists(path) else None)
        if key not in self._cache:
            try:
                with open(path, "rb") as f:
                    data = f.read()
            except OSError as e:
                raise SetlistError(f"cannot read {entry.file}: {e}") from None
            if not is_preset_dump(data):
                raise SetlistError(f"{entry.file} is not a single-preset dump")
            self._cache[key] = data
        return self._cache[key]

    def messages_for(self, entry):
        """The SysEx messages that put this entry on the keyboard."""
        if entry.mode == "slot":
            return [select_preset_message(entry.slot)]
        dump = self.read_dump(entry)
        if dump[3] != 0x24:
            raise SetlistError(f"{entry.file}: live layouts are only measured on the MPK249")
        if entry.display:
            dump = with_display_name(dump, entry.display)
        return live_messages(dump, dump[3])

    def check_files(self):
        """Problems found when every entry is prepared, as a list of strings."""
        problems = []
        for e in self.entries:
            try:
                self.messages_for(e)
            except SetlistError as err:
                problems.append(str(err))
        return problems


class SetlistPlayer:
    """Turns incoming Program Changes into layout changes, one at a time.

    `send(messages)` writes SysEx to the keyboard (blocking); it runs on a worker
    thread. If several Program Changes arrive while a layout is being sent, only the
    last one is applied afterwards: the keyboard ends on the layout asked for last.
    `on_event(kind, entry_or_program, detail)` reports what happened
    (kind = "applied", "unknown", "error").
    """

    def __init__(self, setlist, send, on_event=lambda *a: None):
        self.setlist = setlist
        self.send = send
        self.on_event = on_event
        self._lock = threading.Lock()
        self._pending = None
        self._busy = False
        self.current = None

    def handle_midi(self, msg):
        program = parse_program_change(msg, self.setlist.channel)
        if program is not None:
            self.request(program)
        return program

    def request(self, program):
        entry = self.setlist.entry_for(program)
        if entry is None:
            self.on_event("unknown", program, "")
            return False
        with self._lock:
            self._pending = entry
            if self._busy:
                return True
            self._busy = True
        threading.Thread(target=self._run, daemon=True).start()
        return True

    def _run(self):
        while True:
            with self._lock:
                entry, self._pending = self._pending, None
                if entry is None:
                    self._busy = False
                    return
            try:
                self.send(self.setlist.messages_for(entry))
                self.current = entry
                self.on_event("applied", entry, "")
            except Exception as e:      # a bad file or a MIDI error must not stop the show
                self.on_event("error", entry, str(e))

    def idle(self):
        with self._lock:
            return not self._busy
