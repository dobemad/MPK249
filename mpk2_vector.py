# File: mpk2_vector.py
"""Vector drawing of the MPK249 (the app shows no photo of the product).

Every shape is given in pixels of the original keyboard picture (the same
coordinates as layout.json), so the GUI draws it with the same single scale
factor as the boxes. Knobs, faders, switches, pads and banks are drawn around
the layout groups, so they move together with the boxes when they are aligned.

No tkinter here: this module is unit-tested on its own.

Shapes are tuples:
  ("rect",  x1, y1, x2, y2, fill, outline, width)
  ("round", x1, y1, x2, y2, radius, fill, outline, width)
  ("oval",  x1, y1, x2, y2, fill, outline, width)
  ("poly",  [x1, y1, x2, y2, ...], fill, outline, width)
  ("line",  [x1, y1, x2, y2, ...], colour, width)
  ("text",  x, y, text, size, colour, anchor, bold)
"""

import math

BODY = "#161616"
BODY_EDGE = "#3c3c3c"
PANEL = "#202020"
PANEL_EDGE = "#333333"
LABEL = "#9a9a9a"
KEY_LABEL = "#e0e0e0"         # white print next to the knobs, faders and switches
ACCENT = "#c41e24"            # the red print of the real keyboard
BUTTON = "#7d7d7d"
ARP_DIVISIONS = ("1/4", "1/4T", "1/8", "1/8T", "1/16", "1/16T", "1/32", "1/32T")   # red band under S1-S8
BUTTON_LIT = "#f2b51c"        # amber button LEDs
SLOT = "#0b0b0b"
WHITE_KEY = "#f4f4f2"
WHITE_EDGE = "#9c9c9c"
BLACK_KEY = "#101010"
LCD = "#1f3fc4"
LCD_EDGE = "#0c1a5c"
LCD_TEXT = "#e8eeff"

# Fixed parts of the panel (not editable, so not in layout.json).
BODY_BOX = (36, 128, 1024, 534)
KEYBED = (66, 352, 996, 530)
WHITE_KEYS = 29                  # 49 keys, C to C
BLACK_IN_OCTAVE = (1, 2, 4, 5, 6)  # white keys followed by a black key (C D F G A)
DISPLAY = (482, 162, 595, 221)
ENCODER = (640, 160, 13)         # centre x, y and radius of PUSH TO ENTER


def _bbox(boxes):
    xs = [b[1] for b in boxes] + [b[1] + b[3] for b in boxes]
    ys = [b[2] for b in boxes] + [b[2] + b[4] for b in boxes]
    return min(xs), min(ys), max(xs), max(ys)


def _button(out, cx, cy, label=None, lit=False, w=18, h=11, colour=None, label_above=True, size=5.5):
    out.append(("round", cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, 2,
                colour or (BUTTON_LIT if lit else BUTTON), "#000000", 1))
    if label:
        ly = cy - h / 2 - 5 if label_above else cy + h / 2 + 6
        out.append(("text", cx, ly, label, size, LABEL, "center", False))


def keybed(out):
    x1, y1, x2, y2 = KEYBED
    out.append(("rect", x1 - 2, y1 - 2, x2 + 2, y2 + 2, "#000000", "", 0))
    kw = (x2 - x1) / WHITE_KEYS
    for i in range(WHITE_KEYS):
        out.append(("round", x1 + i * kw + 0.6, y1, x1 + (i + 1) * kw - 0.6, y2, 3, WHITE_KEY, WHITE_EDGE, 1))
    bw, bh = kw * 0.58, (y2 - y1) * 0.62
    for i in range(WHITE_KEYS - 1):
        if i % 7 in [n - 1 for n in BLACK_IN_OCTAVE]:
            cx = x1 + (i + 1) * kw
            out.append(("round", cx - bw / 2, y1, cx + bw / 2, y1 + bh, 2, BLACK_KEY, "#000000", 1))
            out.append(("rect", cx - bw / 2 + 2, y1 + bh - 7, cx + bw / 2 - 2, y1 + bh - 3, "#2a2a2a", "", 0))


