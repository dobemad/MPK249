# File: mpk2_preset.py

# --- SEARCH TABLES ---
KNOB_OFFSET = 0x2FD; KNOB_SIZE = 9; KNOB_COUNT = 24
FADER_OFFSET = 0x3D5; FADER_SIZE = 6; FADER_COUNT = 24
PAD_OFFSET = 0x3D;  # FIXED
PAD_SIZE = 11; PAD_COUNT = 64
SWITCH_OFFSET = 0x465; SWITCH_COUNT = 24
DAW_OFFSET = 0x59D; DAW_COUNT = 5
CONTROL_SIZE = 13

# End table of an MPK249 dump (0x5FA-0x611): eight "04 00 nn" entries, nn = 0..7, in every
# factory preset. Early versions of the editor wrote it as zeros; a preset sent like that
# seems to upset the keyboard (its factory reset no longer restores the slots after it).
TAIL_OFFSET = 0x5FA
STANDARD_TAIL = bytes(b for n in range(8) for b in (0x04, 0x00, n))
MPK249_DUMP_SIZE = 1555


def tail_is_blank(data):
    """True for an MPK249 single-preset dump whose end table is all zeros."""
    return (data is not None and len(data) == MPK249_DUMP_SIZE and data[3] == 0x24
            and not any(data[TAIL_OFFSET:TAIL_OFFSET + len(STANDARD_TAIL)]))


def repair_tail(data):
    """Return the dump with a blank end table replaced by the factory one (unchanged otherwise)."""
    if not tail_is_blank(data): return bytes(data)
    return bytes(data[:TAIL_OFFSET]) + STANDARD_TAIL + bytes(data[TAIL_OFFSET + len(STANDARD_TAIL):])

channel_map = {"Common": 0, **{f"USBA{i}": i for i in range(1, 17)}, **{f"USBB{i}": 0x10 + i for i in range(1, 17)}}
channel_map_rev = {v: k for k, v in channel_map.items()}
note_map = {f"{name}{octave}": 12 * (octave + 1) + i for octave in range(-1, 10) for i, name in enumerate(["C","C#","D","D#","E","F","F#","G","G#","A","A#","B"])}
note_map_rev = {v: k for k, v in note_map.items()}
color_map = {0x00:"Off",0x01:"Red",0x02:"Orange",0x03:"Amber",0x04:"Yellow",0x05:"Green",0x06:"Green_Blue",0x07:"Aqua",0x08:"Light_Blue",0x09:"Blue",0x0A:"Purple",0x0B:"Pink",0x0C:"Hot_Pink",0x0D:"Pastel_Purple",0x0E:"Pastel_Green",0x0F:"Pastel_Pink",0x10:"Grey"}
color_map_rev = {v: k for k, v in color_map.items()}
key1_map = { 0x00:"1", 0x01:"2", 0x02:"3", 0x03:"4", 0x04:"5", 0x05:"6", 0x06:"7", 0x07:"8", 0x08:"9", 0x09:"0", 0x0A:"A", 0x0B:"B", 0x0C:"C", 0x0D:"D", 0x0E:"E", 0x0F:"F", 0x10:"G", 0x11:"H", 0x12:"I", 0x13:"J", 0x14:"K", 0x15:"L", 0x16:"M", 0x17:"N", 0x18:"O", 0x19:"P", 0x1A:"Q", 0x1B:"R", 0x1C:"S", 0x1D:"T", 0x1E:"U", 0x1F:"V", 0x20:"W", 0x21:"X", 0x22:"Y", 0x23:"Z", 0x24:"F1", 0x25:"F2", 0x26:"F3", 0x27:"F4", 0x28:"F5", 0x29:"F6", 0x2A:"F7", 0x2B:"F8", 0x2C:"F9", 0x2D:"F10", 0x2E:"F11", 0x2F:"F12", 0x30:"Backspace", 0x31:"Return", 0x32:"Up", 0x33:"Down", 0x34:"Left", 0x35:"Right", 0x36:"Tab", 0x37:",", 0x38:".", 0x39:"/", 0x3A:"[", 0x3B:"]", 0x3C:"\\", 0x3D:"'", 0x3E:";", 0x3F:"-", 0x40:"=", 0x41:"Esc", 0x42:"Insert", 0x43:"Home", 0x44:"Page Up", 0x45:"Delete", 0x46:"End", 0x47:"Page Down", 0x48:"Num 1", 0x49:"Num 2", 0x4A:"Num 3", 0x4B:"Num 4", 0x4C:"Num 5", 0x4D:"Num 6", 0x4E:"Num 7", 0x4F:"Num 8", 0x50:"Num 9", 0x51:"Num 0", 0x52:"(", 0x53:" " }
key1_map_rev = {v: k for k, v in key1_map.items()}
key2_map = { 0:"None", 1:"Control", 2:"Shift", 3:"Alt", 4:"Option", 5:"Control-Shift", 6:"Control-Alt", 7:"Control-Option", 8:"Shift-Alt", 9:"Shift-Option", 10:"Alt-Option", 11:"Control-Shift-Alt", 12:"Control-Option-Alt", 13:"Control-Shift-Option", 14:"Control-Shift-Alt-Option" }
key2_map_rev = {v: k for k, v in key2_map.items()}
daw_names = ["Enter", "Left", "Right", "Up", "Down"]

