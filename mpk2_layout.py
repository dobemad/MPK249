# File: mpk2_layout.py
"""Hotspot layout: where each box sits on the keyboard picture.

All coordinates live in layout.json, in pixels of the original keyboard image.
The GUI multiplies them by a single scale factor, so the boxes stay aligned
with the picture at any window size, on any OS and at any DPI.

No tkinter here: this module is unit-tested on its own.
"""
import copy
import json
import os
import sys

APP_DIR_NAME = "MPK249 Visual Editor"
LAYOUT_FILE = "layout.json"
SETTINGS_FILE = "settings.json"
DAW_ORDER = ["Up", "Left", "Enter", "Right", "Down"]


def resource_path(name):
    """Find a file shipped with the app (PyInstaller bundle, script folder, cwd)."""
    bases = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bases.append(sys._MEIPASS)
    bases.append(os.path.dirname(os.path.abspath(__file__)))
    bases.append(os.path.abspath("."))
    for base in bases:
        path = os.path.join(base, name)
        if os.path.isfile(path):
            return path
    raise FileNotFoundError(name)


def user_config_dir():
    """Per-user folder for settings and a calibrated layout."""
    if sys.platform == "win32":
        root = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        root = os.path.expanduser("~/Library/Application Support")
    else:
        root = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(root, APP_DIR_NAME)


def load_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp, path)


class Layout:
    """Group definitions from layout.json, expanded into individual boxes."""

    def __init__(self, data):
        self.data = copy.deepcopy(data)
        self.image_size = tuple(self.data.get("image_size", (1058, 635)))
        # Part of the picture shown on screen (x, y, w, h): trims the white margins.
        self.view = tuple(self.data.get("view", (0, 0) + self.image_size))

    @property
    def groups(self):
        return self.data["groups"]

    # --- loading / saving -------------------------------------------------
    @classmethod
    def load_default(cls):
        return cls(load_json(resource_path(LAYOUT_FILE)))

    @classmethod
    def load(cls, config_dir=None):
        """User-calibrated layout if there is a valid one, otherwise the bundled one."""
        default = cls.load_default()
        user = load_json(os.path.join(config_dir or user_config_dir(), LAYOUT_FILE))
        if (isinstance(user, dict) and user.get("version") == default.data.get("version")
                and set(user.get("groups", {})) == set(default.groups)):
            return cls(user), True
        return default, False

    def save_user(self, config_dir=None):
        path = os.path.join(config_dir or user_config_dir(), LAYOUT_FILE)
        save_json(path, self.data)
        return path

    @staticmethod
    def reset_user(config_dir=None):
        path = os.path.join(config_dir or user_config_dir(), LAYOUT_FILE)
        if os.path.exists(path):
            os.remove(path)

    # --- geometry -----------------------------------------------------------
    def boxes(self, group_name):
        """List of (key, x, y, w, h) in image pixels for one group.

        key is: index 0..n-1 for knobs/faders/switches/banks, the pad index
        inside the bank (0 = pad 1, bottom left) for pads, the button name for daw.
        """
        g = self.groups[group_name]
        x0, y0, w, h, dx, dy = g["x"], g["y"], g["w"], g["h"], g.get("dx", 0), g.get("dy", 0)
        out = []
        if group_name == "pads":
            rows, cols = g.get("rows", 4), g.get("cols", 4)
            for i in range(rows * cols):
                col, row = i % cols, rows - 1 - i // cols   # pad 1 is bottom left
                out.append((i, x0 + col * dx, y0 + row * dy, w, h))
        elif group_name == "daw":
            for name in DAW_ORDER:
                cx, cy = g["cells"][name]
                out.append((name, x0 + cx * dx, y0 + cy * dy, w, h))
        else:
            for i in range(g["count"]):
                out.append((i, x0 + i * dx, y0 + i * dy, w, h))
        return out

    def move_group(self, group_name, ddx, ddy):
        g = self.groups[group_name]
        g["x"] = round(g["x"] + ddx, 2)
        g["y"] = round(g["y"] + ddy, 2)

    def change_spacing(self, group_name, ddx, ddy):
        """Spread or tighten a group. Single-row groups only change along their axis."""
        g = self.groups[group_name]
        if g.get("dx", 0) or group_name in ("pads", "daw"):
            g["dx"] = round(max(1.0, g.get("dx", 0) + ddx), 2)
        if g.get("dy", 0) or group_name in ("pads", "daw"):
            g["dy"] = round(max(1.0, g.get("dy", 0) + ddy), 2)

    def resize_group(self, group_name, dw, dh):
        g = self.groups[group_name]
        g["w"] = round(max(4.0, g["w"] + dw), 2)
        g["h"] = round(max(4.0, g["h"] + dh), 2)


def fit(image_w, image_h, area_w, area_h):
    """Scale and offset that fit the image in the area, keeping its proportions."""
    scale = max(0.05, min(area_w / image_w, area_h / image_h))
    off_x = (area_w - image_w * scale) / 2
    off_y = (area_h - image_h * scale) / 2
    return scale, off_x, off_y
