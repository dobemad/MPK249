# Shared preset spec

The MPK249 preset format is read and written by two programs in two repositories:

- the **MPK249 editor** (Python, `mpk2_preset.py` and `mpk2_rammap.py` in
  [dobemad/MPK249](https://github.com/dobemad/MPK249));
- the **MPK249 Layouts plugin** (C++, `plugin/Source/MpkCore.cpp` here).

This folder is the same in both repositories. It holds reference dumps and the values the
Python editor reads from them, so both sides are tested against the same bytes.

| File | What it is |
| --- | --- |
| `data/generic.syx` | The plugin's Generic template (our own preset, not an Akai factory preset) |
| `data/generic_fields.tsv` | Every pad, knob, fader, switch and DAW-button value the Python editor reads from it: control, number (1-based), field (the plugin's label), raw value |
| `data/generic_live_VERSE.bin` | The RAM writes of "Send live" for that preset renamed VERSE (controls and name) |
| `data/preset30.syx`, `data/preset30_ram.bin` | A preset read from a keyboard both as a dump and as RAM (RAM -> dump test) |
| `make_expected.py` | Writes the `.tsv` and `.bin` from the Python editor's own code |

## When the format changes

1. Change the Python editor and the C++ core.
2. Regenerate: `python spec/make_expected.py <folder of the editor> spec/data/generic.syx`.
3. Copy the `spec` folder to the other repository, so both hold the same files.
4. `plugin/tests/core_test.cpp` (here) and the editor's tests must pass.

The plugin's CI (dobemad/MPKReborn) compares this folder with the one in dobemad/MPK249 and
warns when they differ; `tests/test_spec.py` in the editor checks it against the editor's own code.

Known difference today: the editor's "Send live" also writes the preset-wide settings
(keyboard, wheels, pedals, tempo, arpeggiator); the plugin writes controls and name only.