class MPK2Preset:
    def __init__(self, sysex_filepath=None, data=None):
        self.sysex_data = None
        if sysex_filepath: self.load_from_file(sysex_filepath)
        elif data: self.load_from_data(data)

    def load_from_data(self, data):
        self.sysex_data = bytearray(data)

    def load_from_file(self, filepath):
        try:
            with open(filepath, 'rb') as f: self.load_from_data(f.read())
        except Exception: self.sysex_data = None
            
    def save_to_file(self, filepath):
        if not self.sysex_data: return
        try:
            with open(filepath, 'wb') as f: f.write(self.sysex_data)
        except Exception as e: print(f"Errore durante il salvataggio: {e}")

    # --- METADATA (Offset) ---
    def get_model(self):
        if not self.sysex_data or len(self.sysex_data) <= 3: return "N/A"
        return {0x24:"MPK249", 0x25:"MPK261", 0x23:"MPK225"}.get(self.sysex_data[3], "Unknown")

    # Byte 7 contiene il numero del preset GIA' in base 1 (1-30), lo stesso
    # numero mostrato sul display della tastiera (vedi nsmith-/mpk2,
    # readProgramDump.py: presetId == 0 o > 30 viene considerato malformato).
    PRESET_MIN = 1
    PRESET_MAX = 30

    def get_preset_number(self):
        if not self.sysex_data or len(self.sysex_data) <= 7: return -1
        return self.sysex_data[7]

    def set_preset_number(self, number):
        """Imposta il numero del preset (1-30, come sul display della tastiera)."""
        if not self.sysex_data or len(self.sysex_data) <= 7: return False
        if self.PRESET_MIN <= number <= self.PRESET_MAX:
            self.sysex_data[7] = number
            return True
        return False

    def get_preset_name(self):
        if not self.sysex_data or len(self.sysex_data) <= 15: return ""
        # Legge 8 byte e rimuove gli spazi finali
        return self.sysex_data[8:16].decode('ascii', errors='ignore').rstrip(' ')

    def set_preset_name(self, name):
        if not self.sysex_data or len(self.sysex_data) <= 15: return
        # Prepara una stringa di 8 byte, riempiendo con spazi (' ')
        padded_name = name.encode('ascii', errors='ignore').ljust(8, b' ')[:8]
        self.sysex_data[8:16] = padded_name

    # --- CONTROLS  ---
    def get_knob(self, index):
        if not self.sysex_data: return {}
        offset = KNOB_OFFSET + (index - 1) * KNOB_SIZE
        block = self.sysex_data[offset:offset+KNOB_SIZE]
        type_map = {0x00: "MIDI_CC", 0x01: "AFTERTOUCH", 0x02: "INC_DEC1", 0x03: "INC_DEC2"}
        return { "type": type_map.get(block[0]), "channel": channel_map_rev.get(block[1]), "cc": block[2], "min": block[3], "max": block[4], "midi_to_din": "On" if block[5] == 1 else "Off", "msb": block[6], "lsb": block[7], "value": block[8] }

    def set_knob(self, index, **kwargs):
        if not self.sysex_data: return
        offset = KNOB_OFFSET + (index - 1) * KNOB_SIZE; block = self.sysex_data[offset:offset+KNOB_SIZE]
        type_map = {"MIDI_CC": 0x00, "AFTERTOUCH": 0x01, "INC_DEC1": 0x02, "INC_DEC2": 0x03}
        for k, v in kwargs.items():
            if k == "type": block[0] = type_map.get(str(v).upper(), block[0])
            elif k == "channel": block[1] = channel_map.get(v, block[1])
            elif k == "cc": block[2] = int(v)
            elif k == "min": block[3] = int(v)
            elif k == "max": block[4] = int(v)
            elif k == "midi_to_din": block[5] = 1 if str(v).upper() == "ON" else 0
            elif k == "msb": block[6] = int(v)
            elif k == "lsb": block[7] = int(v)
            elif k == "value": block[8] = int(v)
        self.sysex_data[offset:offset+KNOB_SIZE] = block
        
    def get_fader(self, index):
        if not self.sysex_data: return {}
        offset = FADER_OFFSET + (index - 1) * FADER_SIZE
        block = self.sysex_data[offset:offset+FADER_SIZE]
        return { "type": "AFTERTOUCH" if block[0] == 0x01 else "MIDI_CC", "channel": channel_map_rev.get(block[1]), "cc": block[2], "min": block[3], "max": block[4], "midi_to_din": "On" if block[5] == 1 else "Off" }

    def set_fader(self, index, **kwargs):
        if not self.sysex_data: return
        offset = FADER_OFFSET + (index - 1) * FADER_SIZE; block = self.sysex_data[offset:offset+FADER_SIZE]
        for k, v in kwargs.items():
            if k == "type": block[0] = 0x01 if str(v).upper() == "AFTERTOUCH" else 0x00
            elif k == "channel": block[1] = channel_map.get(v, block[1])
            elif k == "cc": block[2] = int(v)
            elif k == "min": block[3] = int(v)
            elif k == "max": block[4] = int(v)
            elif k == "midi_to_din": block[5] = 1 if str(v).upper() == "ON" else 0
        self.sysex_data[offset:offset+FADER_SIZE] = block

    def get_pad(self, index):
        if not self.sysex_data: return {}
        offset = PAD_OFFSET + (index - 1) * PAD_SIZE
        block = self.sysex_data[offset:offset+PAD_SIZE]
        type_raw = block[0]
        d = {"channel": channel_map_rev.get(block[1]), "midi_to_din": "On" if block[3] == 1 else "Off", "mode": "Toggle" if block[4] == 1 else "Momentary", "aftertouch": {0:"Off", 1:"Channel", 2:"Poly"}.get(block[5]), "off_color": color_map.get(block[9]), "on_color": color_map.get(block[10])}
        if type_raw == 1: d.update({"type": "ProgramChange", "program": block[6]})
        elif type_raw == 2: d.update({"type": "ProgramBank", "program": block[6], "msb": block[7], "lsb": block[8]})
        else: d.update({"type": "Note", "note": note_map_rev.get(block[2])})
        return d
        
    def set_pad(self, index, **kwargs):
        if not self.sysex_data: return
        offset = PAD_OFFSET + (index - 1) * PAD_SIZE; block = self.sysex_data[offset:offset+PAD_SIZE]
        type_map = {"NOTE": 0, "PROGRAMCHANGE": 1, "PROGRAMBANK": 2}
        if "type" in kwargs: block[0] = type_map.get(str(kwargs["type"]).upper(), block[0])
        for k, v in kwargs.items():
            if k == "channel": block[1] = channel_map[v]
            elif k == "midi_to_din": block[3] = 1 if str(v).upper() == "ON" else 0
            elif k == "mode": block[4] = 1 if str(v).upper() == "TOGGLE" else 0
            elif k == "aftertouch": block[5] = {"OFF":0, "CHANNEL":1, "POLY":2}.get(str(v).upper(), block[5])
            elif k == "off_color": block[9] = color_map_rev[v]
            elif k == "on_color": block[10] = color_map_rev[v]
            if block[0] == 0 and k == "note": block[2] = note_map[v]
            elif block[0] == 1 and k == "program": block[6] = int(v)
            elif block[0] == 2:
                if k == "program": block[6] = int(v)
                elif k == "msb": block[7] = int(v)
                elif k == "lsb": block[8] = int(v)
        self.sysex_data[offset:offset+PAD_SIZE] = block
        
    def _get_control(self, base_offset, index):
        if not self.sysex_data: return {}
        offset = base_offset + (index - 1) * CONTROL_SIZE
        block = self.sysex_data[offset:offset + CONTROL_SIZE]
        d = {}; type_raw = block[0]
        d['channel'] = channel_map_rev.get(block[1], block[1])
        d['mode'] = "Toggle" if block[3] == 1 else "Momentary"
        if type_raw in [0, 1, 2, 3]: d['midi_to_din'] = "On" if block[7] == 1 else "Off"

        if type_raw == 0: d.update({"type": "CC", "cc": block[2], "invert": "On" if block[5] == 1 else "Off"})
        elif type_raw == 1: d.update({"type": "Note", "note": note_map_rev.get(block[8], block[8]), "velocity": block[9]})
        elif type_raw == 2: d.update({"type": "ProgChange", "program": block[4]})
        elif type_raw == 3: d.update({"type": "ProgBank", "program": block[4], "msb": block[5], "lsb": block[6]})
        elif type_raw == 4: d.update({"type": "Keystroke", "key1": key1_map.get(block[11]), "key2": key2_map.get(block[12])})
        else: d['type'] = f"UNKNOWN_{type_raw}"
        return d

    def _write_control(self, base_offset, index, **kwargs):
        if not self.sysex_data: return
        offset = base_offset + (index - 1) * CONTROL_SIZE; block = self.sysex_data[offset:offset+CONTROL_SIZE]
        type_map = {"NOTE": 1, "CC": 0, "PROGCHANGE": 2, "PROGBANK": 3, "KEYSTROKE": 4}
        if "type" in kwargs:
            new_type_val = type_map.get(str(kwargs["type"]).upper())
            if new_type_val is not None: block[0] = new_type_val
        current_type = block[0]

        for k, v in kwargs.items():
            if k == "channel": block[1] = channel_map.get(v, block[1])
            elif k == "mode": block[3] = 1 if str(v).upper() == "TOGGLE" else 0
            if current_type in [0,1,2,3] and k == "midi_to_din": block[7] = 1 if str(v).upper() == "ON" else 0
            
            if current_type == 0:
                if k == "cc": block[2] = int(v)
                elif k == "invert": block[5] = 1 if str(v).upper() == "ON" else 0
            elif current_type == 1:
                if k == "note": block[8] = note_map.get(v, block[8])
                elif k == "velocity": block[9] = int(v)
            elif current_type == 2:
                if k == "program": block[4] = int(v)
            elif current_type == 3:
                if k == "program": block[4] = int(v)
                elif k == "msb": block[5] = int(v)
                elif k == "lsb": block[6] = int(v)
            elif current_type == 4:
                if k == "key1": block[11] = key1_map_rev.get(v, block[11])
                elif k == "key2": block[12] = key2_map_rev.get(v, block[12])
        self.sysex_data[offset:offset+CONTROL_SIZE] = block
        
    def get_switch(self, index): return self._get_control(SWITCH_OFFSET, index)
    def set_switch(self, index, **kwargs): self._write_control(SWITCH_OFFSET, index, **kwargs)
    def get_daw(self, name): return self._get_control(DAW_OFFSET, daw_names.index(name) + 1)
    def set_daw(self, name, **kwargs): self._write_control(DAW_OFFSET, daw_names.index(name) + 1, **kwargs)


