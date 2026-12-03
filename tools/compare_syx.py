"""Show which bytes differ between two .syx dumps, and which control they belong to.

    python tools/compare_syx.py last_received.syx last_sent.syx
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from mpk2_preset import (PAD_OFFSET, PAD_SIZE, KNOB_OFFSET, KNOB_SIZE, FADER_OFFSET, FADER_SIZE,  # noqa: E402
                         SWITCH_OFFSET, DAW_OFFSET, CONTROL_SIZE)


def where(i):
    for name, base, size, count in [("pad", PAD_OFFSET, PAD_SIZE, 64), ("knob", KNOB_OFFSET, KNOB_SIZE, 24),
                                    ("fader", FADER_OFFSET, FADER_SIZE, 24), ("switch", SWITCH_OFFSET, CONTROL_SIZE, 24),
                                    ("daw", DAW_OFFSET, CONTROL_SIZE, 5)]:
        if base <= i < base + size * count:
            return f"{name} {(i - base) // size + 1} byte {(i - base) % size}"
    return {7: "preset number"}.get(i, "name" if 8 <= i < 16 else "header/other")


a, b = (open(p, "rb").read() for p in sys.argv[1:3])
print(f"{sys.argv[1]}: {len(a)} bytes   {sys.argv[2]}: {len(b)} bytes")
diff = [i for i in range(min(len(a), len(b))) if a[i] != b[i]]
for i in diff:
    print(f"0x{i:03X}  {a[i]:02X} -> {b[i]:02X}   {where(i)}")
print(f"{len(diff)} bytes differ")
