"""Test: can we write text on the MPK249 screen, live?

Writes 8 characters into the name of the active preset (RAM 0x000, SysEx cmd 0x31) on
port 4, then a fast run of values as if you were turning a knob. Nothing is saved:
re-select the preset on the keyboard (or switch it off) to get the real name back.
Only the MIDI OUT port 4 is opened (MIDIOUT4 on Windows, "Remote" on Mac).

    python tools/mpk249_display_test.py            -> "TEST 123", then "Fltr1  0" ... "Fltr1127"
    python tools/mpk249_display_test.py CIAO       -> your text only
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import rtmidi  # noqa: E402
from mpk2_midi import port4_score  # noqa: E402


def name_message(text, model_id=0x24):
    data = [ord(c) if 0x20 <= ord(c) < 0x7F else 0x20 for c in text[:8].ljust(8)]
    n = len(data)
    return [0xF0, 0x47, 0x00, model_id, 0x31, 0x00, n + 3, n, 0x00, 0x00] + data + [0xF7]


def main():
    out = rtmidi.MidiOut()
    names = out.get_ports()
    scores = [port4_score(n) for n in names]
    if not scores or max(scores) == 0:
        print("MPK249 port 4 not found. Ports:", names)
        return 1
    port = scores.index(max(scores))
    print("Port:", names[port])
    out.open_port(port)
    try:
        if len(sys.argv) > 1:
            out.send_message(name_message(" ".join(sys.argv[1:])))
            print("Sent %r. Look at the screen." % " ".join(sys.argv[1:])[:8])
            return 0
        out.send_message(name_message("TEST 123"))
        print("1) Sent 'TEST 123'. Look at the screen for 4 seconds...")
        time.sleep(4)
        print("2) Now 'Fltr1  0' ... 'Fltr1127', 20 per second, like a knob turning.")
        for v in range(0, 128, 4):
            out.send_message(name_message("Fltr1%3d" % v))
            time.sleep(0.05)
        out.send_message(name_message("Fltr1127"))
        print("Done. Re-select the preset on the keyboard to get its real name back.")
    finally:
        out.close_port()
    return 0


if __name__ == "__main__":
    sys.exit(main())
