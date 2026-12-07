# MPK249 Visual Preset Editor

A free, open-source editor for the presets of the **Akai MPK249** controller keyboard, for **Windows** and **Mac** (Apple Silicon and Intel).

Click a knob, fader, pad or switch on the drawing of the keyboard, change what it sends, and send the preset back to the keyboard: no more editing presets one parameter at a time on the small display.

![The editor](gui-interface.png)

- Reads presets **straight from the keyboard** (any of the 30 memories, or the preset you are playing right now) and **sends them back**, to a memory or to the active preset only, to try them at once.
- Edits **every control**: 8 knobs, 8 faders, 8 switches, 16 pads in 4 banks, the DAW buttons, in all 3 control banks.
- Edits the **preset settings**: keyboard channel, octave and transpose, pitch bend and mod wheel, expression pedal and footswitches, tempo, note repeat and the **arpeggiator** with its 16-step pattern.
- Edits the **global settings** of the keyboard (pad and keyboard curves, clock, contrast...), reads model and firmware.
- **Backs up all 30 memories** to files in one click; opens and saves `.syx` files.
- Built-in **help** (F1) and tooltips on every button and field.

The MPK225 and MPK261 use the same preset format and should work too, but they are **untested**.

> **Disclaimer**: use at your own risk. Writing presets to the keyboard can overwrite your own presets; back them up first (Get > All 30 memories to a folder). This tool is not made or supported by Akai.

## Contents

