import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def make_dump(number=5, name=b"TEST    ", model=0x24):
    """A synthetic single-preset dump with the same size and header as a real one (1555 bytes)."""
    data = bytearray(1555)
    data[0:8] = bytes([0xF0, 0x47, 0x00, model, 0x10, 0x0C, 0x0B, number])
    data[8:16] = name
    data[-1] = 0xF7
    return bytes(data)
