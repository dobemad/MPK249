"""Questions to the keyboard: stored presets, global settings, model and firmware.

Facts from the MPK261 memory map and protocol notes published in
hypercube-software/Audio-Workshops (the MPK225/249/261 share the protocol; only the
model byte changes) and checked against the factory presets of an MPK249:

  12 00 01 nn          QPRESET: ask for stored preset nn (1-30). Answer: the 1555-byte dump (cmd 10).
  20 00 03 cc ah al    QGLOB: read cc bytes (max 127) of the global settings. Answer: cmd 30.
  30 00 nn cc ah al .. WGLOB: write global settings in RAM. Answer: cmd 38 ... status (00 = ok).
  7B 00 01 cc          SGLOB: save the global settings to flash (cc = display contrast). No answer.
  F0 7E 7F 06 01 F7    Universal identity request. Answer: model, OS version, serial number.

Never send 72 (update mode: erases the OS), 78 or 79 (write stored fields / serial number).

Every exchange here needs the 4th port's input and output open together for a moment
(send a question, read the answer), like Get live. On Windows the two are opened only
for the exchange and closed right after.
"""

import time

from mpk2_midi import AKAI_ID, MODEL_IDS, SysexAssembler, is_preset_dump
from mpk2_rammap import parse_read_answer

IDENTITY_REQUEST = [0xF0, 0x7E, 0x7F, 0x06, 0x01, 0xF7]
FIRMWARE_APPLE_SILICON = (1, 0, 2)   # Akai: OS 1.02 fixes the USB link with M1/M2 Macs without a hub


def preset_request(slot, model_id=0x24):
    """QPRESET: ask the keyboard for stored preset `slot` (1-30)."""
    if not 1 <= slot <= 30:
        raise ValueError("preset number must be 1-30")
    return [0xF0, AKAI_ID, 0x00, model_id, 0x12, 0x00, 0x01, slot, 0xF7]


def global_read_request(addr=0, n=0x31, model_id=0x24):
    """QGLOB: read n bytes (max 127) of the global settings from addr."""
    return [0xF0, AKAI_ID, 0x00, model_id, 0x20, 0x00, 0x03, n, (addr >> 7) & 0x7F, addr & 0x7F, 0xF7]


def global_write_message(addr, values, model_id=0x24):
    """WGLOB: write bytes into the global settings (RAM only, lost at power off)."""
    values = list(values)
    if not 1 <= len(values) <= 127 or any(not 0 <= v <= 127 for v in values):
        raise ValueError("1-127 values of 0-127")
    n = len(values) + 3
    return [0xF0, AKAI_ID, 0x00, model_id, 0x30, (n >> 7) & 0x7F, n & 0x7F, len(values),
            (addr >> 7) & 0x7F, addr & 0x7F] + values + [0xF7]


def save_globals_message(contrast, model_id=0x24):
    """SGLOB: store the global settings now in RAM to flash. Sets the contrast too."""
    if not 0 <= contrast <= 99:
        raise ValueError("contrast must be 0-99")
    return [0xF0, AKAI_ID, 0x00, model_id, 0x7B, 0x00, 0x01, contrast, 0xF7]


def parse_write_ack(msg):
    """(address, status) of a WGLOB/WEDIT answer (cmd 38/39), or None. Status 0 = ok."""
    if len(msg) == 12 and msg[0] == 0xF0 and msg[1] == AKAI_ID and msg[4] in (0x38, 0x39) and msg[-1] == 0xF7:
        return (msg[8] << 7) | msg[9], msg[10]
    return None


def parse_identity(msg):
    """{model_id, model, version, version_text, serial} from an identity reply, or None."""
    msg = bytes(msg)
    if len(msg) < 17 or msg[:2] != b"\xF0\x7E" or msg[3:5] != b"\x06\x02" or msg[5] != AKAI_ID:
        return None
    model_id = msg[6]
    version = (msg[10], msg[11], msg[12])
    serial = msg[0x12:-1].split(b"\x00")[0].decode("ascii", "replace") if len(msg) > 0x12 else ""
    return {"model_id": model_id, "model": MODEL_IDS.get(model_id, f"0x{model_id:02X}"),
            "version": version, "version_text": f"{version[0]}.{version[1]}{version[2]}", "serial": serial}


def firmware_is_old(version):
    return tuple(version) < FIRMWARE_APPLE_SILICON


# --- global settings ------------------------------------------------------------
# (key, label, address, kind, extra). kind: choice (options) | int (lo, hi, bias = value shown - byte)
PAD_CURVES = ["Linear", "Exponential 1", "Exponential 2", "Logarithmic 1", "Logarithmic 2"]
COMMON_CHANNELS = [f"USB A{i}" for i in range(1, 17)] + [f"USB B{i}" for i in range(1, 17)]

