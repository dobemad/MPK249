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
- **The keyboard is found automatically** on both systems (Windows: `MIDIIN4/MIDIOUT4 (MPK249)`, Mac: `MPK249 Remote`), also for MPK225 and MPK261. If it is not found, pick the ports in **MIDI Ports...**: your choice is remembered. If you plug the keyboard in after starting the app, it is picked up within a few seconds.
- **The boxes always stay on the keyboard picture**: the picture and the boxes are drawn on a single canvas with one scale factor, so the window can be resized freely and looks the same on Windows and Mac, at any screen scaling. The positions are in [layout.json](layout.json).
- **Align boxes** (button or F12): if a group of boxes is off on your screen, drag it with the mouse (Shift+drag changes the spacing, arrows nudge it, + / - change the box size) and press S to save. Press R to go back to the original positions.
- Pads are painted with their **off colour** (fill) and **on colour** (border), and update as soon as you change them.
- Fixed: "Get from Keyboard" used to send a *write* command (`F0 47 00 24 31 00 01 00 F7`) to the keyboard instead of a dump request. Now it only listens: nothing is sent to the keyboard until you press "Send to Keyboard".
- "Send to Keyboard" asks for confirmation and tells you which slot (1-30) will be overwritten. Files that are not a single-preset dump are refused.
- Preset Info: name and number in one dialog.

## MPK249 Layouts plugin (VST3 / AU, new)

Change the keyboard layout from your DAW, on stage or in the studio: the plugin keeps a
list of layouts inside the project and puts one on the keyboard when its Layout parameter
is automated, or on a Program Change. See [plugin/README.md](plugin/README.md).

## MPK Reborn: Ableton Live script and firmware patch

- **MPKReborn** ([ableton/README.md](ableton/README.md)): a Remote Script for Ableton Live
  that drives transport, mixer, the knobs of the instrument in focus (with pages for your
  synths), the pads as drums, scale, chords or clips, the display and a menu on the data knob.
  The plugin installs it (Script tab). It was called MPK249MX up to version 0.18.
- **Firmware patch** ([tools/firmware/README.md](tools/firmware/README.md)): an optional patch
  of the official Akai firmware 1.02 that lets the script use the display, the pad LEDs and the
  data knob. The Akai firmware is not included.

## Known Bugs

~~When using the Preset Info button to change the name and the preset number, the number you type in are 0-29 intead of 1-30.~~
Fixed: the preset number you type in the Preset Info dialog (1-30) is now the same number shown on the keyboard display.

~~"Get from Keyboard" sends a write command to the keyboard.~~ Fixed in 2.0.

## GUI Usage

Plug your keyboard and open the app. The status bar says "Keyboard ready" when the MIDI ports are found.

To load a preset from the keyboard:

1. Click **Get from Keyboard**: the app starts listening.
2. On the keyboard go to GLOBAL --> SysEx --> Send Program.
3. Pick the preset number you want to edit (do not use the 'All' option) and push the encoder to send the preset to the editor.

Click on any knob, fader, switch, pad or DAW button to edit it. Use the A/B/C and A/B/C/D buttons on the picture to change bank.

When you are done, click **Send to Keyboard**: the preset is written into the slot shown next to its name (change it in Preset Info).
With **and load** ticked (the box next to the button, on by default) the keyboard then switches to that slot, so you hear the new version at once.

Presets saved by early versions of this editor can have a blank end table (the last 24 bytes before F7 are zeros instead of `04 00 00 … 04 00 07`). Get and Load warn about it, and Send to Keyboard puts the factory table back before sending.

**Send live** writes the preset straight into the keyboard's working memory, in less than a second: the active preset changes immediately and nothing is saved. Selecting the preset again on the keyboard, or switching it off, brings back the stored version (pressing SAVE on the keyboard would store the live version in the active slot). The preset-wide settings (keyboard channel, octave, transpose, arpeggiator...) stay those of the active preset.

**Get live** reads the preset that is active on the keyboard, without going through GLOBAL > SysEx: it reads the keyboard's working memory, so it also shows changes not yet saved. Name and controls come from the keyboard; the preset-wide settings (channel, octave, arpeggiator...) come from the last normal Get or Send of that slot, until a normal Get of that slot defaults are used for them. On Windows this is the only function that opens the keyboard's input and output port together (for less than a second).
Reload your preset on the keyboard to see the actual changes.

You can also load/save presets to your computer (.syx files).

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

### Missing:
Transport 
Arpeggiator
Keyboard
Pitchebend / Modwheel


## Troubleshooting

Click **Diagnostics** in the app: it shows the app and library versions, the MIDI ports, and the last lines of the log.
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

These files must stay in the same folder: `mpk249_gui.py`, `mpk2_preset.py`, `mpk2_midi.py`, `mpk2_layout.py`, `mpk2_vector.py`, `layout.json`.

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

The MIDI ports of MPK225, MPK249 and MPK261 are found automatically on Windows and Mac. If yours has different port names, choose them in **MIDI Ports...**.

### Works that made this possible:
These guys are the real heroes:

https://github.com/nsmith-/mpk2

http://practicalusage.com/akai-mpk261-mpk2-series-controlling-the-controller-with-sysex/

http://practicalusage.com/akai-mpk261-one-more-thing/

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


## License

This project is released under the **GNU Affero General Public License v3.0** (see [LICENSE](LICENSE)).
The MPK249 Layouts plugin is built with [JUCE](https://juce.com), which may be used in open-source projects under the AGPLv3.

### Trademarks and third-party parts

This is an independent community project, not affiliated with or endorsed by Akai
Professional, inMusic, Ableton, Steinberg or Apple. Akai, MPK and MPK249 are trademarks of
inMusic Brands; Ableton and Live of Ableton AG; VST is a registered trademark of Steinberg
Media Technologies GmbH; Audio Units of Apple Inc. The names are used only to say what the
software works with. The SysEx commands were found by testing a keyboard we own, for
interoperability; no Akai firmware or software is included.

The Ableton Remote Script in `ableton/MPKReborn` (formerly MPK249MX) is based on the MPK261MX script by
[maxcloutier13](https://github.com/maxcloutier13/AbletonLive10_MPK261_MIDIRemoteScript)
and was much modified for the MPK249. The app and the plugin draw the keyboard as
vector graphics: no Akai photos or logos are used.