# --- PRESET-WIDE SETTINGS -------------------------------------------------------
# Keyboard, wheels, pedals, tempo, note repeat, arpeggiator, transport and split live in
# two areas of the dump: 0x10-0x3C (before the pads) and 0x5DE-0x5F9 (after the DAW
# buttons). Offsets found by comparing the 30 factory presets of an MPK249 with the
# parameter lists of the Akai MPK249 User Guide (pp. 11, 19-22, 39-40) and nsmith-/mpk2.
# Fields marked verify=True are the probable byte but have not been confirmed on a
# keyboard yet: the editor shows them with a "?". Arp type and range were confirmed on an
# MPK249 on 4 Dec 2026 (Arp Type Down -> 0x5DE = 2, Range 3 -> 0x5E0 = 3). Note repeat mode,
# footswitch modes, arp pattern and split switch match the MPK261 memory map published in
# hypercube-software/Audio-Workshops (MPK2 presets share one layout). Arp steps: 4 steps in
# the low bits of each byte, step 1 = bit 0 of 0x5E5 (checked on the keyboard, 4 Dec 2026).
TIME_DIVISIONS = ["1/4", "1/4T", "1/8", "1/8T", "1/16", "1/16T", "1/32", "1/32T"]
ARP_TYPES = ["Up", "Up Double", "Down", "Down Double", "Inclusive", "Inclusive Double", "Exclusive",
             "Exclusive Double", "Random", "Random Double", "Chord"]