GLOBAL_FIELDS = [
    ("pad_sensitivity", "Pad velocity sensitivity", 0x03, "int", dict(lo=1, hi=10, bias=1)),
    ("pad_curve", "Pad velocity curve", 0x04, "choice", dict(options=PAD_CURVES)),
    ("pad_threshold", "Pad threshold", 0x05, "int", dict(lo=0, hi=10, bias=0)),
    ("kb_curve", "Keyboard curve", 0x06, "int", dict(lo=-50, hi=50, bias=-50)),
    ("kb_gain", "Keyboard gain", 0x07, "int", dict(lo=-20, hi=20, bias=-20)),
    ("white_sens", "White key sensitivity", 0x08, "int", dict(lo=-20, hi=20, bias=-20)),
    ("black_sens", "Black key sensitivity", 0x09, "int", dict(lo=-20, hi=20, bias=-20)),
    ("common_channel", "Common channel", 0x0A, "choice", dict(options=COMMON_CHANNELS)),
    ("tap_average", "Tap tempo average (taps)", 0x0B, "int", dict(lo=2, hi=4, bias=0)),
    ("clock_source", "Clock source", 0x0C, "choice", dict(options=["Internal", "External"])),
    ("tempo_led", "Tempo LED", 0x0D, "choice", dict(options=["Off", "On"])),
    ("note_display", "Note display", 0x0E, "choice", dict(options=["Value", "Number"])),
    ("transport_din", "Transport to DIN", 0x0F, "choice", dict(options=["Off", "On"])),
    ("contrast", "Display contrast", 0x02, "int", dict(lo=0, hi=99, bias=0)),
]
GLOBAL_READ_SIZE = 0x31   # 0x00-0x30: everything above plus the SysEx device ID


def decode_globals(block):
    """{key: value} from the first bytes of the global settings."""
    out = {}
    for key, _, addr, kind, extra in GLOBAL_FIELDS:
        b = block[addr]
        if kind == "choice":
            out[key] = extra["options"][b] if b < len(extra["options"]) else b
        else:
            out[key] = b + extra["bias"]
    return out


def encode_global(key, value):
    """(address, byte) for one global setting, checked."""
    for k, label, addr, kind, extra in GLOBAL_FIELDS:
        if k != key: continue
        if kind == "choice":
            return addr, extra["options"].index(value)
        n = int(value)
        if not extra["lo"] <= n <= extra["hi"]:
            raise ValueError(f"{label}: use a value from {extra['lo']} to {extra['hi']}")
        return addr, n - extra["bias"]
    raise KeyError(key)


# --- the exchange -----------------------------------------------------------------
class Exchange:
    """Input and output of the 4th port open together, closed on exit (also on errors)."""

    def __init__(self, rtmidi, in_name, out_name, log=None):
        self.rtmidi, self.in_name, self.out_name, self.log = rtmidi, in_name, out_name, log
        self.mi = self.mo = None
        self.asm = SysexAssembler()

    def __enter__(self):
        mi = self.rtmidi.MidiIn(); mi.ignore_types(sysex=False, timing=True, active_sense=True)
        mi.open_port(mi.get_ports().index(self.in_name)); self.mi = mi
        mo = self.rtmidi.MidiOut()
        mo.open_port(mo.get_ports().index(self.out_name)); self.mo = mo
        if self.log: self.log.info("Keyboard: ports open (input and output)")
        return self

    def __exit__(self, *exc):
        for port in (self.mo, self.mi):
            if port is not None:
                try: port.close_port()
                except Exception:
                    if self.log: self.log.exception("Keyboard: error closing a port")
        self.mi = self.mo = None
        if self.log: self.log.info("Keyboard: ports closed")
        return False

    def ask(self, request, accept, timeout=1.0):
        """Send request and return the first SysEx for which accept(sysex) is not None."""
        while self.mi.get_message():   # drop anything left from before
            pass
        self.asm.reset()
        self.mo.send_message(list(request))
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            msg = self.mi.get_message()
            if not msg: time.sleep(0.002); continue
            for sx in self.asm.feed(msg[0]):
                got = accept(sx)
                if got is not None: return got
        raise TimeoutError("no answer from the keyboard")

    def send(self, message):
        self.mo.send_message(list(message))

    # the questions
    def identity(self):
        return self.ask(IDENTITY_REQUEST, parse_identity)

    def preset(self, slot, model_id=0x24):
        def accept(sx):
            return bytes(sx) if is_preset_dump(sx) and sx[7] == slot else None
        return self.ask(preset_request(slot, model_id), accept, timeout=2.0)

    def globals(self, model_id=0x24):
        def accept(sx):
            ans = parse_read_answer(sx)
            return ans[1] if ans and ans[0] == 0 and sx[4] == 0x30 else None
        return self.ask(global_read_request(0, GLOBAL_READ_SIZE, model_id), accept)

    def write_global(self, addr, value, model_id=0x24):
        def accept(sx):
            ack = parse_write_ack(sx)
            return ack[1] if ack and ack[0] == addr else None
        status = self.ask(global_write_message(addr, [value], model_id), accept)
        if status != 0: raise RuntimeError(f"the keyboard refused the write at 0x{addr:02X} (status {status})")
