# File: mpk2_help.py
"""Help texts of the MPK249 Visual Preset Editor: tooltips, the Help window and docs/HELP.md.

Everything the app explains lives here, in one place, so the tooltips, the Help
window and the HELP.md page on GitHub always say the same thing.
The descriptions of the controls follow the Akai MPK249 User Guide (Edit mode and
the "Mode Parameters" appendix).

    python mpk2_help.py > docs/HELP.md     regenerates the GitHub page
"""

# --- tooltips of the main window buttons -----------------------------------------
BUTTONS = {
    "preset_info": "Name of the preset (up to 8 characters) and its memory (1-30): Send > To memory writes it there. "
                   "Click to change them.",
    "preset_settings": "Settings of the whole preset: keyboard channel, octave, transpose, transport, "
                       "pitch bend, mod wheel, pedals, tempo, note repeat and arpeggiator (keyboard split on the MPK261).",
    "pads_banks": "Tools for a whole bank: pad notes from a starting note, one MIDI channel for a bank, "
                  "copy a bank onto another.",
    "help": "How the editor works, what each menu does and what each parameter means (F1).",
    "get": "Bring a preset in from the keyboard: one of the 30 memories, the active preset with its unsaved "
           "changes, or wait for the keyboard to send one (Shift+click).",
    "send": "Send the preset to the keyboard: into its memory (permanent), or into the active preset "
            "to try it at once without saving.",
    "cancel": "Stop waiting for a preset from the keyboard.",
    "editor_help": "Show or hide the help on this control: what the selected Type does, what changes with "
                   "another Type, and what each field means (F1). The choice is remembered.",
    "style_switch": "Show photo / Show drawing: switch between the drawing of the keyboard and its photo.",
}

# --- control editor: the Type of each control ----------------------------------------
TYPES = {
    "knob": {
        "MIDI_CC": "Sends a Control Change: the knob position goes from Min to Max on the chosen CC number.",
        "AFTERTOUCH": "Sends channel aftertouch (pressure) values from Min to Max.",
        "INC_DEC1": "Relative knob for an NRPN: MSB and LSB choose the parameter number, "
                    "turning it sends increment / decrement messages of Value.",
        "INC_DEC2": "Relative knob on one CC: turning right sends 'increase', turning left 'decrease', "
                    "for software that supports relative (endless) encoders.",
    },
    "fader": {
        "MIDI_CC": "Sends a Control Change: the fader position goes from Min to Max on the chosen CC number.",
        "AFTERTOUCH": "Sends channel aftertouch (pressure) values from Min to Max.",
    },
    "pad": {
        "Note": "Plays a note, with the velocity of the hit. Can also send aftertouch while pressed.",
        "ProgramChange": "Sends a Program Change (patch number) when hit.",
        "ProgramBank": "Sends a Bank Select (MSB and LSB) followed by a Program Change, "
                       "to reach sounds beyond the first 128.",
    },
    "switch": {
        "CC": "Sends a Control Change: 127 when pressed and 0 when released (Momentary), "
              "or 127 / 0 on alternate presses (Toggle).",
        "Note": "Plays a note with a fixed Velocity.",
        "ProgChange": "Sends a Program Change (patch number).",
        "ProgBank": "Sends a Bank Select (MSB and LSB) followed by a Program Change.",
        "Keystroke": "Types a key on the computer keyboard (Key 1), optionally with a modifier such as "
                     "Control or Shift (Key 2). Sends no MIDI.",
    },
}

