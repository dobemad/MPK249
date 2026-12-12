# MPK249 Layouts (VST3 / AU plugin)

A plugin that keeps a list of Akai MPK249 layouts **inside your DAW project** and puts
them on the keyboard when the song asks for it: knobs, faders, switches, pads, pad
colours and the name on the screen. No extra app and no virtual MIDI port needed.

## What it does

- **Layout N** goes on the keyboard when:
  - the plugin's **Layout** parameter becomes N (automation, Session clip envelopes,
    a mapped knob, Push...);
  - a **Program Change N** reaches the plugin (where the DAW passes it to plugins);
  - optionally a chosen **CC** has value N.

  The VST3 version receives no CC or Program Change (VST3 delivers them only as hidden
  parameters, and those would hide the plugin's own parameters from Ableton's Remote
  Scripts): use the Layout parameter there. The AU and Standalone versions get both.
- Two kinds of layout:
  - **live**: a preset file (.syx, one preset, as saved by the editor or by the keyboard's
    *Send Program*) is written into the RAM of the keyboard's active preset. Instant,
    nothing saved on the keyboard. You can give it its own 8-character screen name.
  - **stored preset**: one of the keyboard's 30 presets becomes the active one.
- The preset files are stored in the project: send the project to a friend and the
  layouts travel with it.
- **Send the layout when the project opens**: open the set and the keyboard is ready. With many
  plugins in the project only one sends (the master if there is one, else the first loaded); in Live
  with the MPK249MX script the script sends the selected track's layout instead.

## Pad scales

The **Pad scales** tab puts a scale on the pads: root, scale (major, minors, modes,
pentatonics, blues, chromatic), lowest octave, one bank or all four (the scale goes on
from bank A to D), and colours: the root notes in one colour, the other notes in another.
A preview shows the 16 pads. **Send scale to pads** writes it into the active preset's RAM
(instant, not saved). Tick *Add the scale to every layout sent* to keep the scale when
you change layout.

Only the pads: the keyboard does not let a preset remap its keys. For the keys use your
DAW's scale tool (in Live, the Scale MIDI effect). Note names follow the editor app:
C4 = 60 (Ableton calls the same note C3).

### Live's scale and chord pads (with the MPK249MX script)

**Follow Live's scale** (off by default; tick it, then choose the bank, e.g. B): the MPK249MX script sends Live's current scale (the
Scale menu of Live 12 / 13, also changed with knobs C5 and C6) and root and scale come from
there. Every layout sent carries the pads in that scale, and when the scale changes the script
sends the selected track's layout again. Needs the plugin's link with the script (*Show the
knob you turn on the keyboard screen* on).

**Chord pads**: one bank (bank C in the track-centred map) plays chords of the scale. Pads 1-7
send degrees I-VII as notes 96-107 (Live: C6-B6), pads 9-15 the same degrees as notes 108-119
(Live: C7-B7); pads 8 and 16 repeat pads 1 and 9. A MIDI Effect Rack before the synth turns
them into chords:

| Chain | Key zone (Live names) | Devices |
| --- | --- | --- |
| Keys | 0-95 (C-2 to B5) | Scale, *Use Current Scale* on (switch 21 turns it on / off) |
| Triads | 96-107 (C6 to B6) | Pitch -48 semitones (*Use Current Scale* off), then Chord with *Use Current Scale* on, Shift 1 = +2, Shift 2 = +4 (scale degrees) |
| Sevenths | 108-119 (C7 to B7) | Pitch -60 semitones (*Use Current Scale* off), then Chord with *Use Current Scale* on, Shift +2, +4, +6 |

Save the synth with this MIDI Effect Rack (and MPK249 Layouts) as one Instrument Rack preset:
every sound you make from it has keys in the scale and chords on the pads.

## In Ableton Live and in other DAWs

Some parts work only in Ableton Live with the MPK249MX script: the Tracks and Colours tabs, the
(Live) pad roles and the script link. In any other DAW the plugin hides them or switches them off,
and the Layouts tab says so. Layouts, the preset editor, Pad scales (Scale written by the plugin)
and the arpeggiator work everywhere.

## Pads tab: a role for each pad bank

One row per bank (A-D), with a role:

| Role | Who plays it | Where |
| --- | --- | --- |
| Drums, Live's scale, Chords, Clips 4x4 | the MPK249MX script (see [../ableton](../ableton/README.md)) | Ableton Live |
| Scale written by the plugin (root, scale, octave of its own) | this plugin, into the keyboard's notes, with every layout | any DAW |
| Preset notes | nobody: the layout's own pads | any DAW |

