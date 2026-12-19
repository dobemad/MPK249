# MPKReborn: Ableton Live Remote Script

A control surface script for Ableton Live 11 and newer (Live 12 / 13 too), made for the
MPK249 with the **Ableton preset** (`plugin/templates/Ableton_MPKReborn.syx`), in any of
the keyboard's 30 slots.

| Control | Does |
| --- | --- |
| Transport Play / Stop / Loop (CC 118 / 117 / 114, ch 1) | Arrangement: play, stop, loop. Session view: Play launches the selected scene, Stop stops the selected track (press twice quickly = stop everything), Loop = Capture MIDI |
| Record (CC 119) | Arrangement: record. Session: records a loop, or overdubs on the loop that is playing (see *Loop workflow*) |
| Back / Forward (CC 116 / 115) | Show Arrangement / Session |
| DAW Up / Down (CC 88 / 89), Left / Right (CC 20 / 21) | Previous / next scene, previous / next track |
| Knobs bank A (CC 22-29, ch 1, relative) | Parameters of the selected device: a rack's macros 1-8 |
| Knobs bank B (CC 22-29, ch 2, relative) | Macros 9-16 of the selected rack (other devices: parameters 9-16) |
| Knobs bank C (CC 22-29, ch 3, relative) | Selected track: 1 pan, 2 send A, 3 send B, 4 groove amount; Live's scale: 5 root note, 6 scale; 7 Drum Rack page (16 pads up / down), 8 previous / next preset of the instrument (like switches 23 / 24) |
| Faders bank A / B / C (CC 12-19, ch 1 / 2 / 3) | Volume / send A / send B of tracks 1-8 |
| Switches bank A (CC 32-39, ch 2) | Select track 1-8 (the selected MIDI track is armed, as on Push); press again = arm on / off |
| Switches bank B (CC 32-39, ch 3) | Mute tracks 1-8 |
| Switches 17-21 (CC 32-36, ch 4) | Undo, Quantize the clip to 1/16, Duplicate the clip's loop, New (a new scene with the clips that are playing), Live's Scale mode on / off (with the track's Scale devices) |
| Switch 22 (CC 37, ch 4) | Recording length 1 / 2 / 4 / 8 / 16 bars / free |
| Switches 23 / 24 (CC 112 / 113, ch 4) | Preset - / + |
| Pads, banks A-D (notes 60-86 on ch 2-5) | A role for each bank, chosen in the plugin's **Pads** tab (default: A Drums, B Scale from C1, C Chords, D Clips). See *Pad banks* below |

**Drum pad colours.** With a Drum Rack on the selected track, the script reads the names of its 16 visible pads and colours bank A by kind of sound: kick red, snare and rim orange, clap amber, closed hi-hat yellow, open hi-hat aqua, other cymbals blue, toms green, cowbell pink, shakers light green, congas and bongos green-blue, tambourine hot pink, claves and blocks light purple, other percussion light blue, anything else purple; empty pads off, grey when hit. It needs MPK249 Layouts in the set (it writes the colours). `DRUM_COLOURS = False` turns it off; `DRUM_GROUPS` holds the words and colours.

**Track-centred map.** Everything follows the selected track: it is armed when you select it
(the track armed before by the script is disarmed), the knobs follow its instrument, the keyboard
gets its layout. To go back to the old map (faders = volume of tracks 1-24, knobs = pan, switches
= arm tracks 1-24) set `TRACK_MAP = False` at the top of `MPKReborn.py`; `ARM_FOLLOWS_SELECTION =
False` keeps the switches and knobs but stops the automatic arm.

**Scale on the keys** (switch 21) turns on and off every Live *Scale* MIDI effect on the selected
track, also inside a rack: put one before the synth and turn on its *Use Current Scale* to keep the keys
in Live's scale, which knobs C5 (root) and C6 (scale) change. Pads of banks B and C follow the
same scale at once: the script changes which note each pad plays inside Live (like Push), so
nothing is written to the keyboard while you play. Keep the pads of preset 25 as they are; in Live
the MPK249 Layouts plugin no longer writes pad notes.
**Quantize** and **Duplicate loop** work on the clip shown in the clip view (or the selected slot).

**New: layout follow.** When you select a track that holds the **MPK249 Layouts** plugin
(see [../plugin/README.md](../plugin/README.md)), the script presses the plugin's
*Send now* parameter and the plugin puts that track's layout on the keyboard. Tracks
without the plugin leave the keyboard as it is.

## Pad banks

Each pad bank has a role, set in the **Pads** tab of the MPK249 Layouts plugin (the master's, or
the first plugin in the set) and saved in the Live Set. The script plays the Live roles by
translating the pads' notes inside Live, as Push does, so changing role or scale is instant:

- **Drums**: the selected track's Drum Rack (16 visible pads, knob C7 pages), each pad coloured by
  its sound. On a track without a Drum Rack the bank plays Live's scale instead.
- **Live's scale**: from the octave chosen in the tab, root red, other notes blue.
- **Chords**: pads 1-7 triads, 9-15 sevenths, 8 and 16 the root chord, for the *MPK249 Scala e
  Accordi* rack.
- **Clips 4x4**: the clips of 4 tracks x 4 scenes from the selected track and scene (move with the
  arrows one step at a time, or with knob C7 by 4 scenes on a track without a Drum Rack), in their colours; a playing clip is green, a recording one red, one about to start or stop blinks. A second Clips bank shows the next 4 tracks.
- **Scale written by the plugin** and **Preset notes**: the script leaves the bank alone.

Keep the Ableton preset selected on the keyboard: the script expects its pad notes.

## Loop workflow (Session view)

Record one instrument, let it loop, add the next one on top, as with a loop station:

1. Select the track with switches 1-8 (bank A): it is armed.
2. **REC** (or **Enter** of the DAW keypad, CC 90 in the Ableton preset) records a clip of fixed
   length in the first free slot of the selected track, then it loops on its own. Notes are
   quantized to 1/16 while recording, the metronome is on only while recording (Live's count-in,
   if set in the Metronome menu, comes first). Press REC again to stop early.
3. **REC on a MIDI track whose clip is playing = overdub**: what you play is added to the loop
   at every pass (kick first, then snare, then hi-hats with Note Repeat). REC again ends it.
   Undo (switch 17) removes the last pass. On an audio track REC records a new take instead.
4. Select the next track and do the same: the other loops keep playing.
5. **New** (switch 20) makes a new scene with the clips that are playing and leaves the selected
   track's slot empty: REC records a variation while the rest goes on.
6. **Play** launches the selected scene; **Stop** stops the selected track at the next bar,
   Stop twice quickly stops everything.
7. **Loop**: *Capture MIDI*. Play freely, then press Loop: Live makes a clip of what you just
   played and loops it (with the transport stopped it also guesses the tempo).

**Switch 22** (bank C): recording length 1, 2, 4, 8, 16 bars or free (REC closes the loop).
The data knob menu *Record* has the same settings plus input quantize and click.

In Arrangement view REC, Play, Stop and Loop are Live's buttons as before. `LOOP_TRANSPORT =
False` at the top of `MPKReborn.py` keeps Play / Stop as Live's everywhere. A footswitch can
work as REC: set `REC_FOOTSWITCH = (channel - 1, cc)`, e.g. `(0, 64)`.

## Preset - / + (switches 23 and 24, knob C8)

Switches 23 and 24 (bank C, CC 112 and 113 on USB A4 in the Ableton preset) and knob C8
step through the sounds of the selected track's instrument, like the preset buttons of Push.
The MPK249 Layouts plugin and effects are skipped, even when their window is open.

- **Rack with macro variations**: they recall the previous / next variation.
- **Live instrument** (Wavetable, Drift, Operator...): the presets under it in the browser
  (Instruments > Wavetable > ...), subfolders included.
- **Plugin** (VST/AU): the plugin's own program list; if it has none, the presets under it
  in Plug-ins.
- **Saved rack**: the other presets of its folder (User Library, Current Project, Sounds,
  Drums).

Turning knob C8 works like browsing on Push 2: it runs through the names (keyboard screen and
Live's status bar) and pre-listens the selected preset, without loading it. **Switch 24 loads**
the selected preset, **switch 23 cancels** (after 20 s without a choice the browse is dropped).
While browsing, the DAW keypad works on the browser too: **Up / Down** move, **Enter** loads,
**Left** cancels.
A plugin's own programs (Sylenth1...) change once the knob rests for a second instead. Each folder is looked up once and remembered. To browse the
sounds kept inside a plugin's own window (Serum, Diva, u-he, Komplete Kontrol, Analog Lab...),
save the ones you like as Live presets in a User Library folder. If the rack also holds
MPK249 Layouts, its layout goes on the keyboard with the sound. The preset name shows in
Live's status bar and on the keyboard screen (with the plugin's "Link with the MPKReborn script" on).

## Keyboard display (4 lines x 20)

The script draws the whole display (SysEx 01 of firmware 1.02, sent through MPKReborn_Port4):

1. selected track and its instrument
2. the knob just turned (name, value, bar) or the last message; otherwise tempo and Play/Stop
3. Live's scale and the pad banks (D drums, S scale, C chords, G clip grid, P plugin, N preset notes)
4. the instrument's preset (while browsing: the selected item, after an arrow)

Once the script has written it, the keyboard keeps showing the script's picture until it is
switched off (no command gives the screen back). When Live closes the screen says so.
`DISPLAY_FULL = False` at the top of MPKReborn.py keeps the keyboard's own screen.

## Browser on an empty track (like Push 2)

On a track with no devices, turn knob C8 (or press switch 23 / 24) to open Live's browser:
Sounds, Drums, Instruments, Audio Effects, MIDI Effects, Plug-ins, User Library.

- **Knob C8** or **Up / Down**: move in the column; loadable items are pre-listened.
- **Right**: open the folder. **Left**: back (from the categories: close the browser).
- **Enter**: load the selected item on the track (on a folder: open it).
- **Switches 23 / 24**: previous / next category.

The path shows in Live's status bar, the item on the keyboard screen. After 30 s without a
move the browser closes; outside the browser the arrows move between tracks and scenes again.
Needs the Ableton preset with Enter on CC 90 (plugin/templates/Ableton_MPKReborn.syx).

## Test commands

For checking the script without touching the keyboard: write a `test_commands.txt` file
next to `MPKReborn.py`. Within a second the script runs its lines, deletes the file and writes
the answers to `test_results.txt` (and to Live's Log.txt). Lines: `midi b3 1d 01` (bytes as
if sent by the keyboard on port 1), `wait 10` (about one second), `state` (selected track,
its instrument, preset folder, scale, pad bank roles). Without the file nothing happens.

## Synth maps (pages of parameters)

A JSON file in `MPKReborn/maps` gives a plugin pages of 8 parameters: knobs A = the current page,
knobs B = the next one, the panel arrows (or the menu) change page. The MPK249 Layouts plugin makes
them in its Knobs tab (*Edit map...*). Format:

```
{"devices": ["Sylenth1"],
 "pages": [{"name": "Filter", "params": [{"name": "Cutoff", "param": "<Live parameter name>"}, null, ...]}],
 "faders": [24 entries, optional: the faders in Synth mode],
 "presets": [1, 7]}
```

`presets` (optional): choosing one of these keyboard presets selects that synth in Live (the selected
track first, then the others; inside racks too). Without it the preset's name is compared with the
maps' device names (`SYLENTH1` -> Sylenth1). Needs `DISPLAY_FULL` (the script reads the active preset
through MPKReborn_Port4).

`programs` (optional): the folder the synth loads its presets from on Bank Select + Program Change,
e.g. Diva's `...\Diva.data\Presets\Diva\MIDI Programs` (bank 0 = the folder, bank n = its n-th
sub-folder, program = n-th preset, alphabetical). The script cannot see a Program Change, so it
reads the values of the keyboard's Prog Change page and shows the preset's name (Live's status bar,
the keyboard's display and the menu's Sound line). Diva ignores folder links: `tools/diva_midi_programs.ps1`
fills that folder with hard links to your preset folders (no copies).

## Install

Only Ableton Live users need the script. The easiest way: in the MPK249 Layouts plugin open
the **Script** tab and press **Install / update the script...**. It finds the User Library (or
asks where it is), copies `MPKReborn` and `MPKReborn_Port4`, and the tab explains every step
below. Or get `MPKReborn-for-Ableton-Live.zip` from the
[release](https://github.com/dobemad/MPK249/releases).

By hand:

1. Copy the `MPKReborn` and `MPKReborn_Port4` folders into
   `Documents\Ableton\User Library\Remote Scripts` (Windows) or
   `~/Music/Ableton/User Library/Remote Scripts` (macOS).
2. Restart Live. *Settings > Link, Tempo & MIDI*, Control Surface table:
   - row 1: **MPKReborn**, Input and Output **MPK249** (the keyboard's first port);
   - row 2: **MPKReborn_Port4**, Input and Output on the 4th port (Windows `MIDIIN4 (MPK249)` /
     `MIDIOUT4 (MPK249)`, macOS *MPK249 Remote*).
3. In the MIDI Ports list: the first port's input with Track and Remote on, ports 2 and 3
   with Track off, port 4 left to MPKReborn_Port4.
4. Put the Ableton preset on the keyboard, in any slot (the plugin's Script tab has
   **Save the Ableton preset on the keyboard...**, or send `plugin/templates/Ableton_MPKReborn.syx`
   with the editor app), and select it.
5. Optional: the [firmware patch](../tools/firmware/README.md) for the display, pad colours and
   the data knob menu. Without it set `FIRMWARE_UNLOCK`, `CUSTOM_CHARS`, `LED_LEVELS`,
   `PAD_PALETTE` and `LED_FINE` to `False` at the top of `MPKReborn.py`.

**Port 4 bridge.** `MPKReborn_Port4` is a second, tiny control surface. Live holds port 4 and
the script and every MPK249 Layouts plugin send their SysEx through it (UDP 47250 on this
computer), so port 4 is never busy or "not found"; reading a preset from the keyboard in the
plugin goes through it too. Without it the plugin opens port 4 itself, as in other DAWs.

### Upgrading from MPK249MX

Up to version 0.18 the script was called MPK249MX. Install MPKReborn, then in Live's Control
Surface table choose **MPKReborn** and **MPKReborn_Port4** instead of MPK249MX and
MPK249MX_Port4. On its first start MPKReborn copies your files from the old folder (pad roles
and colours, menu choices, `pad_colours.json`, the synth maps in `maps`). Then you can delete
the `MPK249MX` and `MPK249MX_Port4` folders.

## Layouts that keep the script working

The script listens for the CCs in the table above. A layout made for a synth should change
the knobs of a bank the script does not use, the pads and their colours, and leave
transport, DAW buttons, faders and switches as in the Ableton preset. Otherwise those controls stop
driving Live while that layout is on the keyboard.
