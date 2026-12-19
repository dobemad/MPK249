#!/usr/bin/env python3
"""Development helper: assembles the --colours routines of mpk249_fw_patch.py (needs keystone-engine).
Prints COLOURS_CODE / COLOURS_SYMS / COLOURS_PAL, COLOURS_NAMES for the number of colours in BASE_COLOURS."""
import sys
from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB
ks = Ks(KS_ARCH_ARM, KS_MODE_THUMB)
def asm(src, addr):
    enc, _ = ks.asm(src, addr)
    return bytes(enc)
def build(base, n):
    """Code at base; palette and names follow. Returns (code+data bytes, symbols)."""
    def src(pal, names):
        return f"""
maxfn:
 ldr r1, types
 ldr.w r0, [r1, r0, lsl #3]
 cmp r0, #59
 beq max127
 ldr r1, minmax
 add.w r0, r1, r0, lsl #1
 ldrb r0, [r0, #1]
 bx lr
max127:
 movs r0, #127
 bx lr
menumax:
 ldr r1, types
 ldr.w r0, [r1, r0, lsl #3]
 cmp r0, #59
 beq maxmenu
 ldr r1, minmax
 add.w r0, r1, r0, lsl #1
 ldrb r0, [r0, #1]
 bx lr
maxmenu:
 movs r0, #{16 + n}
 bx lr
look:
 cmp r0, #17
 bhs look_hi
 ldr r1, factory
 add.w r0, r0, r0, lsl #1
 add r1, r0
 b look_out
look_hi:
 subs r0, #17
 ldr r1, ram
 ldr r2, [r1]
 ldr r3, sig
 cmp r2, r3
 bne look_flash
 ldrb r2, [r1, #4]
 cmp r0, r2
 bhs look_flash
 add.w r0, r0, r0, lsl #1
 add r1, r0
 adds r1, #8
 b look_out
look_flash:
 cmp r0, #{n}
 bhs look_zero
 ldr r1, palp
 add.w r0, r0, r0, lsl #1
 add r1, r0
look_out:
 ldrb r0, [r1]
 ldrb r2, [r1, #1]
 ldrb r3, [r1, #2]
 orr.w r0, r0, r2, lsl #8
 orr.w r0, r0, r3, lsl #16
 bx lr
look_zero:
 movs r0, #0
 bx lr
sign:
 push {{r1, r2, r3, lr}}
 str r0, [r3]
 adds r3, #8
 ldr r1, palp
 movw r2, #333
 movw r12, #{3 * n}
sign_loop:
 subs r2, #1
 movs r0, #0
 cmp r2, r12
 bhs sign_put
 ldrb r0, [r1, r2]
sign_put:
 strb r0, [r3, r2]
 cmp r2, #0
 bne sign_loop
 pop {{r1, r2, r3}}
 movs r0, #{n}
 strb r0, [r3, #4]
 pop {{pc}}
name:
 sub.w r1, r4, #11
 cmp r1, #10
 bhs name_ret
 sub.w r2, r0, #17
 cmp r2, #{n}
 bhs name_old
 add.w r2, r2, r2, lsl #2
 ldr r3, namesp
 add.w r3, r3, r2, lsl #1
 ldrb r5, [r3, r1]
name_ret:
 bx lr
name_old:
 b.w 0x080328e0
 .align 2
types: .word 0x0801a69c
minmax: .word 0x200007b6
factory: .word 0x080321d3
ram: .word 0x20008000
sig: .word 0x504b504d
palp: .word {pal}
namesp: .word {names}
symtab: .word maxfn, menumax, look, sign, name
"""
    code = asm(src(0, 0), base)
    pal = base + ((len(code) + 3) & ~3)
    names = pal + ((3 * n + 3) & ~3)
    code = asm(src(pal, names), base)
    assert base + len(code) <= pal
    import struct
    labels = dict(zip(("maxfn", "menumax", "look", "sign", "name"), struct.unpack("<5I", code[-20:])))
    return code, pal, names, labels


if __name__ == "__main__":
    import mpk249_fw_patch as P
    code, pal, names, labels = build(P.COLOURS_AT, len(P.BASE_COLOURS))
    print('COLOURS_CODE = "%s"' % code.hex())
    print("COLOURS_SYMS = %r" % labels)
    print("COLOURS_PAL, COLOURS_NAMES = 0x%08X, 0x%08X" % (pal, names))
