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
  with the MPKReborn script the script sends the selected track's layout instead.

### Chord pads in Live (Chords role of the MPKReborn script)

A bank with the **Chords** role (Pads tab) plays chords of Live's scale (root and scale also
with knobs K5C and K6C). Pads 1-7 send degrees I-VII as notes 96-107 (Live: C6-B6), pads 9-15
the same degrees as notes 108-119 (Live: C7-B7); pads 8 and 16 repeat pads 1 and 9. A MIDI
Effect Rack before the synth turns them into chords:

| Chain | Key zone (Live names) | Devices |
| --- | --- | --- |
| Keys | 0-95 (C-2 to B5) | Scale, *Use Current Scale* on (switch 21 turns it on / off) |
| Triads | 96-107 (C6 to B6) | Pitch -48 semitones (*Use Current Scale* off), then Chord with *Use Current Scale* on, Shift 1 = +2, Shift 2 = +4 (scale degrees) |
| Sevenths | 108-119 (C7 to B7) | Pitch -60 semitones (*Use Current Scale* off), then Chord with *Use Current Scale* on, Shift +2, +4, +6 |

Save the synth with this MIDI Effect Rack (and MPK249 Layouts) as one Instrument Rack preset:
every sound you make from it has keys in the scale and chords on the pads.

## In Ableton Live and in other DAWs

Some parts work only in Ableton Live with the MPKReborn script: the Tracks and Knobs tabs, the
(Live) pad roles with their colours, and the script link. In any other DAW the plugin hides them or switches them off,
and the Layouts tab says so. Layouts, the preset editor, the Pads tab's "Scale written by the plugin"
and the arpeggiator work everywhere.

## Pads tab: roles and colours of the pad banks

One row per bank (A-D), with a role:

| Role | Who plays it | Where |
| --- | --- | --- |
| Drums, Live's scale, Chords, Clips 4x4 | the MPKReborn script (see [../ableton](../ableton/README.md)) | Ableton Live |
| Scale written by the plugin (root, scale, octave of its own) | this plugin, into the keyboard's notes, with every layout | any DAW |
| Preset notes | nobody: the layout's own pads | any DAW |

- **Bank A: chromatic drum pads** sets bank A to notes 36-51 (pad 1 = 36), like a drum rack in any DAW.
- Under the table: the colours of the plugin's scale banks (root, other notes, when hit) and
  **Send to keyboard** (they also go with every layout). Only the pads: the keyboard does not let a
  preset remap its keys, for those use the DAW's scale tool.
- In Live, at the bottom: the colours of the (Live) roles (Drum Rack sounds, scale, chords, clips).
  With *Display > Pads: Track colour* in the keyboard's menu, scale and chord banks take the selected
  track's colour instead.
- Octaves are written as `C3  (note 48, Live C2)`: C4 = 60 as in the editor app, Live's name beside it.

Four scales on four banks, all banks as clip grids, bank D left to the preset: any mix works. In Live
the roles come from the Master plugin (Tracks tab), or else from the first MPK249 Layouts loaded, and
are written, with their colours, into `MPKReborn_settings.txt` in the script's folder
(`User Library/Remote Scripts/MPKReborn`) when they change. The script reads that file when Live starts
and whenever it changes, so the roles and colours stay even in a set without the plugin.

Projects saved with the old *Pad scales* tab and *Add the scale to every layout sent* open with the
same scale as "Scale written by the plugin" on that bank (outside Live).

## Edit tab: the preset editor

The Edit tab changes any preset, the one for Ableton or one of your own.

- **Open / new...** picks what to edit: **Read a preset from the keyboard** (1-30) reads that
  slot and opens a copy of it; **New from the Ableton preset** starts from the preset the
  MPKReborn script is made for; **New from a generic preset** starts from a plain MIDI CC layout;
  **Copy of this layout** duplicates the one on screen. Each one becomes a layout in the list.
- Click a pad, knob, fader, switch or DAW button on the drawing and change its fields (type,
  channel, CC, note, colours, mode...). A-D change the pad bank, A-C the control bank.
- With **Keyboard follows the edits** each change goes to the keyboard's working memory at
  once (only the changed byte, so it is instant). Nothing is saved yet: switching the keyboard
  off or changing preset loses it.
- **Save on keyboard...** writes the layout into one of the 30 preset slots, for good, after
  asking. **Save as .syx** writes a preset file for the editor app or for later.
- **Show what each control does in Live** (on by default) writes on the drawing the job of
  each knob, fader, switch and DAW button with the MPKReborn script, and clicking one explains
  it. The job comes from the CC and channel the control sends: give a knob another knob's CC
  and it takes over that job.

In Live the MPKReborn script sets the pad colours of each role, so colours edited here show
outside Live. Reading from the keyboard works in Live too: the script's port 4 bridge passes
the request on. The **Help** tab explains every option and lists the CCs the script uses.