TRANSPORT_TYPES = ["MMC", "MMC/MIDI Clock", "MIDI Real Time", "MIDI CC", "Pro Tools Express"]
FOOTSWITCH_TYPES = ["MIDI CC", "Tap Tempo", "Play", "Record", "Stop", "Play/Stop", "Arp/Seq", "Sustain"]
SPLIT_TARGETS = ["Pitch Bend", "Mod Wheel", "Footswitch 1", "Footswitch 2", "Expression", "Arpeggiator", "Aftertouch"]
SPLIT_ZONES = ["Off", "A", "B", "A+B"]


def _field(key, label, offset, kind, **extra):
    return dict(key=key, label=label, offset=offset, kind=kind, **extra)


def _footswitch(n, base):
    return [
        _field(f"fs{n}_type", "Type", base, "choice", options=FOOTSWITCH_TYPES),
        _field(f"fs{n}_channel", "MIDI channel", base + 1, "channel"),
        _field(f"fs{n}_cc", "CC", base + 2, "int", lo=0, hi=127, only={f"fs{n}_type": ["MIDI CC"]}),
        _field(f"fs{n}_mode", "Mode", base + 3, "choice", options=["Momentary", "Toggle"]),
        _field(f"fs{n}_midi_to_din", "MIDI to DIN", base + 5, "onoff"),
    ]


