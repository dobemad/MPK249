# Setlist mode: change the keyboard layout from your DAW

Setlist mode turns the MPK249 into a keyboard that follows your song. Your DAW sends a
**Program Change**, the editor looks it up in a setlist and puts the matching layout on
the keyboard at once: knobs, faders, switches, pads, pad colours and the name on the
screen.

Typical uses on stage:

- one layout per scene or per song: launch the "Drop" scene and the faders move from the
  mixer to the synth filters, the pads turn red and the screen shows `DROP`;
- the same setlist works in Ableton Live, Bitwig, Logic, Reaper, Cubase, MainStage and
  Gig Performer, because every one of them can send a Program Change.

## Two kinds of layout

| Kind | What happens | Speed | Saved on the keyboard? |
| --- | --- | --- | --- |
| **Preset file, live** | A `.syx` preset is written into the RAM of the keyboard's active preset | about 0.7 s | No: re-selecting the preset, or switching off, brings back the stored one |
| **Stored preset** | One of the 30 presets stored in the keyboard becomes the active one | about 0.5 s | They are already stored |

Live layouts are unlimited (one file each) and can show their own name on the screen
(up to 8 characters). They have been measured on the MPK249 only. The keyboard-wide part
of a preset (keyboard zones, arpeggiator, transport) is not changed by a live layout yet.

## Set up

1. **A MIDI port between the DAW and the editor.**
   - **Windows:** install [loopMIDI](https://www.tobias-erichsen.de/software/loopmidi.html)
     and create a port, for example `MPK249 Setlist`.
   - **macOS:** choose *Virtual port 'MPK249 Setlist'* in the editor (it creates it), or
     use the IAC Driver bus (Audio MIDI Setup > MIDI Studio > IAC Driver > Device is online).
2. In the editor press **Setlist...**, add one line per layout (**Add...** for a `.syx`
   file or a stored preset, **Add editor preset...** to save the preset you are editing),
   then **Save as...** to keep the setlist (`.json`). It is reopened next time.
3. Choose the port in *Listen for Program Change on* and press **Start**.

While the setlist runs it keeps the keyboard's 4th output port open, so Get and Send in
the main window are paused until you press **Stop**. The editor never opens the
keyboard's 4th *input* port in setlist mode (on Windows the input and the output of that
port must not be open together).

Press **Try** on a line to send that layout now, without the DAW.

## Ableton Live

1. *Preferences > Link, Tempo & MIDI*: for the loopMIDI port (Windows) or *MPK249 Setlist*
   (Mac) turn **Track** on in the *Output* list. On Windows leave the MPK249's
   `MIDIIN4/MIDIOUT4` ports **off** in Live: the editor needs them.
2. Make a MIDI track, call it `MPK`, set **MIDI To** = that port.
3. In each scene put a short clip on the `MPK` track. In the clip's *Notes* box set
   **Pgm** to the setlist's program number (Bank and Sub stay empty). Live sends the
   Program Change when the clip starts.

In Arrangement view do the same with one clip at the start of each song or section.

## Other DAWs

- **Bitwig, Reaper, Cubase, Logic:** a MIDI track sent to the setlist port, with Program
  Change events (or the track's program setting) where the layout must change.
- **MainStage:** in each patch send a Program Change to the setlist port (patch
  settings, *Program Change* / an External MIDI channel strip on that port).
- **Gig Performer:** route a MIDI Out block to the setlist port and send a Program Change
  when the rackspace changes.

## Setlist file

A plain JSON file, easy to share. `file` is relative to the setlist.

```json
{
  "version": 1,
  "channel": 0,
  "entries": [
    {"program": 1, "label": "Verse", "mode": "live", "file": "layouts/verse.syx", "display": "VERSE"},
    {"program": 2, "label": "Drop", "mode": "slot", "slot": 12}
  ]
}
```

`channel` 0 accepts the Program Change on every MIDI channel, 1-16 only on that one.
`program` is 1-128, as DAWs show it.

## Tips for the stage

- Change layout between phrases, not while you hold a chord: if two layouts send the
  keys on different MIDI channels, a key held during the change can hang.
- Faders do not move by themselves: after a change, use your DAW's pick-up / takeover
  mode so a fader does not jump.
- If several Program Changes arrive close together, the editor applies the last one.