# --- control editor: every field ---------------------------------------------------
FIELDS = {
    "type": "What the control sends. Only the fields used by this type can be edited, the others are greyed out.",
    "channel": "MIDI channel. Common = the keyboard's own channel (Preset Settings > Keyboard). "
               "USBA1-16 / USBB1-16 = channel 1-16 on USB port A or B (B is the second MIDI device of the MPK).",
    "cc": "Control Change number, 0-127 (e.g. 1 = modulation, 7 = volume, 10 = pan, 64 = sustain).",
    "min": "Value sent at the bottom / left end, 0-127. Set Min higher than Max to reverse the direction.",
    "max": "Value sent at the top / right end, 0-127.",
    "midi_to_din": "On: the messages also go out of the MIDI Out socket on the back (for hardware synths). "
                   "USB always receives them.",
    "msb": "Bank Select MSB (CC 0), 0-127. For Inc/Dec 1 knobs: high byte of the NRPN number.",
    "lsb": "Bank Select LSB (CC 32), 0-127. For Inc/Dec 1 knobs: low byte of the NRPN number.",
    "value": "Inc/Dec 1 knobs: the amount sent with each increment or decrement, 0-127.",
    "mode": "Momentary: on while you hold it, off when you let go. Toggle: one press on, next press off.",
    "aftertouch": "Pressure after the hit. Off, Channel (one value for the whole channel) or "
                  "Poly (one value per pad / note).",
    "note": "Note sent, C-1 to G9 (C4 = MIDI note 60, middle C).",
    "program": "Program Change number, 0-127.",
    "off_color": "Pad colour while the pad is not pressed (the fill of the pad on screen).",
    "on_color": "Pad colour while the pad is pressed or toggled on (the border of the pad on screen).",
    "invert": "On: the switch sends the opposite values (0 when pressed, 127 when released).",
    "velocity": "Velocity of the note, 0-127 (switches have no velocity sensing).",
    "key1": "Key typed on the computer: letters, numbers, F1-F12, arrows, Return, Esc...",
    "key2": "Modifier held together with Key 1: None, Control, Shift, Alt / Option, or a combination.",
}

# --- control editor: names of the fields, and the help panel next to them ---------------
FIELD_LABELS = {"cc": "CC", "midi_to_din": "MIDI to DIN", "msb": "MSB", "lsb": "LSB", "key1": "Key 1", "key2": "Key 2",
                "off_color": "Off color", "on_color": "On color"}


def field_label(field):
    """Name of a field as the editor shows it."""
    return FIELD_LABELS.get(field, field.replace("_", " ").capitalize())


# What changes when you change the Type of a control.
SWITCHING = {
    "knob": "MIDI_CC and AFTERTOUCH send the knob position, from Min to Max: MIDI_CC as controller number CC, "
            "AFTERTOUCH as channel pressure (no CC number: only what listens to aftertouch reacts). "
            "INC_DEC1 and INC_DEC2 send no position, only 'one step up / one step down', for software "
            "that supports endless (relative) encoders.",
    "fader": "Both types send the fader position, from Min (fader down) to Max (fader up). "
             "MIDI_CC sends it as controller number CC, so you choose which parameter moves. "
             "AFTERTOUCH sends it as channel pressure, the message the keys send when you press harder: "
             "it has no CC number, and only what listens to aftertouch reacts (often vibrato, filter or volume "
             "in synths). Min and Max count for both types.",
    "pad": "Note plays a sound. ProgramChange and ProgramBank change the sound (patch) of the synth or plugin "
           "listening on the channel. The two colours count for every type.",
    "switch": "CC and Note send a message when pressed (and on release, with Momentary). ProgChange and ProgBank "
              "change the sound of the synth or plugin. Keystroke sends no MIDI: it types on the computer keyboard.",
}


def control_help(kind, type_name, active):
    """Text of the help panel of the control editor (light Markdown, see PAGES)."""
    kind = "switch" if kind == "daw" else kind
    out = [f"## {type_name}", TYPES.get(kind, {}).get(type_name, ""),
           "", "## Changing the type", SWITCHING.get(kind, ""),
           "", "## Fields used"]
    out += [f"- **{field_label(f)}**: {FIELDS.get(f, '')}" for f in active if f != "type"]
    out += ["", "Greyed-out fields are ignored by the keyboard with this type; their values stay in the preset."]
    return "\n".join(out)


