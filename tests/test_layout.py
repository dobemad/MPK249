import json
import os

import pytest

from mpk2_layout import Layout, fit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_layout_file_is_valid():
    layout = Layout.load_default()
    w, h = layout.image_size
    for group, count in [("knobs", 8), ("faders", 8), ("switches", 8), ("pads", 16),
                         ("pad_banks", 4), ("control_banks", 3), ("daw", 5)]:
        boxes = layout.boxes(group)
        assert len(boxes) == count
        for _, x, y, bw, bh in boxes:
            assert 0 <= x and x + bw <= w and 0 <= y and y + bh <= h, group


def test_layout_matches_image():
    from PIL import Image
    with Image.open(os.path.join(ROOT, "keyboard.jpg")) as im:
        assert tuple(im.size) == Layout.load_default().image_size


def test_pad_order_bottom_left_first():
    boxes = {k: (x, y) for k, x, y, _, _ in Layout.load_default().boxes("pads")}
    assert boxes[0][1] > boxes[12][1]       # pad 1 below pad 13
    assert boxes[0][0] < boxes[3][0]        # pad 1 left of pad 4
    assert boxes[0][0] == boxes[12][0]


def test_no_overlaps_inside_groups():
    layout = Layout.load_default()
    for group in layout.groups:
        boxes = layout.boxes(group)
        for i, (_, x1, y1, w1, h1) in enumerate(boxes):
            for _, x2, y2, w2, h2 in boxes[i + 1:]:
                assert x1 + w1 <= x2 + 0.01 or x2 + w2 <= x1 + 0.01 or y1 + h1 <= y2 + 0.01 or y2 + h2 <= y1 + 0.01, group


@pytest.mark.parametrize("area", [(1058, 635), (529, 400), (2116, 1270), (800, 1200), (1600, 500)])
def test_fit_keeps_proportions_and_centres(area):
    s, ox, oy = fit(1058, 635, *area)
    assert s * 1058 <= area[0] + 1e-6 and s * 635 <= area[1] + 1e-6
    assert ox >= 0 and oy >= 0
    assert abs(ox) < 1e-6 or abs(oy) < 1e-6     # touches two sides


def test_user_layout_roundtrip(tmp_path):
    layout = Layout.load_default()
    layout.move_group("knobs", 5, -3)
    layout.change_spacing("knobs", 1, 1)
    layout.resize_group("pads", 2, 2)
    layout.save_user(str(tmp_path))
    loaded, custom = Layout.load(str(tmp_path))
    assert custom
    assert loaded.groups["knobs"]["x"] == Layout.load_default().groups["knobs"]["x"] + 5
    assert loaded.groups["knobs"]["dy"] == 0            # a row only spreads along its row
    Layout.reset_user(str(tmp_path))
    assert Layout.load(str(tmp_path))[1] is False


def test_broken_user_layout_is_ignored(tmp_path):
    (tmp_path / "layout.json").write_text("{not json")
    assert Layout.load(str(tmp_path))[1] is False
    (tmp_path / "layout.json").write_text(json.dumps({"version": 1, "groups": {"knobs": {}}}))
    assert Layout.load(str(tmp_path))[1] is False


def test_all_boxes_inside_the_visible_area():
    layout = Layout.load_default()
    vx, vy, vw, vh = layout.view
    for group in layout.groups:
        for _, x, y, w, h in layout.boxes(group):
            assert vx <= x and x + w <= vx + vw and vy <= y and y + h <= vy + vh, group