Four scales on four banks, all banks as clip grids, bank D left to the preset: any mix works. In Live
the roles come from the Master plugin (Tracks tab), or else from the first MPK249 Layouts loaded,
are written, with the Colours tab, into `MPK249MX_settings.txt` in the script's folder
(`User Library/Remote Scripts/MPK249MX`) when they change. The script reads that file when Live starts
and whenever it changes, so the roles and colours stay even in a set without the plugin.

## Edit tab: the preset editor

Pick a live layout, click a pad, knob, fader, switch or DAW button on the drawing and change
its fields (type, channel, CC, note, colours, mode...). A-D change the pad bank, A-C the
control bank. With **Keyboard follows the edits** each change goes to the keyboard at once:
only the changed byte, so it is instant. **New layout** starts from a template (Ableton +
MPK249MX script, or Generic, a plain MIDI CC layout) or copies the current layout;
**Save as .syx** writes a preset file for the editor app or a keyboard slot. **Save preset...** saves the
layout on the keyboard as one of its 30 presets, for good, after asking (25 is the LiveSuit the
Ableton script expects). **Show what each control does in Live** (on by default) writes on the
drawing the job of each knob, fader, switch and DAW button with the MPK249MX script, and clicking
one explains it. The job comes from the CC and channel the control sends: give a knob another
knob's CC and it takes over that job. With no layout in the list the drawing shows LiveSuit
(preset 25) read-only. Stored presets
can't be edited (the plugin has no copy of them). The **Help** tab explains every option and
lists the CCs the MPK249MX script uses.

## Arp tab: the arpeggiator

A 16-step grid for the keyboard's arpeggiator pattern (click or drag to switch steps on or
off), plus type, division, range, gate and swing. Every change goes straight into the
active preset's RAM (not saved). "Keyboard tempo follows the DAW" switches the keyboard's
clock to Internal and writes the host tempo whenever it changes, so the arpeggiator runs
with the transport stopped too (in time, but not locked to the bar). The addresses come
from the MPK261 map and were checked against an MPK249's RAM. In Live, where the keyboard follows Live's MIDI clock (Clock External), leave it off: the
plugin shows a warning when it is on.

## Tracks tab: one master plugin for the whole set (Ableton Live)

Instead of one plugin per track, put **one** MPK249 Layouts with all your layouts on any track and
switch **Master** on in the Tracks tab. The tab lists every track of the set (sent by the MPK249MX
script): choose a layout next to each track. From then on selecting that track puts its layout on the
keyboard. No need to select the track first, so the plugin window can stay where it is.

- The MPK249MX script gives every track a hidden id saved in the Live Set, so the link survives
  renaming and moving the track; a duplicated track gets a new id and keeps the original's layout.
- A track with its own MPK249 Layouts sends its own layout (it wins over the master).
- "Other tracks": a layout for tracks with no link, or leave the keyboard as it is.
- Links follow a layout by name when you reorder the list.
- Layouts and Layouts FX can share a set: they are separate files, so the script sends its messages
  to both (ports 47249 and 47252). The first one loaded writes pad colours and screen text; the other
  keeps the scale and the selected track, and takes over when the first is removed. The master and its
  links live in one of them: keep the master's tracks with that kind.

## Install

Download the zip for your system from the latest run of the *Build the MPK249 Layouts
plugin* workflow (Actions tab) and copy:

| | Windows | macOS |
| --- | --- | --- |
| VST3 | `MPK249 Layouts.vst3` to `C:\Program Files\Common Files\VST3` | to `~/Library/Audio/Plug-Ins/VST3` |
| AU (Logic, MainStage, GarageBand) | - | `MPK249 Layouts.component` to `~/Library/Audio/Plug-Ins/Components` |

The plugin is not signed. On macOS, if the DAW refuses it, run once in Terminal:
`xattr -dr com.apple.quarantine ~/Library/Audio/Plug-Ins/VST3/"MPK249 Layouts.vst3"`
(and the same for the `.component`).

## Important: the keyboard's 4th port

The plugin talks to the keyboard on its SysEx port (Windows `MIDIOUT4 (MPK249)`, macOS
`MPK249 Remote`). It opens it only for the fraction of a second it needs, then closes it.

**On Windows a MIDI port can be used by one program at a time**: in your DAW's MIDI
preferences turn the MPK249's `MIDIIN4` / `MIDIOUT4` ports **off** (the keys, knobs and
pads use ports 1-3, which stay on). Close the editor app while you play, or the plugin
cannot open the port. On macOS ports are shared, nothing to do.