# --- Preset Settings window, by setting key (see mpk2_preset.SETTINGS) ----------------
_CH = "MIDI channel of {}: USBA1-16 / USBB1-16 (USB port A or B), Common = keyboard channel."
_DIN = "On: also send to the MIDI Out socket (USB always receives)."
SETTINGS = {
    "kb_channel": "MIDI channel of the keys. Controls set to 'Common' use this channel too.",
    "kb_octave": "Octave shift of the keys, -3 to +3 (the Octave buttons on the keyboard).",
    "kb_transpose": "Transpose of the keys in semitones, -36 to +36.",
    "kb_aftertouch": "Aftertouch of the keys: Off, or Channel (pressing harder on a held key sends channel pressure).",
    "kb_midi_to_din": "On: notes also go out of the MIDI Out socket (USB always receives them).",
    "transport": "What the transport buttons (Rewind, Forward, Stop, Play, Record) send: MMC, MMC and MIDI Clock, "
                 "MIDI Real Time, MIDI CC or Pro Tools Express. Choose the one your DAW expects.",
    "pb_channel": _CH.format("the pitch bend wheel"), "pb_midi_to_din": _DIN,
    "mw_channel": _CH.format("the mod wheel"), "mw_cc": "CC sent by the mod wheel (1 = modulation).",
    "mw_min": "Mod wheel value at the bottom, 0-127.", "mw_max": "Mod wheel value at the top, 0-127.",
    "mw_midi_to_din": _DIN,
    "exp_channel": _CH.format("the expression pedal"), "exp_cc": "CC sent by the expression pedal (11 = expression).",
    "exp_min": "Pedal value heel down, 0-127.", "exp_max": "Pedal value toe down, 0-127.", "exp_midi_to_din": _DIN,
    "fs_type": "What the footswitch does: MIDI CC, Tap Tempo, Play, Record, Stop, Play/Stop, "
               "Arp/Seq (arpeggiator on/off) or Sustain.",
    "fs_channel": _CH.format("the footswitch"),
    "fs_cc": "CC sent when Type is MIDI CC (64 = sustain).",
    "fs_mode": "Momentary: on while pressed. Toggle: one press on, next press off.",
    "fs_midi_to_din": _DIN,
    "tempo": "Internal tempo, 30-300 BPM, used by the arpeggiator and Note Repeat when the clock is internal.",
    "time_division": "Note length of Note Repeat and the arpeggiator: 1/4 to 1/32, T = triplet.",
    "nr_mode": "Note Repeat button: Momentary (on while held) or Toggle (press on, press off).",
    "arp_type": "Order of the arpeggio notes: Up, Down, Inclusive (up and down, end notes twice), "
                "Exclusive (up and down, end notes once), Random, Chord. 'Double' plays each note twice.",
    "arp_range": "How many octaves the arpeggio climbs above the notes you hold, 0-3.",
    "arp_gate": "Length of each note, as % of the time division (0-99). One value for the arpeggiator "
                "and Note Repeat: the keyboard keeps them together.",
    "arp_swing": "Swing, 50% (straight) to 75%. One value for the arpeggiator and Note Repeat.",
    "arp_pattern": "On: the arpeggiator follows a rhythm pattern of steps (some steps are rests).",
    "arp_length": "Number of steps of the pattern, 1-16.",
    "arp_steps": "The 16 steps of the pattern: click a step to switch it on (it plays) or off (rest). Only the first 'Pattern length' steps are used.",
    "split": "On: the keys are split in two zones, A below the split note and B from the split note up.",
    "split_note": "First note of zone B.",
    "split_b_channel": "MIDI channel of zone B (zone A uses the keyboard channel).",
    "split_zone": "Which zone this function applies to: A, B, both (A+B) or none (Off).",
}


def setting_help(key):
    """Tooltip of a Preset Settings field (footswitch and split fields share one text)."""
    if key in SETTINGS: return SETTINGS[key]
    if key.startswith("fs") and "_" in key: return SETTINGS.get("fs_" + key.split("_", 1)[1], "")
    if key.startswith("split_"): return SETTINGS["split_zone"]
    return ""


def field_help(kind, field, type_name=None):
    """Tooltip of a field of the control editor; for 'type' it also explains the selected type."""
    text = FIELDS.get(field, "")
    if field == "type" and type_name:
        what = TYPES.get("switch" if kind == "daw" else kind, {}).get(type_name)
        if what: text = f"{type_name}: {what}\n\n{text}"
    return text


