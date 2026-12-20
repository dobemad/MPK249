"""Writes the reference files of a dump from the Python editor's own code (mpk2_preset.py,
mpk2_rammap.py): <name>_fields.tsv and <name>_live_VERSE.bin.

Usage: python spec/make_expected.py <folder with mpk2_preset.py> spec/data/generic.syx

Each line: control, number (1-based, as on the keyboard), field label (the plugin's label), raw
byte value. The plugin's core test (plugin/tests/core_test.cpp) reads the same file, so the
Python editor and the C++ core must decode the dump the same way.

<name>_live_VERSE.bin: the RAM writes of "Send live" for the dump renamed VERSE, controls and
name only (the plugin does not write the preset-wide settings yet; the editor does).
"""
import os
import sys

sys.path.insert(0, os.path.abspath(sys.argv[1]))
import mpk2_preset as mp  # noqa: E402
import mpk2_rammap as rm  # noqa: E402

src = sys.argv[2]
p = mp.MPK2Preset(src)
onoff = {"Off": 0, "On": 1}
mode = {"Momentary": 0, "Toggle": 1}
rows = []


def add(control, n, label, value):
    if value is not None:
        rows.append((control, n, label, value))


for n in range(1, mp.PAD_COUNT + 1):
    d = p.get_pad(n)
    add("Pad", n, "Type", {"Note": 0, "ProgramChange": 1, "ProgramBank": 2}[d["type"]])
    add("Pad", n, "Channel", mp.channel_map.get(d["channel"]))
    if d["type"] == "Note":
        add("Pad", n, "Note", mp.note_map.get(d["note"]))
    add("Pad", n, "Mode", mode[d["mode"]])
    add("Pad", n, "Aftertouch", {"Off": 0, "Channel": 1, "Poly": 2}.get(d["aftertouch"]))
    add("Pad", n, "Colour off", mp.color_map_rev.get(d["off_color"]))
    add("Pad", n, "Colour on", mp.color_map_rev.get(d["on_color"]))
    add("Pad", n, "MIDI to DIN", onoff[d["midi_to_din"]])

for control, getter, count in (("Knob", p.get_knob, mp.KNOB_COUNT), ("Fader", p.get_fader, mp.FADER_COUNT)):
    for n in range(1, count + 1):
        d = getter(n)
        if d.get("type") not in ("MIDI_CC",):
            continue
        add(control, n, "Channel", mp.channel_map.get(d["channel"]))
        add(control, n, "CC", d["cc"])
        add(control, n, "Min", d["min"])
        add(control, n, "Max", d["max"])
        add(control, n, "MIDI to DIN", onoff[d["midi_to_din"]])

for n in range(1, mp.SWITCH_COUNT + 1):
    d = p.get_switch(n)
    if d.get("type") == "CC":
        add("Switch", n, "Channel", mp.channel_map.get(d["channel"]))
        add("Switch", n, "CC", d["cc"])
        add("Switch", n, "Mode", mode[d["mode"]])
        add("Switch", n, "Invert", onoff[d["invert"]])

for n, name in enumerate(mp.daw_names, 1):
    d = p.get_daw(name)
    if d.get("type") == "Keystroke":
        add("Daw", n, "Key", mp.key1_map_rev.get(d["key1"]))
        add("Daw", n, "Modifier", mp.key2_map_rev.get(d["key2"]))

out = os.path.splitext(src)[0] + "_fields.tsv"
with open(out, "w", newline="\n") as f:
    f.write("# control\tnumber\tfield\tvalue   (written by spec/make_expected.py from mpk2_preset.py)\n")
    for r in rows:
        f.write("\t".join(str(x) for x in r) + "\n")
print(out, len(rows), "values")


# Send live without the preset-wide settings, as the plugin does.
named = mp.MPK2Preset(src)
named.set_preset_name("VERSE")
plain = rm.dump_to_ram
rm.dump_to_ram = lambda d, settings=False: plain(d, settings=False)
try:
    live = b"".join(bytes(m) for m in rm.live_messages(bytes(named.sysex_data)))
finally:
    rm.dump_to_ram = plain
out = os.path.splitext(src)[0] + "_live_VERSE.bin"
with open(out, "wb") as f:
    f.write(live)
print(out, len(live), "bytes")
