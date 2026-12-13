"""MPK Reborn welcome screen of the editor.

A drawn MPK249 display (4 x 20 characters, 5 x 8 dots each) and the 16 pads play the same
animation as the MPK Reborn Remote Script on the keyboard: flames rise on the display, a scanner
leaves the big MPK logo, REBORN types itself while one fire blaze rises and dies on the pads, the
version slides in, the logo holds a moment and crumbles away.

Pure drawing: nothing is sent to the keyboard. A click or a key skips it.
"""
import math
import random
try:
    import tkinter as tk
except ImportError:          # the drawing logic stays testable without Tk
    tk = None

FPS = 10
SECONDS = 4.5          # length of the timeline below
HOLD_AT = 3.6          # the finished logo stays still here for HOLD seconds, to read it
HOLD = 2.0

SPACE, BLOCK = 32, 16

# The 7 custom characters (codes 8-14), 5 x 8 dots, bit 4 = left dot.
FLAME_GLYPHS = [tuple(0x1F if y >= 7 - k else 0 for y in range(8)) for k in range(7)]
LOGO_GLYPHS = [
    tuple(sum(1 << (4 - x) for x in range(5) if x < round(5 * (8 - y) / 8.0)) for y in range(8)),      # 8 upper left
    tuple(sum(1 << (4 - x) for x in range(5) if 4 - x < round(5 * (8 - y) / 8.0)) for y in range(8)),  # 9 upper right
    tuple(sum(1 << (4 - x) for x in range(5) if x < round(5 * (y + 1) / 8.0)) for y in range(8)),      # 10 lower left
    tuple(sum(1 << (4 - x) for x in range(5) if 4 - x < round(5 * (y + 1) / 8.0)) for y in range(8)),  # 11 lower right
    (0x1F, 0x1F, 0x1F, 0x1F, 0, 0, 0, 0),                                                            # 12 top half
    (0, 0, 0, 0, 0x1F, 0x1F, 0x1F, 0x1F),                                                            # 13 bottom half
    (0x00, 0x04, 0x04, 0x1F, 0x04, 0x04, 0x00, 0x00),                                                # 14 star
]
# Big MPK, 12 x 3 cells: # full block, ^ top half, _ bottom half,
#   l = upper left half (8), r = upper right (9), L = lower left (10), R = lower right (11)
ART = ('#LR# #^L #Rl',
       '#rl# #_l ## ',
       '#  # #   #rL')
ART_CODES = {'#': BLOCK, 'l': 8, 'r': 9, 'L': 10, 'R': 11, '^': 12, '_': 13, ' ': SPACE}

# 5 x 8 dot font (character LCD style) for the few letters the screen writes; rows top to bottom.
FONT = {
    ' ': '00000 00000 00000 00000 00000 00000 00000 00000',
    '|': '00100 00100 00100 00100 00100 00100 00100 00000',
    '.': '00000 00000 00000 00000 00000 01100 01100 00000',
    '-': '00000 00000 00000 11111 00000 00000 00000 00000',
    '0': '01110 10001 10011 10101 11001 10001 01110 00000',
    '1': '00100 01100 00100 00100 00100 00100 01110 00000',
    '2': '01110 10001 00001 00010 00100 01000 11111 00000',
    '3': '11111 00010 00100 00010 00001 10001 01110 00000',
    '4': '00010 00110 01010 10010 11111 00010 00010 00000',
    '5': '11111 10000 11110 00001 00001 10001 01110 00000',
    '6': '00110 01000 10000 11110 10001 10001 01110 00000',
    '7': '11111 00001 00010 00100 01000 01000 01000 00000',
    '8': '01110 10001 10001 01110 10001 10001 01110 00000',
    '9': '01110 10001 10001 01111 00001 00010 01100 00000',
    'B': '11110 10001 10001 11110 10001 10001 11110 00000',
    'E': '11111 10000 10000 11110 10000 10000 11111 00000',
    'N': '10001 10001 11001 10101 10011 10001 10001 00000',
    'O': '01110 10001 10001 10001 10001 10001 01110 00000',
    'R': '11110 10001 10001 11110 10100 10010 10001 00000',
    'a': '00000 00000 01110 00001 01111 10001 01111 00000',
    'd': '00001 00001 01101 10011 10001 10001 01111 00000',
    'e': '00000 00000 01110 10001 11111 10000 01110 00000',
    'i': '00100 00000 01100 00100 00100 00100 01110 00000',
    'o': '00000 00000 01110 10001 10001 10001 01110 00000',
    'r': '00000 00000 10110 11001 10000 10000 10000 00000',
    't': '01000 01000 11100 01000 01000 01001 00110 00000',
    'v': '00000 00000 10001 10001 10001 01010 00100 00000',
}


