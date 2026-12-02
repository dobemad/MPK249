#!/usr/bin/env python3
"""Fail if any Mach-O file inside an app bundle needs a newer macOS than allowed.

Usage: check_min_macos.py path/to/App.app [max_version]   (default max: 12.0)

This catches the problem that broke the 1.1.0 dmg on Monterey: it was built
with Homebrew Python on macOS 15, so Python, Tcl/Tk and OpenSSL inside the
bundle required macOS 15.0 and the app could not start on macOS 12.
"""
import os
import struct
import sys

CPU = {0x01000007: 'x86_64', 0x0100000C: 'arm64'}


def ver(v):
    return (v >> 16, (v >> 8) & 0xFF)


def thin_slices(data):
    magic = data[:4]
    if magic == b'\xca\xfe\xba\xbe':  # fat (big endian)
        n = struct.unpack('>I', data[4:8])[0]
        for i in range(n):
            _, _, off, size, _ = struct.unpack('>iiIII', data[8 + 20 * i:28 + 20 * i])
            yield data[off:off + size]
    elif magic == b'\xcf\xfa\xed\xfe':
        yield data


def inspect(data):
    cpu, _, _, ncmds, _ = struct.unpack('<iiiII', data[4:24])
    p = 32
    minos = None
    for _ in range(ncmds):
        cmd, size = struct.unpack('<II', data[p:p + 8])
        if cmd == 0x32:  # LC_BUILD_VERSION
            minos = ver(struct.unpack('<I', data[p + 12:p + 16])[0])
        elif cmd == 0x24:  # LC_VERSION_MIN_MACOSX
            minos = ver(struct.unpack('<I', data[p + 8:p + 12])[0])
        if size == 0:
            break
        p += size
    return CPU.get(cpu, hex(cpu)), minos


def main():
    root = sys.argv[1]
    limit = tuple(int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else '12.0').split('.'))[:2]
    bad, archs, count = [], set(), 0
    for dirpath, _, files in os.walk(root):
        for f in files:
            path = os.path.join(dirpath, f)
            if os.path.islink(path):
                continue
            with open(path, 'rb') as fh:
                if fh.read(4) not in (b'\xca\xfe\xba\xbe', b'\xcf\xfa\xed\xfe'):
                    continue
                fh.seek(0)
                data = fh.read()
            for sl in thin_slices(data):
                if sl[:4] != b'\xcf\xfa\xed\xfe':
                    continue
                count += 1
                arch, minos = inspect(sl)
                archs.add(arch)
                if minos and minos > limit:
                    bad.append((os.path.relpath(path, root), arch, minos))
    print(f'{count} Mach-O slices checked, architectures: {", ".join(sorted(archs))}')
    for path, arch, minos in bad:
        print(f'  TOO NEW: {path} [{arch}] needs macOS {minos[0]}.{minos[1]}')
    if bad:
        print(f'FAIL: {len(bad)} binaries need a macOS newer than {limit[0]}.{limit[1]}')
        sys.exit(1)
    print(f'OK: everything runs on macOS {limit[0]}.{limit[1]} or older')


if __name__ == '__main__':
    main()