# (section title, [fields]). kind: channel | choice | int | signed | onoff | note | tempo | steps | zone
SETTINGS = [
    ("Keyboard", [
        _field("kb_channel", "MIDI channel", 0x1D, "channel"),
        _field("kb_octave", "Octave", 0x1E, "signed", lo=-3, hi=3, bias=4),
        _field("kb_transpose", "Transpose", 0x22, "signed", lo=-36, hi=36, bias=36),
        _field("kb_midi_to_din", "MIDI to DIN", 0x21, "onoff"),
        # 0x1F per the MPK261 memory map (1 = Channel in all 30 factory presets). An MPK249
        # test on 3 Dec 2026 did not see this byte move with Aftertouch Off: still to confirm.
        _field("kb_aftertouch", "Aftertouch", 0x1F, "choice", options=["Off", "Channel"], verify=True),
        _field("transport", "Transport", 0x23, "choice", options=TRANSPORT_TYPES),
    ]),
    ("Pitch bend", [
        _field("pb_channel", "MIDI channel", 0x29, "channel"),
        _field("pb_midi_to_din", "MIDI to DIN", 0x2A, "onoff"),
    ]),
    ("Mod wheel", [
        _field("mw_channel", "MIDI channel", 0x24, "channel"),
        _field("mw_cc", "CC", 0x25, "int", lo=0, hi=127),
        _field("mw_min", "Min", 0x26, "int", lo=0, hi=127),
        _field("mw_max", "Max", 0x27, "int", lo=0, hi=127),
        _field("mw_midi_to_din", "MIDI to DIN", 0x28, "onoff"),
    ]),
    ("Expression pedal", [
        _field("exp_channel", "MIDI channel", 0x2C, "channel"),
        _field("exp_cc", "CC", 0x2D, "int", lo=0, hi=127),
        _field("exp_min", "Min", 0x2E, "int", lo=0, hi=127),
        _field("exp_max", "Max", 0x2F, "int", lo=0, hi=127),
        _field("exp_midi_to_din", "MIDI to DIN", 0x30, "onoff"),
    ]),
    ("Footswitch 1", _footswitch(1, 0x31)),
    ("Footswitch 2", _footswitch(2, 0x37)),
    ("Tempo & Note Repeat", [
        _field("tempo", "Tempo (BPM)", 0x11, "tempo", lo=30, hi=300),
        _field("time_division", "Time division", 0x14, "choice", options=TIME_DIVISIONS),
        _field("nr_mode", "Note repeat mode", 0x15, "choice", options=["Momentary", "Toggle"]),
    ]),
    ("Arpeggiator", [
        _field("arp_type", "Type", 0x5DE, "choice", options=ARP_TYPES),
        _field("arp_range", "Range (octaves)", 0x5E0, "int", lo=0, hi=3),
        # One gate and one swing for arpeggiator and note repeat, stored twice in the dump
        # (a change on the keyboard moved 0x16 and 0x5E1 together, test of 4 Dec 2026).
        _field("arp_gate", "Gate % (arp + note repeat)", 0x5E1, "int", lo=0, hi=99, mirror=0x16),
        _field("arp_swing", "Swing % (arp + note repeat)", 0x5E2, "int", lo=50, hi=75, mirror=0x17),
        _field("arp_pattern", "Pattern", 0x5E3, "onoff"),
        _field("arp_length", "Pattern length", 0x5E4, "int", lo=1, hi=16, only={"arp_pattern": ["On"]}),
        _field("arp_steps", "Pattern steps", 0x5E5, "steps", only={"arp_pattern": ["On"]}),
    ]),
    ("Keyboard split", [
        _field("split", "Split", 0x5F7, "onoff"),
        _field("split_note", "Split note", 0x5F8, "note", only={"split": ["On"]}),
        _field("split_b_channel", "Zone B channel", 0x5F9, "channel", only={"split": ["On"]}),
    ] + [_field(f"split_{i}", t, 0x5E9 + i, "zone", only={"split": ["On"]}) for i, t in enumerate(SPLIT_TARGETS)]),
]