## Ableton Live

Two versions come in the same download:

- **MPK249 Layouts FX** (audio effect): put it after the synth on the synth's own track, no
  rack needed. It passes the audio through untouched. This is the easiest way with Live.
- **MPK249 Layouts** (instrument, makes no sound): on its own MIDI track, or next to a synth
  in an Instrument Rack. In other DAWs (and as AU) it can also change layout on Program Change / CC.

1. Put **MPK249 Layouts FX** after your synth (or **MPK249 Layouts** on a MIDI track).
2. Open it, add the layouts (*Add preset files...* / *Add stored preset...*), give them
   names. The number on the left is the layout number.
3. Change layout per scene: in each scene put a clip on that track and, in the clip's
   *Envelopes*, choose *MPK249 Layouts > Layout* and draw the value (for example 3).
   In Arrangement view, automate the **Layout** parameter.
4. Or map the Layout parameter to a control of your choice (Configure, then MIDI Map).
5. In Live the layouts should keep the LiveSuit controls (preset 25): a layout that moves knobs,
   faders or switches gets a warning in the status line and in the log, because the script would
   lose those controls.
6. **Follow the selected track**: with the MPK249MX Remote Script ([../ableton](../ableton/README.md);
   the **Install Ableton script...** button in the Layouts tab copies MPK249MX and MPK249MX_Port4 into
   Live's User Library, and warns before replacing a newer script with the plugin's older copy),
   selecting a track that holds the plugin puts that track's layout on the keyboard.
   Put one instance on each track that needs its own layout and set its Layout parameter.

The **Send now** parameter sends the current layout again when it goes from off to on:
map it to a button if you want to restore the layout by hand.

### Parameter display (experimental)

The MPK249MX script watches the parameter that each knob and fader controls. When you
turn one, Live's status bar shows "device | parameter: value", and the script sends the
same to the plugin (UDP on 127.0.0.1:47249, this computer only). The plugin writes it on
the keyboard's screen in place of the preset name: 5 letters of the name and the value
0-127, e.g. "Fltr1 64". After 1.5 s without changes it puts the layout's name back. One
plugin anywhere in the set is enough; switch it off with "Ableton script link". Whether the screen updates at once after a RAM write is still to be
checked: `tools/mpk249_display_test.py` tests it without Live.

### Clip grid on pad bank D (experimental)

With the LiveSuit template, pad bank D (pads 49-64, notes C4..D6 on USB A5) is a 4x4
clip launcher: the pads fire the clips of 4 tracks x 4 scenes starting at the selected
track and scene (top row = selected scene). The script sends the clip colours to the
plugin, which writes them in the pads' RAM: empty slot off, clip in its colour (nearest of
the 16 pad colours), playing clip blinking. Bank A stays the Drum Rack.

## Other hosts

- **Bitwig, Reaper, Cubase, Logic, Studio One**: automate the Layout parameter, or send
  a Program Change to the track.
- **MainStage**: put the plugin in each patch with its layout; or one instance at concert
  level and set its Layout parameter from each patch.
- **Gig Performer**: one instance in the global rackspace, set its Layout parameter
  from each rackspace (or send it a Program Change).

## Build from source

```
cmake -S plugin -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
```

JUCE 8 is downloaded by CMake. The protocol code (`Source/MpkCore.*`) does not need
JUCE and is checked against the Python editor by `tests/core_test.cpp`.

## Not yet

- Following the selected track in other DAWs than Live.
- The keyboard-wide part of a preset (keyboard zones, arpeggiator, transport) is not
  changed by a live layout.
- Live layouts have been measured on the MPK249 only.

## License

AGPLv3, like the rest of the repository (see [../LICENSE](../LICENSE)). JUCE is used under its AGPLv3 open-source option.

### Trademarks and third-party parts

This is an independent community project, not affiliated with or endorsed by Akai
Professional, inMusic, Ableton, Steinberg or Apple. Akai, MPK and MPK249 are trademarks of
inMusic Brands; Ableton and Live of Ableton AG; VST is a registered trademark of Steinberg
Media Technologies GmbH; Audio Units of Apple Inc. The names are used only to say what the
software works with. The SysEx commands were found by testing a keyboard we own, for
interoperability; no Akai firmware or software is included.

The Ableton Remote Script in `ableton/MPK249MX` is based on the MPK261MX script by
[maxcloutier13](https://github.com/maxcloutier13/AbletonLive10_MPK261_MIDIRemoteScript)
and was much modified for the MPK249. The app and the plugin draw the keyboard as
vector graphics: no Akai photos or logos are used.

