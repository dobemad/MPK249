# File: mpk249_gui.py
"""AKAI MPK249 Visual Preset Editor - one app for Windows and macOS.

Run from source:  pip install customtkinter pillow python-rtmidi
                  python mpk249_gui.py
Keep mpk2_preset.py, mpk2_midi.py, mpk2_layout.py, mpk2_vector.py, layout.json
and keyboard.jpg in the same folder.
"""
import faulthandler
import logging
import os
import re
import sys
import traceback
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox

os.environ.setdefault("TK_SILENCE_DEPRECATION", "1")

import customtkinter as ctk
from PIL import Image, ImageTk

try:
    import rtmidi
except ImportError:  # the editor still works on files without MIDI
    rtmidi = None

from mpk2_rammap import live_messages, ram_to_dump, default_template, read_request, read_global_request, parse_read_answer, RAM_SIZE
from mpk2_preset import (MPK2Preset, tail_is_blank, repair_tail, note_map, color_map, channel_map, key1_map_rev,
                         key2_map_rev, daw_names, note_map_rev, settings_for, setting_options, fields_for)
from mpk2_midi import SysexAssembler, find_mpk_ports, is_preset_dump, select_preset_message, MODEL_IDS, port_model
from mpk2_device import (Exchange, GLOBAL_FIELDS, decode_globals, encode_global, firmware_is_old,
                         save_globals_message)
from mpk2_layout import (Layout, fit, resource_path, user_config_dir, load_json, save_json,
                         SETTINGS_FILE)
import mpk2_vector
import mpk2_help

APP_VERSION = "2.0.0"
APP_TITLE = f"AKAI MPK249 Visual Preset Editor {APP_VERSION}"

# Approximate LED colours of the 17 pad colours, used to paint the pads on screen.
PAD_COLOR_HEX = {
    "Off": "#2a2a2a", "Red": "#e0242b", "Orange": "#ff7a1a", "Amber": "#ffaa00",
    "Yellow": "#ffe41a", "Green": "#2ec42e", "Green_Blue": "#00c48c", "Aqua": "#1ad6d6",
    "Light_Blue": "#4aa8ff", "Blue": "#2a4dff", "Purple": "#8a3cff", "Pink": "#ff63c8",
    "Hot_Pink": "#ff1a8c", "Pastel_Purple": "#c7a8ff", "Pastel_Green": "#b0f5b0",
    "Pastel_Pink": "#ffbfdc", "Grey": "#9a9a9a",
}
BOX_FILL, BOX_HOVER, BOX_OUTLINE = "#2f2f2f", "#4a4a4a", "#8a8a8a"
BANK_ACTIVE, BANK_INACTIVE = "#337AB7", "#555555"
CALIB_OUTLINE = "#ffd400"
LOAD_DELAY = 1.5   # seconds the keyboard needs to store a received preset before it can be selected
LEGEND = {"ProgramBank": "PGB", "AFTERTOUCH": "AFT", "INC_DEC1": "ID1", "INC_DEC2": "ID2",
          "Keystroke": "KEY", "ProgBank": "PGB"}


log = logging.getLogger("mpk249")
LOG_FILE = os.path.join(user_config_dir(), "mpk249_editor.log")
HELP = mpk2_help.BUTTONS
_crash_file = None


def setup_logging():
    """Write a log next to the user settings; native crashes (faulthandler) go there too."""
    global _crash_file
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > 512 * 1024:
            os.replace(LOG_FILE, LOG_FILE + ".old")
        handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logging.basicConfig(level=logging.INFO, handlers=[handler])
        _crash_file = open(LOG_FILE, "a", encoding="utf-8")
        faulthandler.enable(file=_crash_file, all_threads=True)
    except OSError:
        pass
    log.info("---- %s start (python %s, %s)", APP_TITLE, sys.version.split()[0], sys.platform)
    try:
        log.info("python-rtmidi %s, API %s", getattr(rtmidi, "__version__", "?"),
                 [rtmidi.get_api_display_name(a) for a in rtmidi.get_compiled_api()])
    except Exception:
        log.info("python-rtmidi not available")
    sys.excepthook = lambda *exc: log.error("Uncaught error:\n%s", "".join(traceback.format_exception(*exc)))


