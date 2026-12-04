# A visual editor for Akai MPK2 series + a collection of command line scripts
Tested and reversed engineered on Akai MPK249. 
Usage on other controllers of the MPK2 series is _untested_.
The /scripts are a collection of command line tools for reading / writing single preset dump files and are mostly for research purpose. 
End user should use the gui only

_Disclaimer:_ Use of this material can possibly void your warranty, corrupt your presets or brick your controller.

## GUI Download & Install

Version 2.0 is **one app for Windows and Mac**, built automatically by GitHub Actions from the same source code.
Download the latest version (direct links to the files of the [latest release](https://github.com/dobemad/MPK249/releases/latest)):

- Windows: [MPK249_Visual_Editor.exe](https://github.com/dobemad/MPK249/releases/latest/download/MPK249_Visual_Editor.exe) (no installation, just run it)
- Mac with Apple Silicon (M1/M2/M3/M4...): [MPK249_Visual_Editor_AppleSilicon.dmg](https://github.com/dobemad/MPK249/releases/latest/download/MPK249_Visual_Editor_AppleSilicon.dmg)
- Mac with Intel processor: [MPK249_Visual_Editor_Intel.dmg](https://github.com/dobemad/MPK249/releases/latest/download/MPK249_Visual_Editor_Intel.dmg)

Older versions are on the [Releases page](https://github.com/dobemad/MPK249/releases).

To know which Mac version you need, click the Apple logo > About This Mac: if it says "Chip Apple M..." use Apple Silicon, if it says "Processor ... Intel" use Intel. Both run on macOS 12 Monterey and newer.

The apps are not signed (no paid Apple / Microsoft developer certificate), so the first time you open them you get a security warning:

- **Windows**: if SmartScreen says "Windows protected your PC", click "More info" and then "Run anyway".
- **Mac**: if the app is blocked, click on the Apple logo (top left), System Settings, Privacy and Security, scroll down to the security section and click on "Open" next to the warning (This Mac has prevented mpk249_gui from running).
- **macOS 12 Monterey**: right-click (or Ctrl-click) the app and choose "Open", then "Open" again in the dialog. Or go to Apple logo > System Preferences > Security & Privacy > General and click "Open Anyway".

If macOS says the app "is damaged and can't be opened", open Terminal and run (adjust the path if you put the app elsewhere):

```sh
xattr -dr com.apple.quarantine /Applications/mpk249_gui.app
```

## What's new in 2.0

- One source file for Windows and Mac (`mpk249_gui.py`); the old `mpk249_gui_mac.py` is gone.
- **The keyboard is found automatically** on both systems (Windows: `MIDIIN4/MIDIOUT4 (MPK249)`, Mac: `MPK249 Remote`), also for MPK225 and MPK261. If it is not found, pick the ports in **Setup > MIDI ports**: your choice is remembered. If you plug the keyboard in after starting the app, it is picked up within a few seconds.
- **The boxes always stay on the keyboard picture**: the picture and the boxes are drawn on a single canvas with one scale factor, so the window can be resized freely and looks the same on Windows and Mac, at any screen scaling. The positions are in [layout.json](layout.json), in pixels of `keyboard.jpg`.
- **Align boxes** (Setup menu or F12): if a group of boxes is off on your screen, drag it with the mouse (Shift+drag changes the spacing, arrows nudge it, + / - change the box size) and press S to save. Press R to go back to the original positions.
- Pads are painted with their **off colour** (fill) and **on colour** (border), and update as soon as you change them.
- Fixed: "Get from Keyboard" used to send a *write* command (`F0 47 00 24 31 00 01 00 F7`) to the keyboard instead of a dump request. Now it only listens: nothing is sent to the keyboard until you press "Send to Keyboard".
- "Send to Keyboard" asks for confirmation and tells you which slot (1-30) will be overwritten. Files that are not a single-preset dump are refused.
- Preset Info: name and number in one dialog.

## Known Bugs

~~When using the Preset Info button to change the name and the preset number, the number you type in are 0-29 intead of 1-30.~~
Fixed: the preset number you type in the Preset Info dialog (1-30) is now the same number shown on the keyboard display.

~~"Get from Keyboard" sends a write command to the keyboard.~~ Fixed in 2.0.

## GUI Usage

**Help**: the ? button (or F1) opens a guide to every menu and parameter, and resting the mouse on a button or on a field name shows what it does. The same guide is in [docs/HELP.md](docs/HELP.md).

Plug your keyboard and open the app. The line at the bottom says "Keyboard ready" when the MIDI ports are found.

The bar follows the work from left to right: **Get** a preset, **Edit** it, **Send** it. Everything else is in the menus: **File**, **Get**, **Edit**, **Send**, **Setup** and **Help** (on the Mac, in the system menu bar). Two words come back everywhere: a **memory** is one of the 30 presets stored on the keyboard, the **active preset** is the one you are playing right now, with its unsaved changes.

**Get** (button or menu):
- **From memory 1-30** (Ctrl+G opens the list): the app asks the keyboard for that stored preset, nothing to do on the keyboard. It does not need to be the active one.
- **Active preset** (Ctrl+Shift+G): reads the keyboard's working memory, so it also shows changes not yet saved. Name and controls come from the keyboard; the preset-wide settings (channel, octave, arpeggiator...) come from the last Get or Send of that memory, otherwise defaults are used.
- **Wait for the keyboard to send** (or **Shift+click** on Get): the original Get. The app only listens (input port only); then on the keyboard go to GLOBAL --> SysEx --> Send Program, pick the preset (not 'All') and push the encoder.
- **All 30 memories to a folder** (Get menu): saves the 30 stored presets as `preset_01.syx` ... `preset_30.syx` in a new dated folder.

**Edit**: click on any knob, fader, switch, pad or DAW button on the picture to edit it, and use the A/B/C and A/B/C/D buttons on the picture to change bank. In the bar, click the name to change name and memory; **Settings** holds the preset-wide settings; **Pads & banks** sets the pad notes, the MIDI channel of a bank, or copies a bank onto another.

**Send** (button or menu):
- **To memory** (Ctrl+Enter): the preset is written into the memory shown next to its name, after a confirmation. With **Autoselect after send** ticked (on by default) the keyboard then switches to that memory, so you hear the new version at once. To do it without stepping through another preset, the app first reads which preset is active (input and output port open together for a moment): if the memory is already the active one, its working memory is refreshed instead. If the keyboard does not answer, it steps to the next memory and back as before.
- **To active preset (not saved)** (Ctrl+Shift+Enter): writes the preset straight into the keyboard's working memory, in less than a second: the active preset changes immediately and nothing is saved. Selecting the preset again on the keyboard, or switching it off, brings back the stored version (to keep it, store it on the keyboard: PRESET, right cursor button to "Store Program", press the Value dial). The preset settings (keyboard, wheels, pedals, tempo, arpeggiator) are sent too, except MIDI to DIN of mod wheel and pitch bend.

Presets saved by early versions of this editor can have a blank end table (the last 24 bytes before F7 are zeros instead of `04 00 00 … 04 00 07`). Get and Open warn about it, and Send > To memory puts the factory table back before sending.

**File**: Open, Save (back into the file the preset came from), Save as, Quit. On the Mac the shortcuts use Cmd instead of Ctrl.

**Setup**: things of the whole keyboard, not of a preset.
- **Global settings**: pad sensitivity, curve and threshold, keyboard curve, gain and key sensitivity, common channel, clock source, tap average, tempo LED, note display, transport to DIN and contrast. **Apply** changes them until the keyboard is switched off; **Apply and save on keyboard** keeps them.
- **Model and firmware**: model, firmware version and serial number, read only when you ask. Firmware older than 1.02 gets a warning: on Apple Silicon Macs (M1/M2...) such keyboards work only through a powered USB hub, and Akai's 1.02 update fixes it.
- **MIDI ports**: pick the ports by hand if the keyboard is not found.
- **Align boxes** (F12).

Get > From memory, Get > Active preset, the backup, Global settings, Model and firmware and the active-preset check of Send with Autoselect open the keyboard's input and output port together, only for the exchange. Send without Autoselect, Send > To active preset and Get > Wait for the keyboard to send use one port only.

On Windows a MIDI port can be used by one program at a time: if the app says it cannot open the port, close Ableton (or disable `MIDIIN4/MIDIOUT4 (MPK249)` in its MIDI preferences) and try again.

Done!

### The actual interface
![screenshot](https://github.com/dobemad/MPK249/blob/main/gui-interface.png)

### Features:
Get Presets from Keyboard

Send Presets to Keyboard

Save and load from files

Set all parameters for pads

Set all parameters for knobs

Set all parameters for faders

Set all parameters for switches

Set all parameters for the 4 daw buttons

Bulk functions (midi channels, note settings, etc.)

**Preset Settings**: keyboard (channel, octave, transpose, MIDI to DIN), transport type, pitch bend, mod wheel, expression pedal, footswitches 1 and 2, tempo, note repeat, arpeggiator (type, range, gate, swing, pattern). Keyboard split is shown only for the MPK261: an MPK249 ignores it. Fields marked "(?)" sit at their probable place in the preset but are not yet confirmed on a keyboard. They belong to the preset, not to Global: **Send > To active preset** plays them at once without storing anything, **Send > To memory** stores them in the preset memory. Not sent to the active preset: MIDI to DIN of mod wheel and pitch bend (RAM address not certain).

In the control editors, only the fields used by the selected **Type** can be edited (e.g. a Keystroke switch only uses Key 1 and Key 2); the others are greyed out and left unchanged, as in the parameter tables of the MPK249 User Guide.


## Troubleshooting

Open **Help > Diagnostics and log** in the app: it shows the app and library versions, the MIDI ports, and the last lines of the log.
**Copy all** puts everything on the clipboard, ready to paste in an issue; **Open log folder** opens the folder with the log file.
Tick **Detailed log (debug)** to record every MIDI chunk and mouse/redraw event (the choice is remembered).

The log also records crashes, and if the window stops responding for 8 seconds it writes where the program is stuck.
Log file: Windows `%APPDATA%\MPK249 Visual Editor\mpk249_editor.log`, Mac `~/Library/Application Support/MPK249 Visual Editor/mpk249_editor.log`.

If **Send** says the preset was sent but the keyboard does not change, turn the MPK249 off and on again.
After an app crash or an interrupted transfer the keyboard can stop applying incoming presets until it is restarted.
`last_received.syx` and `last_sent.syx` in the same folder as the log hold the last preset received and sent, to compare them or resend them.

## Running the source code in your own python environment
If you prefer running the GUI source code in your python environment, instead of using the executables above.

Install Python 3.12 (on Mac use the installer from [python.org](https://www.python.org/downloads/macos/), it includes a working Tk), then:

```sh
pip install -r requirements.txt
python mpk249_gui.py
```

These files must stay in the same folder: `mpk249_gui.py`, `mpk2_preset.py`, `mpk2_midi.py`, `mpk2_layout.py`, `mpk2_rammap.py`, `mpk2_vector.py`, `mpk2_help.py`, `layout.json`, `keyboard.jpg`.

Tests: `pip install -r requirements-build.txt` and then `python -m pytest tests`.

## Building the apps

GitHub Actions ([.github/workflows/build.yml](.github/workflows/build.yml)) builds the Windows exe and the two Mac dmg files on every change to the app. The files are in the "Artifacts" section of each run.

To publish a new version:

1. Set `APP_VERSION` in [mpk249_gui.py](mpk249_gui.py) (for example `2.0.1`) and merge it into `main`.
2. Push a tag with the same version: `git tag v2.0.1 && git push origin v2.0.1`.
   Or on GitHub: Releases > Draft a new release > choose tag `v2.0.1` > Publish.

The workflow checks that the tag matches `APP_VERSION`, builds the three files and creates the release with the files attached (with a tag pushed by hand) or attaches them to the release you published. A tag with a dash, like `v2.1.0-beta1`, becomes a pre-release. The download links above always point to the newest release that is not a pre-release.

To build by hand: on Windows `pip install -r requirements-build.txt` then `pyinstaller packaging/mpk249_gui.spec`; on Mac see [macos/build_mac.sh](macos/build_mac.sh).

## Usage with other MPK2 series keyboards (untested)

The script is set to identify the keyboard from the sysex data. 

```sh
def get_model(self):
        if not self.sysex_data or len(self.sysex_data) <= 3: return "N/A"
        return {0x24:"MPK249", 0x25:"MPK261", 0x23:"MPK225"}.get(self.sysex_data[3], "Unknown")
```

The MIDI ports of MPK225, MPK249 and MPK261 are found automatically on Windows and Mac. If yours has different port names, choose them in **Setup > MIDI ports**.

### Works that made this possible:
These guys are the real heroes:

https://github.com/nsmith-/mpk2

http://practicalusage.com/akai-mpk261-mpk2-series-controlling-the-controller-with-sysex/

http://practicalusage.com/akai-mpk261-one-more-thing/

https://github.com/hypercube-software/Audio-Workshops (protocol notes and memory map of the MPK261: stored-preset request, global settings, identity reply)

https://cdn.inmusicbrands.com/akai/attachments/MPK249/MPK2_Series_Bitwig_Scripts_v1.0.8.zip

## Command-line scripts usage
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