def left_section(out, layout):
    # Pitch bend and modulation wheels.
    for x in (82, 131):
        out.append(("round", x - 4, 200, x + 28, 304, 8, SLOT, PANEL_EDGE, 1))
        out.append(("round", x + 1, 208, x + 23, 296, 9, "#2b2b2b", "#454545", 1))
        out.append(("line", [x + 3, 252, x + 21, 252], "#4c4c4c", 2))
    # Model name only, in a plain font: no maker's logo or lettering.
    out.append(("text", 80, 328, "MPK249", 19, "#e6e6e6", "w", True))

    # DAW control: a square pad behind the five buttons.
    bx1, by1, bx2, by2 = _bbox(layout.boxes("daw"))
    cx, cy = (bx1 + bx2) / 2, (by1 + by2) / 2
    r = max(bx2 - bx1, by2 - by1) / 2 + 5
    out.append(("round", cx - r, cy - r, cx + r, cy + r, 6, PANEL, PANEL_EDGE, 1))
    out.append(("text", cx, cy - r - 6, "DAW CONTROL", 5.5, LABEL, "center", False))

    for cx, cy, label in ((192, 268, "TAP TEMPO"), (228, 268, "NOTE REPEAT"),
                          (192, 302, "ARPEGGIATOR"), (228, 302, "LATCH")):
        _button(out, cx, cy, label, lit=True, w=17, h=12)


def pad_section(out, layout):
    # Pad bank column with FULL LEVEL and 16 LEVEL above it.
    banks = layout.boxes("pad_banks")
    g = layout.groups["pad_banks"]
    cx = g["x"] + g["w"] / 2
    step = g.get("dy", 30) or 30
    for i, label in enumerate(("FULL LEVEL", "16 LEVEL")):
        y = g["y"] + g["h"] / 2 - (2 - i) * step
        _button(out, cx, y, label, lit=True, w=g["w"], h=g["h"] * 0.7, size=5)
    for i, (_, x, y, w, h) in enumerate(banks):
        out.append(("text", x + w / 2, y - 5, "BANK " + "ABCD"[i], 5, LABEL, "center", False))
    bx1, by1, bx2, by2 = _bbox(banks)
    out.append(("round", bx1 - 6, by1 - 2 * step - 4, bx2 + 6, by2 + 6, 4, "", PANEL_EDGE, 1))

    # Pads: a frame around the 4 x 4 grid, a dark well and the pad number under each box.
    pads = layout.boxes("pads")
    x1, y1, x2, y2 = _bbox(pads)
    out.append(("round", x1 - 9, y1 - 9, x2 + 9, y2 + 9, 6, "#0f0f0f", "#5a5a5a", 1))
    for i, x, y, w, h in pads:
        out.append(("round", x - 2, y - 2, x + w + 2, y + h + 2, 4, "#050505", "", 0))


def centre_section(out, layout):
    # Display and the controls around it.
    x1, y1, x2, y2 = DISPLAY
    out.append(("round", x1 - 4, y1 - 4, x2 + 4, y2 + 4, 4, "#050505", "", 0))
    out.append(("rect", x1, y1, x2, y2, LCD, LCD_EDGE, 2))
    ex, ey, er = ENCODER
    out.append(("text", ex, ey - er - 7, "PUSH TO ENTER", 5, LABEL, "center", False))
    out.append(("oval", ex - er, ey - er, ex + er, ey + er, "#1a1a1a", "#5a5a5a", 2))
    out.append(("oval", ex - er + 4, ey - er + 4, ex + er - 4, ey + er - 4, "#262626", "", 0))
    # Cursor buttons (left, up, down, right) under the encoder.
    out.append(("round", 618, 183, 662, 217, 5, PANEL, PANEL_EDGE, 1))
    for cx, cy, w, h in ((628, 200, 10, 20), (640, 190, 16, 9), (640, 210, 16, 9), (652, 200, 10, 20)):
        out.append(("round", cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, 2, BUTTON, "#000000", 1))

    for i, label in enumerate(("PRESET", "EDIT", "GLOBAL", "PROG CHG", "PREVIEW", "LOOP")):
        _button(out, 487 + i * 30.6, 244, label, lit=(i == 0), w=18, h=10)
    for i, label in enumerate(("◀◀", "▶▶", "STOP", "PLAY")):
        _button(out, 490 + i * 37, 279, None, w=22, h=15, colour="#c9c9c9")
        out.append(("text", 490 + i * 37, 266, label, 5.5, LABEL, "center", False))
    _button(out, 638, 279, None, w=20, h=16, colour=ACCENT)
    out.append(("text", 638, 266, "REC", 5.5, LABEL, "center", False))

    # Octave buttons next to the control banks.
    g = layout.groups["control_banks"]
    cy = g["y"] + g["h"] / 2
    for i, label in enumerate(("DOWN", "UP")):
        _button(out, 487 + i * 30, cy, label, lit=(i == 1), w=g["w"], h=g["h"] * 0.8)
    out.append(("text", 502, cy + g["h"] / 2 + 6, "OCTAVE", 5, LABEL, "center", False))
    for i, (_, x, y, w, h) in enumerate(layout.boxes("control_banks")):
        out.append(("text", x + w / 2, y - 5, "ABC"[i], 5, LABEL, "center", False))
    bx1, _, bx2, _ = _bbox(layout.boxes("control_banks"))
    out.append(("text", (bx1 + bx2) / 2, cy + g["h"] / 2 + 6, "CONTROL BANK", 5, LABEL, "center", False))