def text_color_for(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return "#000000" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#ffffff"


def modal(window, parent):
    """Make a CTkToplevel modal once it is visible (grab fails on hidden windows)."""
    window.transient(parent)
    def grab():
        try:
            window.lift(); window.focus_force(); window.grab_set()
        except tk.TclError:
            window.after(50, grab)
    window.after(20, grab)


class Tooltip:
    """Short explanation shown when the mouse rests on a widget.

    <Enter>/<Leave> alone are not reliable: CTk widgets are made of several Tk widgets,
    and a modal dialog (grab) or a moved window can swallow the <Leave>. So while a
    tooltip is visible it checks every POLL ms that the pointer is still over its
    widget, in front, and that the window has not moved; otherwise it goes away.
    Not "topmost": it never stays above other windows or other programs."""
    DELAY = 600   # ms before showing
    POLL = 150    # ms between checks while visible

    def __init__(self, widget, text, wrap=380):
        self.widget, self.text, self.wrap = widget, text, wrap
        self.tip = self.job = self.anchor = None
        for seq, fn in (("<Enter>", self._enter), ("<Leave>", self._leave), ("<ButtonPress>", self.hide)):
            widget.bind(seq, fn, add="+")

    def _enter(self, _e=None):
        self._cancel()
        if self.tip is None and self.text:
            self.job = self.widget.after(self.DELAY, self._show)

    def _leave(self, _e=None):
        if not self._pointer_over():
            self.hide()

    def _pointer_over(self):
        """True if the widget (or one of its parts) is the window under the mouse."""
        try:
            x, y = self.widget.winfo_pointerxy()
            under = self.widget.winfo_containing(x, y)
        except (tk.TclError, KeyError):
            return False
        me = str(self.widget)
        return under is not None and (str(under) == me or str(under).startswith(me + "."))

    def _place(self):
        w = self.widget
        return w.winfo_rootx(), w.winfo_rooty(), w.winfo_width(), w.winfo_height()

    def _cancel(self):
        if self.job is not None:
            try: self.widget.after_cancel(self.job)
            except tk.TclError: pass
            self.job = None

    def _show(self):
        self.job = None
        try:
            if not self.widget.winfo_viewable() or not self._pointer_over(): return
            tip = self.tip = tk.Toplevel(self.widget)
            tip.wm_overrideredirect(True)
            tk.Label(tip, text=self.text, justify="left", wraplength=self.wrap, bg="#ffffe1", fg="#111111",
                     relief="solid", borderwidth=1, padx=6, pady=4).pack()
            tip.update_idletasks()
            self.anchor = self._place()
            wx, wy, _ww, wh = self.anchor
            x, y = wx + 8, wy + wh + 4
            sw, sh = tip.winfo_screenwidth(), tip.winfo_screenheight()
            w, h = tip.winfo_reqwidth(), tip.winfo_reqheight()
            if x + w > sw - 4: x = max(4, sw - w - 4)
            if y + h > sh - 4: y = max(4, wy - h - 4)
            tip.wm_geometry(f"+{x}+{y}")
            self.job = self.widget.after(self.POLL, self._watch)
        except tk.TclError:
            self.hide()

    def _watch(self):
        self.job = None
        try:
            ok = (self.tip is not None and self.widget.winfo_exists() and self.widget.winfo_viewable()
                  and self._place() == self.anchor and self._pointer_over())
        except tk.TclError:
            ok = False
        if ok: self.job = self.widget.after(self.POLL, self._watch)
        else: self.hide()

    def hide(self, _e=None):
        self._cancel()
        if self.tip is not None:
            try: self.tip.destroy()
            except tk.TclError: pass
            self.tip = None


def tip(widget, text):
    """Attach a tooltip and return the widget (handy inside .pack() chains)."""
    if text: Tooltip(widget, text)
    return widget


def help_text_widget(parent, **kw):
    """Read-only tk.Text styled for help (light Markdown via render_help). Plain Tk: light to drag on Windows."""
    dark = ctk.get_appearance_mode() == "Dark"
    bg, fg, accent = ("#242424", "#e6e6e6", "#6fb3ff") if dark else ("#f4f4f4", "#1a1a1a", "#1f5fa8")
    base = tkfont.nametofont("TkDefaultFont").actual()
    size = max(11, abs(int(base.get("size", 11))))
    family = base.get("family", "TkDefaultFont")
    text = tk.Text(parent, wrap="word", bg=bg, fg=fg, relief="flat", borderwidth=0, highlightthickness=0,
                   padx=12, pady=8, font=(family, size), cursor="arrow", spacing1=2, spacing3=2, **kw)
    text.tag_configure("h", font=(family, size + 2, "bold"), foreground=accent, spacing1=10, spacing3=3)
    text.tag_configure("b", font=(family, size, "bold"))
    text.tag_configure("li", lmargin1=8, lmargin2=24)
    return text


def render_help(text, body):
    """Light Markdown: '## ' headings, '- ' bullets, **bold**."""
    for line in body.strip().splitlines():
        if line.startswith("## "):
            text.insert("end", line[3:] + "\n", "h"); continue
        tags = ()
        if line.startswith("- "):
            line, tags = "\u2022 " + line[2:], ("li",)
        for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", line)):
            if part: text.insert("end", part, tags + (("b",) if i % 2 else ()))
        text.insert("end", "\n", tags)


def set_help_text(text, body):
    text.configure(state="normal"); text.delete("1.0", "end")
    render_help(text, body)
    text.configure(state="disabled")


class HelpWindow(ctk.CTkToplevel):
    """The Help pages of mpk2_help.PAGES, one tab each. Not modal: it can stay open next to the editor."""

    def __init__(self, parent, page=None):
        super().__init__(parent)
        self.title("Help - MPK249 Visual Preset Editor")
        self.geometry("820x600")
        self.minsize(520, 360)
        self.tabs = ctk.CTkTabview(self); self.tabs.pack(padx=10, pady=(6, 0), fill="both", expand=True)
        for title, body in mpk2_help.PAGES:
            tab = self.tabs.add(title)
            frame = ctk.CTkFrame(tab, fg_color="transparent"); frame.pack(fill="both", expand=True)
            text = help_text_widget(frame)
            bar = ctk.CTkScrollbar(frame, command=text.yview); bar.pack(side="right", fill="y")
            text.configure(yscrollcommand=bar.set); text.pack(side="left", fill="both", expand=True)
            set_help_text(text, body)
        if page: self.tabs.set(page)
        ctk.CTkButton(self, text="Close", command=self.destroy, fg_color="gray", width=100).pack(pady=8)
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(50, self.lift)


# ---------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------
class BankClonerWindow(ctk.CTkToplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("Bank Cloner")
        frame = ctk.CTkFrame(self); frame.pack(padx=20, pady=20, fill="both", expand=True)
        ctk.CTkLabel(frame, text="Control Type:").grid(row=0, column=0, padx=5, pady=10, sticky="w")
        self.type_var = ctk.StringVar(value="Pads")
        ctk.CTkOptionMenu(frame, variable=self.type_var, values=["Pads", "Knobs", "Faders", "Switches"],
                          command=self.update_bank_options).grid(row=0, column=1, padx=5, pady=10, sticky="ew")
        ctk.CTkLabel(frame, text="Source Bank:").grid(row=1, column=0, padx=5, pady=10, sticky="w")
        self.source_bank_var = ctk.StringVar()
        self.source_bank_menu = ctk.CTkOptionMenu(frame, variable=self.source_bank_var, command=self.update_dest_options)
        self.source_bank_menu.grid(row=1, column=1, padx=5, pady=10, sticky="ew")
        ctk.CTkLabel(frame, text="Destination Bank:").grid(row=2, column=0, padx=5, pady=10, sticky="w")
        self.dest_bank_var = ctk.StringVar()
        self.dest_bank_menu = ctk.CTkOptionMenu(frame, variable=self.dest_bank_var)
        self.dest_bank_menu.grid(row=2, column=1, padx=5, pady=10, sticky="ew")
        buttons = ctk.CTkFrame(self); buttons.pack(padx=20, pady=(0, 20), fill="x")
        ctk.CTkButton(buttons, text="Apply Clone", command=self.apply_clone).pack(side="left", expand=True, padx=5)
        ctk.CTkButton(buttons, text="Cancel", command=self.destroy, fg_color="gray").pack(side="right", expand=True, padx=5)
        self.update_bank_options("Pads")
        modal(self, parent)

    def update_bank_options(self, control_type):
        self.banks = ["A", "B", "C", "D"] if control_type == "Pads" else ["A", "B", "C"]
        self.source_bank_menu.configure(values=self.banks)
        self.source_bank_var.set(self.banks[0])
        self.update_dest_options(self.banks[0])

    def update_dest_options(self, selected_source):
        dest = [b for b in self.banks if b != selected_source]
        self.dest_bank_menu.configure(values=dest)
        self.dest_bank_var.set(dest[0] if dest else "")

    def apply_clone(self):
        source, dest = self.source_bank_var.get(), self.dest_bank_var.get()
        if not source or not dest:
            messagebox.showwarning("Warning", "Source and Destination banks must be selected.", parent=self); return
        self.parent.apply_bank_clone(self.type_var.get(), source, dest)
        self.destroy()


class ChannelMapperWindow(ctk.CTkToplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("Bulk MIDI Channel Mapper")
        frame = ctk.CTkFrame(self); frame.pack(padx=20, pady=20, fill="both", expand=True)
        ctk.CTkLabel(frame, text="Control Type:").grid(row=0, column=0, padx=5, pady=10, sticky="w")
        self.type_var = ctk.StringVar(value="Pads")
        ctk.CTkOptionMenu(frame, variable=self.type_var, values=["Pads", "Knobs", "Faders", "Switches"],
                          command=self.update_bank_options).grid(row=0, column=1, padx=5, pady=10, sticky="ew")
        ctk.CTkLabel(frame, text="Target Bank:").grid(row=1, column=0, padx=5, pady=10, sticky="w")
        self.bank_var = ctk.StringVar(value="All")
        self.bank_menu = ctk.CTkOptionMenu(frame, variable=self.bank_var, values=["All", "A", "B", "C", "D"])
        self.bank_menu.grid(row=1, column=1, padx=5, pady=10, sticky="ew")
        ctk.CTkLabel(frame, text="New Channel:").grid(row=2, column=0, padx=5, pady=10, sticky="w")
        self.channel_var = ctk.StringVar(value="Common")
        ctk.CTkOptionMenu(frame, variable=self.channel_var, values=list(channel_map.keys())).grid(
            row=2, column=1, padx=5, pady=10, sticky="ew")
        buttons = ctk.CTkFrame(self); buttons.pack(padx=20, pady=(0, 20), fill="x")
        ctk.CTkButton(buttons, text="Apply", command=self.apply_change).pack(side="left", expand=True, padx=5)
        ctk.CTkButton(buttons, text="Cancel", command=self.destroy, fg_color="gray").pack(side="right", expand=True, padx=5)
        self.update_bank_options("Pads")
        modal(self, parent)

    def update_bank_options(self, control_type):
        banks = ["All", "A", "B", "C", "D"] if control_type == "Pads" else ["All", "A", "B", "C"]
        self.bank_menu.configure(values=banks)
        self.bank_var.set("All")

    def apply_change(self):
        self.parent.apply_bulk_channel(self.type_var.get(), self.bank_var.get(), self.channel_var.get())
        self.destroy()


class PadMapperWindow(ctk.CTkToplevel):
    NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("Set Pad Notes in Bulk")
        frame = ctk.CTkFrame(self); frame.pack(padx=20, pady=20, fill="both", expand=True)
        ctk.CTkLabel(frame, text="Target Pad Bank:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.bank_var = ctk.StringVar(value="A")
        ctk.CTkOptionMenu(frame, variable=self.bank_var, values=["A", "B", "C", "D"]).grid(row=0, column=1, padx=5, pady=5, sticky="ew")
        ctk.CTkLabel(frame, text="Starting Note:").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        note_frame = ctk.CTkFrame(frame, fg_color="transparent"); note_frame.grid(row=1, column=1, padx=0, pady=5, sticky="ew")
        self.start_note_name = ctk.StringVar(value="C")
        self.start_note_octave = ctk.StringVar(value="3")
        ctk.CTkOptionMenu(note_frame, variable=self.start_note_name, values=self.NOTE_NAMES, width=70).pack(side="left", expand=True, fill="x", padx=(0, 5))
        ctk.CTkOptionMenu(note_frame, variable=self.start_note_octave, values=[str(i) for i in range(-1, 10)], width=70).pack(side="left", expand=True, fill="x")
        ctk.CTkLabel(frame, text="Mapping Type:").grid(row=2, column=0, padx=5, pady=5, sticky="w")
        self.map_type_var = ctk.StringVar(value="Chromatic (All Notes)")
        ctk.CTkOptionMenu(frame, variable=self.map_type_var, values=["Chromatic (All Notes)", "Diatonic (White Notes Only)"]).grid(
            row=2, column=1, padx=5, pady=5, sticky="ew")
        buttons = ctk.CTkFrame(self); buttons.pack(padx=20, pady=(0, 20), fill="x")
        ctk.CTkButton(buttons, text="Apply", command=self.apply_mapping).pack(side="left", expand=True, padx=5)
        ctk.CTkButton(buttons, text="Cancel", command=self.destroy, fg_color="gray").pack(side="right", expand=True, padx=5)
        modal(self, parent)

    def apply_mapping(self):
        map_type = "Diatonic" if "Diatonic" in self.map_type_var.get() else "Chromatic"
        self.parent.apply_pad_mapping(self.bank_var.get(), self.start_note_name.get() + self.start_note_octave.get(), map_type)
        self.destroy()


class PresetInfoWindow(ctk.CTkToplevel):
    """Name and number (1-30, as on the keyboard display) in one dialog."""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("Name and memory")
        frame = ctk.CTkFrame(self); frame.pack(padx=20, pady=20, fill="both", expand=True)
        ctk.CTkLabel(frame, text="Name (max 8 characters):").grid(row=0, column=0, padx=5, pady=8, sticky="w")
        self.name_entry = ctk.CTkEntry(frame, width=140)
        self.name_entry.insert(0, parent.preset.get_preset_name())
        self.name_entry.grid(row=0, column=1, padx=5, pady=8, sticky="ew")
        ctk.CTkLabel(frame, text="Memory (1-30):").grid(row=1, column=0, padx=5, pady=8, sticky="w")
        num = parent.preset.get_preset_number()
        self.num_var = ctk.StringVar(value=str(num if 1 <= num <= 30 else 1))
        ctk.CTkOptionMenu(frame, variable=self.num_var, values=[str(i) for i in range(1, 31)], width=140).grid(
            row=1, column=1, padx=5, pady=8, sticky="ew")
        ctk.CTkLabel(frame, text=f"Model: {parent.preset.get_model()}", text_color="gray").grid(
            row=2, column=0, columnspan=2, padx=5, pady=(4, 0), sticky="w")
        buttons = ctk.CTkFrame(self); buttons.pack(padx=20, pady=(0, 20), fill="x")
        ctk.CTkButton(buttons, text="Save", command=self.save).pack(side="left", expand=True, padx=5)
        ctk.CTkButton(buttons, text="Cancel", command=self.destroy, fg_color="gray").pack(side="right", expand=True, padx=5)
        self.name_entry.bind("<Return>", lambda e: self.save())
        modal(self, parent)

    def save(self):
        name = self.name_entry.get()
        if not name.isascii():
            messagebox.showerror("Error", "Use plain letters, numbers and symbols only (ASCII).", parent=self); return
        self.parent.preset.set_preset_name(name)
        self.parent.preset.set_preset_number(int(self.num_var.get()))
        self.parent.update_preset_label()
        self.destroy()


LABEL_ON, LABEL_OFF = ("gray10", "gray90"), ("gray60", "gray40")


def theme_color(pair):
    """The light or dark half of a CTk colour pair, for plain Tk widgets."""
    return pair[1] if isinstance(pair, (tuple, list)) and ctk.get_appearance_mode() == "Dark" else \
        pair[0] if isinstance(pair, (tuple, list)) else pair


def set_field_enabled(label, widgets, on):
    """Grey out a field the keyboard ignores (its value stays as it is in the preset)."""
    for w in widgets:
        w.configure(state="normal" if on else "disabled")
    if label is None:
        return
    if isinstance(label, ctk.CTkLabel):
        label.configure(text_color=LABEL_ON if on else LABEL_OFF)
    else:
        label.configure(fg=theme_color(LABEL_ON if on else LABEL_OFF))


class StepSequencer(tk.Frame):
    """The 16 steps of the arpeggiator pattern as on/off cells (2 rows of 8): only valid
    values can be entered. Steps past the pattern length are dimmed. Same get/set/
    configure(state=...) as an entry, so the Preset Settings code treats it like one."""
    ON, OFF, DIM, OFF_DIM, TEXT = "#1f6aa5", "#4a4a4a", "#2c4a63", "#333333", "#e0e0e0"

    def __init__(self, parent, value, bg, family, on_change=None):
        super().__init__(parent, bg=bg)
        self.steps = [c == "x" for c in (value if isinstance(value, str) and len(value) == 16 else "x" * 16)]
        self.length, self.enabled, self.on_change = 16, True, on_change
        self.cells = []
        for i in range(16):
            c = tk.Label(self, text=str(i + 1), width=2, font=(family, -11), fg=self.TEXT, cursor="hand2")
            c.grid(row=i // 8, column=i % 8, padx=1, pady=1)
            c.bind("<Button-1>", lambda e, i=i: self.toggle(i))
            self.cells.append(c)
        self.paint()

    def toggle(self, i):
        if not self.enabled: return
        self.steps[i] = not self.steps[i]
        self.paint()
        if self.on_change: self.on_change()

    def set_length(self, n):
        self.length = n if isinstance(n, int) and 1 <= n <= 16 else 16
        self.paint()

    def paint(self):
        for i, c in enumerate(self.cells):
            inside = i < self.length
            colour = (self.ON if inside else self.DIM) if self.steps[i] else (self.OFF if inside else self.OFF_DIM)
            c.configure(bg=colour, fg=self.TEXT if self.enabled and inside else "gray55",
                        cursor="hand2" if self.enabled else "")

    def get(self):
        return "".join("x" if on else "-" for on in self.steps)

    def set(self, value):
        self.steps = [c == "x" for c in value]; self.paint()

    def configure(self, cnf=None, **kw):
        if "state" in kw:
            self.enabled = kw.pop("state") != "disabled"; self.paint()
        return super().configure(cnf, **kw) if (cnf or kw) else None

    config = configure


class PresetSettingsWindow(ctk.CTkToplevel):
    """Preset-wide settings: keyboard, wheels, pedals, tempo, note repeat, arpeggiator, split.

    Built light on purpose: plain Tk frames and labels, CTk only for the input fields, and
    only one page mapped at a time. With a CTkTabview and rounded CTk frames the window had
    ~250 canvases to repaint and on Windows it trailed behind the mouse while dragged.
    """
    TABS = [("Keyboard", [["Keyboard"], ["Pitch bend", "Mod wheel"]]),
            ("Pedals", [["Expression pedal"], ["Footswitch 1", "Footswitch 2"]]),
            ("Tempo & Arp", [["Tempo & Note Repeat"], ["Arpeggiator"]]),
            ("Split", [["Keyboard split"]])]

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("Preset Settings")
        self.rows = {}   # key -> (field, label, widget)
        sections = dict(settings_for(parent.preset.sysex_data[3]))
        values = self.values = parent.preset.get_settings()
        # Only pages with something this model uses (no Split page on an MPK249).
        tabs = [(n, [[t for t in col if t in sections] for col in cols]) for n, cols in self.TABS]
        self.TABS = [(n, [c for c in cols if c]) for n, cols in tabs if any(cols)]
        bg = theme_color(self.cget("fg_color"))
        fg = theme_color(LABEL_ON)
        family = ctk.CTkFont().cget("family")
        self.tab_bar = ctk.CTkSegmentedButton(self, values=[n for n, _ in self.TABS], command=self.show_page)
        self.tab_bar.pack(padx=10, pady=(10, 4))
        self.body = tk.Frame(self, bg=bg); self.body.pack(padx=10, pady=0, fill="both", expand=True)
        self.pages = {}
        for tab_name, columns in self.TABS:
            page = self.pages[tab_name] = tk.Frame(self.body, bg=bg)
            for col, titles in enumerate(columns):
                box = tk.Frame(page, bg=bg); box.grid(row=0, column=col, padx=10, pady=4, sticky="n")
                r = 0
                for title in titles:
                    tk.Label(box, text=title, bg=bg, fg=fg, font=(family, -14, "bold")).grid(
                        row=r, column=0, columnspan=2, padx=4, pady=(8, 2), sticky="w"); r += 1
                    for f in sections[title]:
                        text = f["label"] + (" (?)" if f.get("verify") else "") + ":"
                        label = tk.Label(box, text=text, bg=bg, fg=fg, font=(family, -13))
                        label.grid(row=r, column=0, padx=4, pady=3, sticky="w")
                        tip(label, mpk2_help.setting_help(f["key"]))
                        options = setting_options(f)
                        if f["kind"] == "steps":
                            w = StepSequencer(box, values.get(f["key"]), bg, family)
                        elif options:
                            w = ctk.CTkOptionMenu(box, values=options, width=150, command=lambda _v: self.update_states())
                            w.set(str(values.get(f["key"], options[0])))
                        else:
                            w = ctk.CTkEntry(box, width=150)
                            w.insert(0, str(values.get(f["key"], "")))
                        w.grid(row=r, column=1, padx=4, pady=3, sticky="w" if f["kind"] == "steps" else "ew"); r += 1
                        if f["key"] == "arp_length": w.bind("<KeyRelease>", lambda e: self.update_states(), add="+")
                        self.rows[f["key"]] = (f, label, w)
        tk.Label(self, text="(?) = probable position in the preset, not yet confirmed on a keyboard.   "
                            "Pattern steps: click a step to turn it on or off.\nThese settings belong to this preset, not to Global. "
                            "Send > To active preset: they play at once, nothing is stored. Send > To memory: stored in the preset slot.\n"
                            "Rest the mouse on a name to see what it does.",
                 bg=bg, fg="gray50", justify="left", font=(family, -12)).pack(padx=12, pady=(6, 0), anchor="w")
        buttons = tk.Frame(self, bg=bg); buttons.pack(padx=10, pady=10, fill="x")
        ctk.CTkButton(buttons, text="Save", command=self.save).pack(side="left", expand=True, padx=5)
        ctk.CTkButton(buttons, text="Cancel", command=self.destroy, fg_color="gray").pack(side="right", expand=True, padx=5)
        self.update_states()
        self.fix_size()
        self.show_page(self.TABS[0][0])
        self.bind("<Escape>", lambda e: self.destroy())
        modal(self, parent)

    def show_page(self, name):
        """Map only the chosen page: hidden pages cost nothing while the window is moved."""
        self.tab_bar.set(name)
        for n, page in self.pages.items():
            if n != name: page.place_forget()
        self.pages[name].place(x=0, y=0, relwidth=1, relheight=1)
        self.current_page = name

    def fix_size(self):
        """One size for all pages, so the window never resizes itself when the page changes."""
        self.update_idletasks()
        w = max(p.winfo_reqwidth() for p in self.pages.values())
        h = max(p.winfo_reqheight() for p in self.pages.values())
        self.body.configure(width=w, height=h)
        self.body.pack_propagate(False)
        self.update_idletasks()
        scale = ctk.ScalingTracker.get_window_scaling(self) or 1
        W, H = self.winfo_reqwidth(), self.winfo_reqheight()
        self.geometry(f"{round(W / scale)}x{round(H / scale)}")
        self.minsize(round(W / scale), round(H / scale))

    def is_active(self, f):
        return all(self.rows[k][2].get() in allowed for k, allowed in f.get("only", {}).items())

    def update_states(self):
        for f, label, w in self.rows.values():
            set_field_enabled(label, [w], self.is_active(f))
        steps, length = self.rows.get("arp_steps"), self.rows.get("arp_length")
        if steps and length:
            try: steps[2].set_length(int(length[2].get()))
            except ValueError: steps[2].set_length(16)

    def save(self):
        # Only what was changed is written: bytes the editor does not understand stay as they are.
        new = {key: w.get().strip() for key, (f, _l, w) in self.rows.items()
               if self.is_active(f) and w.get().strip() != str(self.values.get(key, ""))}
        try:
            self.parent.preset.set_settings(**new)
        except (ValueError, KeyError) as e:
            messagebox.showerror("Error", f"Invalid value: {e}", parent=self); return
        log.info("Preset settings saved")
        self.parent.show_status("Preset settings changed. Send > To active preset to try them, Send > To memory to store them.", "#3fbf3f")
        self.destroy()


def open_folder(path):
    import subprocess
    if sys.platform == "win32": os.startfile(path)
    elif sys.platform == "darwin": subprocess.Popen(["open", path])
    else: subprocess.Popen(["xdg-open", path])


class DiagnosticsWindow(ctk.CTkToplevel):
    """Everything needed to report a problem, one click away (no hunting in %APPDATA%)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("Diagnostics")
        self.geometry("760x520")
        self.text = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Courier", size=12), wrap="none")
        self.text.pack(padx=10, pady=(10, 6), fill="both", expand=True)
        self.text.insert("1.0", parent.diagnostics_text())
        self.text.configure(state="disabled")
        buttons = ctk.CTkFrame(self); buttons.pack(padx=10, pady=(0, 10), fill="x")
        ctk.CTkButton(buttons, text="Copy all", command=self.copy).pack(side="left", padx=5)
        ctk.CTkButton(buttons, text="Open log folder", command=lambda: open_folder(os.path.dirname(LOG_FILE))).pack(side="left", padx=5)
        self.debug_var = ctk.BooleanVar(value=logging.getLogger().level <= logging.DEBUG)
        ctk.CTkCheckBox(buttons, text="Detailed log (debug)", variable=self.debug_var, command=self.toggle_debug).pack(side="left", padx=12)
        ctk.CTkButton(buttons, text="Close", command=self.destroy, fg_color="gray").pack(side="right", padx=5)
        modal(self, parent)

    def copy(self):
        self.clipboard_clear(); self.clipboard_append(self.parent.diagnostics_text())
        self.parent.show_status("Diagnostics copied: paste them in your message.", "#3fbf3f")

    def toggle_debug(self):
        self.parent.set_debug(self.debug_var.get())


class KeyboardWindow(ctk.CTkToplevel):
    """Asks the keyboard directly. One window per question, opened from the menus:
    Setup > Model and firmware, Setup > Global settings, Get > All 30 memories (backup).
    Each question opens the 4th port's input and output together for the exchange only
    (like Get > Active preset), then closes them."""

    TITLES = {"identity": "Model and firmware", "globals": "Global settings", "backup": "Back up all 30 memories"}

    def __init__(self, parent, section, folder=None):
        super().__init__(parent)
        self.parent = parent
        self.section = section
        self.title(self.TITLES[section])
        self.model_id = 0x24
        self.job = None
        self.global_vars = {}
        self.globals_read = None
        self.identify_button = self.backup_button = self.read_globals_button = None
        self.write_globals_button = self.store_globals_button = None
        if section == "identity":
            f = ctk.CTkFrame(self); f.pack(padx=16, pady=(16, 8), fill="x")
            self.info_label = ctk.CTkLabel(f, text="Asking the keyboard...", justify="left", wraplength=480)
            self.info_label.grid(row=0, column=0, padx=5, pady=4, sticky="w")
            self.identify_button = ctk.CTkButton(f, text="Read again", width=110, command=self.identify)
            self.identify_button.grid(row=0, column=1, padx=5, pady=4, sticky="ne")
            f.grid_columnconfigure(0, weight=1)
        elif section == "backup":
            p = ctk.CTkFrame(self); p.pack(padx=16, pady=(16, 8), fill="x")
            ctk.CTkLabel(p, text="Each memory is saved as preset_01.syx ... preset_30.syx in a new folder.\n"
                                 "Nothing is changed on the keyboard: it sends a copy of every stored preset.",
                         justify="left", text_color="gray70").pack(padx=5, pady=4, anchor="w")
        else:
            g = ctk.CTkFrame(self); g.pack(padx=16, pady=(16, 8), fill="x")
            ctk.CTkLabel(g, text="Settings of the whole keyboard, not of a preset.", text_color="gray70").grid(
                row=0, column=0, columnspan=3, padx=5, sticky="w")
            self.read_globals_button = ctk.CTkButton(g, text="Read again", width=100, command=self.read_globals)
            self.read_globals_button.grid(row=0, column=3, padx=5, pady=4, sticky="e")
            for i, (key, label, _, kind, extra) in enumerate(GLOBAL_FIELDS):
                r, c = 1 + i // 2, (i % 2) * 2
                ctk.CTkLabel(g, text=label + ":").grid(row=r, column=c, padx=5, pady=2, sticky="w")
                var = ctk.StringVar(value="")
                if kind == "choice":
                    w = ctk.CTkOptionMenu(g, variable=var, values=list(extra["options"]), width=130, state="disabled")
                else:
                    w = ctk.CTkEntry(g, textvariable=var, width=60, state="disabled")
                w.grid(row=r, column=c + 1, padx=5, pady=2, sticky="w")
                self.global_vars[key] = (var, w)
            row = 2 + len(GLOBAL_FIELDS) // 2
            gb = ctk.CTkFrame(g, fg_color="transparent"); gb.grid(row=row, column=0, columnspan=4, pady=(8, 2), sticky="ew")
            self.write_globals_button = ctk.CTkButton(gb, text="Apply (until power off)", command=lambda: self.write_globals(False), state="disabled")
            self.write_globals_button.pack(side="left", padx=5)
            self.store_globals_button = ctk.CTkButton(gb, text="Apply and save on keyboard", command=lambda: self.write_globals(True), state="disabled")
            self.store_globals_button.pack(side="left", padx=5)

        self.status = ctk.CTkLabel(self, text="", justify="left", wraplength=520)
        self.status.pack(padx=16, pady=(4, 4), anchor="w")
        ctk.CTkButton(self, text="Close", fg_color="gray", command=self.close).pack(padx=16, pady=(0, 16), anchor="e")
        self.protocol("WM_DELETE_WINDOW", self.close)
        model = port_model(parent.midi_out_name or "")
        self.model_id = {v: k for k, v in MODEL_IDS.items()}.get(model, 0x24)
        modal(self, parent)
        # The window was opened to ask this question: ask it at once.
        if section == "identity": self.after(100, self.identify)
        elif section == "globals": self.after(100, self.read_globals)
        else: self.after(100, lambda: self.backup(folder))

    # --- plumbing ---
    def say(self, text, color="gray80"):
        self.status.configure(text=text, text_color=color)

    def buttons(self, state):
        for b in (self.identify_button, self.read_globals_button):
            if b is not None: b.configure(state=state)
        on = state == "normal" and self.globals_read is not None
        for b in (self.write_globals_button, self.store_globals_button):
            if b is not None: b.configure(state="normal" if on else "disabled")

    def run(self, label, work, done):
        """work(exchange) runs in a thread with both ports open; done(result) back in the GUI."""
        par = self.parent
        if self.job is not None: return
        if par.listen_port is not None or par.sending is not None:
            self.say("Wait for Get / Send to finish first.", "orange"); return
        if not (par.midi_in_name and par.midi_out_name): par.detect_ports()
        if not (par.midi_in_name and par.midi_out_name):
            self.say("MPK keyboard ports not found: connect it or pick them in Setup > MIDI ports.", "orange"); return
        log.info("Keyboard: %s", label)
        self.job = {"done": False, "result": None, "error": None, "progress": ""}
        job, in_name, out_name, closed = self.job, par.midi_in_name, par.midi_out_name, par.input_closed

        def worker():
            try:
                if not closed.wait(5): log.warning("Keyboard: input still closing")
                with Exchange(rtmidi, in_name, out_name, log) as ex:
                    job["result"] = work(ex, job)
            except Exception as e:
                log.exception("Keyboard: %s failed", label); job["error"] = e
            finally:
                job["done"] = True

        self.buttons("disabled"); self.say(label + "...", "#4aa8ff")
        threading.Thread(target=worker, daemon=True).start()
        self.after(50, lambda: self._check(done))

    def _check(self, done):
        job = self.job
        if not job["done"]:
            if job["progress"]: self.say(job["progress"], "#4aa8ff")
            self.after(50, lambda: self._check(done)); return
        self.job = None
        try: self.buttons("normal")
        except tk.TclError: return   # window closed meanwhile
        if job["error"] is not None:
            e = job["error"]
            self.say(f"No answer from the keyboard ({e}). Check Setup > MIDI ports, or switch the "
                     "keyboard off and on." if isinstance(e, TimeoutError) else f"Error: {e}", "orange"); return
        done(job["result"])

    def close(self):
        if self.job is not None:
            self.say("Wait: the keyboard is answering.", "orange"); return
        self.destroy()

    # --- model and firmware ---
    def identify(self):
        self.run("Asking model and firmware", lambda ex, job: ex.identity(), self._identified)

    def _identified(self, info):
        self.model_id = info["model_id"]
        text = f"{info['model']}, firmware {info['version_text']}, serial {info['serial'] or '-'}"
        old = firmware_is_old(info["version"])
        if old:
            text += ("\nFirmware older than 1.02: on Apple Silicon Macs (M1/M2...) the keyboard works only through a "
                     "powered USB hub. Akai's update 1.02 fixes it (akaipro.com, MPK249/MPK261 downloads).")
        self.info_label.configure(text=text, text_color="orange" if old else "gray90")
        self.say("Keyboard identified.", "#3fbf3f")

    # --- presets ---
    def backup(self, folder):
        folder = os.path.join(folder, "MPK_backup_" + time.strftime("%Y%m%d_%H%M%S"))
        model_id = self.model_id

        def work(ex, job):
            os.makedirs(folder, exist_ok=True)
            names = []
            for slot in range(1, 31):
                job["progress"] = f"Backing up memory {slot} of 30..."
                data = ex.preset(slot, model_id)
                with open(os.path.join(folder, f"preset_{slot:02d}.syx"), "wb") as fh: fh.write(data)
                names.append(data[8:16].decode("ascii", "replace").rstrip())
            return names
        self.run("Backing up 30 memories", work, lambda names: self._backed_up(folder, names))

    def _backed_up(self, folder, names):
        log.info("Keyboard: backup in %s", folder)
        self.say(f"30 presets saved in {folder}", "#3fbf3f")
        try: open_folder(folder)
        except Exception: pass

    # --- global settings ---
    def read_globals(self):
        self.run("Reading the global settings", lambda ex, job: ex.globals(self.model_id), self._got_globals)

    def _got_globals(self, block):
        self.globals_read = decode_globals(block)
        for key, value in self.globals_read.items():
            var, w = self.global_vars[key]
            w.configure(state="normal"); var.set(str(value))
        self.buttons("normal")
        self.say("Global settings read. Change them and press Apply.", "#3fbf3f")

    def write_globals(self, store):
        try:
            changes = []
            for key, (var, _) in self.global_vars.items():
                if var.get() != str(self.globals_read[key]):
                    changes.append((key, var.get()) + encode_global(key, var.get()))
        except (ValueError, KeyError) as e:
            self.say(str(e), "orange"); return
        if not changes and not store:
            self.say("Nothing changed.", "gray80"); return
        if store and not messagebox.askyesno("Save global settings", "Save the global settings on the keyboard?\n"
                                             "They stay after power off.", parent=self):
            return
        contrast = int(self.global_vars["contrast"][0].get())
        model_id = self.model_id

        def work(ex, job):
            for key, _, addr, byte in changes:
                ex.write_global(addr, byte, model_id)
            if store:
                ex.send(save_globals_message(contrast, model_id))
                time.sleep(0.3)   # the keyboard writes its flash (about 200 ms) and does not answer
            return changes

        self.run("Writing the global settings", work, lambda _: self.read_globals_after_write(store, len(changes)))

    def read_globals_after_write(self, store, n):
        def after(block):
            self._got_globals(block)
            self.say(f"{n} setting(s) applied" + (" and saved on the keyboard." if store else
                     " (until power off: press 'Apply and save' to keep them)."), "#3fbf3f")
        self.run("Checking the global settings", lambda ex, job: ex.globals(self.model_id), after)


class MidiPortsWindow(ctk.CTkToplevel):
    """Shows what was detected and lets the user pick the ports by hand."""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("MIDI Ports")
        frame = ctk.CTkFrame(self); frame.pack(padx=20, pady=20, fill="both", expand=True)
        ctk.CTkLabel(frame, text="The MPK2 keyboards exchange presets on their 4th port\n"
                                 "(Windows: MIDIIN4 / MIDIOUT4, Mac: Remote).", justify="left").grid(
            row=0, column=0, columnspan=2, padx=5, pady=(0, 10), sticky="w")
        ctk.CTkLabel(frame, text="Input (from keyboard):").grid(row=1, column=0, padx=5, pady=8, sticky="w")
        self.in_var = ctk.StringVar()
        self.in_menu = ctk.CTkOptionMenu(frame, variable=self.in_var, values=["-"], width=280, dynamic_resizing=False)
        self.in_menu.grid(row=1, column=1, padx=5, pady=8, sticky="ew")
        ctk.CTkLabel(frame, text="Output (to keyboard):").grid(row=2, column=0, padx=5, pady=8, sticky="w")
        self.out_var = ctk.StringVar()
        self.out_menu = ctk.CTkOptionMenu(frame, variable=self.out_var, values=["-"], width=280, dynamic_resizing=False)
        self.out_menu.grid(row=2, column=1, padx=5, pady=8, sticky="ew")
        buttons = ctk.CTkFrame(self); buttons.pack(padx=20, pady=(0, 20), fill="x")
        ctk.CTkButton(buttons, text="Auto-detect", command=self.auto).pack(side="left", expand=True, padx=5)
        ctk.CTkButton(buttons, text="Use these ports", command=self.save).pack(side="left", expand=True, padx=5)
        ctk.CTkButton(buttons, text="Cancel", command=self.destroy, fg_color="gray").pack(side="right", expand=True, padx=5)
        self.fill(parent.midi_in_name, parent.midi_out_name)
        modal(self, parent)

    def fill(self, in_name, out_name):
        ins, outs = self.parent.list_ports()
        self.in_menu.configure(values=ins or ["(no input ports)"])
        self.out_menu.configure(values=outs or ["(no output ports)"])
        self.in_var.set(in_name if in_name in ins else (ins[0] if ins else "(no input ports)"))
        self.out_var.set(out_name if out_name in outs else (outs[0] if outs else "(no output ports)"))

    def auto(self):
        ins, outs = self.parent.list_ports()
        in_name, out_name, _ = find_mpk_ports(ins, outs)
        if not (in_name or out_name):
            messagebox.showwarning("MIDI", "No MPK2 keyboard found. Is it connected and switched on?", parent=self)
        self.fill(in_name, out_name)

    def save(self):
        ins, outs = self.parent.list_ports()
        in_name = self.in_var.get() if self.in_var.get() in ins else None
        out_name = self.out_var.get() if self.out_var.get() in outs else None
        self.parent.set_ports(in_name, out_name, manual=True)
        self.destroy()


class ControlEditor(ctk.CTkToplevel):
    NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    FIELDS = {
        "knob": ["type", "channel", "cc", "min", "max", "midi_to_din", "msb", "lsb", "value"],
        "fader": ["type", "channel", "cc", "min", "max", "midi_to_din"],
        "pad": ["type", "channel", "mode", "aftertouch", "note", "program", "msb", "lsb", "off_color", "on_color", "midi_to_din"],
        "switch": ["type", "channel", "mode", "midi_to_din", "cc", "invert", "note", "velocity", "program", "msb", "lsb", "key1", "key2"],
    }
    TYPES = {
        "knob": ["MIDI_CC", "AFTERTOUCH", "INC_DEC1", "INC_DEC2"],
        "fader": ["MIDI_CC", "AFTERTOUCH"],
        "pad": ["Note", "ProgramChange", "ProgramBank"],
        "switch": ["CC", "Note", "ProgChange", "ProgBank", "Keystroke"],
    }

    def __init__(self, parent, control_type, absolute_index, name=""):
        super().__init__(parent)
        self.parent = parent
        self.control_type, self.absolute_index, self.name = control_type, absolute_index, name
        self.kind = "switch" if control_type == "daw" else control_type
        self.title(f"Edit {control_type.capitalize()} {name or absolute_index}")
        self.widgets, self.labels, self.tips = {}, {}, {}
        body = ctk.CTkFrame(self, fg_color="transparent"); body.pack(padx=10, pady=10, fill="both", expand=True)
        frame = ctk.CTkFrame(body); frame.pack(side="left", fill="y")
        self.build_fields(frame, self.FIELDS[self.kind])
        # Help panel: what the selected Type does, which fields count, what changes with another Type.
        # Hidden until asked for ("?" button or F1); the last choice is remembered.
        self.help_box = tk.Frame(body, bg=theme_color(self.cget("fg_color")))
        self.help_text = help_text_widget(self.help_box, width=48, height=max(24, 2 * len(self.FIELDS[self.kind])))
        bar = ctk.CTkScrollbar(self.help_box, command=self.help_text.yview); bar.pack(side="right", fill="y")
        self.help_text.configure(yscrollcommand=bar.set)
        self.help_text.pack(side="left", fill="both", expand=True, padx=(10, 0))
        buttons = ctk.CTkFrame(self); buttons.pack(padx=10, pady=(0, 10), fill="x")
        ctk.CTkButton(buttons, text="Save", command=self.save_changes).pack(side="left", expand=True, padx=5)
        self.help_button = tip(ctk.CTkButton(buttons, text="?", width=32, fg_color="gray30", command=self.toggle_help),
                               HELP["editor_help"])
        self.help_button.pack(side="left", padx=5)
        ctk.CTkButton(buttons, text="Cancel", command=self.destroy, fg_color="gray").pack(side="right", expand=True, padx=5)
        self.show_help(bool(parent.settings.get("editor_help", False)), remember=False)
        self.bind("<F1>", lambda e: self.toggle_help())
        self.populate_data()
        self.update_states()
        self.bind("<Escape>", lambda e: self.destroy())
        modal(self, parent)

    def active_fields(self):
        return fields_for(self.kind, self.widgets["type"].get())

    def toggle_help(self):
        self.show_help(not self.help_visible)

    def show_help(self, on, remember=True):
        self.help_visible = on
        if on: self.help_box.pack(side="left", fill="both", expand=True)
        else: self.help_box.pack_forget()
        self.help_button.configure(fg_color=("#3a7ebf", "#1f538d") if on else "gray30")
        if remember: self.parent.remember("editor_help", on)

    def update_states(self):
        """Enable only the fields the selected Type uses; the others are greyed out and left unchanged."""
        active = self.active_fields()
        type_name = self.widgets["type"].get()
        self.tips["type"].text = mpk2_help.field_help(self.kind, "type", type_name)
        set_help_text(self.help_text, mpk2_help.control_help(self.kind, type_name, active))
        for field, label in self.labels.items():
            ws = [self.widgets["note_name"], self.widgets["note_octave"]] if field == "note" else [self.widgets[field]]
            set_field_enabled(label, ws, field in active)

    def build_fields(self, parent, field_names):
        for i, field in enumerate(field_names):
            label = ctk.CTkLabel(parent, text=f"{mpk2_help.field_label(field)}:")
            label.grid(row=i, column=0, padx=5, pady=4, sticky="w")
            self.labels[field] = label
            self.tips[field] = Tooltip(label, mpk2_help.field_help(self.kind, field))
            if field == "note":
                note_frame = ctk.CTkFrame(parent, fg_color="transparent"); note_frame.grid(row=i, column=1, padx=5, pady=4, sticky="ew")
                self.widgets["note_name"] = ctk.CTkOptionMenu(note_frame, values=self.NOTE_NAMES, width=70)
                self.widgets["note_name"].pack(side="left", expand=True, fill="x", padx=(0, 5))
                self.widgets["note_octave"] = ctk.CTkOptionMenu(note_frame, values=[str(o) for o in range(-1, 10)], width=70)
                self.widgets["note_octave"].pack(side="left", expand=True, fill="x")
                continue
            if field == "type": widget = ctk.CTkOptionMenu(parent, values=self.TYPES[self.kind], command=lambda _v: self.update_states())
            elif field == "channel": widget = ctk.CTkOptionMenu(parent, values=list(channel_map.keys()))
            elif field == "mode": widget = ctk.CTkOptionMenu(parent, values=["Toggle", "Momentary"])
            elif field in ("midi_to_din", "invert"): widget = ctk.CTkOptionMenu(parent, values=["On", "Off"])
            elif field == "aftertouch": widget = ctk.CTkOptionMenu(parent, values=["Off", "Channel", "Poly"])
            elif field in ("off_color", "on_color"): widget = ctk.CTkOptionMenu(parent, values=list(color_map.values()))
            elif field == "key1": widget = ctk.CTkOptionMenu(parent, values=list(key1_map_rev.keys()))
            elif field == "key2": widget = ctk.CTkOptionMenu(parent, values=list(key2_map_rev.keys()))
            else: widget = ctk.CTkEntry(parent)
            widget.grid(row=i, column=1, padx=5, pady=4, sticky="ew")
            self.widgets[field] = widget

    def populate_data(self):
        data = self.parent.get_control_data(self.control_type, self.absolute_index, self.name)
        note = data.get("note")
        if isinstance(note, str) and "note_name" in self.widgets:
            m = re.match(r"([A-G]#?)(-?\d+)$", note)
            if m:
                self.widgets["note_name"].set(m.group(1)); self.widgets["note_octave"].set(m.group(2))
        for field, widget in self.widgets.items():
            if field in ("note_name", "note_octave"): continue
            value = data.get(field)
            if value is None: continue
            if isinstance(widget, ctk.CTkOptionMenu): widget.set(str(value))
            else: widget.delete(0, "end"); widget.insert(0, str(value))

    def save_changes(self):
        new_data = {}
        active = self.active_fields()
        if "note_name" in self.widgets and "note" in active:
            new_data["note"] = f"{self.widgets['note_name'].get()}{self.widgets['note_octave'].get()}"
        for field, widget in self.widgets.items():
            if field in ("note_name", "note_octave") or field not in active: continue
            value = widget.get()
            if isinstance(widget, ctk.CTkEntry):
                if value == "": continue
                try: number = int(value)
                except ValueError:
                    messagebox.showerror("Error", f"{field}: '{value}' is not a number.", parent=self); return
                if not 0 <= number <= 127:
                    messagebox.showerror("Error", f"{field}: use a value from 0 to 127.", parent=self); return
                new_data[field] = number
            else:
                new_data[field] = value
        self.parent.set_control_data(self.control_type, self.absolute_index, new_data, self.name)
        self.parent.refresh_view()
        self.destroy()


# ---------------------------------------------------------------------------
# Keyboard view: drawing (or picture) and boxes on one canvas, one scale factor
# ---------------------------------------------------------------------------
class KeyboardView(tk.Canvas):
    GROUPS = ["knobs", "faders", "switches", "pads", "pad_banks", "control_banks", "daw"]
    BOX_SHAPES = ("rectangle", "oval")

    def __init__(self, parent, image, layout, on_click, describe, on_status, style="vector", display=None):
        super().__init__(parent, highlightthickness=0, bg="#1e1e1e", bd=0)
        self.layout = layout
        vx, vy, vw, vh = layout.view
        # The photo is optional: without it the keyboard is drawn as vector graphics.
        self.image = image.crop((vx, vy, vx + vw, vy + vh)) if image is not None else None
        self.style = style if self.image is not None else "vector"
        self.display = display          # () -> (line1, line2) shown on the drawn display
        self.on_toggle_style = None     # set by the app: the "Photo / Drawing" switch in the corner
        self.on_click, self.describe, self.on_status = on_click, describe, on_status
        self.font_family = tkfont.nametofont("TkDefaultFont").actual("family")
        self.scale_factor, self.off_x, self.off_y = 1.0, 0.0, 0.0
        self._render_job, self._photo, self._photo_key = None, None, None
        self.items = {}                 # canvas item id -> (group, key)
        self.calibrating = False
        self.selected_group = None
        self._drag = None
        self.bind("<Configure>", lambda e: self.schedule_render())
        self.tag_bind("hs", "<ButtonPress-1>", self._press)
        self.tag_bind("hs", "<B1-Motion>", self._motion)
        self.tag_bind("hs", "<ButtonRelease-1>", self._release)
        # Hover is handled on <Motion> and only acts when the box under the mouse
        # changes. Per-item <Enter>/<Leave> that restyle the item can trigger each
        # other in a loop on Windows (flickering cursor, then "not responding").
        self.hover_key = None
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))

    # --- coordinates -----------------------------------------------------
    def to_screen(self, x, y):
        vx, vy = self.layout.view[:2]
        return self.off_x + (x - vx) * self.scale_factor, self.off_y + (y - vy) * self.scale_factor

    def schedule_render(self):
        if self._render_job: self.after_cancel(self._render_job)
        self._render_job = self.after(40, self.render)

    def render(self):
        self._render_job = None
        cw, ch = max(self.winfo_width(), 50), max(self.winfo_height(), 50)
        iw, ih = self.layout.view[2:]
        self.scale_factor, self.off_x, self.off_y = fit(iw, ih, cw, ch)
        log.debug("render canvas %dx%d scale %.3f %s", cw, ch, self.scale_factor, self.style)
        self.delete("all"); self.items.clear(); self.hover_key = None
        if self.style == "photo":
            size = (max(1, round(iw * self.scale_factor)), max(1, round(ih * self.scale_factor)))
            if self._photo_key != size:
                self._photo = ImageTk.PhotoImage(self.image.resize(size, Image.Resampling.LANCZOS))
                self._photo_key = size
            self.create_image(round(self.off_x), round(self.off_y), image=self._photo, anchor="nw", tags=("bg",))
        else:
            self._draw_vector()
        for group in self.GROUPS:
            for key, x, y, w, h in self.layout.boxes(group):
                self._draw_box(group, key, x, y, w, h)
        if self.calibrating:
            self._draw_calibration_help()
        else:
            self._draw_style_switch(cw, ch)
        self.refresh()

    def set_style(self, style):
        if self.image is None: style = "vector"
        if style != self.style:
            self.style = style
            self.render()

    def _draw_vector(self):
        """The keyboard as vector shapes from mpk2_vector, scaled like the boxes."""
        s = self.scale_factor
        pts = lambda flat: [c for i in range(0, len(flat), 2) for c in self.to_screen(flat[i], flat[i + 1])]
        lw = lambda w: max(1, round(w * s)) if w else 0
        for shape in mpk2_vector.shapes(self.layout):
            kind = shape[0]
            if kind == "rect":
                _, x1, y1, x2, y2, fill, outline, width = shape
                self.create_rectangle(*pts([x1, y1, x2, y2]), fill=fill, outline=outline, width=lw(width), tags=("bg",))
            elif kind == "round":
                _, x1, y1, x2, y2, r, fill, outline, width = shape
                self.create_polygon(pts(mpk2_vector.rounded_points(x1, y1, x2, y2, r)), smooth=True,
                                    fill=fill, outline=outline, width=lw(width), tags=("bg",))
            elif kind == "oval":
                _, x1, y1, x2, y2, fill, outline, width = shape
                self.create_oval(*pts([x1, y1, x2, y2]), fill=fill, outline=outline, width=lw(width), tags=("bg",))
            elif kind == "line":
                _, flat, colour, width = shape
                self.create_line(pts(flat), fill=colour, width=lw(width), tags=("bg",))
            elif kind == "text":
                _, x, y, text, size, colour, anchor, bold = shape
                if size * s < 4.5: continue               # too small to read: leave it out, do not overlap
                font = (self.font_family, -max(5, round(size * s))) + (("bold",) if bold else ())
                self.create_text(*self.to_screen(x, y), text=text, fill=colour, font=font, anchor=anchor, tags=("bg",))
        x1, y1, x2, y2 = mpk2_vector.DISPLAY
        for i in range(2):
            self.create_text(*self.to_screen(x1 + 7, y1 + 15 + i * 22), text="", anchor="w", fill=mpk2_vector.LCD_TEXT,
                             font=("Courier", -max(7, round(12 * s)), "bold"), tags=("bg", "lcd", f"lcd{i}"))

    def _draw_style_switch(self, cw, ch):
        """Small "Photo / Drawing" switch in the bottom right corner (no room left in the toolbars)."""
        if self.image is None or not self.on_toggle_style: return
        text = "Show photo" if self.style == "vector" else "Show drawing"
        t = self.create_text(cw - 12, ch - 8, text=text, anchor="se", fill="#cfcfcf",
                             font=(self.font_family, -12), tags=("switch",))
        x1, y1, x2, y2 = self.bbox(t)
        r = self.create_rectangle(x1 - 8, y1 - 4, x2 + 8, y2 + 4, fill="#333333", outline="#555555", tags=("switch",))
        self.tag_lower(r, t)
        self.tag_bind("switch", "<ButtonPress-1>", lambda e: self.on_toggle_style())
        self.tag_bind("switch", "<Enter>", lambda e: self.configure(cursor="hand2"))
        self.tag_bind("switch", "<Leave>", lambda e: self.configure(cursor=""))

    def _refresh_display(self):
        if self.style != "vector" or not self.display: return
        for i, line in enumerate(self.display()):
            self.itemconfigure(f"lcd{i}", text=line)

    def _font(self, px):
        return (self.font_family, -max(7, round(px * self.scale_factor)))   # negative = pixels, same on every OS

    def _draw_box(self, group, key, x, y, w, h):
        x1, y1 = self.to_screen(x, y); x2, y2 = self.to_screen(x + w, y + h)
        tags = ("hs", f"g:{group}", f"k:{group}:{key}")
        # On the drawing the knobs are round, like the real ones.
        make = self.create_oval if group == "knobs" and self.style == "vector" else self.create_rectangle
        rect = make(x1, y1, x2, y2, fill=BOX_FILL, outline=BOX_OUTLINE, width=1, tags=tags + ("box",))
        self.items[rect] = (group, key)
        if group == "faders":
            fs = self._font(9)
            t1 = self.create_text((x1 + x2) / 2, y1 + 8 * self.scale_factor, text="", fill="white", font=fs, tags=tags + ("top",))
            t2 = self.create_text((x1 + x2) / 2, y2 - 8 * self.scale_factor, text="", fill="white", font=fs, tags=tags + ("bottom",))
            self.items[t1] = self.items[t2] = (group, key)
        else:
            px = {"pads": 10, "knobs": 10, "daw": 7.5, "switches": 9, "pad_banks": 10, "control_banks": 10}.get(group, 9)
            t = self.create_text((x1 + x2) / 2, (y1 + y2) / 2, text="", fill="white", font=self._font(px), tags=tags + ("label",))
            self.items[t] = (group, key)

    def refresh(self):
        """Update texts and colours from the preset without moving anything."""
        self._refresh_display()
        for item, (group, key) in list(self.items.items()):
            info = self.describe(group, key)
            kind = self.type(item)
            if kind in self.BOX_SHAPES:
                if self.calibrating:
                    self.itemconfigure(item, fill=info.get("fill", BOX_FILL), outline=CALIB_OUTLINE,
                                       width=3 if group == self.selected_group else 1)
                else:
                    self.itemconfigure(item, fill=info.get("fill", BOX_FILL), outline=info.get("outline", BOX_OUTLINE),
                                       width=info.get("width", 1))
            elif kind == "text":
                tags = self.gettags(item)
                text = info.get("top", "") if "top" in tags else info.get("bottom", "") if "bottom" in tags else info.get("text", "")
                self.itemconfigure(item, text=text, fill=info.get("text_color", "white"))

    def _draw_calibration_help(self):
        msg = ("ALIGN BOXES   drag = move group   Shift+drag = spacing   arrows = nudge   + / - = box size   "
               "S = save   R = reset   Esc = done")
        t = self.create_text(10, 10, text=msg, anchor="nw", fill="black", font=(self.font_family, -12), tags=("help",))
        bbox = self.bbox(t)
        if bbox:
            r = self.create_rectangle(bbox[0] - 6, bbox[1] - 4, bbox[2] + 6, bbox[3] + 4, fill=CALIB_OUTLINE, outline="", tags=("help",))
            self.tag_lower(r, t)

    # --- mouse -----------------------------------------------------------
    def _current(self):
        cur = self.find_withtag("current")
        return self.items.get(cur[0]) if cur else None

    def _on_motion(self, event):
        if self.calibrating: return
        hit = self.find_overlapping(event.x, event.y, event.x, event.y)
        key = None
        for item in reversed(hit):
            if item in self.items:
                key = self.items[item]; break
        if key != self.hover_key:
            self._set_hover(key)

    def _set_hover(self, key):
        old, self.hover_key = self.hover_key, key
        log.debug("hover %s -> %s", old, key)
        for k, on in ((old, False), (key, True)):
            if k is None: continue
            group, name = k
            info = self.describe(group, name)
            if "fill" in info: continue          # coloured boxes (pads, banks) keep their colour
            for item in self.find_withtag(f"k:{group}:{name}"):
                if self.type(item) in self.BOX_SHAPES:
                    self.itemconfigure(item, fill=BOX_HOVER if on else BOX_FILL)
        want = "hand2" if key else ""
        if str(self.cget("cursor")) != want:
            self.configure(cursor=want)

    def _press(self, event):
        cur = self._current()
        if not cur: return
        if not self.calibrating:
            self.on_click(*cur); return
        self.selected_group = cur[0]
        self._drag = (event.x, event.y, bool(event.state & 0x0001))
        self.on_status(self._group_status(cur[0]))
        self.refresh()

    def _motion(self, event):
        if not (self.calibrating and self._drag and self.selected_group): return
        x0, y0, shift = self._drag
        dx, dy = (event.x - x0) / self.scale_factor, (event.y - y0) / self.scale_factor
        g = self.selected_group
        if shift:
            spans = {"pads": 3, "daw": 2}
            n = spans.get(g, max(1, self.layout.groups[g].get("count", 2) - 1))
            self.layout.change_spacing(g, dx / n, dy / n)
        else:
            self.layout.move_group(g, dx, dy)
        self._drag = (event.x, event.y, shift)
        self.render()
        self.on_status(self._group_status(g))

    def _release(self, event):
        self._drag = None

    def _group_status(self, g):
        d = self.layout.groups[g]
        return (f"{g}: x={d['x']:.1f} y={d['y']:.1f} size={d['w']:.0f}x{d['h']:.0f} "
                f"spacing={d.get('dx', 0):.1f}/{d.get('dy', 0):.1f}")

    # --- calibration keys ----------------------------------------------------
    def set_calibrating(self, on):
        self.calibrating = on
        if not on: self.selected_group = None
        self.render()

    def key(self, keysym, shift=False):
        g = self.selected_group
        if not g: return False
        step = 10 if shift else 1
        moves = {"Left": (-step, 0), "Right": (step, 0), "Up": (0, -step), "Down": (0, step)}
        if keysym in moves:
            self.layout.move_group(g, *moves[keysym])
        elif keysym in ("plus", "equal", "KP_Add"):
            self.layout.resize_group(g, 1, 1)
        elif keysym in ("minus", "underscore", "KP_Subtract"):
            self.layout.resize_group(g, -1, -1)
        else:
            return False
        self.render(); self.on_status(self._group_status(g))
        return True


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.preset = MPK2Preset()
        self.current_control_bank = 0
        self.current_pad_bank = 0
        self.config_dir = user_config_dir()
        self.settings = load_json(os.path.join(self.config_dir, SETTINGS_FILE), {}) or {}
        self.midi_in_name = self.midi_out_name = None
        if self.settings.get("debug"):
            logging.getLogger().setLevel(logging.DEBUG)
        self.listen_port = None      # the input port while "Get" is waiting
        self.input_closed = threading.Event(); self.input_closed.set()
        self.sending = None
        self.assembler = SysexAssembler()
        self._poll_job = self._rescan_job = None
        self.view = None
        self.current_file = None     # the .syx the preset came from (File > Save writes it back)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # --- one bar, in the order of the work: Get a preset, Edit it, Send it --------------
        bar = ctk.CTkFrame(self); bar.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 4))
        self.bar = bar

        def area(text):
            ctk.CTkLabel(bar, text=text, text_color="gray60", font=ctk.CTkFont(size=11)).pack(side="left", padx=(8, 2), pady=6)

        def separator():
            ctk.CTkFrame(bar, width=2, height=26, fg_color="gray35").pack(side="left", padx=8, pady=6)

        area("Get")
        self.get_button = ctk.CTkButton(bar, text="Get ▾", command=self.get_dropdown, width=90)
        self.get_button.pack(side="left", padx=4, pady=6); tip(self.get_button, HELP["get"])
        self._get_shift = False
        self.get_button.bind("<Button-1>", lambda e: setattr(self, "_get_shift", bool(e.state & 0x1)), add="+")
        self.cancel_button = tip(ctk.CTkButton(bar, text="Cancel", command=self.stop_listening, fg_color="gray", width=80), HELP["cancel"])
        separator(); area("Edit")
        self.preset_label = ctk.CTkButton(bar, text="No preset", command=self.edit_preset_info, width=190,
                                          fg_color="transparent", border_width=1, border_color=("gray60", "gray40"),
                                          hover_color=("gray80", "gray25"), text_color=("gray10", "gray90"),
                                          font=ctk.CTkFont(size=14, weight="bold"))
        self.preset_label.pack(side="left", padx=4, pady=6); tip(self.preset_label, HELP["preset_info"])
        tip(ctk.CTkButton(bar, text="Settings", command=self.edit_preset_settings, width=80, fg_color="gray30"),
            HELP["preset_settings"]).pack(side="left", padx=4, pady=6)
        self.pads_button = ctk.CTkButton(bar, text="Pads & banks ▾", command=self.pads_dropdown, width=120, fg_color="gray30")
        self.pads_button.pack(side="left", padx=4, pady=6); tip(self.pads_button, HELP["pads_banks"])
        separator(); area("Send")
        self.send_button = ctk.CTkButton(bar, text="Send ▾", command=self.send_dropdown, width=90)
        self.send_button.pack(side="left", padx=4, pady=6); tip(self.send_button, HELP["send"])
        self.help_window = None
        tip(ctk.CTkButton(bar, text="?", command=self.open_help, width=32, fg_color="gray30"),
            HELP["help"]).pack(side="right", padx=6, pady=6)
        self.autoselect_var = tk.BooleanVar(value=self.settings.get("load_after_send", True))

        status = ctk.CTkFrame(self, height=28, corner_radius=0, fg_color="transparent")
        status.grid(row=3, column=0, sticky="ew", padx=10, pady=(0, 6))
        self.status_label = ctk.CTkLabel(status, text="Looking for the keyboard...", text_color="gray", anchor="w")
        self.status_label.pack(side="left", padx=4, fill="x", expand=True)
        self.build_menus()

        try:
            self.layout, self.layout_is_custom = Layout.load(self.config_dir)
            try:
                image = Image.open(resource_path("keyboard.jpg")).convert("RGB")
                if image.size != tuple(self.layout.image_size):
                    # A different picture: stretch-free resize to the size the layout was made for.
                    image = image.resize(tuple(self.layout.image_size), Image.Resampling.LANCZOS)
            except (FileNotFoundError, OSError, ValueError) as e:
                log.info("No keyboard photo (%s): only the drawing is available", e)
                image = None
            self.view = KeyboardView(self, image, self.layout, self.on_hotspot, self.describe, self.show_status,
                                     style=self.settings.get("keyboard_style", "vector"), display=self.display_lines)
            self.view.on_toggle_style = self.toggle_keyboard_style
            self.view.grid(row=2, column=0, sticky="nsew", padx=10, pady=(4, 2))
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError) as e:
            ctk.CTkLabel(self, text=f"Cannot load layout.json: {e}", text_color="orange",
                         font=ctk.CTkFont(size=16)).grid(row=2, column=0, sticky="nsew")

        self._initial_geometry()
        self.bind_all("<KeyPress>", self._on_key, add="+")
        self.bind("<F12>", lambda e: self.toggle_calibration())
        self.bind("<F1>", lambda e: self.open_help())
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.after(100, self.detect_ports)
        self._watchdog()

    def _watchdog(self):
        """If the window stops responding for 8 s, write where every thread is stuck to the log.

        faulthandler's timer runs in C, so it works even if a driver call holds the GIL.
        """
        if _crash_file is not None:
            try:
                _crash_file.flush()
                faulthandler.dump_traceback_later(8, repeat=False, file=_crash_file, exit=False)
            except Exception:
                pass
        self.after(500, self._watchdog)

    def report_callback_exception(self, exc, val, tb):
        log.error("Error in the GUI:\n%s", "".join(traceback.format_exception(exc, val, tb)))
        messagebox.showerror("Unexpected error", f"{exc.__name__}: {val}\n\nDetails were written to:\n{LOG_FILE}")

    def _initial_geometry(self):
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w = min(int(sw * 0.9), 1400)
        h = min(int(sh * 0.85), int((w - 20) * 452 / 1012) + 150)
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
        self.minsize(900, 520)

    # --- status ----------------------------------------------------------
    def show_status(self, text, color="gray"):
        self.status_label.configure(text=text, text_color=color)

    # --- MIDI ports --------------------------------------------------------
    def list_ports(self):
        if rtmidi is None: return [], []
        try:
            mi, mo = rtmidi.MidiIn(), rtmidi.MidiOut()
            ins, outs = mi.get_ports(), mo.get_ports()
            del mi, mo
            return ins, outs
        except Exception:
            return [], []

    def detect_ports(self):
        self._rescan_job = None
        if self.listen_port is not None: return
        if rtmidi is None:
            self.show_status("python-rtmidi is not installed: MIDI disabled (files still work).", "orange"); return
        ins, outs = self.list_ports()
        saved_in, saved_out = self.settings.get("midi_in"), self.settings.get("midi_out")
        if saved_in in ins and saved_out in outs:
            self.set_ports(saved_in, saved_out)
        else:
            in_name, out_name, _ = find_mpk_ports(ins, outs)
            self.set_ports(in_name, out_name)
        if not (self.midi_in_name and self.midi_out_name):
            self._rescan_job = self.after(3000, self.detect_ports)   # keep looking: plug-in is picked up

    def set_ports(self, in_name, out_name, manual=False):
        if (in_name, out_name) != (self.midi_in_name, self.midi_out_name) or manual:
            log.info("Ports: in=%r out=%r (manual=%s)", in_name, out_name, manual)
        self.midi_in_name, self.midi_out_name = in_name, out_name
        if manual:
            self.settings.update(midi_in=in_name, midi_out=out_name)
            try: save_json(os.path.join(self.config_dir, SETTINGS_FILE), self.settings)
            except OSError: pass
        if in_name and out_name:
            self.show_status(f"Keyboard ready  -  in: {in_name}   out: {out_name}", "#3fbf3f")
        elif in_name or out_name:
            self.show_status(f"Only one MPK port found (in: {in_name or '-'}, out: {out_name or '-'}). Use Setup > MIDI ports.", "orange")
        else:
            self.show_status("MPK keyboard not found. Connect it (USB) or choose the ports in Setup > MIDI ports.", "orange")

    def _open_error(self, port, e):
        hint = ("\n\nOn Windows a MIDI port can be used by one program at a time: close Ableton or other "
                "MIDI software, or disable this port in its MIDI preferences, then try again.") if sys.platform == "win32" else ""
        messagebox.showerror("MIDI Error", f"Cannot open '{port}': {e}{hint}")

    # --- get a stored preset ---------------------------------------------------
    # Get from Keyboard asks the keyboard for the chosen preset (QPRESET, 12 00 01 nn):
    # nothing to do on the keyboard. Like Get live it opens the 4th port's input and output
    # together for the exchange only. Shift+click, or the last menu item, is the original Get:
    # input only, the preset is sent from the keyboard (GLOBAL > SysEx > Send Program).
    def get_dropdown(self):
        """The Get button: the 30 memories, the active preset, or wait for the keyboard."""
        shift, self._get_shift = self._get_shift, False
        if self.listen_port is not None or self.sending is not None: return
        if shift:
            self.get_preset_from_keyboard(); return
        menu = tk.Menu(self, tearoff=0)
        self._fill_memories(menu)
        menu.add_separator()
        menu.add_command(label="Active preset", accelerator=self.accel("Shift+G"), command=self.get_live)
        menu.add_command(label="Wait for the keyboard to send...", command=self.get_preset_from_keyboard)
        self._popup(menu, self.get_button)

    def _fill_memories(self, menu):
        menu.delete(0, "end")
        current = self.preset.get_preset_number() if self.preset.sysex_data else -1
        for slot in range(1, 31):
            menu.add_command(label=f"Memory {slot}" + ("  \u2022" if slot == current else ""),
                             command=lambda n=slot: self.get_stored_preset(n), columnbreak=(slot in (11, 21)))

    def send_dropdown(self):
        if self.listen_port is not None or self.sending is not None: return
        menu = tk.Menu(self, tearoff=0)
        self._fill_send(menu)
        self._popup(menu, self.send_button)

    def _fill_send(self, menu):
        menu.delete(0, "end")
        num = self.preset.get_preset_number() if self.preset.sysex_data else None
        state = "disabled" if self.sending is not None or self.listen_port is not None else "normal"
        menu.add_command(label=f"To memory {num}" if num else "To memory", accelerator=self.accel("Enter"),
                         command=self.send_preset_to_keyboard, state=state)
        menu.add_checkbutton(label="Autoselect after send", variable=self.autoselect_var, command=self.toggle_load_after_send)
        menu.add_separator()
        menu.add_command(label="To active preset (not saved)", accelerator=self.accel("Shift+Enter"), command=self.send_live,
                         state=state)

    def pads_dropdown(self):
        menu = tk.Menu(self, tearoff=0)
        self._fill_pads(menu)
        self._popup(menu, self.pads_button)

    def _fill_pads(self, menu):
        menu.add_command(label="Pad notes...", command=self.open_pad_mapper)
        menu.add_command(label="MIDI channel...", command=self.open_channel_mapper)
        menu.add_command(label="Copy bank...", command=self.open_bank_cloner)

    def _popup(self, menu, button):
        try:
            menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())
        finally:
            menu.grab_release()

    def accel(self, keys):
        """Shortcut text shown in the menus: Ctrl on Windows, Cmd on the Mac."""
        return ("Cmd+" if sys.platform == "darwin" else "Ctrl+") + keys

    def build_menus(self):
        """The menu bar (the Mac's own menu bar on macOS): File, Get, Edit, Send, Setup, Help."""
        bar = tk.Menu(self, tearoff=0)
        m = tk.Menu(bar, tearoff=0); bar.add_cascade(label="File", menu=m)
        m.add_command(label="Open...", accelerator=self.accel("O"), command=self.load_preset_from_file)
        m.add_command(label="Save", accelerator=self.accel("S"), command=self.save_preset)
        m.add_command(label="Save as...", accelerator=self.accel("Shift+S"), command=self.save_preset_to_file)
        if sys.platform != "darwin":   # the Mac has Quit in the application menu
            m.add_separator()
            m.add_command(label="Quit", accelerator=self.accel("Q"), command=self.on_closing)

        self.get_menu = m = tk.Menu(bar, tearoff=0); bar.add_cascade(label="Get", menu=m)
        mem = tk.Menu(m, tearoff=0, postcommand=lambda: self._fill_memories(mem))
        m.add_cascade(label="From memory", menu=mem)
        m.add_command(label="Active preset", accelerator=self.accel("Shift+G"), command=self.get_live)
        m.add_command(label="Wait for the keyboard to send...", command=self.get_preset_from_keyboard)
        m.add_separator()
        m.add_command(label="All 30 memories to a folder (backup)...", command=self.backup_all)

        m = tk.Menu(bar, tearoff=0); bar.add_cascade(label="Edit", menu=m)
        m.add_command(label="Name and memory...", command=self.edit_preset_info)
        m.add_command(label="Preset settings (keys, wheels, pedals, arp)...", command=self.edit_preset_settings)
        m.add_separator()
        self._fill_pads(m)

        self.send_menu = m = tk.Menu(bar, tearoff=0, postcommand=lambda: self._fill_send(self.send_menu))
        bar.add_cascade(label="Send", menu=m)
        self._fill_send(m)

        m = tk.Menu(bar, tearoff=0); bar.add_cascade(label="Setup", menu=m)
        m.add_command(label="Global settings...", command=lambda: self.keyboard_window("globals"))
        m.add_command(label="Model and firmware...", command=lambda: self.keyboard_window("identity"))
        m.add_command(label="MIDI ports...", command=lambda: MidiPortsWindow(self))
        m.add_separator()
        self.calib_var = tk.BooleanVar(value=False)
        m.add_checkbutton(label="Align boxes", accelerator="F12", variable=self.calib_var, command=self.toggle_calibration)

        m = tk.Menu(bar, tearoff=0); bar.add_cascade(label="Help", menu=m)
        m.add_command(label="Help", accelerator="F1", command=self.open_help)
        m.add_command(label="Diagnostics and log...", command=lambda: DiagnosticsWindow(self))
        self.configure(menu=bar)
        self.menubar = bar

        mod = "Command" if sys.platform == "darwin" else "Control"
        for seq, fn in [("o", self.load_preset_from_file), ("s", self.save_preset), ("S", self.save_preset_to_file),
                        ("g", self.get_dropdown), ("G", self.get_live), ("Return", self.send_preset_to_keyboard),
                        ("Shift-Return", self.send_live)] + ([] if sys.platform == "darwin" else [("q", self.on_closing)]):
            self.bind(f"<{mod}-{seq}>", lambda e, f=fn: (f(), "break")[1])
        if sys.platform == "darwin":
            self.createcommand("tk::mac::Quit", self.on_closing)

    def set_io_state(self, state):
        """Get and Send (buttons and menus) are off while the keyboard is busy."""
        self.get_button.configure(state=state); self.send_button.configure(state=state)
        for menu in (self.get_menu, self.send_menu):
            for i in range(menu.index("end") + 1):
                if menu.type(i) != "separator": menu.entryconfigure(i, state=state)

    def keyboard_window(self, section, folder=None):
        if self.listen_port is not None or self.sending is not None:
            self.show_status("Wait for Get / Send to finish first.", "orange"); return
        KeyboardWindow(self, section, folder)

    def backup_all(self):
        if self.listen_port is not None or self.sending is not None:
            self.show_status("Wait for Get / Send to finish first.", "orange"); return
        folder = filedialog.askdirectory(parent=self, title="Folder for the backup of the 30 memories")
        if folder: self.keyboard_window("backup", folder)

    def get_stored_preset(self, slot):
        log.info("Get: asking the keyboard for preset %d", slot)
        if self.listen_port is not None or self.sending is not None: return
        if not (self.midi_in_name and self.midi_out_name): self.detect_ports()
        if not (self.midi_in_name and self.midi_out_name):
            messagebox.showerror("MIDI Error", "MPK keyboard ports not found.\nConnect the keyboard or pick the ports in Setup > MIDI ports."); return
        model = port_model(self.midi_out_name) or port_model(self.midi_in_name)
        model_id = {v: k for k, v in MODEL_IDS.items()}.get(model, 0x24)
        self.sending = job = {"done": False, "error": None, "data": None}
        self.set_io_state("disabled")
        self.show_status(f"Getting memory {slot} from the keyboard...", "#4aa8ff")
        in_name, out_name, closed = self.midi_in_name, self.midi_out_name, self.input_closed

        def worker():
            try:
                if not closed.wait(5): log.warning("Get: input still closing")
                with Exchange(rtmidi, in_name, out_name, log) as ex:
                    job["data"] = ex.preset(slot, model_id)
            except Exception as e:
                log.exception("Get: no preset"); job["error"] = e
            finally:
                job["done"] = True
        threading.Thread(target=worker, daemon=True).start()
        self.after(50, self._get_stored_check)

    def _get_stored_check(self):
        job = self.sending
        if not job["done"]:
            self.after(50, self._get_stored_check); return
        self.sending = None
        self.set_io_state("normal")
        if job["error"] is not None:
            e = job["error"]
            if isinstance(e, TimeoutError):
                self.show_status("No answer from the keyboard. Check Setup > MIDI ports, or use Get > Wait for the keyboard to send and send "
                                 "the preset from the keyboard.", "orange")
            else:
                self.show_status(f"Get failed: {e}", "orange")
            return
        self.load_preset_from_data(job["data"]); log.info("Get: preset %d shown", job["data"][7])

    # --- receive -----------------------------------------------------------
    # MIDI on Windows: the MPK249's 4th port must not have its input and its output
    # open at the same time (the app stops responding). So each operation opens only
    # the port it needs, and the input is closed in the background before a Send.
    def get_preset_from_keyboard(self):
        log.info("Get: button pressed")
        if self.listen_port is not None or self.sending is not None: return
        if not self.midi_in_name: self.detect_ports()
        if not self.midi_in_name:
            messagebox.showerror("MIDI Error", "MPK keyboard input port not found.\nConnect the keyboard or pick the port in Setup > MIDI ports."); return
        if not self.input_closed.wait(3):
            log.warning("Get: previous input still closing")
        ins, _ = self.list_ports()
        if self.midi_in_name not in ins:
            messagebox.showerror("MIDI Error", "The MIDI ports changed. Check the connection and try again."); return
        try:
            port = rtmidi.MidiIn()
            port.ignore_types(sysex=False, timing=True, active_sense=True)
            port.open_port(ins.index(self.midi_in_name))
        except Exception as e:
            log.exception("Get: cannot open port")
            self._open_error(self.midi_in_name, e); return
        log.info("Get: listening on '%s' (input only)", self.midi_in_name)
        # Nothing is sent to the keyboard: the preset dump is started from the keyboard itself.
        self.listen_port = port
        self.assembler.reset()
        self.set_io_state("disabled")
        self.cancel_button.pack(side="left", padx=4, pady=6, after=self.get_button)
        self.show_status("Waiting... On the keyboard: GLOBAL > SysEx > Send Program, pick ONE preset (not All), push the encoder.", "#4aa8ff")
        self._poll_job = self.after(10, self._poll_midi)

    def _poll_midi(self):
        self._poll_job = None
        port = self.listen_port
        if port is None: return
        try:
            while True:
                msg = port.get_message()
                if not msg: break
                log.debug("Get: chunk of %d bytes", len(msg[0]))
                for sysex in self.assembler.feed(msg[0]):
                    log.info("Get: SysEx %d bytes, header %s", len(sysex), sysex[:8].hex(" "))
                    if is_preset_dump(sysex):
                        self.stop_listening()
                        self.load_preset_from_data(sysex); log.info("Get: preset shown")
                        return
        except Exception as e:
            log.exception("Get: receive error")
            self.stop_listening(); messagebox.showerror("MIDI Error", f"Receive error: {e}"); return
        self._poll_job = self.after(10, self._poll_midi)

    def stop_listening(self):
        if self._poll_job: self.after_cancel(self._poll_job); self._poll_job = None
        port, self.listen_port = self.listen_port, None
        if port is not None:
            self.input_closed.clear()
            threading.Thread(target=self._close_input, args=(port,), daemon=True).start()
        if self.sending is None:
            self.set_io_state("normal")
        self.cancel_button.pack_forget()
        self.set_ports(self.midi_in_name, self.midi_out_name)

    def _close_input(self, port):
        log.info("Get: closing input")
        try:
            port.close_port()
            log.info("Get: input closed")
        except Exception:
            log.exception("Get: error closing input")
        finally:
            self.input_closed.set()

    def save_debug_copy(self, name, data):
        """Keep the last received / sent dump next to the log, to compare them byte by byte."""
        try:
            with open(os.path.join(os.path.dirname(LOG_FILE), name), "wb") as fh: fh.write(bytes(data))
        except OSError:
            log.exception("cannot save %s", name)

    def remember_slot_dump(self, data):
        """Keep the last real dump of each slot: Get live takes the preset-wide settings from it."""
        try:
            folder = os.path.join(self.config_dir, "slots"); os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, f"slot_{data[7]:02d}.syx"), "wb") as fh: fh.write(bytes(data))
        except OSError:
            log.exception("cannot keep the slot dump")

    def slot_template(self, slot):
        path = os.path.join(self.config_dir, "slots", f"slot_{slot:02d}.syx")
        try:
            with open(path, "rb") as fh: data = fh.read()
            if is_preset_dump(data): return data
        except OSError:
            pass
        return None

    def load_preset_from_data(self, sysex_bytes, remember=True):
        if remember and is_preset_dump(sysex_bytes): self.remember_slot_dump(sysex_bytes)
        self.received_data = bytes(sysex_bytes)
        self.save_debug_copy("last_received.syx", sysex_bytes)
        self.preset = MPK2Preset(data=sysex_bytes)
        self.current_file = None
        self.update_preset_label(); self.refresh_view()
        self.after(1000, lambda: log.info("GUI alive 1 s after the preset was shown"))
        self.after(5000, lambda: log.info("GUI alive 5 s after the preset was shown"))
        self.show_status(f"Preset received ({len(sysex_bytes)} bytes).", "#3fbf3f")
        self.warn_blank_tail()

    def warn_blank_tail(self):
        if tail_is_blank(self.preset.sysex_data):
            log.warning("Preset '%s' has a blank end table", self.preset.get_preset_name())
            self.show_status("The end table of this preset is blank (written by an older editor): Send > To memory will repair it.", "orange")

    # --- get live (RAM read) ----------------------------------------------------
    # Reads the active preset's RAM with SysEx 0x21. Unlike Get, this needs MIDIIN4 and
    # MIDIOUT4 open together for a moment (send a request, read the answer).
    def get_live(self):
        log.info("Get live: button pressed")
        if self.listen_port is not None or self.sending is not None: return
        if not (self.midi_in_name and self.midi_out_name): self.detect_ports()
        if not (self.midi_in_name and self.midi_out_name):
            messagebox.showerror("MIDI Error", "MPK keyboard ports not found."); return
        self.sending = {"done": False, "error": None, "start": time.monotonic(), "in": self.midi_in_name,
                        "out": self.midi_out_name, "ram": None, "slot": None}
        self.set_io_state("disabled")
        self.show_status("Reading the active preset from the keyboard...", "#4aa8ff")
        threading.Thread(target=self._get_live_worker, args=(self.sending, self.input_closed), daemon=True).start()
        self.after(50, self._get_live_check)

    @staticmethod
    def _get_live_worker(job, input_closed):
        mi = mo = None
        try:
            if not input_closed.wait(5): log.warning("Get live: input still closing")
            mi = rtmidi.MidiIn(); mi.ignore_types(sysex=False, timing=True, active_sense=True)
            mi.open_port(mi.get_ports().index(job["in"])); job["in_open"] = True
            mo = rtmidi.MidiOut()
            mo.open_port(mo.get_ports().index(job["out"])); job["out_open"] = True
            log.info("Get live: ports open (input and output)")
            asm = SysexAssembler()

            def ask(req, addr):
                mo.send_message(req)
                end = time.monotonic() + 0.6
                while time.monotonic() < end:
                    msg = mi.get_message()
                    if not msg: time.sleep(0.002); continue
                    for sx in asm.feed(msg[0]):
                        ans = parse_read_answer(sx)
                        if ans and ans[0] == addr: return ans[1]
                raise RuntimeError(f"no answer from the keyboard (address 0x{addr:03X})")

            job["slot"] = ask(read_global_request(0), 0)[1] + 1
            ram = bytearray()
            for addr in range(0, RAM_SIZE, 64):
                ram += ask(read_request(addr), addr)
            job["ram"] = bytes(ram)
            log.info("Get live: slot %d, %d bytes of RAM", job["slot"], len(ram))
        except Exception as e:
            log.exception("Get live: error"); job["error"] = e
        finally:
            for port, key in ((mo, "out_open"), (mi, "in_open")):
                if port is not None and job.get(key):
                    try: port.close_port()
                    except Exception: log.exception("Get live: error closing a port")
            log.info("Get live: ports closed")
            job["done"] = True

    def _get_live_check(self):
        job = self.sending
        if not job["done"]:
            self.after(50, self._get_live_check); return
        self.sending = None
        self.set_io_state("normal")
        if job["error"] is not None:
            self.set_ports(self.midi_in_name, self.midi_out_name)
            messagebox.showerror("MIDI Error", f"Get active preset failed: {job['error']}\n\nDetails: {LOG_FILE}"); return
        slot = job["slot"]
        template, note = self.slot_template(slot), ""
        if template is None:
            template = default_template()
            note = " (a few preset-wide settings could not be read and are defaults: Get > From memory brings them)"
        dump = ram_to_dump(job["ram"], template, slot)
        self.load_preset_from_data(dump, remember=False)
        log.info("Get live: preset #%d shown", slot)
        self.show_status(f"Active preset (memory {slot}) '{self.preset.get_preset_name()}' read from the keyboard.{note}", "#3fbf3f")
        self.warn_blank_tail()

    # --- send --------------------------------------------------------------
    def send_preset_to_keyboard(self):
        log.info("Send: button pressed (sending=%s, listening=%s)", self.sending is not None, self.listen_port is not None)
        if self.sending is not None or self.listen_port is not None: return
        if not self.preset.sysex_data:
            messagebox.showerror("Error", "No preset to send."); return
        data = bytes(self.preset.sysex_data)
        if not is_preset_dump(data):
            messagebox.showerror("Error", "This is not a valid single-preset dump, it will not be sent."); return
        if not self.midi_out_name: self.detect_ports()
        if not self.midi_out_name:
            messagebox.showerror("MIDI Error", "MPK keyboard output port not found.\nConnect the keyboard or pick the port in Setup > MIDI ports."); return
        num, name = self.preset.get_preset_number(), self.preset.get_preset_name()
        log.info("Send: asking confirmation for preset '%s' #%d", name, num)
        load = bool(self.autoselect_var.get())
        blank = tail_is_blank(data)
        if not messagebox.askokcancel("Send to memory", f"Write preset '{name}' into memory {num} of the keyboard?\n"
                                                          f"The preset now in memory {num} will be replaced."
                                                          + (f"\nThen preset #{num} becomes the active one." if load else "")
                                                          + ("\n\nIts end table is blank (written by an older editor): "
                                                             "it will be repaired with the factory values." if blank else ""), parent=self):
            log.info("Send: cancelled"); return
        if blank:
            data = repair_tail(data); self.preset.sysex_data = bytearray(data)
            log.info("Send: blank end table repaired")
        log.info("Send: %d bytes, preset '%s' #%d, model byte %02X, to '%s'", len(data), name, num, data[3], self.midi_out_name)
        self.save_debug_copy("last_sent.syx", data)
        self.remember_slot_dump(data)
        ref = getattr(self, "received_data", None)
        if ref is not None and len(ref) == len(data):
            diff = [i for i in range(len(data)) if data[i] != ref[i]]
            log.info("Send: %d bytes differ from the last Get%s", len(diff),
                     ": " + ", ".join(f"0x{i:03X} {ref[i]:02X}->{data[i]:02X}" for i in diff[:40]) if diff else " (nothing was edited)")
        # Everything that touches the MIDI driver runs in a worker thread, so the
        # window never freezes, whatever the driver does.
        self.sending = {"done": False, "error": None, "port_name": self.midi_out_name, "start": time.monotonic(),
                        "select": [select_preset_message(n, data[3]) for n in (num % 30 + 1, num)] if load else [],
                        # Autoselect: read which preset is active first (input and output open together
                        # for a moment, like Get > Active preset), so the keyboard does not step through another one.
                        "ask_active": load and bool(self.midi_in_name), "in_name": self.midi_in_name,
                        "num": num, "model_id": data[3], "dump": data}
        self.set_io_state("disabled")
        self.show_status(f"Sending '{name}' to memory {num}...", "#4aa8ff")
        threading.Thread(target=self._send_worker, args=(self.sending, self.input_closed, list(data)), daemon=True).start()
        self.after(50, self._send_check, name, num)

    def send_live(self):
        """Write the preset into the RAM of the keyboard's active preset: the change is
        immediate and nothing is saved (re-selecting the preset brings back the stored one)."""
        log.info("Send live: button pressed")
        if self.sending is not None or self.listen_port is not None: return
        if not self.preset.sysex_data:
            messagebox.showerror("Error", "No preset to send."); return
        data = bytes(self.preset.sysex_data)
        if not is_preset_dump(data):
            messagebox.showerror("Error", "This is not a valid single-preset dump, it will not be sent."); return
        if not self.midi_out_name: self.detect_ports()
        if not self.midi_out_name:
            messagebox.showerror("MIDI Error", "MPK keyboard output port not found.\nConnect the keyboard or pick the port in Setup > MIDI ports."); return
        if data[3] != 0x24:
            messagebox.showinfo("Send to active preset", f"Sending to the active preset has only been measured on the MPK249; this preset is for the "
                                f"{MODEL_IDS.get(data[3], 'unknown model')}. Use Send > To memory (with Autoselect after send)."); return
        name = self.preset.get_preset_name()
        msgs = live_messages(data, data[3])
        log.info("Send live: preset '%s', %d messages, to '%s'", name, len(msgs), self.midi_out_name)
        self.save_debug_copy("last_sent_live.syx", data)
        self.sending = {"done": False, "error": None, "port_name": self.midi_out_name, "start": time.monotonic(),
                        "select": [], "live": True}
        self.set_io_state("disabled")
        self.show_status(f"Sending '{name}' to the active preset...", "#4aa8ff")
        threading.Thread(target=self._send_worker, args=(self.sending, self.input_closed, msgs), daemon=True).start()
        self.after(50, self._send_check, name, None)

    @staticmethod
    def _send_worker(job, input_closed, message):
        port = None
        try:
            if not input_closed.wait(5):
                log.warning("Send: the input port is still closing, sending anyway")
            active = None
            if job.get("ask_active"):
                try:
                    with Exchange(rtmidi, job["in_name"], job["port_name"], log) as ex:
                        active = ex.ask(read_global_request(1, 1, job["model_id"]),
                                        lambda sx: (lambda a: a[1][0] + 1 if a and a[0] == 1 and sx[4] == 0x30 else None)(parse_read_answer(sx)))
                    log.info("Send: active preset is %d", active)
                except Exception:
                    log.exception("Send: cannot read the active preset, selecting the old way")
            if active is not None:
                if active != job["num"]:
                    job["select"] = job["select"][-1:]          # select the target directly
                elif job["model_id"] == 0x24:
                    job["select"] = []                          # already active: refresh its working memory
                    job["refresh"] = live_messages(job["dump"], job["model_id"])
            port = rtmidi.MidiOut()
            outs = port.get_ports()
            log.info("Send: outputs %s", outs)
            if job["port_name"] not in outs:
                raise RuntimeError(f"port '{job['port_name']}' not found")
            port.open_port(outs.index(job["port_name"])); job["opened"] = True; log.info("Send: port open (output only)")
            if job.get("live"):
                for msg in message:          # many short RAM writes: give the keyboard a moment between them
                    port.send_message(msg); time.sleep(0.03)
                log.info("Send live: %d RAM writes sent", len(message))
            else:
                port.send_message(message); log.info("Send: message sent")
            if job["select"]:
                # The keyboard keeps playing the old copy of the preset until it is selected again:
                # give it time to store the dump, then select it. When the active preset could not be
                # read, step to the next slot and back to reload it.
                time.sleep(LOAD_DELAY)
                for msg in job["select"]:
                    port.send_message(msg); log.info("Send: select %s", " ".join(f"{b:02X}" for b in msg))
                    time.sleep(0.3)
            if job.get("refresh"):
                time.sleep(LOAD_DELAY)
                for msg in job["refresh"]:
                    port.send_message(msg); time.sleep(0.03)
                job["select"] = ["refreshed"]
                log.info("Send: target is the active preset, %d RAM writes", len(job["refresh"]))
        except Exception as e:
            log.exception("Send: error"); job["error"] = e
        finally:
            if port is not None and job.get("opened"):
                try: port.close_port(); log.info("Send: port closed")
                except Exception: log.exception("Send: error closing the port")
            job["done"] = True

    def _send_check(self, name, num):
        job = self.sending
        if not job["done"]:
            waited = time.monotonic() - job["start"]
            if waited > 5:
                self.show_status(f"Still sending ({waited:.0f} s): waiting for the MIDI driver...", "orange")
                if not job.get("logged"):
                    job["logged"] = True; log.warning("Send: driver still busy after 5 s")
            self.after(200, self._send_check, name, num); return
        self.sending = None
        self.set_io_state("normal")
        if job["error"] is not None:
            self.set_ports(self.midi_in_name, self.midi_out_name)
            if not job.get("opened"):
                self._open_error(job["port_name"], job["error"])
            else:
                messagebox.showerror("MIDI Error", f"Send error: {job['error']}\n\nDetails: {LOG_FILE}")
            return
        took = time.monotonic() - job["start"]
        log.info("Send: finished in %.2f s", took)
        if job.get("live"):
            self.show_status(f"Preset '{name}' is now playing on the keyboard (not saved: to keep it, PRESET > "
                             f"Store Program on the keyboard) ({took:.1f} s).", "#3fbf3f")
            return
        loaded = " and selected" if job["select"] else ""
        self.show_status(f"Preset '{name}' sent to memory {num}{loaded} on {job['port_name']} ({took:.1f} s).", "#3fbf3f")

    # --- drawing or photo ----------------------------------------------------------
    def toggle_keyboard_style(self):
        if not self.view or self.view.image is None: return
        self.view.set_style("photo" if self.view.style == "vector" else "vector")
        self.settings["keyboard_style"] = self.view.style
        try: save_json(os.path.join(self.config_dir, SETTINGS_FILE), self.settings)
        except OSError as e: log.warning("Cannot save settings: %s", e)

    def display_lines(self):
        if not self.preset.sysex_data:
            return mpk2_vector.display_lines("", None)
        try:
            return mpk2_vector.display_lines(self.preset.get_preset_name(), self.preset.get_preset_number())
        except (IndexError, KeyError, ValueError):
            return mpk2_vector.display_lines("", None)

    # --- calibration -----------------------------------------------------------
    def toggle_calibration(self):
        if not self.view: return
        on = not self.view.calibrating
        self.view.set_calibrating(on)
        self.calib_var.set(on)
        if on: self.show_status("Click a box to select its group, then drag it. Shift+drag changes the spacing.", CALIB_OUTLINE)
        else: self.set_ports(self.midi_in_name, self.midi_out_name)

    def _on_key(self, event):
        if not (self.view and self.view.calibrating): return
        if isinstance(event.widget, tk.Entry) or event.widget.winfo_toplevel() is not self: return
        k = event.keysym
        if k in ("Escape",):
            self.toggle_calibration()
        elif k in ("s", "S"):
            path = self.layout.save_user(self.config_dir)
            self.show_status(f"Layout saved to {path}", "#3fbf3f")
        elif k in ("r", "R"):
            if messagebox.askyesno("Reset layout", "Go back to the original box positions?"):
                Layout.reset_user(self.config_dir)
                self.layout = Layout.load_default(); self.view.layout = self.layout; self.view.render()
                self.show_status("Original layout restored.", "#3fbf3f")
        else:
            self.view.key(k, bool(event.state & 0x0001))

    # --- view -------------------------------------------------------------------
    def refresh_view(self):
        if self.view: self.view.refresh()

    def describe(self, group, key):
        """Text and colours of one box, read from the preset."""
        if group == "pad_banks":
            active = key == self.current_pad_bank
            return {"text": "ABCD"[key], "fill": BANK_ACTIVE if active else BANK_INACTIVE}
        if group == "control_banks":
            active = key == self.current_control_bank
            return {"text": "ABC"[key], "fill": BANK_ACTIVE if active else BANK_INACTIVE}
        if not self.preset.sysex_data:
            return {}
        try:
            if group == "knobs":
                d = self.preset.get_knob(self.current_control_bank * 8 + key + 1); t = d.get("type", "")
                return {"text": str(d.get("cc", "")) if t in ("MIDI_CC", "INC_DEC2") else LEGEND.get(t, "")}
            if group == "faders":
                d = self.preset.get_fader(self.current_control_bank * 8 + key + 1)
                if d.get("type") == "MIDI_CC": return {"top": str(d.get("cc", "")), "bottom": ""}
                return {"top": str(d.get("max", "")), "bottom": str(d.get("min", ""))}
            if group in ("switches", "daw"):
                d = self.preset.get_switch(self.current_control_bank * 8 + key + 1) if group == "switches" else self.preset.get_daw(key)
                t = d.get("type", "")
                if t == "CC": return {"text": str(d.get("cc", ""))}
                if t == "Note": return {"text": str(d.get("note", ""))}
                if t == "ProgChange": return {"text": f"P{d.get('program', '')}"}
                return {"text": LEGEND.get(t, t)}
            if group == "pads":
                d = self.preset.get_pad(self.current_pad_bank * 16 + key + 1); t = d.get("type", "")
                text = str(d.get("note", "")) if t == "Note" else f"P{d.get('program', '')}" if t == "ProgramChange" else LEGEND.get(t, t)
                off = PAD_COLOR_HEX.get(d.get("off_color"), BOX_FILL)
                on = PAD_COLOR_HEX.get(d.get("on_color"), BOX_OUTLINE)
                return {"text": text, "fill": off, "outline": on, "width": 3, "text_color": text_color_for(off)}
        except (IndexError, KeyError, ValueError):
            return {}
        return {}

    def on_hotspot(self, group, key):
        if group == "pad_banks": self.current_pad_bank = key; self.refresh_view(); return
        if group == "control_banks": self.current_control_bank = key; self.refresh_view(); return
        if group == "daw": self.open_editor("daw", name=key); return
        self.open_editor({"knobs": "knob", "faders": "fader", "switches": "switch", "pads": "pad"}[group], key)

    def require_preset(self):
        if not self.preset.sysex_data:
            messagebox.showerror("Error", "Load a preset first (from the keyboard or from a file)."); return False
        return True

    def open_editor(self, control_type, relative_index=0, name=""):
        if not self.require_preset(): return
        if control_type in ("knob", "fader", "switch"):
            absolute_index = self.current_control_bank * 8 + relative_index + 1
            name = f"{'ABC'[self.current_control_bank]}{relative_index + 1}"
        elif control_type == "pad":
            absolute_index = self.current_pad_bank * 16 + relative_index + 1
            name = f"{'ABCD'[self.current_pad_bank]}{relative_index + 1}"
        else:
            absolute_index = daw_names.index(name) + 1
        ControlEditor(self, control_type, absolute_index, name)

    # --- bulk tools -------------------------------------------------------------
    def open_pad_mapper(self):
        if self.require_preset(): PadMapperWindow(self)

    def open_channel_mapper(self):
        if self.require_preset(): ChannelMapperWindow(self)

    def open_bank_cloner(self):
        if self.require_preset(): BankClonerWindow(self)

    def apply_pad_mapping(self, bank, start_note, map_type):
        start = note_map.get(start_note)
        if start is None: messagebox.showerror("Error", f"Invalid starting note: {start_note}"); return
        first_pad = "ABCD".index(bank) * 16 + 1
        notes, n = [], start
        white = {0, 2, 4, 5, 7, 9, 11}
        for i in range(16):
            if map_type == "Diatonic":
                if i: n += 1
                while n % 12 not in white: n += 1
            else:
                n = start + i
            notes.append(n)
        for i, n in enumerate(notes):
            if 0 <= n <= 127: self.preset.set_pad(first_pad + i, type="Note", note=note_map_rev[n])
        self.refresh_view()
        self.show_status(f"Pad bank {bank} mapped ({map_type.lower()} from {start_note}).", "#3fbf3f")

    def _bank_funcs(self, c_type):
        if c_type == "Pads": return 16, "ABCD", 64, self.preset.get_pad, self.preset.set_pad
        funcs = {"Knobs": (self.preset.get_knob, self.preset.set_knob), "Faders": (self.preset.get_fader, self.preset.set_fader),
                 "Switches": (self.preset.get_switch, self.preset.set_switch)}[c_type]
        return (8, "ABC", 24) + funcs

    def apply_bulk_channel(self, c_type, bank, new_channel):
        per_bank, banks, total, _, set_func = self._bank_funcs(c_type)
        if bank == "All": start, end = 1, total + 1
        else: start = banks.index(bank) * per_bank + 1; end = start + per_bank
        for i in range(start, end): set_func(i, channel=new_channel)
        self.refresh_view()
        self.show_status(f"Channel of {'all ' + c_type if bank == 'All' else c_type + ' bank ' + bank} set to {new_channel}.", "#3fbf3f")

    def apply_bank_clone(self, c_type, source_bank, dest_bank):
        per_bank, banks, _, get_func, set_func = self._bank_funcs(c_type)
        src, dst = banks.index(source_bank) * per_bank + 1, banks.index(dest_bank) * per_bank + 1
        for i in range(per_bank): set_func(dst + i, **get_func(src + i))
        self.refresh_view()
        self.show_status(f"{c_type} bank {source_bank} cloned to bank {dest_bank}.", "#3fbf3f")

    def get_control_data(self, control_type, index, name=""):
        return {"knob": lambda: self.preset.get_knob(index), "fader": lambda: self.preset.get_fader(index),
                "pad": lambda: self.preset.get_pad(index), "switch": lambda: self.preset.get_switch(index),
                "daw": lambda: self.preset.get_daw(name)}[control_type]()

    def set_control_data(self, control_type, index, data, name=""):
        log.info("Edit %s %s: %s", control_type, name or index, data)
        if control_type == "knob": self.preset.set_knob(index, **data)
        elif control_type == "fader": self.preset.set_fader(index, **data)
        elif control_type == "pad": self.preset.set_pad(index, **data)
        elif control_type == "switch": self.preset.set_switch(index, **data)
        elif control_type == "daw": self.preset.set_daw(name, **data)

    # --- files ------------------------------------------------------------------
    def load_preset_from_file(self):
        path = filedialog.askopenfilename(filetypes=[("SysEx files", "*.syx"), ("All files", "*.*")])
        if not path: return
        try:
            with open(path, "rb") as fh: data = fh.read()
        except OSError as e:
            messagebox.showerror("Error", f"Cannot read the file: {e}"); return
        if not is_preset_dump(data):
            messagebox.showerror("Error", "This file is not a single-preset dump of an MPK2 keyboard.\n"
                                          "(Dumps made with the 'All' option are not supported.)"); return
        self.preset = MPK2Preset(data=data)
        self.current_file = path
        self.update_preset_label(); self.refresh_view()
        self.show_status(f"Opened {os.path.basename(path)}", "#3fbf3f")
        self.warn_blank_tail()

    def save_preset(self):
        """File > Save: back into the file it was opened from; a preset from the keyboard asks for a name."""
        if self.current_file and self.preset.sysex_data:
            self.write_preset_file(self.current_file)
        else:
            self.save_preset_to_file()

    def save_preset_to_file(self):
        """File > Save as..."""
        if not self.preset.sysex_data: messagebox.showerror("Error", "No data to save."); return
        if self.current_file:
            folder, default = os.path.split(self.current_file)
        else:
            folder, default = None, (self.preset.get_preset_name().strip() or "preset") + ".syx"
        path = filedialog.asksaveasfilename(defaultextension=".syx", initialfile=default, initialdir=folder,
                                            filetypes=[("SysEx files", "*.syx")])
        if path: self.write_preset_file(path)

    def write_preset_file(self, path):
        try:
            with open(path, "wb") as fh: fh.write(self.preset.sysex_data)
        except OSError as e:
            messagebox.showerror("Error", f"Cannot save the file: {e}"); return
        self.current_file = path
        self.update_preset_label()
        self.show_status(f"Saved {os.path.basename(path)}", "#3fbf3f")

    def update_preset_label(self):
        p = self.preset
        self.preset_label.configure(text=f"{p.get_preset_name().strip() or '-'}  \u00b7  memory {p.get_preset_number()}")
        name = os.path.basename(self.current_file) if self.current_file else None
        self.title(f"{APP_TITLE} - {name}" if name else APP_TITLE)

    def edit_preset_info(self):
        if self.require_preset(): PresetInfoWindow(self)

    def open_help(self, page=None):
        """One Help window: a second click brings it to the front."""
        w = self.help_window
        if w is not None and w.winfo_exists():
            if page: w.tabs.set(page)
            w.deiconify(); w.lift(); w.focus_force(); return
        self.help_window = HelpWindow(self, page)

    def edit_preset_settings(self):
        if self.require_preset(): PresetSettingsWindow(self)

    def toggle_load_after_send(self):
        self.remember("load_after_send", bool(self.autoselect_var.get()))

    def remember(self, key, value):
        """Store a user choice in the settings file (kept between sessions)."""
        self.settings[key] = value
        try: save_json(os.path.join(self.config_dir, SETTINGS_FILE), self.settings)
        except OSError: pass

    # --- diagnostics -------------------------------------------------------------
    def set_debug(self, on):
        logging.getLogger().setLevel(logging.DEBUG if on else logging.INFO)
        self.settings["debug"] = bool(on)
        try: save_json(os.path.join(self.config_dir, SETTINGS_FILE), self.settings)
        except OSError: pass
        log.info("Detailed log %s", "on" if on else "off")

    def diagnostics_text(self):
        import platform
        ins, outs = self.list_ports() if self.listen_port is None and self.sending is None else ([], [])
        lines = [
            f"{APP_TITLE}",
            f"System: {platform.platform()} ({platform.machine()}), Python {sys.version.split()[0]}",
            f"Libraries: python-rtmidi {getattr(rtmidi, '__version__', 'missing')}, customtkinter {ctk.__version__}, Tk {self.tk.call('info', 'patchlevel')}",
            f"Screen scaling: {self.winfo_fpixels('1i') / 72:.2f}x, window {self.winfo_width()}x{self.winfo_height()}",
            f"Layout: {'calibrated by you' if getattr(self, 'layout_is_custom', False) else 'original'}",
            f"Selected ports: in={self.midi_in_name!r} out={self.midi_out_name!r}",
            f"Input ports:  {ins}",
            f"Output ports: {outs}",
            f"Preset: {self.preset.get_preset_name()!r} #{self.preset.get_preset_number()} {self.preset.get_model()}" if self.preset.sysex_data else "Preset: none",
            f"Log file: {LOG_FILE}",
            "",
            "---- last 60 log lines ----",
        ]
        try:
            with open(LOG_FILE, encoding="utf-8", errors="replace") as fh:
                lines += [l.rstrip("\n") for l in fh.readlines()[-60:]]
        except OSError as e:
            lines.append(f"(cannot read the log: {e})")
        return "\n".join(lines)

    def on_closing(self):
        log.info("Closing")
        faulthandler.cancel_dump_traceback_later()
        if self.listen_port is not None: self.stop_listening()
        self.destroy()
        if sys.platform == "win32":
            # Do not wait for MIDI port destructors, which can hang in the Windows driver;
            # Windows releases the MIDI ports when the process ends.
            logging.shutdown()
            os._exit(0)


def main():
    setup_logging()
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    App().mainloop()


if __name__ == "__main__":
    main()
