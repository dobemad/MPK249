# MPK249 firmware patch (MPK Reborn)

An optional patch for the official Akai firmware 1.02 of the MPK249 (the MPK261 uses the same
file). It lets the MPKReborn Ableton script use the keyboard's display, pad LEDs and data knob,
and gives everything back to the keyboard when you press **Preset**, **Edit**, **Global**,
**Program Change** or **Preview**.

The Akai firmware is **not** included here. You need the official update from akaipro.com
(MPK249 product page, *MPK249 & MPK261 PC 1.02 Update*). The patcher only accepts that exact
file: it checks its SHA-256 and refuses anything else, including a file that is already patched.

The script works without the patch too, with less: no custom display, no pad colours from
Live, no data knob (see "Without the patch" below).

## Two ways to patch

- **In the plugin**: MPK249 Layouts, Script tab: pick the level, press **Patch the Akai firmware
  file...** and choose the Akai `.upd` (or `.syx`); the plugin writes
  `<name> MPK Reborn <level>.upd` next to it.
- **From the command line** (Python 3, no extra packages):

  ```
  python mpk249_fw_patch.py --full  "MPK249 & MPK261 1.02.upd"  "MPK249 MPK Reborn.upd"
  ```

  A `.syx` works too (give a `.syx` output name, and optionally an input and output `.upd` after it).

Both give the same files: the plugin uses the patch data that this script exports
(`--export`, see `plugin/Source/FirmwarePatchData.h`).

## Levels

Three levels; each one has everything of the one before.

| Level | What it adds | Script settings (top of `MPKReborn.py`) |
| --- | --- | --- |
| `--basic` | SysEx 02 gives the display and the LEDs back to the keyboard (with the original firmware, once a program writes them they stay taken until power off). While the script owns the display, the data knob, its click and the four arrows go to the computer (the script's menu); **Preset**, **Edit**, **Global**, **Program Change** and **Preview** always give everything back. The Global page reads "Version: V1.02 R9". | `CUSTOM_CHARS`, `LED_LEVELS`, `PAD_PALETTE`, `LED_FINE` = `False` |
| `--advanced` | The 8 custom characters of the display (the script's bars and envelope / filter curves). Two keyboard zones like the MPK261: keyboard split and its menu pages (factory presets 1 and 7 have the split on at B3: switch it off there if you don't want it). | `LED_LEVELS`, `PAD_PALETTE`, `LED_FINE` = `False` |
| `--full` (default) | 33 brightness levels for every LED (0-32), so the pads show many more colours and finer dark tones. A base palette in the firmware: pad colours 17-86 are Live's 70 clip colours and 87-111 extra colours, each with a name in the Edit menu (pad On / Off Color), also without Live; the script can change them and uses 127 for its own colour. | all `True` (as shipped) |

One option: `--relative` makes the data knob send +1 / -1 instead of a position, so the first
click is never lost. It has not been tried on a keyboard yet; with it set `KNOB_RELATIVE = True`
in `MPKReborn.py`. The plugin's button writes the levels without it.

What changes in the firmware: a few bytes in the SysEx 02/03 handlers, the panel button and
knob handlers and the LED driver, plus new routines in unused flash (0x08032700-0x080333FF).
The bootloader, the update flag page and the end marker are not touched.

## Installing

1. Close Ableton Live and every other program that uses the keyboard.
2. Start the official Akai updater (MPK249/MPK261 MIDI Updater, from the same download) and
   open the patched `.upd` instead of the original one. Follow its steps.
3. When it is done, switch the keyboard off and on. **Global** should show
   "Version: V1.02 R9".

## Going back to the original firmware

Flash the original Akai `.upd` with the same updater. If the keyboard does not start or
does not answer: switch it on while holding the data knob pressed (*Push to Enter*). The
display shows "Emergency Updater". Start the Akai updater, and flash the original `.upd`.

## Without the patch

With the original Akai firmware, set these to `False` at the top of
`ableton/MPKReborn/MPKReborn.py` (in Live's User Library), then restart Live:
`FIRMWARE_UNLOCK`, `CUSTOM_CHARS`, `LED_LEVELS`, `PAD_PALETTE`, `LED_FINE` (and `DISPLAY_FULL`
to leave the display to the keyboard). Otherwise the
script sends commands that keep the display or the LEDs locked until power off.

## Risk

This is not an Akai product and Akai does not support it. Flashing any firmware can go wrong
(cable pulled, computer asleep): keep the keyboard connected straight to the computer, not
through a hub, and keep the original `.upd` at hand for the Emergency Updater. You use the
patch at your own risk.
