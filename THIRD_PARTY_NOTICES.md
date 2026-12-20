# Third-party notices

MPK249 is released under the GNU Affero General Public License v3.0 (see [LICENSE](LICENSE)).
It uses the third-party software listed below. Each part keeps its own license; the
license texts are in the projects linked here and, for the binaries we ship, are
reproduced or referenced as each license requires.

## Visual Editor app (Python; Windows .exe and macOS .dmg)

The packaged app bundles these libraries:

| Component | Version | License |
|---|---|---|
| [Python](https://www.python.org) | 3.12 | PSF License Agreement |
| Tcl/Tk (bundled with Python) | 8.6 | Tcl/Tk license (BSD-style) |
| [python-rtmidi](https://github.com/SpotlightKid/python-rtmidi) | 1.5.8 | MIT, (c) 2012-2023 Christopher Arndt |
| [RtMidi](https://github.com/thestk/rtmidi) (inside python-rtmidi) | | modified MIT, (c) 2003-2019 Gary P. Scavone |
| [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) | 5.2.2 | CC0 1.0 / MIT |
| [darkdetect](https://github.com/albertosottile/darkdetect) | 0.8.0 | BSD-3-Clause |
| [packaging](https://github.com/pypa/packaging) | >=24 | Apache-2.0 OR BSD-2-Clause |
| [Pillow](https://python-pillow.org) | 11.3.0 | MIT-CMU |
| [PyInstaller](https://pyinstaller.org) bootloader | 6.16.0 | GPLv2 with the PyInstaller bootloader exception (allows any license for the bundled app) |

## MPK249 Layouts plugin (VST3 / AU / Standalone)

- **[JUCE](https://juce.com)** is used under its open-source option, the
  **GNU AGPLv3**. The whole plugin source is in this repository under the same license.
- **VST 3 SDK** (Steinberg Media Technologies GmbH), included through JUCE. Since
  version 3.8 the VST 3 SDK is released under the **MIT License**:
  `Copyright (c) 2025, Steinberg Media Technologies GmbH`. The MIT notice must stay with
  copies of the SDK; see https://github.com/steinbergmedia/vst3sdk.
  VST is a registered trademark of Steinberg Media Technologies GmbH.
- **Audio Units** SDK and frameworks from Apple (macOS build only).

## MPK Synth Scanner (scanner/, Windows .exe)

- **VST 3 SDK** v3.8.1 (Steinberg Media Technologies GmbH), **MIT License**,
  copyright Steinberg Media Technologies GmbH, used by `plugin_dump` to read the
  parameters of installed plug-ins. Fetched at build time; the MIT notice ships with the exe.
- **Python** 3.12 (PSF License) and the **PyInstaller** bootloader (GPLv2 with the bootloader
  exception), as for the Visual Editor app.
- The VST2 part of `plugin_dump` uses only the plug-in binary interface, declared in our own code;
  no VST2 SDK file is included.

## Ableton Remote Script (`ableton/MPK249MX`)

Based on the MPK261MX script by
[maxcloutier13](https://github.com/maxcloutier13/AbletonLive10_MPK261_MIDIRemoteScript),
much modified for the MPK249.

## Trademarks

This is an independent community project, not affiliated with or endorsed by Akai
Professional, inMusic, Ableton, Steinberg or Apple. Akai, MPK and MPK249 are trademarks of
inMusic Brands; Ableton and Live are trademarks of Ableton AG; VST® is a registered trademark
of Steinberg Media Technologies GmbH; Audio Units is a trademark of Apple Inc. The names are
used only to say what the software works with.
