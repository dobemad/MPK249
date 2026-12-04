# MPK249 Visual Preset Editor - Help

_The same text is in the app: Help button or F1. Generated from `mpk2_help.py`._

## Getting started

This editor reads, edits and writes the presets of the Akai MPK249 (MPK225 and MPK261 should work too, but are untested).

### Three steps
- **1. Bring a preset in**: Get from Keyboard, Get live, or Load from File.
- **2. Edit it**: click any knob, fader, switch, pad or DAW button on the picture. The A/B/C buttons next to the knobs change the control bank, the A/B/C/D buttons next to the pads change the pad bank. Preset Settings holds what belongs to the whole preset (keyboard, pedals, arpeggiator...).
- **3. Put it back**: Send live to try it at once without saving, Send to Keyboard to store it in a slot, or Save to File.

### Presets on the MPK249
The keyboard holds 30 presets (slots 1-30). The one you play is loaded from its slot into the keyboard's working memory (RAM). Changes made in the working memory, from the keyboard's Edit mode or with Send live, are lost when you select another preset or switch off, unless you store them: on the keyboard press PRESET, then the right cursor button until "Store Program", then press the Value dial.

### Tooltips
Rest the mouse on any button, or on the name of a field in the editors, to see what it does. F1 opens this Help.

## Get and Send

Four buttons talk to the keyboard. They differ in where they read or write.

### Reading
- **Get from Keyboard**: the editor waits, and you send the preset from the keyboard: GLOBAL > SysEx > Send Program, choose the number (not "All") and press the Value dial. You get the preset as it is stored in its slot, complete with Preset Settings. Nothing is sent to the keyboard. Cancel stops waiting.
- **Get live**: reads the preset that is active right now from the keyboard's working memory, in about a second, with no menu on the keyboard. It also shows changes that are not saved yet. The Preset Settings are not in that memory: they come from the last normal Get or Send of that slot in this session, otherwise defaults are shown.

### Writing
- **Send to Keyboard**: writes the whole preset (controls and Preset Settings) into its slot, shown in Preset Info. The preset that was in that slot is replaced, the app asks for confirmation first. This is permanent.
- **and load** (the tick next to Send to Keyboard): after sending, the keyboard switches to that slot, so you hear the new version at once. The keyboard keeps playing the old copy until the preset is selected again.
- **Send live**: writes the controls into the working memory of the active preset, in less than a second. Nothing is saved: selecting a preset or switching off brings back the stored version. To keep it, store it on the keyboard (PRESET, right cursor to "Store Program", Value dial) or use Send to Keyboard. Preset Settings are not sent live. Measured on the MPK249 only.

### Which one?
- Try ideas quickly: Send live, then Get live to read back what you changed on the keyboard.
- Keep the result: Send to Keyboard (or Save to File for a backup on the computer).

### Ports
The MPK2 exchanges presets on its 4th MIDI port (Windows: MIDIIN4 / MIDIOUT4 (MPK249), Mac: MPK249 Remote). On Windows a port can be used by one program at a time: close your DAW or disable that port in it if the editor cannot open it.

## Buttons

### Top bar
- **Load from File...**: open a .syx file with one preset.
- **Save to File...**: save the preset in the editor to a .syx file.
- **Preset Info**: name (up to 8 characters) and slot number (1-30). The slot is where Send to Keyboard writes.
- **Preset Settings**: keyboard, wheels, pedals, tempo, note repeat and arpeggiator (see the Preset Settings page).
- **Set Pads**: consecutive notes on the 16 pads of a bank, from a starting note, chromatic or white notes only.
- **Set MIDI Chn**: one MIDI channel for all knobs, faders, switches or pads of a bank, or of all banks.
- **Clone Bank**: copy a bank of knobs, faders, switches or pads onto another bank.
- **Help**: this window (F1).

### MIDI bar
- **Get from Keyboard**, **Get live**, **Send to Keyboard** with **and load**, **Send live**: see the Get and Send page.
- **MIDI Ports...**: choose the ports by hand if the keyboard is not found. Auto-detect finds them again.
- **Diagnostics**: versions, MIDI ports and the last lines of the log. Copy all puts it on the clipboard for a bug report, Detailed log records every MIDI message.
- **Align boxes** (F12): if the boxes do not sit on the controls, drag a group (Shift+drag changes the spacing, arrows nudge, + / - box size), S saves, R resets, Esc ends.

### On the picture
- Click a box to edit that control. Pads show their off colour as fill and their on colour as border.
- **A/B/C** (controls) and **A/B/C/D** (pads) change the bank shown.
- **Show photo / Show drawing** (bottom right corner): switch between the drawing and the photo of the keyboard.

## Controls

Click a control on the picture to edit it. Only the fields used by the chosen Type can be edited: the others are greyed out and left as they are in the preset. The **?** button (or F1) in the editor opens a help panel on the chosen Type and its fields.

### Fields used by every type
- **Channel**: Common = the keyboard channel (Preset Settings > Keyboard). USBA1-16 / USBB1-16 = channel 1-16 on USB port A or B: the MPK shows up as more than one MIDI device, B is the second one.
- **MIDI to DIN**: On = also send out of the MIDI Out socket on the back. USB always receives the messages.