SETTINGS_BY_KEY = {f["key"]: f for _, fields in SETTINGS for f in fields}

# Sections that only some models use (model byte of the dump). The split bytes come from
# notes on an MPK261 (nsmith-/mpk2); an MPK249 has no Split menu and ignored them in a
# test on 4 Dec 2026, so the editor hides them there and leaves those bytes as they are.
SECTION_MODELS = {"Keyboard split": {0x25}}


def settings_for(model_id):
    """[(section title, fields)] the editor shows for a model (0x24 MPK249, 0x25 MPK261, 0x23 MPK225)."""
    return [(t, f) for t, f in SETTINGS if model_id in SECTION_MODELS.get(t, {model_id})]


def setting_options(field):
    """Values the editor offers for a field (None = free number)."""
    k = field["kind"]
    if k == "channel": return list(channel_map.keys())
    if k == "choice": return list(field["options"])
    if k == "onoff": return ["Off", "On"]
    if k == "note": return list(note_map.keys())
    if k == "zone": return list(SPLIT_ZONES)
    return None


def _get_setting(data, f):
    k, o = f["kind"], f["offset"]
    if k == "channel": return channel_map_rev.get(data[o], data[o])
    if k == "choice": return f["options"][data[o]] if data[o] < len(f["options"]) else data[o]
    if k == "onoff": return "On" if data[o] else "Off"
    if k == "note": return note_map_rev.get(data[o], data[o])
    if k == "signed": return data[o] - f["bias"]
    if k == "tempo": return (data[o] << 7) | data[o + 1]
    if k == "steps": return "".join("x" if data[o + i // 4] >> (i % 4) & 1 else "-" for i in range(16))
    if k == "zone": return SPLIT_ZONES[(1 if data[o] else 0) | (2 if data[o + 7] else 0)]
    return data[o]


def _set_setting(data, f, v):
    k, o = f["kind"], f["offset"]
    if k == "channel": data[o] = channel_map[v]
    elif k == "choice": data[o] = f["options"].index(v)
    elif k == "onoff": data[o] = 1 if str(v).upper() == "ON" else 0
    elif k == "note": data[o] = note_map[v]
    elif k in ("int", "signed", "tempo"):
        n = int(v)
        if not f["lo"] <= n <= f["hi"]: raise ValueError(f"{f['label']}: use a value from {f['lo']} to {f['hi']}")
        if k == "signed": data[o] = n + f["bias"]
        elif k == "tempo": data[o], data[o + 1] = n >> 7, n & 0x7F
        else: data[o] = n
        if "mirror" in f: data[f["mirror"]] = data[o]
    elif k == "steps":
        s = str(v).strip()
        if len(s) != 16 or set(s) - set("x-"): raise ValueError(f"{f['label']}: 16 characters, x = on, - = off")
        for b in range(4):
            data[o + b] = sum(1 << i for i in range(4) if s[b * 4 + i] == "x")
    elif k == "zone":
        z = SPLIT_ZONES.index(v)
        data[o], data[o + 7] = z & 1, (z >> 1) & 1


def _preset_settings(self):
    """{key: value} of every preset-wide setting, empty without a full MPK249 dump."""
    if not self.sysex_data or len(self.sysex_data) < 0x5FA: return {}
    return {f["key"]: _get_setting(self.sysex_data, f)
            for _, fields in settings_for(self.sysex_data[3]) for f in fields}


def _set_preset_settings(self, **values):
    """Write settings by key. Values are checked first: on any error nothing is changed."""
    if not self.sysex_data or len(self.sysex_data) < 0x5FA: return
    data = bytearray(self.sysex_data)
    for key, v in values.items():
        _set_setting(data, SETTINGS_BY_KEY[key], v)
    self.sysex_data[:] = data


MPK2Preset.get_settings = _preset_settings
MPK2Preset.set_settings = _set_preset_settings


# --- WHICH FIELDS COUNT FOR EACH TYPE -------------------------------------------
# From the parameter tables of the MPK249 User Guide (pp. 35-38). Fields not listed for
# a type are ignored by the keyboard: the editor greys them out and leaves their bytes alone.
FIELDS_BY_TYPE = {
    "knob": {
        "MIDI_CC": ["channel", "cc", "min", "max", "midi_to_din"],
        "AFTERTOUCH": ["channel", "min", "max", "midi_to_din"],
        "INC_DEC1": ["channel", "msb", "lsb", "value", "midi_to_din"],
        "INC_DEC2": ["channel", "cc", "midi_to_din"],
    },
    "fader": {
        "MIDI_CC": ["channel", "cc", "min", "max", "midi_to_din"],
        "AFTERTOUCH": ["channel", "min", "max", "midi_to_din"],
    },
    "pad": {
        "Note": ["channel", "note", "aftertouch", "mode", "off_color", "on_color", "midi_to_din"],
        "ProgramChange": ["channel", "program", "off_color", "on_color", "midi_to_din"],
        "ProgramBank": ["channel", "program", "msb", "lsb", "off_color", "on_color", "midi_to_din"],
    },
    "switch": {
        "CC": ["channel", "cc", "mode", "invert", "midi_to_din"],
        "Note": ["channel", "note", "velocity", "mode", "midi_to_din"],
        "ProgChange": ["channel", "program", "midi_to_din"],
        "ProgBank": ["channel", "program", "msb", "lsb", "midi_to_din"],
        "Keystroke": ["key1", "key2"],
    },
}


def fields_for(kind, type_name):
    """Fields that matter for a control of this kind ('daw' = 'switch') and type."""
    table = FIELDS_BY_TYPE["switch" if kind == "daw" else kind]
    return ["type"] + table.get(type_name, sorted({f for v in table.values() for f in v}))