def _font_rows(ch):
    pattern = FONT.get(ch, FONT[' '])
    return tuple(int(row, 2) for row in pattern.split())


def cell_rows(code, glyphs):
    """The 8 rows (5 bits each) of one display cell."""
    if code == BLOCK:
        return (0x1F,) * 8
    if 8 <= code <= 14:
        return glyphs[code - 8] if glyphs else (0,) * 8
    return _font_rows(chr(code))


def _text(text):
    return [ord(c) if c in FONT else SPACE for c in text]


def _flames(heights):
    cells = []
    for r in range(4):
        floor = (3 - r) * 8
        for x in range(20):
            level = max(0, min(8, heights[x] - floor))
            cells.append(SPACE if level == 0 else BLOCK if level == 8 else 8 + level - 1)
    return cells


def frame(t, version):
    """(80 cell codes, the 7 custom characters) of the display at time t (seconds of the timeline)."""
    logo = [[SPACE] * 20 for _ in range(4)]
    for r, row in enumerate(ART):
        for c, ch in enumerate(row):
            logo[r][c] = ART_CODES[ch]
    if t < 1.0:
        heights = []
        for x in range(20):
            base = 3.5 + 44.0 * t / 0.9
            wave = 3 * math.sin(x * 0.7 + t * 6) + 2 * math.sin(x * 1.9 - t * 4)
            heights.append(max(1, int(base + wave)))
        return _flames(heights), FLAME_GLYPHS
    if t < 1.6:
        x = int((t - 1.0) / 0.6 * 21)
        rows = []
        for r in range(4):
            row = logo[r][:x] + [SPACE] * (20 - x)
            rows += [row[c] if c < x else (BLOCK if c > x else ord('|')) for c in range(20)]
        return rows, LOGO_GLYPHS
    art = [row[:] for row in logo]
    word = 'REBORN'
    typed = max(0, min(len(word), int((t - 1.6) / 0.11)))
    for i in range(typed):
        art[1][13 + i] = ord(word[i])
    if typed < len(word) and int(t * 6) % 2 == 0:
        art[1][13 + typed] = BLOCK                     # the blinking cursor
    if t >= 2.3:
        for i in range(min(6, int((t - 2.3) / 0.06) + 1)):
            art[2][13 + i] = 12                        # the underline draws itself
        line = ('Editor v%s' % version)[:20].rjust(20)
        shift = max(0, 20 - int((t - 2.5) / 0.4 * 20)) if t >= 2.5 else 20
        art[3] = [SPACE] * shift + _text(line)[:20 - shift]
    if 2.6 <= t < 3.7:
        spots = ((0, 13), (0, 18), (0, 15), (2, 19), (0, 16), (2, 12))
        r, c = spots[int(t * 8) % len(spots)]
        if art[r][c] == SPACE:
            art[r][c] = 14                             # a star hops around REBORN
    if 2.95 <= t < 3.1:
        inverse = {BLOCK: SPACE, SPACE: BLOCK}         # the flash: big letters in negative
        for r in range(3):
            art[r][:12] = [inverse.get(c, c) for c in art[r][:12]]
    cells = sum(art, [])
    if t >= 3.7:
        order = list(range(80))
        random.Random(249).shuffle(order)
        order.sort(key=lambda i: -(i // 20) + random.Random(i).random() * 2.5)
        for i in order[:int((t - 3.7) / 0.7 * 80)]:
            cells[i] = SPACE                           # the logo crumbles, bottom first
    return cells, LOGO_GLYPHS


# --- the pads: one fire blaze while REBORN appears ---
FIRE_ROWS = 12
FIRE_GRADIENT = ((0.00, (0, 0, 0)), (0.12, (1, 0, 0)), (0.25, (3, 0, 0)), (0.40, (6, 0, 0)),
                 (0.55, (8, 1, 0)), (0.70, (8, 3, 0)), (0.82, (8, 5, 0)), (0.92, (8, 7, 1)),
                 (1.00, (8, 8, 3)))


def fire_colour(heat):
    heat = max(0.0, min(1.0, heat))
    for (h0, c0), (h1, c1) in zip(FIRE_GRADIENT, FIRE_GRADIENT[1:]):
        if heat <= h1:
            f = (heat - h0) / (h1 - h0)
            return tuple(int(round(a + (b - a) * f)) for a, b in zip(c0, c1))
    return FIRE_GRADIENT[-1][1]


class Fire:
    """Heat field 4 columns x 12 rows (3 per pad row, row 0 = bottom) fed by random gusts."""

    def __init__(self, seed=None):
        self.rnd = random.Random(seed)
        self.field = [[0.0] * 4 for _ in range(FIRE_ROWS)]
        self.gust = [0.8] * 4
        self.tall = [1.0] * 4

    def step(self, height):
        rnd = self.rnd.random
        for x in range(4):
            g = self.gust[x] + (rnd() - 0.5) * 0.35
            if rnd() < 0.08:
                g += 0.5
            self.gust[x] = max(0.35, min(1.25, g))
            self.tall[x] = max(0.5, min(1.8, self.tall[x] + (rnd() - 0.5) * 0.5))
        new = [[0.0] * 4 for _ in range(FIRE_ROWS)]
        for x in range(4):
            new[0][x] = min(1.0, self.gust[x] * (0.85 + 0.15 * rnd()))
        cool = 1.0 / max(1.5, 3.0 * height)
        for y in range(1, FIRE_ROWS):
            for x in range(4):
                drift = x + (1 if rnd() < 0.25 else -1 if rnd() < 0.33 else 0)
                drift = max(0, min(3, drift))
                below = 0.6 * self.field[y - 1][drift] + 0.4 * new[y - 1][x]
                side = (self.field[y - 1][max(0, x - 1)] + self.field[y - 1][min(3, x + 1)]) * 0.5
                new[y][x] = max(0.0, 0.9 * below + 0.1 * side - cool / self.tall[x] * (0.2 + 1.6 * rnd()))
        self.field = new

    def pads(self):
        """16 (r, g, b) levels 0-8, pad 1 = bottom left."""
        out = []
        for p in range(16):
            row, col = p // 4, p % 4
            band = self.field[3 * row:3 * row + 3]
            heat = max(c[col] for c in band) * 0.55 + sum(c[col] for c in band) / 3.0 * 0.45
            out.append(fire_colour(heat))
        return out


def pad_levels(t, fire):
    """The 16 pad colours at time t: dark, one blaze from 1.6 s to 3 s, dark again."""
    start, peak, end = 1.6, 2.0, 3.0
    if t < start or t >= end:
        return [(0, 0, 0)] * 16
    if t < peak:
        height = 1.0 + 4.5 * (t - start) / (peak - start)
    else:
        height = max(0.0, 5.5 * (1 - (t - peak) / (end - 0.2 - peak)))
    for _ in range(2):
        fire.step(height)
    return fire.pads() if height > 0.3 else [(0, 0, 0)] * 16


def timeline(frame_index):
    """Time of the timeline for a frame number, with the hold on the finished logo."""
    t = frame_index / float(FPS)
    if t >= HOLD_AT:
        t = max(HOLD_AT, t - HOLD)
    return t


# --- the window ---
DOT, GAP = 4, 1                  # one display dot and the space between dots, in pixels
LCD_BG, DOT_OFF, DOT_ON = '#2f55c8', '#3659cf', '#eef2ff'
BODY, PAD_OFF = '#18181b', '#2a2a2e'


def _hex(levels):
    return '#%02x%02x%02x' % tuple(max(0x2a, int(255 * v / 8.0)) for v in levels)


class Splash(tk.Toplevel if tk else object):
    """Borderless window in the middle of the screen; calls on_done() when over or skipped."""

    def __init__(self, master, version, on_done=None):
        super().__init__(master)
        self.version, self.on_done = version, on_done
        self.overrideredirect(True)
        self.configure(bg=BODY)
        cell_w, cell_h = 5 * (DOT + GAP) + 2, 8 * (DOT + GAP) + 3
        lcd_w, lcd_h = 20 * cell_w + 20, 4 * cell_h + 20
        pad, pad_gap = 52, 10
        width = lcd_w + 60
        height = 30 + lcd_h + 30 + 4 * pad + 3 * pad_gap + 30
        self.canvas = tk.Canvas(self, width=width, height=height, bg=BODY, highlightthickness=0)
        self.canvas.pack()
        x0, y0 = 30, 30
        self.canvas.create_rectangle(x0, y0, x0 + lcd_w, y0 + lcd_h, fill=LCD_BG, outline='#1d3a92', width=2)
        self.dots = []                                  # [cell][row][col] -> canvas item
        for cell in range(80):
            r, c = divmod(cell, 20)
            cx, cy = x0 + 10 + c * cell_w, y0 + 10 + r * cell_h
            rows = []
            for y in range(8):
                rows.append([self.canvas.create_rectangle(
                    cx + x * (DOT + GAP), cy + y * (DOT + GAP),
                    cx + x * (DOT + GAP) + DOT - 1, cy + y * (DOT + GAP) + DOT - 1,
                    fill=DOT_OFF, outline='') for x in range(5)])
            self.dots.append(rows)
        self.shown = [None] * 80
        self.pad_items = []
        px0 = (width - (4 * pad + 3 * pad_gap)) // 2
        py0 = y0 + lcd_h + 30
        for p in range(16):
            row, col = divmod(p, 4)
            x, y = px0 + col * (pad + pad_gap), py0 + (3 - row) * (pad + pad_gap)
            self.pad_items.append(self.canvas.create_rectangle(x, y, x + pad, y + pad, fill=PAD_OFF,
                                                               outline='#3a3a40'))
        self.update_idletasks()
        sx = (self.winfo_screenwidth() - width) // 2
        sy = (self.winfo_screenheight() - height) // 2
        self.geometry('%dx%d+%d+%d' % (width, height, sx, sy))
        self.lift()
        try:
            self.attributes('-topmost', True)
        except tk.TclError:
            pass
        self.bind('<Button-1>', lambda e: self.finish())
        self.bind('<Key>', lambda e: self.finish())
        self.focus_force()
        self.fire = Fire()
        self.frame_index = 0
        self.done = False
        self.after(0, self.tick)

    def draw(self, cells, glyphs, pads):
        for i, code in enumerate(cells):
            rows = cell_rows(code, glyphs)
            if rows == self.shown[i]:
                continue
            self.shown[i] = rows
            for y in range(8):
                for x in range(5):
                    on = (rows[y] >> (4 - x)) & 1
                    self.canvas.itemconfigure(self.dots[i][y][x], fill=DOT_ON if on else DOT_OFF)
        for item, levels in zip(self.pad_items, pads):
            self.canvas.itemconfigure(item, fill=_hex(levels) if any(levels) else PAD_OFF)

    def tick(self):
        if self.done:
            return
        t = timeline(self.frame_index)
        if t >= SECONDS:
            self.finish()
            return
        cells, glyphs = frame(t, self.version)
        self.draw(cells, glyphs, pad_levels(t, self.fire))
        self.frame_index += 1
        self.after(1000 // FPS, self.tick)

    def finish(self):
        if self.done:
            return
        self.done = True
        try:
            self.destroy()
        finally:
            if self.on_done:
                self.on_done()