## Script tab: the Ableton companion

Everything about the MPKReborn script in one place: how to install it (**Install / update the
script...** copies MPKReborn and MPKReborn_Port4 into Live's User Library, and warns before
replacing a newer copy), how to switch it on in Live (two Control Surface rows and which MIDI
ports to turn on), the **Ableton preset** (put it in any slot with **Save the Ableton preset
on keyboard...**, or save it as a .syx), and the optional **firmware patch**. The top line shows
the installed script version and whether the link with it is running.

**Patch the Akai firmware file...** takes the official MPK249 firmware 1.02 (`.upd` or `.syx`,
from akaipro.com), checks that it is the untouched Akai file, and writes `<name> MPK Reborn
<level>.upd` next to it. Three levels: Basic (display, LEDs and data knob), Advanced (+ display
characters and keyboard split), Full (+ pad colours and LED levels, recommended). You then install that file with Akai's own updater. See
[tools/firmware](../tools/firmware/README.md) for the list of patches, the risks and how to
go back to the original firmware.

## Arp tab: the arpeggiator

A 16-step grid for the keyboard's arpeggiator pattern (click or drag to switch steps on or
off), plus type, division, range, gate and swing. Every change goes straight into the
active preset's RAM (not saved). "Keyboard tempo follows the DAW" switches the keyboard's
clock to Internal and writes the host tempo whenever it changes, so the arpeggiator runs
with the transport stopped too (in time, but not locked to the bar). The addresses come
from the MPK261 map and were checked against an MPK249's RAM. In Live, where the keyboard follows Live's MIDI clock (Clock External), leave it off: the
plugin shows a warning when it is on.

## Knobs tab: pages of parameters for each synth (Ableton Live)

The Knobs tab shows the knobs A and B of the device in focus in Live as the MPKReborn script maps
them, with the pages of its map. **Edit map...** makes or changes that map:

1. Select the synth in Live (its title bar), then press *Edit map...*: the script sends the list of its
   parameters (MPKReborn 0.18 or newer).
2. Pick a page (or *Add page*, give it a name) and click a knob K1A-K8A. Then click a parameter in the
   list, or simply **move it in the synth's window** (learn): it goes on that knob and the next knob is
   selected. Parameters turned from the keyboard's own knobs are not learned.
3. Every change is saved at once in `Remote Scripts/MPKReborn/maps/<synth>.json`, and the script puts it
   on the knobs within a second: knobs A = the page, knobs B = the next one, the panel arrows change page.
   Other parts of an existing map (e.g. its faders) are kept.

**Keyboard presets**: numbers 1-30 (e.g. `1, 7`). Choosing one of them on the keyboard selects that
synth in Live, so the knobs get its pages at once. A preset that is in no map's list is matched by its
name instead: a preset called `SYLENTH1` picks the Sylenth1 map. The preset's own CCs are not changed.

## Tracks tab: one master plugin for the whole set (Ableton Live)

Instead of one plugin per track, put **one** MPK249 Layouts with all your layouts on any track and
switch **Master** on in the Tracks tab. The tab lists every track of the set (sent by the MPKReborn
script): choose a layout next to each track. From then on selecting that track puts its layout on the
keyboard. No need to select the track first, so the plugin window can stay where it is.

- The MPKReborn script gives every track a hidden id saved in the Live Set, so the link survives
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
5. In Live the layouts should keep the controls of the Ableton preset: a layout that moves
   knobs, faders or switches gets a warning in the status line and in the log, because the
   script would lose those controls.
6. **Follow the selected track**: with the MPKReborn Remote Script ([../ableton](../ableton/README.md);
   the **Install / update the script...** button in the Script tab copies MPKReborn and
   MPKReborn_Port4 into Live's User Library, and warns before replacing a newer script),
   selecting a track that holds the plugin puts that track's layout on the keyboard.
   Put one instance on each track that needs its own layout and set its Layout parameter.

The **Send now** parameter sends the current layout again when it goes from off to on:
map it to a button if you want to restore the layout by hand.

### The keyboard's display and the pad colours in Live

The MPKReborn script draws the whole display itself (track, knob turned with its value,
scale, preset) and writes the pad colours of every role (Drum Rack sounds, scale, chords,
clips) straight into the keyboard through MPKReborn_Port4. The plugin only chooses the roles
and colours (Pads tab); *Link with the MPKReborn script* in the Layouts tab
switches the whole link off.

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

The Ableton Remote Script in `ableton/MPKReborn` is based on the MPK261MX script by
[maxcloutier13](https://github.com/maxcloutier13/AbletonLive10_MPK261_MIDIRemoteScript)
and was much modified for the MPK249. The app and the plugin draw the keyboard as
vector graphics: no Akai photos or logos are used.

