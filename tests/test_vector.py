"""The vector drawing of the keyboard (mpk2_vector), without tkinter."""
from mpk2_layout import Layout
import mpk2_vector as v


def _points(shape):
    kind = shape[0]
    if kind in ("rect", "oval", "round"):
        return [shape[1:3], shape[3:5]]
    if kind in ("poly", "line"):
        flat = shape[1]
        return [flat[i:i + 2] for i in range(0, len(flat), 2)]
    return [shape[1:3]]


def test_shapes_inside_the_view():
    layout = Layout.load_default()
    vx, vy, vw, vh = layout.view
    shapes = v.shapes(layout)
    assert len(shapes) > 100
    for shape in shapes:
        for x, y in _points(shape):
            assert vx <= x <= vx + vw and vy <= y <= vy + vh, shape


def test_49_keys():
    out = []
    v.keybed(out)
    white = [s for s in out if s[0] == "round" and s[6] == v.WHITE_KEY]
    black = [s for s in out if s[0] == "round" and s[6] == v.BLACK_KEY]
    assert (len(white), len(black)) == (29, 20)


def test_drawing_follows_aligned_boxes():
    layout = Layout.load_default()
    before = [s for s in v.shapes(layout) if s[0] == "oval" and s[5] == "#0a0a0a"]   # knob rings
    layout.move_group("knobs", 5, -3)
    after = [s for s in v.shapes(layout) if s[0] == "oval" and s[5] == "#0a0a0a"]
    assert len(before) == len(after) == 8
    for b, a in zip(before, after):
        assert (round(a[1] - b[1], 6), round(a[2] - b[2], 6)) == (5, -3)


def test_display_lines():
    assert v.display_lines("", None) == ("MPK249", "No preset")
    assert v.display_lines("My Synth", 7) == ("Preset 7", "My Synth")


def test_rounded_points_stay_in_the_box():
    pts = v.rounded_points(10, 20, 30, 25, 8)
    xs, ys = pts[0::2], pts[1::2]
    assert min(xs) == 10 and max(xs) == 30 and min(ys) == 20 and max(ys) == 25


def test_labels_between_close_buttons_have_a_width_limit():
    # The GUI shrinks these labels to max_w, so they never run into each other
    # with a wider system font (the Mac one) or at an unlucky window size.
    texts = {s[3]: s for s in v.shapes(Layout.load_default()) if s[0] == "text"}
    assert all(len(s) == 9 for s in texts.values())
    for label in ("TAP TEMPO", "NOTE REPEAT", "ARPEGGIATOR", "LATCH", "PROG CHG", "PREVIEW", "FULL LEVEL"):
        assert texts[label][8], label
    tap, note = texts["TAP TEMPO"], texts["NOTE REPEAT"]
    assert tap[8] / 2 + note[8] / 2 <= note[1] - tap[1]


def test_full_level_label_inside_the_bank_frame():
    layout = Layout.load_default()
    shapes = v.shapes(layout)
    label = next(s for s in shapes if s[0] == "text" and s[3] == "FULL LEVEL")
    g = layout.groups["pad_banks"]
    frame = next(s for s in shapes if s[0] == "round" and s[1] == g["x"] - 6)
    assert frame[2] < label[2] - label[4]      # frame top above the text, not across it


def test_switch_labels_centred_on_the_red_strip():
    shapes = v.shapes(Layout.load_default())
    strip = next(s for s in shapes if s[0] == "rect" and s[5] == v.ACCENT)
    labels = [s for s in shapes if s[0] == "text" and s[3] in {f"S{i}" for i in range(1, 9)}]
    assert len(labels) == 8
    for s in labels:
        assert s[2] == (strip[2] + strip[4]) / 2 and s[6] == "center"
        assert s[4] <= strip[4] - strip[2]          # the text is not taller than the strip
