#!/usr/bin/env python3
"""Development helper: assembles the --fine routines of mpk249_fw_patch.py (needs keystone-engine).
FRAMES frames per LED cycle (FRAMES + 1 levels). Prints FINE_CODE / FINE_SYMS for the patcher."""
import struct
from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB
ks = Ks(KS_ARCH_ARM, KS_MODE_THUMB)

FRAMES = 32
BUF = 0x20008200            # FRAMES x 11 bytes in free RAM (the palette in RAM ends at 0x20008155)
FLAGS = 0x20000BF0          # +2 = "LEDs changed", +3 = frame counter
LEVELS = 0x20001A30         # 86 bytes, level of each LED


def patterns(n):
    """Level k = k frames on out of n, spread evenly (bit set = on)."""
    out = []
    for k in range(n + 1):
        p = 0
        for f in range(n):
            if (f + 1) * k // n != f * k // n:
                p |= 1 << f
        out.append(p)
    return out


def build(base):
    n = FRAMES
    words = "\n".join(" .word 0x%08x" % p for p in patterns(n))
    src = f"""
pat:
{words}
fine:
 push {{r4, r5, r6, r7, lr}}
 mov r5, r1
 bl 0x800d338
 subs r4, r0, #0
 blt fine_out
 bl 0x800d566
 cmp r0, r4
 ble fine_out
 cmp r5, #{n}
 bls fine_lvl
 movs r5, #{n}
fine_lvl:
 ldr r0, patp
 ldr.w r0, [r0, r5, lsl #2]
 and r3, r4, #{n - 1}
 ror.w r6, r0, r3
 ldr r0, bufp
 add.w r0, r0, r4, lsr #3
 and r3, r4, #7
 movs r2, #1
 lsl.w r2, r2, r3
 movs r1, #0
fine_loop:
 ldrb r3, [r0]
 lsr.w r7, r6, r1
 tst.w r7, #1
 beq fine_off
 bics r3, r2
 b fine_st
fine_off:
 orrs r3, r2
fine_st:
 strb r3, [r0], #11
 adds r1, #1
 cmp r1, #{n}
 blo fine_loop
 ldr r0, flagp
 movs r1, #1
 strb r1, [r0, #2]
fine_out:
 pop {{r4, r5, r6, r7, pc}}
shim:
 cmp r0, #32
 blo shim_x
 cmp r0, #80
 blo shim_go
shim_x:
 lsls r1, r1, #2
 cmp r1, #{n}
 bls shim_go
 movs r1, #{n}
shim_go:
 b fine
win:
 push {{r4, r5, r6, r7, lr}}
 mov r5, r1
 mov r6, r2
 bl 0x800d338
 subs r4, r0, #0
 blt win_out
 bl 0x800d566
 cmp r0, r4
 ble win_out
 adds r7, r5, r6
 cmp r7, #8
 bhi win_flag
 lsls r5, r5, #2
 lsls r6, r6, #2
 adds r7, r5, r6
 ldr r0, bufp
 add.w r0, r0, r4, lsr #3
 and r3, r4, #7
 movs r2, #1
 lsl.w r2, r2, r3
 movs r1, #0
win_loop:
 ldrb r3, [r0]
 cmp r1, r6
 blo win_offb
 cmp r1, r7
 bhs win_offb
 bics r3, r2
 b win_st
win_offb:
 orrs r3, r2
win_st:
 strb r3, [r0], #11
 adds r1, #1
 cmp r1, #{n}
 blo win_loop
win_flag:
 ldr r0, flagp
 movs r1, #1
 strb r1, [r0, #2]
win_out:
 pop {{r4, r5, r6, r7, pc}}
frame:
 ldr r1, flagp
 ldrb r0, [r1, #3]
 adds r0, #1
 and r0, r0, #{n - 1}
 strb r0, [r1, #3]
 movs r2, #11
 ldr r1, bufp
 mla r0, r0, r2, r1
 bx lr
clear:
 push {{r4, lr}}
 movs r2, #0xff
 mov.w r1, #{11 * n}
 ldr r0, bufp
 bl 0x8006204
 movs r1, #0x56
 ldr r0, levp
 bl 0x8006212
 ldr r1, flagp
 movs r0, #1
 strb r0, [r1, #2]
 pop {{r4, pc}}
 .align 2
patp: .word pat
bufp: .word {BUF}
flagp: .word {FLAGS}
levp: .word {LEVELS}
symtab: .word pat, fine, shim, win, frame, clear
"""
    enc, _ = ks.asm(src, base)
    code = bytes(enc)
    labels = dict(zip(("pat", "fine", "shim", "win", "frame", "clear"), struct.unpack("<6I", code[-24:])))
    labels = {k: v & ~1 for k, v in labels.items()}
    return code[:-24], labels


if __name__ == "__main__":
    import mpk249_fw_patch as P
    code, labels = build(P.FINE_STUB)
    print('FINE_CODE = "%s"' % code.hex())
    print("FINE_SYMS = %r" % labels)
    print(len(code), "bytes, ends at 0x%08X" % (P.FINE_STUB + len(code)))
