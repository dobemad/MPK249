# MPK249MX: Ableton Live Remote Script

A control surface script for Ableton Live 11 and newer (Live 12 / 13 too), made for the
MPK249 with its preset **LiveSuit** (slot 25).

| Control | Does |
| --- | --- |
| Transport Play / Stop / Loop (CC 118 / 117 / 114, ch 1) | Play, stop, loop |
| Record (CC 119) | Arrangement: record. Session: launch the selected slot, then overdub on / off |
| Back / Forward (CC 116 / 115) | Show Arrangement / Session |
| DAW Up / Down (CC 88 / 89), Left / Right (CC 20 / 21) | Previous / next scene, previous / next track |
| Faders, banks A-C (CC 12-19, ch 1-3) | Volume of tracks 1-24 |
| Knobs, banks A-C (CC 22-29, ch 2-4, relative) | Pan of tracks 1-24 |
| Switches, banks A-C (CC 32-39, ch 2-4) | Arm tracks 1-24 |
| Knobs on ch 1 (CC 22-29, relative) | Parameters of the selected device |
| Pads, bank A (notes on ch 2) | Drum Rack |

**New: layout follow.** When you select a track that holds the **MPK249 Layouts** plugin
(see [../plugin/README.md](../plugin/README.md)), the script presses the plugin's
*Send now* parameter and the plugin puts that track's layout on the keyboard. Tracks
without the plugin leave the keyboard as it is.

## Simple recording (Session view)

For recording without worrying about playing in time:

- **Loop** (transport): *Capture MIDI*. Play freely, then press Loop: Live makes a clip of
  what you just played and loops it (with the transport stopped it also guesses the tempo).
  In Arrangement view Loop still turns the loop on and off.
- **REC** (and **Enter** of the DAW keypad, set to CC 119 in the LiveSuit preset): records a
  clip of fixed length in the first free slot of the selected track, then it loops on its own.
  Notes are quantized to 1/16 while recording, the metronome is on only while recording.
  Press REC again to stop early. In Arrangement view REC is Live's record button as before.
- **Switch 22** (bank C): recording length 1, 2, 4 or 8 bars (shown on the screen). This
  switch no longer arms track 22.

Then move to the next track (Left / Right) and record the next instrument.

## Preset - / + (switches 23 and 24)

Switches 23 and 24 (bank C, CC 112 and 113 on USB A4 in the LiveSuit preset) step through
the sounds of the selected track, like the preset buttons of Push:

- **Rack with macro variations**: they recall the previous / next variation.
- **Anything else**: the script finds the device's preset in Live's browser (User Library
  first, then Live's own instruments and sounds) and loads the previous / next preset of the
  same folder in its place.

To browse plugin sounds (Serum, Diva, u-he, Komplete Kontrol, Analog Lab...), save the ones
you like as Live presets in a User Library folder (the plugin in an Instrument Rack, or
*Save Preset* on the device). If the rack also holds MPK249 Layouts, its layout goes on the
keyboard with the sound. The preset name shows in Live's status bar and on the keyboard
screen (with the plugin's "Ableton script link" on).

## Install

Get `MPK249MX-for-Ableton-Live.zip` from the [release](https://github.com/dobemad/MPK249/releases)
(only Ableton Live users need it), or press **Install Ableton script...** in the MPK249 Layouts
plugin (Layouts tab): it finds the User Library, or asks you where it is, and copies the script.

By hand:

1. Copy the `MPK249MX` folder into `Documents\Ableton\User Library\Remote Scripts`
   (Windows) or `~/Music/Ableton/User Library/Remote Scripts` (macOS).
2. Restart Live. *Settings > Link, Tempo & MIDI*: choose **MPK249MX** as Control Surface,
   Input **MPK249** and Output **MPK249** (the keyboard's first port).
3. Leave the 4th port (`MIDIIN4` / `MIDIOUT4 (MPK249)`, *MPK249 (Port 4)*) with Track and
   Remote **off**: the MPK249 Layouts plugin uses it.
4. On the keyboard select preset 25 (LiveSuit), or send it from the editor.

## Layouts that keep the script working

The script listens for the CCs in the table above. A layout made for a synth should change
the knobs of a bank the script does not use, the pads and their colours, and leave
transport, DAW buttons, faders and switches as in LiveSuit. Otherwise those controls stop
driving Live while that layout is on the keyboard.