### Knobs (24: 8 per bank A/B/C)
- **MIDI_CC**: sends CC number **CC** from **Min** to **Max**. Min higher than Max reverses the knob.
- **AFTERTOUCH**: sends channel aftertouch from Min to Max.
- **INC_DEC1**: relative knob for an NRPN. **MSB** and **LSB** choose the NRPN number, **Value** is the amount of each increment / decrement.
- **INC_DEC2**: relative knob on one CC (**CC**), for software that supports endless / relative encoders.

### Faders (24: 8 per bank)
- **MIDI_CC**: sends CC number **CC**, from **Min** (fader down) to **Max** (fader up).
- **AFTERTOUCH**: sends channel pressure from **Min** to **Max**. No CC number: only what listens to aftertouch reacts.
- Channel, Min, Max and MIDI to DIN count with both types; CC counts only with MIDI_CC.

### Pads (64: 16 per bank A/B/C/D)
- **Note**: plays **Note** with the velocity of the hit. **Aftertouch** Off, Channel or Poly. **Mode** Momentary (note off when released) or Toggle (note off on the next hit).
- **ProgramChange**: sends **Program** (0-127).
- **ProgramBank**: sends Bank Select **MSB** and **LSB**, then **Program**.
- **Off color** / **On color**: the pad light when not pressed / when pressed or toggled on (17 colours).

### Switches (24: 8 per bank) and DAW buttons
The 4 DAW buttons next to the transport work like the switches.
- **CC**: sends CC **CC**: 127 when pressed. **Mode** Momentary (0 on release) or Toggle (127 / 0 on alternate presses). **Invert** swaps the values.
- **Note**: plays **Note** with a fixed **Velocity**, Momentary or Toggle.
- **ProgChange**: sends **Program**.
- **ProgBank**: sends **MSB**, **LSB** and **Program**.
- **Keystroke**: types a computer key (**Key 1**) with an optional modifier (**Key 2**: Control, Shift, Alt / Option...). No MIDI.

### Values
Numbers go from 0 to 127. Notes go from C-1 (MIDI note 0) to G9 (127): C4 is MIDI note 60, middle C.

## Preset Settings

Settings that belong to the whole preset. They reach the keyboard only with **Send to Keyboard** (Send live does not send them, and Get live cannot read them). Fields marked (?) sit at their probable place in the preset but are not confirmed on a keyboard yet.

### Keyboard
- **MIDI channel**: channel of the keys, also used by controls set to Common.
- **Octave** (-3 to +3) and **Transpose** (-36 to +36 semitones).
- **Aftertouch**: Off or Channel (pressure on held keys).
- **MIDI to DIN**: also send the notes to the MIDI Out socket.
- **Transport**: what the transport buttons send: MMC, MMC/MIDI Clock, MIDI Real Time, MIDI CC or Pro Tools Express. Pick the one your DAW expects.

### Pitch bend and mod wheel
- Channel and MIDI to DIN for both, CC, Min and Max for the mod wheel.

### Pedals
- **Expression pedal**: channel, CC, Min (heel) and Max (toe).
- **Footswitch 1 and 2**: Type MIDI CC, Tap Tempo, Play, Record, Stop, Play/Stop, Arp/Seq or Sustain. CC is used by the MIDI CC type. Mode Momentary or Toggle.

### Tempo and Note Repeat
- **Tempo**: 30-300 BPM, used by the arpeggiator and Note Repeat on the internal clock.
- **Time division**: 1/4 to 1/32, T = triplet.
- **Note repeat mode**: Momentary (on while held) or Toggle. Gate and Swing are shared with the arpeggiator.

### Arpeggiator
- **Type**: Up, Down, Inclusive (up and down, end notes repeated), Exclusive (up and down, end notes once), Random, Chord. Double plays each note twice.
- **Range**: how many octaves the arpeggio climbs, 0-3.
- **Gate** (note length, % of the time division) and **Swing** (50-75%): one value for the arpeggiator and Note Repeat together.
- **Pattern** On: the arpeggio follows a rhythm of **Pattern length** steps; in **Pattern steps** click a step to switch it on (it plays) or off (rest).

### Keyboard split (MPK261 only)
The MPK249 has no split: the editor shows this page only for MPK261 presets.
- **Split** On divides the keys in zone A (below **Split note**) and zone B (from Split note up). **Zone B channel** is the channel of zone B.
- The other lines choose which zone each function applies to (pitch bend, mod wheel, footswitches, expression, arpeggiator, aftertouch): A, B, A+B or Off.

## Troubleshooting

- **The keyboard is not found**: use MIDI Ports... On Windows close other programs that use MIDIIN4 / MIDIOUT4 (Ableton, other editors).
- **Send works but the keyboard does not change**: switch the MPK249 off and on again. After an interrupted transfer it can stop applying presets until it is restarted.
- **Get from Keyboard waits forever**: on the keyboard use GLOBAL > SysEx > Send Program with a single preset number, not All.
- **Send live does nothing visible**: you are playing another preset than you think, or a preset was selected after the send (that reloads the stored version).
- **Something else**: open Diagnostics, Copy all, and paste it in an issue on GitHub. The log and the last preset sent and received (last_sent.syx, last_received.syx) are in the log folder.