- [Download](#download)
- [Install and first start](#install-and-first-start)
- [Quick start](#quick-start)
- [How it works: memories and the active preset](#how-it-works-memories-and-the-active-preset)
- [Get, Edit, Send](#get-edit-send)
- [Setup: global settings, firmware, MIDI ports](#setup-global-settings-firmware-midi-ports)
- [Troubleshooting](#troubleshooting)
- [What's new](#whats-new)
- [Running from source, tests and builds](#running-from-source-tests-and-builds)
- [Command-line scripts](#command-line-scripts)
- [Credits, trademarks](#credits-and-trademarks)
- [License](#license)

## Download

Get the file for your computer from the [latest release](https://github.com/dobemad/MPK249/releases/latest):

| Computer | File |
|---|---|
| Windows 10 / 11 | [MPK249_Visual_Editor.exe](https://github.com/dobemad/MPK249/releases/latest/download/MPK249_Visual_Editor.exe) |
| Mac with Apple Silicon (M1, M2, M3, M4...) | [MPK249_Visual_Editor_AppleSilicon.dmg](https://github.com/dobemad/MPK249/releases/latest/download/MPK249_Visual_Editor_AppleSilicon.dmg) |
| Mac with Intel processor | [MPK249_Visual_Editor_Intel.dmg](https://github.com/dobemad/MPK249/releases/latest/download/MPK249_Visual_Editor_Intel.dmg) |

**Which Mac do I have?** Click the Apple logo > About This Mac. "Chip Apple M..." means Apple Silicon; "Processor ... Intel" means Intel. Both versions run on macOS 12 Monterey and newer.

Older versions are on the [Releases page](https://github.com/dobemad/MPK249/releases).

## Install and first start

The apps are free and **not signed** (signing needs a paid Apple / Microsoft developer account), so the first time your computer shows a security warning. This is expected; you only have to accept it once.

### Windows

1. Download `MPK249_Visual_Editor.exe`. There is nothing to install: put it wherever you like (Desktop, Documents...).
2. Double-click it. If SmartScreen says **"Windows protected your PC"**, click **More info** and then **Run anyway**.
3. Connect the MPK249 with USB. The status line at the bottom of the window says when the keyboard is found.

**Close Ableton Live (or any other MIDI program) first**, or turn off the `MIDIIN4 (MPK249)` and `MIDIOUT4 (MPK249)` ports in its MIDI preferences: on Windows a MIDI port can be used by only one program at a time.

### Mac (Apple Silicon or Intel)

1. Download the `.dmg` for your Mac and open it.
2. Drag **mpk249_gui** into the **Applications** folder.
3. Open it from Applications. If macOS blocks it:
   - **macOS 13 Ventura and newer**: open System Settings > **Privacy & Security**, scroll down to the Security section and click **Open Anyway** next to the message about mpk249_gui. Confirm with your password.
   - **macOS 12 Monterey**: right-click (or Ctrl-click) the app, choose **Open**, then **Open** again in the dialog.
4. If macOS says the app **"is damaged and can't be opened"**, open Terminal and run:

   ```sh
   xattr -dr com.apple.quarantine /Applications/mpk249_gui.app
   ```

On Apple Silicon Macs, keyboards with firmware older than 1.02 need a powered USB hub or Akai's 1.02 firmware update (Setup > Model and firmware tells you which firmware you have).

## Quick start

1. **Back up your presets** (once): Get > **All 30 memories to a folder**. You get `preset_01.syx` ... `preset_30.syx` in a new dated folder.
2. **Get** a preset: Get > **From memory** > pick 1-30 (or Ctrl+G).
3. **Edit** it: click a knob, fader, pad or switch on the drawing and change its settings. Use the A/B/C buttons to change the control bank and A/B/C/D for the pad bank. **Settings** holds what belongs to the whole preset (keyboard, pedals, arpeggiator).
4. **Try** it: Send > **To active preset** (Ctrl+Shift+Enter). The keyboard plays your changes at once, without saving anything.
5. **Store** it: Send > **To memory** (Ctrl+Enter). The preset is written into its memory slot and stays there after switching off.
6. Optionally **save** it to a file: File > Save as.

Rest the mouse on any button or field to see what it does, or press **F1** for the full guide (also in [docs/HELP.md](docs/HELP.md)).

## How it works: memories and the active preset

Two words come back everywhere in the app:

- A **memory** is one of the 30 presets stored on the keyboard. It stays there when you switch the keyboard off.
- The **active preset** is the one you are playing now, in the keyboard's working memory, with its unsaved changes. Selecting a preset on the keyboard, or switching it off, reloads the stored version.

So **Send > To active preset** is for trying things (fast, nothing is overwritten), and **Send > To memory** is for keeping them. To keep something you sent to the active preset from the keyboard itself: PRESET, right cursor button to "Store Program", press the Value dial.

## Get, Edit, Send

The bar at the top follows the work from left to right; everything is also in the menus **File, Get, Edit, Send, Setup, Help** (on the Mac, in the system menu bar; shortcuts use Cmd instead of Ctrl).

### Get

| Menu item | What it does |
|---|---|
| **From memory 1-30** (Ctrl+G) | Asks the keyboard for that stored preset. Nothing to do on the keyboard, and the active preset does not change. |
| **Active preset** (Ctrl+Shift+G) | Reads the keyboard's working memory, so you also get changes not yet stored. |
| **Wait for the keyboard to send** (or Shift+click on Get) | The app only listens. On the keyboard: GLOBAL > SysEx > Send Program, pick one preset (not "All") and push the encoder. Useful if the other Get modes get no answer. |
| **All 30 memories to a folder** | Backup of all 30 presets as `.syx` files. |

File > **Open** loads a `.syx` file (a single-preset dump; "All" dumps are not supported).

### Edit

- **Controls**: click any knob, fader, switch, pad or DAW button on the drawing. The editor only lets you change the fields that the chosen **Type** uses (a Keystroke switch only uses Key 1 and Key 2, for example); the others are greyed out and left as they are. The **?** button in the editor explains the type and every field.
- **Name and memory**: click the preset name in the bar.
- **Settings** (preset settings):

  ![Preset settings](docs/screenshots/preset-settings.png)

  - *Keyboard*: MIDI channel, octave, transpose, MIDI to DIN, transport type; pitch bend and mod wheel.
  - *Pedals*: expression pedal, footswitch 1 and 2.
  - *Tempo & Arp*: tempo, note repeat, arpeggiator (type, range, gate, swing) and its 16-step pattern: click a step to turn it on or off.

  Fields marked "(?)" sit at their most probable place in the preset but are not yet confirmed on a keyboard.
- **Pads & banks**: pad notes, the MIDI channel of a whole bank, copy a bank onto another.

![Control editor with its help panel](docs/screenshots/control-editor.png)

### Send

| Menu item | What it does |
|---|---|
| **To memory** (Ctrl+Enter) | Writes the preset into the memory shown next to its name, after a confirmation. With **Autoselect after send** ticked (default) the keyboard then switches to that memory, so you hear it at once. |
| **To active preset (not saved)** (Ctrl+Shift+Enter) | Writes the preset into the keyboard's working memory in less than a second. Nothing is stored. |

File > **Save** writes back into the file the preset came from; **Save as** asks for a new name.

## Setup: global settings, firmware, MIDI ports

- **Global settings**: pad sensitivity, curve and threshold, keyboard curve, gain and sensitivity, common channel, clock source, tap average, tempo LED, note display, transport to DIN, contrast. **Apply** changes them until the keyboard is switched off; **Apply and save on keyboard** keeps them.
- **Model and firmware**: model, firmware version and serial number.
- **MIDI ports**: the keyboard is found automatically (Windows: `MIDIIN4/MIDIOUT4 (MPK249)`, Mac: `MPK249 Remote`; also MPK225 and MPK261). If yours has other names, pick the ports here: the choice is remembered. A keyboard plugged in after starting the app is picked up within a few seconds.
- **Align boxes** (F12): fine-tune where the clickable boxes sit on the drawing (drag with the mouse, S saves, R resets).

## Troubleshooting

| Problem | What to do |
|---|---|
| "Keyboard not found" | Check the USB cable, then Setup > MIDI ports. On Windows close Ableton and any other program using `MIDIIN4/MIDIOUT4 (MPK249)`. |
| "Cannot open the port" (Windows) | Another program is using the port: close it (or disable the port in its MIDI settings) and try again. |
| Send says OK but the keyboard does not change | Switch the MPK249 off and on again. After an interrupted transfer it can stop applying presets until it is restarted. |
| Get > From memory gets no answer | Check Setup > MIDI ports, or use Get > Wait for the keyboard to send. |
| Wait for the keyboard to send waits forever | On the keyboard use GLOBAL > SysEx > Send Program with a single preset number, not All. |
| Send > To active preset does nothing visible | A preset was selected on the keyboard after the send (that reloads the stored version), or you are on another preset than you think. |
| Mac: "app is damaged" | Run the `xattr` command from [Install](#mac-apple-silicon-or-intel). |
| Old presets with a warning about the "end table" | Presets saved by early versions of this editor can have the last 24 bytes blank. Get and Open warn about it, and Send > To memory puts the factory table back. |

**Reporting a problem**: open Help > **Diagnostics and log**, click **Copy all** and paste it into a [GitHub issue](https://github.com/dobemad/MPK249/issues). Tick **Detailed log** before repeating the problem to record every MIDI message. The log folder (Help > Diagnostics > Open log folder) also holds `last_sent.syx` and `last_received.syx`, the last preset sent and received.

Log file: Windows `%APPDATA%\MPK249 Visual Editor\mpk249_editor.log`, Mac `~/Library/Application Support/MPK249 Visual Editor/mpk249_editor.log`.

## What's new

### 2.1.1

- Fix: pads, switches and DAW buttons set to **Program Change** now send the program number you choose (before, the keyboard kept sending 000).

### 2.1.0

- **New menus and one bar**: Get, Edit, Send, plus File, Setup and Help menus, with keyboard shortcuts.
- **Get from any memory** without touching the keyboard, and **Get > Active preset** with unsaved changes.
- **Backup of all 30 memories** to a folder in one click.
- **Preset settings**: keyboard, pitch bend, mod wheel, pedals, tempo, note repeat, arpeggiator with a 16-step pattern editor.
- **Global settings** and **model / firmware** read from the keyboard.
- **Send > To memory with Autoselect** switches straight to the new preset, without stepping through another one.
- Control editors only enable the fields that the chosen Type uses, with a help panel for every type.
- **Help** window (F1), tooltips everywhere, [docs/HELP.md](docs/HELP.md).
- The keyboard is drawn as vector graphics (no product photo), new app icon.

### 2.0.0

- One app for Windows and Mac, built automatically; keyboard found automatically; the boxes always stay on the picture at any window size; Align boxes (F12).
- Fixed: "Get from Keyboard" sent a write command instead of only listening; the preset number in Preset Info is 1-30 as on the display.

## Running from source, tests and builds

Install Python 3.12 (on Mac use the installer from [python.org](https://www.python.org/downloads/macos/), it includes a working Tk; python-rtmidi 1.5.8 has no wheels for newer Pythons), then:

```sh
pip install -r requirements.txt
python mpk249_gui.py
```

Keep these files in the same folder: `mpk249_gui.py`, `mpk2_preset.py`, `mpk2_midi.py`, `mpk2_layout.py`, `mpk2_rammap.py`, `mpk2_device.py`, `mpk2_vector.py`, `mpk2_help.py`, `layout.json`.

Tests: `pip install -r requirements-build.txt`, then `python -m pytest tests`.

**Builds**: GitHub Actions ([.github/workflows/build.yml](.github/workflows/build.yml)) builds the Windows exe and the two Mac dmg files on every change to the app; the files are in the "Artifacts" section of each run. To build by hand: on Windows `pip install -r requirements-build.txt` then `pyinstaller packaging/mpk249_gui.spec`; on Mac see [macos/build_mac.sh](macos/build_mac.sh).

**Publishing a new version**:

1. Set `APP_VERSION` in [mpk249_gui.py](mpk249_gui.py) (e.g. `2.1.1`), optionally write the notes in `docs/releases/v2.1.1.md`, and merge into `main`.
2. Create the tag `v2.1.1`: on GitHub, Releases > Draft a new release > Choose a tag > type `v2.1.1` > Create new tag on publish > Publish. Or from git: `git tag v2.1.1 && git push origin v2.1.1`.

The workflow checks that the tag matches `APP_VERSION`, builds the three files and attaches them to the release. A tag with a dash (`v2.2.0-beta1`) becomes a pre-release. The download links above always point to the newest release that is not a pre-release.

## Command-line scripts
The command line scripts are my first attempt to configure the keyboard. You don't need them if you are using the visual editor.
I published those if you are interested in developing your own tools or visual gui.
To use the command line scripts in the scripts folder, you will need to already have a SINGLE preset dump file (.syx)
(do not use the "ALL" preset dump).

All scripts have a --debug option so you can read the actual dump bytes that the script is reading / referring to

### Sample usage:
### Faders script

#### List values
```sh
python mpk2_fader_editor.py --import PRESET_FILE.syx --list-faders
```
Sample Output:

Fader  1 | Type=MIDI_CC    CC= 18 Ch= 0 Min=  0 Max=127 Din=Off

Fader  2 | Type=MIDI_CC    CC= 21 Ch= 0 Min=  0 Max=127 Din=Off

Fader  3 | Type=MIDI_CC    CC= 22 Ch= 0 Min=  0 Max=127 Din=Off

#### Set Values (set Fader 1 CC to 19)
```sh
python mpk2_fader_editor.py --import PRESET_FILE.syx  --set-fader 1 MIDI_CC 19 0 0 127 Off --export PRESET_FILE_NEW.syx
```
### Switches/Daw Buttons script
#### List values
```sh
python mpk2_switch_daw_editor.py --import PRESET_FILE.syx --list-switches
```
#### Set Values (set switch 1 channel to USBA1)
```sh
Python mpk2_switch_daw_editor.py --import PRESET_FILE.syx --set-switch 1 --type CC --channel USBA1 --export PRESET_FILE_NEW.syx
```
### Other scripts
see command line help

## Credits and trademarks

These projects and notes made this editor possible:

- https://github.com/nsmith-/mpk2
- http://practicalusage.com/akai-mpk261-mpk2-series-controlling-the-controller-with-sysex/
- http://practicalusage.com/akai-mpk261-one-more-thing/
- https://github.com/hypercube-software/Audio-Workshops (protocol notes and memory map of the MPK261: stored-preset request, global settings, identity reply)
- https://cdn.inmusicbrands.com/akai/attachments/MPK249/MPK2_Series_Bitwig_Scripts_v1.0.8.zip

This is an independent community project, not affiliated with or endorsed by Akai Professional or inMusic. Akai, MPK and MPK249 are trademarks of inMusic Brands; Ableton and Live are trademarks of Ableton AG; VST® is a registered trademark of Steinberg Media Technologies GmbH; Audio Units is a trademark of Apple Inc. The names are used only to say what the software works with. The SysEx commands were found by testing a keyboard we own, for interoperability; no Akai firmware or software is included, and the app draws the keyboard as vector graphics, without Akai photos or logos.

## License

This project is released under the **GNU Affero General Public License v3.0** (see [LICENSE](LICENSE)).

- The MPK249 Layouts plugin is built with [JUCE](https://juce.com), used under its open-source AGPLv3 option.
- The VST 3 SDK (Steinberg Media Technologies GmbH), included through JUCE, is released under the MIT License since version 3.8.
- The Windows and macOS builds of the app bundle Python and some open-source libraries (python-rtmidi, CustomTkinter, Pillow and others), each under its own license.

The full list, with versions and licenses, is in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
