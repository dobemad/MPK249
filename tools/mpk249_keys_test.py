"""Test: change the keys MIDI channel and octave of the active MPK249 preset, live.

Writes 2 bytes of the active preset's RAM (SysEx cmd 0x31, address 0x016) on port 4.
Nothing is saved: re-select the preset on the keyboard (or switch it off) to go back.
Only the MIDI OUT port 4 is opened (MIDIOUT4 on Windows, "Remote" on Mac).

    python tools/mpk249_keys_test.py 5        -> keys on USB A channel 5, octave 0
    python tools/mpk249_keys_test.py 5 -1     -> channel 5, octave -1
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import rtmidi  # noqa: E402
from mpk2_midi import port4_score  # noqa: E402


def keys_message(channel, octave, model_id=0x24):
    data = [channel, octave + 4]          # dump 0x1D (1-16 = USB A 1-16) and 0x1E (+4)
    n = len(data)
    return [0xF0, 0x47, 0x00, model_id, 0x31, 0x00, n + 3, n, 0x00, 0x16] + data + [0xF7]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    channel = int(sys.argv[1])
    octave = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    if not 1 <= channel <= 16 or not -4 <= octave <= 4:
        print("channel 1-16, octave -4..+4")
        return 1
    out = rtmidi.MidiOut()
    names = out.get_ports()
    scores = [port4_score(n) for n in names]
    if not scores or max(scores) == 0:
        print("MPK249 port 4 not found. Ports:", names)
        return 1
    port = scores.index(max(scores))
    msg = keys_message(channel, octave)
    print("Port:", names[port])
    print("Send:", " ".join("%02X" % b for b in msg))
    out.open_port(port)
    out.send_message(msg)
    out.close_port()
    print("Done. Play the keys: they should now send on channel %d, octave %+d." % (channel, octave))
    return 0


if __name__ == "__main__":
    sys.exit(main())