# --- Help window pages (also docs/HELP.md) -------------------------------------
# Light Markdown: "## " heading, "- " bullet, **bold**. The Help window renders the same text.
PAGES = [
    ("Getting started", """
This editor reads, edits and writes the presets of the Akai MPK249 (MPK225 and MPK261 should work too, but are untested).

## Three steps, left to right
- **1. Get**: bring a preset in from the keyboard (Get button or menu), or open a .syx file (File > Open).
- **2. Edit**: click any knob, fader, switch, pad or DAW button on the picture. The A/B/C buttons next to the knobs change the control bank, the A/B/C/D buttons next to the pads change the pad bank. Settings holds what belongs to the whole preset (keyboard, pedals, arpeggiator...); Pads & banks changes a whole bank at once.
- **3. Send**: to the active preset to try it at once without saving, to its memory to store it, or save it to a file (File > Save).

## Memory and active preset
The keyboard holds 30 presets, in memories 1-30. The one you play is copied from its memory into the keyboard's working memory: that is the **active preset**. Changes made to the active preset, from the keyboard's Edit mode or with Send > To active preset, are lost when you select another preset or switch off, unless you store them: on the keyboard press PRESET, then the right cursor button until "Store Program", then press the Value dial.

## Tooltips
Rest the mouse on any button, or on the name of a field in the editors, to see what it does. F1 opens this Help.
"""),
    ("Get and Send", """
The Get and Send buttons open a short list; the Get and Send menus hold the same commands. They differ in where they read or write.

## Get
- **From memory 1-30** (Ctrl+G opens the list): the keyboard sends a copy of that stored preset, complete with its settings, in about a second. Nothing changes on the keyboard, even if that preset is not the active one.
- **Active preset** (Ctrl+Shift+G): reads the preset you are playing right now, with the changes not saved yet. Its preset-wide settings are not read from the keyboard: they come from the last Get or Send of that memory in this session, otherwise defaults are shown.
- **Wait for the keyboard to send** (or Shift+click on Get): the editor only listens, and you send the preset from the keyboard: GLOBAL > SysEx > Send Program, choose the number (not "All") and press the Value dial. Nothing is sent to the keyboard. Cancel stops waiting.
- **All 30 memories to a folder** (Get menu): a backup, one .syx per memory, in a new dated folder.

## Send
- **To memory** (Ctrl+Enter): writes the whole preset (controls and settings) into its memory, the number shown next to the name. The preset that was there is replaced, the app asks first. This is permanent.
- **Autoselect after send** (tick): after sending, the keyboard switches to that memory, so you hear the new version at once. The editor first reads which preset is active, so the keyboard goes straight to the memory (or, if it is already the active one, its working memory is refreshed). Without it the keyboard keeps playing the old copy until the preset is selected again.
- **To active preset (not saved)** (Ctrl+Shift+Enter): writes the controls and the preset settings into the preset you are playing, in less than a second. Nothing is saved: selecting a preset or switching off brings back the stored version. To keep it, store it on the keyboard (PRESET, right cursor to "Store Program", Value dial) or use Send > To memory. MIDI to DIN of the mod wheel and pitch bend is not sent this way. Measured on the MPK249 only.

## Which one?
- Try ideas quickly: Send > To active preset, then Get > Active preset to read back what you changed on the keyboard.
- Keep the result: Send > To memory (and File > Save for a copy on the computer).

## Ports
The MPK2 exchanges presets on its 4th MIDI port (Windows: MIDIIN4 / MIDIOUT4 (MPK249), Mac: MPK249 Remote). On Windows a port can be used by one program at a time: close your DAW or disable that port in it if the editor cannot open it.
"""),
    ("Menus", """
## The bar
- **Get**: see the Get and Send page.
- **Edit**: the name and memory of the preset (click to change them), **Settings** (see the Preset Settings page) and **Pads & banks**.
- **Send**: see the Get and Send page.
- **?**: this window (F1).
The line at the bottom says what the editor is doing and which MIDI ports it uses.

## File
- **Open...** (Ctrl+O): open a .syx file with one preset.
- **Save** (Ctrl+S): save into the file the preset came from; a preset from the keyboard asks for a name.
- **Save as...** (Ctrl+Shift+S): save to a new .syx file.
- **Quit** (Ctrl+Q). On the Mac it is in the application menu, and Ctrl is Cmd.

## Get, Send
The same commands as the Get and Send buttons, plus **All 30 memories to a folder** (backup).

## Edit
- **Name and memory...**: name (up to 8 characters) and memory (1-30). The memory is where Send > To memory writes.
- **Preset settings...**: keyboard, wheels, pedals, tempo, note repeat and arpeggiator.
- **Pad notes...**: consecutive notes on the 16 pads of a bank, from a starting note, chromatic or white notes only.
- **MIDI channel...**: one MIDI channel for all knobs, faders, switches or pads of a bank, or of all banks.
- **Copy bank...**: copy a bank of knobs, faders, switches or pads onto another bank.

## Setup
Things of the whole keyboard and of the editor, not of a preset.
- **Global settings...**: read and change the keyboard's global settings: apply them until power off, or save them on the keyboard.
- **Model and firmware...**: which MPK2 is connected, its firmware and serial number.
- **MIDI ports...**: choose the ports by hand if the keyboard is not found. Auto-detect finds them again.
- **Align boxes** (F12): if the boxes do not sit on the controls, drag a group (Shift+drag changes the spacing, arrows nudge, + / - box size), S saves, R resets, Esc ends.

## Help
- **Help** (F1): this window.
- **Diagnostics and log...**: versions, MIDI ports and the last lines of the log. Copy all puts it on the clipboard for a bug report, Detailed log records every MIDI message.

## On the picture
- Click a box to edit that control. Pads show their off colour as fill and their on colour as border.
- **A/B/C** (controls) and **A/B/C/D** (pads) change the bank shown.
- **Show photo / Show drawing** (bottom right corner): switch between the drawing and the photo of the keyboard.
"""),
    ("Controls", """
Click a control on the picture to edit it. Only the fields used by the chosen Type can be edited: the others are greyed out and left as they are in the preset. The **?** button (or F1) in the editor opens a help panel on the chosen Type and its fields.

## Fields used by every type
- **Channel**: Common = the keyboard channel (Preset Settings > Keyboard). USBA1-16 / USBB1-16 = channel 1-16 on USB port A or B: the MPK shows up as more than one MIDI device, B is the second one.
- **MIDI to DIN**: On = also send out of the MIDI Out socket on the back. USB always receives the messages.

## Knobs (24: 8 per bank A/B/C)
- **MIDI_CC**: sends CC number **CC** from **Min** to **Max**. Min higher than Max reverses the knob.
- **AFTERTOUCH**: sends channel aftertouch from Min to Max.
- **INC_DEC1**: relative knob for an NRPN. **MSB** and **LSB** choose the NRPN number, **Value** is the amount of each increment / decrement.
- **INC_DEC2**: relative knob on one CC (**CC**), for software that supports endless / relative encoders.

## Faders (24: 8 per bank)
- **MIDI_CC**: sends CC number **CC**, from **Min** (fader down) to **Max** (fader up).
- **AFTERTOUCH**: sends channel pressure from **Min** to **Max**. No CC number: only what listens to aftertouch reacts.
- Channel, Min, Max and MIDI to DIN count with both types; CC counts only with MIDI_CC.

## Pads (64: 16 per bank A/B/C/D)
- **Note**: plays **Note** with the velocity of the hit. **Aftertouch** Off, Channel or Poly. **Mode** Momentary (note off when released) or Toggle (note off on the next hit).
- **ProgramChange**: sends **Program** (0-127).
- **ProgramBank**: sends Bank Select **MSB** and **LSB**, then **Program**.
- **Off color** / **On color**: the pad light when not pressed / when pressed or toggled on (17 colours).

## Switches (24: 8 per bank) and DAW buttons
The 4 DAW buttons next to the transport work like the switches.
- **CC**: sends CC **CC**: 127 when pressed. **Mode** Momentary (0 on release) or Toggle (127 / 0 on alternate presses). **Invert** swaps the values.
- **Note**: plays **Note** with a fixed **Velocity**, Momentary or Toggle.
- **ProgChange**: sends **Program**.
- **ProgBank**: sends **MSB**, **LSB** and **Program**.
- **Keystroke**: types a computer key (**Key 1**) with an optional modifier (**Key 2**: Control, Shift, Alt / Option...). No MIDI.

## Values
Numbers go from 0 to 127. Notes go from C-1 (MIDI note 0) to G9 (127): C4 is MIDI note 60, middle C.
"""),
    ("Preset Settings", """
Settings of the whole preset (not Global settings): **Send > To active preset** plays them at once without storing anything, **Send > To memory** stores them in the preset memory. Get > Active preset does not read them yet. Fields marked (?) sit at their probable place in the preset but are not confirmed on a keyboard yet.

## Keyboard
- **MIDI channel**: channel of the keys, also used by controls set to Common.
- **Octave** (-3 to +3) and **Transpose** (-36 to +36 semitones).
- **Aftertouch**: Off or Channel (pressure on held keys).
- **MIDI to DIN**: also send the notes to the MIDI Out socket.
- **Transport**: what the transport buttons send: MMC, MMC/MIDI Clock, MIDI Real Time, MIDI CC or Pro Tools Express. Pick the one your DAW expects.

## Pitch bend and mod wheel
- Channel and MIDI to DIN for both, CC, Min and Max for the mod wheel.

## Pedals
- **Expression pedal**: channel, CC, Min (heel) and Max (toe).
- **Footswitch 1 and 2**: Type MIDI CC, Tap Tempo, Play, Record, Stop, Play/Stop, Arp/Seq or Sustain. CC is used by the MIDI CC type. Mode Momentary or Toggle.

## Tempo and Note Repeat
- **Tempo**: 30-300 BPM, used by the arpeggiator and Note Repeat on the internal clock.
- **Time division**: 1/4 to 1/32, T = triplet.
- **Note repeat mode**: Momentary (on while held) or Toggle. Gate and Swing are shared with the arpeggiator.

## Arpeggiator
- **Type**: Up, Down, Inclusive (up and down, end notes repeated), Exclusive (up and down, end notes once), Random, Chord. Double plays each note twice.
- **Range**: how many octaves the arpeggio climbs, 0-3.
- **Gate** (note length, % of the time division) and **Swing** (50-75%): one value for the arpeggiator and Note Repeat together.
- **Pattern** On: the arpeggio follows a rhythm of **Pattern length** steps; in **Pattern steps** click a step to switch it on (it plays) or off (rest).

## Keyboard split (MPK261 only)
The MPK249 has no split: the editor shows this page only for MPK261 presets.
- **Split** On divides the keys in zone A (below **Split note**) and zone B (from Split note up). **Zone B channel** is the channel of zone B.
- The other lines choose which zone each function applies to (pitch bend, mod wheel, footswitches, expression, arpeggiator, aftertouch): A, B, A+B or Off.
"""),
    ("Troubleshooting", """
- **The keyboard is not found**: use Setup > MIDI ports. On Windows close other programs that use MIDIIN4 / MIDIOUT4 (Ableton, other editors).
- **Send works but the keyboard does not change**: switch the MPK249 off and on again. After an interrupted transfer it can stop applying presets until it is restarted.
- **Get > From memory gets no answer**: check Setup > MIDI ports, or use Get > Wait for the keyboard to send.
- **Get > Wait for the keyboard to send waits forever**: on the keyboard use GLOBAL > SysEx > Send Program with a single preset number, not All.
- **Send > To active preset does nothing visible**: you are playing another preset than you think, or a preset was selected after the send (that reloads the stored version).
- **Something else**: open Help > Diagnostics and log, Copy all, and paste it in an issue on GitHub. The log and the last preset sent and received (last_sent.syx, last_received.syx) are in the log folder.
"""),
]


def markdown():
    """docs/HELP.md: the same pages as the Help window."""
    out = ["# MPK249 Visual Preset Editor - Help", "",
           "_The same text is in the app: Help button or F1. Generated from `mpk2_help.py`._", ""]
    for title, body in PAGES:
        out += [f"## {title}", ""]
        for line in body.strip().splitlines():
            out.append("#" + line if line.startswith("## ") else line)
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    import sys
    sys.stdout.write(markdown())