def mixer_section(out, layout):
    knobs, faders, switches = layout.boxes("knobs"), layout.boxes("faders"), layout.boxes("switches")
    fx1, fy1, fx2, fy2 = _bbox(faders)
    sx1, sy1, sx2, sy2 = _bbox(switches)
    kx1, ky1, kx2, ky2 = _bbox(knobs)
    left = min(fx1, sx1, kx1) - 12
    right = max(fx2, sx2, kx2) + 12
    # Frame around the knob row, thin red lines between the columns (from under the knobs
    # down to the switches), like the printed panel.
    out.append(("round", left, ky1 - 8, right, ky2 + 8, 5, "", PANEL_EDGE, 1))
    for (_, ax, *_), (_, bx, *_ ) in zip(faders, faders[1:]):
        mid = (ax + bx) / 2 + faders[0][3] / 2
        out.append(("line", [mid, ky2 + 14, mid, sy2 + 8], "#5a1416", 1))
    # Red band under the switches: the arpeggiator's time division of each switch
    # (with TIME DIV held, S1-S8 pick it on the fly), as printed on the real panel.
    out.append(("round", left, sy2 + 13, right, sy2 + 22, 3, ACCENT, "", 0))

    for i, x, y, w, h in knobs:
        cx, cy, r = x + w / 2, y + h / 2, max(w, h) / 2
        # Knurled black knob: outer ring with grip lines, white pointer at the top.
        out.append(("oval", cx - r - 5, cy - r - 5, cx + r + 5, cy + r + 5, "#050505", "#3a3a3a", 1))
        for t in range(24):
            a = t * math.pi * 2 / 24
            ca, sa = math.cos(a), math.sin(a)
            out.append(("line", [cx + ca * (r + 1.5), cy + sa * (r + 1.5), cx + ca * (r + 4.5), cy + sa * (r + 4.5)], "#262626", 1))
        out.append(("line", [cx, cy - r - 5, cx, cy - r + 1], "#f0f0f0", 2))
        out.append(("text", cx, cy + r + 12, f"K{i + 1}", 6.5, KEY_LABEL, "center", True))
    for i, x, y, w, h in faders:
        cx = x + w / 2
        out.append(("rect", cx - 1.5, y + 2, cx + 1.5, y + h - 2, SLOT, "#3a3a3a", 1))
        for t in range(9):                         # scale ticks on both sides, longer in the middle
            ty = y + 4 + t * (h - 8) / 8
            ln = 7 if t == 4 else 5
            out.append(("line", [x - 2 - ln, ty, x - 2, ty], "#d0d0d0", 1))
            out.append(("line", [x + w + 2, ty, x + w + 2 + ln, ty], "#d0d0d0", 1))
        out.append(("text", cx, y + h + 9, f"F{i + 1}", 6.5, KEY_LABEL, "center", True))
    for i, x, y, w, h in switches:
        out.append(("round", x - 2, y - 2, x + w + 2, y + h + 2, 3, "#9a9a9a", "#000000", 1))
        out.append(("text", x + w / 2, y + h + 7, f"S{i + 1}", 6, KEY_LABEL, "center", True))
        out.append(("text", x + w / 2, y + h + 17.5, ARP_DIVISIONS[i], 6, "#ffffff", "center", True))


def shapes(layout):
    """All the shapes of the keyboard drawing, back to front, in image pixels."""
    out = []
    x1, y1, x2, y2 = BODY_BOX
    out.append(("round", x1, y1, x2, y2, 16, BODY, BODY_EDGE, 2))
    out.append(("line", [x1 + 10, y1 + 3, x2 - 10, y1 + 3], "#2c2c2c", 1))     # top bevel
    keybed(out)
    left_section(out, layout)
    pad_section(out, layout)
    centre_section(out, layout)
    mixer_section(out, layout)
    return out


def display_lines(name, number):
    """The two lines shown on the drawn display for the loaded preset."""
    if not name and not number:
        return "MPK249", "No preset"
    return f"Preset {number}" if number else "Preset", (name or "")[:12]


def rounded_points(x1, y1, x2, y2, r):
    """Polygon points of a rounded rectangle (draw with smooth=True)."""
    r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
            x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
