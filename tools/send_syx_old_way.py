"""Send a .syx file to the keyboard exactly like the original Windows editor did.

    python tools/send_syx_old_way.py last_sent.syx

Same calls as the 1.x editor: MidiOut(), open the first port whose name contains
"MIDIOUT4 (MPK249)", send_message(list(data)), close_port(). No threads, nothing else.
Use it to tell a data problem (the file) from a transport problem (the app).
"""
import sys

import rtmidi

PORT = "MIDIOUT4 (MPK249)"

data = open(sys.argv[1], "rb").read()
print(f"{sys.argv[1]}: {len(data)} bytes, header {data[:8].hex(' ')}, last byte {data[-1]:02x}")
midi_out = rtmidi.MidiOut()
ports = midi_out.get_ports()
idx = next((i for i, p in enumerate(ports) if PORT in p), None)
if idx is None:
    sys.exit(f"Port {PORT!r} not found in {ports}")
midi_out.open_port(idx)
midi_out.send_message(list(data))
midi_out.close_port()
del midi_out
print(f"Sent to {ports[idx]}")
