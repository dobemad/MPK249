# File: mpk249_gui.py
"""AKAI MPK249 Visual Preset Editor - one app for Windows and macOS.

Run from source:  pip install customtkinter pillow python-rtmidi
                  python mpk249_gui.py
Keep mpk2_preset.py, mpk2_midi.py, mpk2_layout.py, mpk2_vector.py, layout.json
and keyboard.jpg in the same folder.
"""
import faulthandler
import queue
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
                         key2_map_rev, daw_names, note_map_rev)
from mpk2_midi import SysexAssembler, find_mpk_ports, is_preset_dump, select_preset_message, MODEL_IDS
from mpk2_layout import (Layout, fit, resource_path, user_config_dir, load_json, save_json,
                         SETTINGS_FILE)
import mpk2_vector
from mpk2_setlist import (Setlist, Entry, SetlistError, SetlistPlayer, is_sysex_port,
                          VIRTUAL_PORT_NAME)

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
SETLIST_GAP = 0.03  # seconds between RAM writes, as Send live
LOAD_DELAY = 1.5   # seconds the keyboard needs to store a received preset before it can be selected
LEGEND = {"ProgramBank": "PGB", "AFTERTOUCH": "AFT", "INC_DEC1": "ID1", "INC_DEC2": "ID2",
          "Keystroke": "KEY", "ProgBank": "PGB"}


log = logging.getLogger("mpk249")
LOG_FILE = os.path.join(user_config_dir(), "mpk249_editor.log")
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
        self.title("Preset Info")
        frame = ctk.CTkFrame(self); frame.pack(padx=20, pady=20, fill="both", expand=True)
        ctk.CTkLabel(frame, text="Name (max 8 characters):").grid(row=0, column=0, padx=5, pady=8, sticky="w")
        self.name_entry = ctk.CTkEntry(frame, width=140)
        self.name_entry.insert(0, parent.preset.get_preset_name())
        self.name_entry.grid(row=0, column=1, padx=5, pady=8, sticky="ew")
        ctk.CTkLabel(frame, text="Preset number (1-30):").grid(row=1, column=0, padx=5, pady=8, sticky="w")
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


class SetlistEntryDialog(ctk.CTkToplevel):
    """Add or change one setlist entry: which Program Change loads which layout."""

    def __init__(self, parent, setlist, entry=None, on_done=None):
        super().__init__(parent)
        self.setlist, self.entry, self.on_done = setlist, entry, on_done
        self.title("Setlist entry")
        f = ctk.CTkFrame(self); f.pack(padx=20, pady=20, fill="both", expand=True)
        program = entry.program if entry else (setlist.next_free_program() or 1)
        rows = [("Program Change (1-128):", "program"), ("Label:", "label"), ("Load:", "mode"),
                ("Preset file (.syx):", "file"), ("Stored preset (1-30):", "slot"), ("Screen name (max 8):", "display")]
        for i, (text, _) in enumerate(rows):
            ctk.CTkLabel(f, text=text).grid(row=i, column=0, padx=5, pady=6, sticky="w")
        self.program = ctk.CTkEntry(f, width=80); self.program.insert(0, str(program)); self.program.grid(row=0, column=1, padx=5, pady=6, sticky="w")
        self.label = ctk.CTkEntry(f, width=240); self.label.insert(0, entry.label if entry else ""); self.label.grid(row=1, column=1, columnspan=2, padx=5, pady=6, sticky="ew")
        self.mode = ctk.StringVar(value="Preset file, live (instant, not saved)" if not entry or entry.mode == "live" else "Stored preset on the keyboard")
        ctk.CTkOptionMenu(f, variable=self.mode, width=300, command=lambda _: self.update_mode(),
                          values=["Preset file, live (instant, not saved)", "Stored preset on the keyboard"]).grid(
            row=2, column=1, columnspan=2, padx=5, pady=6, sticky="ew")
        self.file = ctk.CTkEntry(f, width=240)
        if entry and entry.file: self.file.insert(0, entry.file)
        self.file.grid(row=3, column=1, padx=5, pady=6, sticky="ew")
        self.browse = ctk.CTkButton(f, text="Browse...", width=80, command=self.pick_file); self.browse.grid(row=3, column=2, padx=5, pady=6)
        self.slot = ctk.StringVar(value=str(entry.slot if entry and entry.slot else 1))
        self.slot_menu = ctk.CTkOptionMenu(f, variable=self.slot, values=[str(i) for i in range(1, 31)], width=80)
        self.slot_menu.grid(row=4, column=1, padx=5, pady=6, sticky="w")
        self.display = ctk.CTkEntry(f, width=120); self.display.insert(0, entry.display if entry else ""); self.display.grid(row=5, column=1, padx=5, pady=6, sticky="w")
        b = ctk.CTkFrame(self); b.pack(padx=20, pady=(0, 20), fill="x")
        ctk.CTkButton(b, text="OK", command=self.ok).pack(side="left", expand=True, padx=5)
        ctk.CTkButton(b, text="Cancel", command=self.destroy, fg_color="gray").pack(side="right", expand=True, padx=5)
        self.update_mode()
        modal(self, parent)

    def is_live(self):
        return self.mode.get().startswith("Preset file")

    def update_mode(self):
        live = self.is_live()
        for w in (self.file, self.browse, self.display):
            w.configure(state="normal" if live else "disabled")
        self.slot_menu.configure(state="disabled" if live else "normal")

    def pick_file(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("SysEx files", "*.syx"), ("All files", "*.*")])
        if path:
            self.file.delete(0, "end"); self.file.insert(0, self.setlist.relative(path))
            if not self.label.get():
                self.label.insert(0, os.path.splitext(os.path.basename(path))[0])

    def ok(self):
        try:
            program = int(self.program.get())
            new = Entry(program, self.label.get().strip(), "live" if self.is_live() else "slot",
                        self.file.get().strip() or None, int(self.slot.get()) if not self.is_live() else None,
                        self.display.get().strip() if self.is_live() else "")
            if not self.display.get().isascii():
                raise SetlistError("the screen name must use plain letters and numbers (ASCII)")
            other = self.setlist.entry_for(program)
            if other is not None and other is not self.entry:
                raise SetlistError(f"program {program} is already used by '{other.label or other.describe()}'")
            if new.mode == "live":
                self.setlist.messages_for(new)         # the file must be a readable MPK249 preset
        except ValueError as e:
            messagebox.showerror("Setlist", str(e) if isinstance(e, SetlistError) else "Program must be a number 1-128.", parent=self); return
        if self.entry is not None:
            self.setlist.remove(self.entry.program)
        self.setlist.add(new)
        self.destroy()
        if self.on_done: self.on_done()


class SetlistWindow(ctk.CTkToplevel):
    """Setlist mode: a Program Change from the DAW loads a layout on the keyboard.

    The DAW sends the Program Change on another MIDI port (loopMIDI on Windows, the IAC
    bus or the app's own virtual port on macOS). Only the keyboard's 4th port OUTPUT is
    opened, never its input: on Windows the two must not be open together.
    """
    VIRTUAL = f"Virtual port '{VIRTUAL_PORT_NAME}' (created by this app)"

    def __init__(self, parent):
        super().__init__(parent)
        self.app = parent
        self.title("Setlist - layouts on the fly")
        self.geometry("720x560")
        self.minsize(600, 420)
        self.setlist = Setlist()
        self.player = None
        self.midi_in = self.midi_out = None
        self.events = queue.Queue()
        self.out_lock = threading.Lock()

        top = ctk.CTkFrame(self); top.pack(fill="x", padx=12, pady=(12, 6))
        ctk.CTkLabel(top, text="Listen for Program Change on:").grid(row=0, column=0, padx=5, pady=6, sticky="w")
        self.in_var = ctk.StringVar()
        self.in_menu = ctk.CTkOptionMenu(top, variable=self.in_var, values=["-"], width=330, dynamic_resizing=False)
        self.in_menu.grid(row=0, column=1, padx=5, pady=6, sticky="ew")
        ctk.CTkButton(top, text="Refresh", width=70, command=self.fill_ports).grid(row=0, column=2, padx=5, pady=6)
        ctk.CTkLabel(top, text="MIDI channel:").grid(row=1, column=0, padx=5, pady=6, sticky="w")
        self.chan_var = ctk.StringVar(value="Any")
        ctk.CTkOptionMenu(top, variable=self.chan_var, values=["Any"] + [str(i) for i in range(1, 17)], width=90,
                          command=self.set_channel).grid(row=1, column=1, padx=5, pady=6, sticky="w")
        top.grid_columnconfigure(1, weight=1)

        self.title_label = ctk.CTkLabel(self, text="New setlist", font=ctk.CTkFont(size=14, weight="bold"), anchor="w")
        self.title_label.pack(fill="x", padx=16)
        self.rows = ctk.CTkScrollableFrame(self); self.rows.pack(fill="both", expand=True, padx=12, pady=6)

        edit = ctk.CTkFrame(self); edit.pack(fill="x", padx=12, pady=4)
        for text, cmd in [("Add...", self.add_entry), ("Add editor preset...", self.add_current),
                          ("Open...", self.open_setlist), ("Save", self.save_setlist), ("Save as...", self.save_as)]:
            ctk.CTkButton(edit, text=text, command=cmd, width=110).pack(side="left", padx=4, pady=6)

        run = ctk.CTkFrame(self); run.pack(fill="x", padx=12, pady=(4, 12))
        self.start_button = ctk.CTkButton(run, text="Start", width=110, command=self.toggle, fg_color="#2e8b57")
        self.start_button.pack(side="left", padx=4, pady=6)
        self.status = ctk.CTkLabel(run, text="Stopped.", text_color="gray", anchor="w", justify="left")
        self.status.pack(side="left", padx=10, fill="x", expand=True)

        self.fill_ports()
        last = self.app.settings.get("setlist_file")
        if last and os.path.exists(last):
            self.load(last)
        self.refresh_rows()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(100, self._poll_events)

    # --- ports ---------------------------------------------------------------
    def input_choices(self):
        ins, _ = self.app.list_ports()
        names = [n for n in ins if not is_sysex_port(n)]
        if sys.platform != "win32":
            names.insert(0, self.VIRTUAL)       # rtmidi cannot create virtual ports on Windows
        return names

    def fill_ports(self):
        names = self.input_choices()
        self.in_menu.configure(values=names or ["(no MIDI input: on Windows install loopMIDI)"])
        saved = self.app.settings.get("setlist_input")
        self.in_var.set(saved if saved in names else (names[0] if names else "(no MIDI input: on Windows install loopMIDI)"))

    def set_channel(self, value):
        self.setlist.channel = 0 if value == "Any" else int(value)

    # --- list ------------------------------------------------------------------
    def refresh_rows(self):
        for w in self.rows.winfo_children():
            w.destroy()
        if not self.setlist.entries:
            ctk.CTkLabel(self.rows, text="Empty setlist. Add a preset file (live) or a stored preset for each Program Change.",
                         text_color="gray").pack(padx=8, pady=20)
        current = self.player.current if self.player else None
        for e in self.setlist.entries:
            row = ctk.CTkFrame(self.rows, fg_color="#1f4f7a" if e is current else "transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=f"PC {e.program:>3}", width=60, anchor="w", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=6)
            ctk.CTkLabel(row, text=e.label or "-", width=150, anchor="w").pack(side="left", padx=4)
            ctk.CTkLabel(row, text=e.describe(), anchor="w", text_color="gray70").pack(side="left", padx=4, fill="x", expand=True)
            ctk.CTkButton(row, text="Remove", width=64, fg_color="gray30", command=lambda p=e.program: self.remove(p)).pack(side="right", padx=3)
            ctk.CTkButton(row, text="Edit", width=50, fg_color="gray30", command=lambda x=e: self.edit_entry(x)).pack(side="right", padx=3)
            ctk.CTkButton(row, text="Try", width=50, command=lambda p=e.program: self.try_entry(p)).pack(side="right", padx=3)
        name = os.path.basename(self.setlist.path) if self.setlist.path else "New setlist"
        self.title_label.configure(text=f"{name}  ({len(self.setlist.entries)} layouts)")
        self.chan_var.set("Any" if not self.setlist.channel else str(self.setlist.channel))

    def add_entry(self):
        SetlistEntryDialog(self, self.setlist, on_done=self.refresh_rows)

    def edit_entry(self, entry):
        SetlistEntryDialog(self, self.setlist, entry, on_done=self.refresh_rows)

    def remove(self, program):
        self.setlist.remove(program); self.refresh_rows()

    def add_current(self):
        """Save the preset open in the editor as a .syx and add it to the setlist."""
        data = self.app.preset.sysex_data
        if not data or not is_preset_dump(bytes(data)):
            messagebox.showinfo("Setlist", "Open a preset in the editor first (from the keyboard or a file).", parent=self); return
        name = self.app.preset.get_preset_name() or "layout"
        path = filedialog.asksaveasfilename(parent=self, title="Save the layout for the setlist", defaultextension=".syx",
                                            initialdir=self.setlist.base_dir(), initialfile=f"{name}.syx",
                                            filetypes=[("SysEx files", "*.syx")])
        if not path: return
        with open(path, "wb") as fh:
            fh.write(bytes(data))
        program = self.setlist.next_free_program()
        if program is None:
            messagebox.showerror("Setlist", "All 128 programs are used.", parent=self); return
        self.setlist.add(Entry(program, name, "live", self.setlist.relative(path)))
        self.refresh_rows()

    def load(self, path):
        try:
            self.setlist = Setlist.load(path)
        except (OSError, ValueError) as e:
            messagebox.showerror("Setlist", f"Cannot open {os.path.basename(path)}:\n{e}", parent=self); return False
        problems = self.setlist.check_files()
        if problems:
            messagebox.showwarning("Setlist", "Some layouts cannot be loaded:\n\n" + "\n".join(problems[:10]), parent=self)
        self.remember(setlist_file=self.setlist.path)
        if self.player: self.player.setlist = self.setlist
        return True

    def open_setlist(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("Setlist", "*.json"), ("All files", "*.*")])
        if path and self.load(path):
            self.refresh_rows()

    def save_setlist(self):
        if not self.setlist.path: return self.save_as()
        self._save(self.setlist.path)

    def save_as(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".json", filetypes=[("Setlist", "*.json")],
                                            initialfile="setlist.json")
        if path: self._save(path)

    def _save(self, path):
        try:
            self.setlist.save(path)
        except OSError as e:
            messagebox.showerror("Setlist", f"Cannot save: {e}", parent=self); return
        self.remember(setlist_file=self.setlist.path)
        self.refresh_rows()

    def remember(self, **values):
        self.app.settings.update(values)
        try: save_json(os.path.join(self.app.config_dir, SETTINGS_FILE), self.app.settings)
        except OSError: pass

    # --- run ---------------------------------------------------------------------
    def send(self, messages):
        """Worker thread: write the SysEx to the keyboard's 4th port (kept open while running)."""
        with self.out_lock:
            port, opened_here = self.midi_out, False
            if port is None:                     # "Try" while stopped: open the output just for this
                port = rtmidi.MidiOut(); outs = port.get_ports()
                if self.app.midi_out_name not in outs:
                    raise RuntimeError("MPK keyboard output port not found")
                port.open_port(outs.index(self.app.midi_out_name)); opened_here = True
            try:
                for i, msg in enumerate(messages):
                    port.send_message(msg)
                    if i < len(messages) - 1:
                        time.sleep(SETLIST_GAP)   # same pause as Send live: the keyboard needs it
            finally:
                if opened_here:
                    port.close_port()

    def on_event(self, kind, what, detail):
        self.events.put((kind, what, detail, time.monotonic()))

    def _poll_events(self):
        try:
            while True:
                kind, what, detail, _ = self.events.get_nowait()
                if kind == "applied":
                    log.info("Setlist: PC %d -> %s", what.program, what.describe())
                    self.status.configure(text=f"PC {what.program}: {what.label or what.describe()} is on the keyboard", text_color="#3fbf3f")
                    self.refresh_rows()
                elif kind == "unknown":
                    self.status.configure(text=f"PC {what} is not in the setlist: keyboard unchanged", text_color="orange")
                elif kind == "error":
                    log.warning("Setlist: PC %d failed: %s", what.program, detail)
                    self.status.configure(text=f"PC {what.program} failed: {detail}", text_color="#ff6b6b")
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(100, self._poll_events)

    def try_entry(self, program):
        if self.app.sending is not None or self.app.listen_port is not None:
            messagebox.showinfo("Setlist", "Wait for the current Get or Send to finish.", parent=self); return
        if not self.app.midi_out_name: self.app.detect_ports()
        if not self.app.midi_out_name:
            messagebox.showerror("Setlist", "MPK keyboard output port not found.", parent=self); return
        (self.player or SetlistPlayer(self.setlist, self.send, self.on_event)).request(program)

    def toggle(self):
        if self.player: self.stop()
        else: self.start()

    def start(self):
        if rtmidi is None:
            messagebox.showerror("Setlist", "python-rtmidi is not installed.", parent=self); return
        if self.app.sending is not None or self.app.listen_port is not None:
            messagebox.showinfo("Setlist", "Wait for the current Get or Send to finish.", parent=self); return
        if not self.setlist.entries:
            messagebox.showinfo("Setlist", "Add at least one layout first.", parent=self); return
        if not self.app.midi_out_name: self.app.detect_ports()
        if not self.app.midi_out_name:
            messagebox.showerror("Setlist", "MPK keyboard output port not found.", parent=self); return
        source = self.in_var.get()
        if source != self.VIRTUAL and is_sysex_port(source):
            messagebox.showerror("Setlist", "This is the keyboard's SysEx port: choose the port your DAW sends to.", parent=self); return
        try:
            mo = rtmidi.MidiOut(); outs = mo.get_ports()
            if self.app.midi_out_name not in outs:
                raise RuntimeError(f"'{self.app.midi_out_name}' not found")
            mo.open_port(outs.index(self.app.midi_out_name)); self.midi_out = mo
            mi = rtmidi.MidiIn()
            mi.ignore_types(sysex=True, timing=True, active_sense=True)
            if source == self.VIRTUAL:
                mi.open_virtual_port(VIRTUAL_PORT_NAME)
            else:
                ins = mi.get_ports()
                if source not in ins:
                    raise RuntimeError(f"input '{source}' not found")
                mi.open_port(ins.index(source))
            self.midi_in = mi
        except Exception as e:
            log.exception("Setlist: cannot start")
            self._close_ports()
            self.app._open_error(source if self.midi_out else self.app.midi_out_name, e); return
        self.player = SetlistPlayer(self.setlist, self.send, self.on_event)
        self.midi_in.set_callback(lambda event, _: self.player and self.player.handle_midi(event[0]))
        self.remember(setlist_input=source)
        log.info("Setlist: started, listening on %r, sending to %r", source, self.app.midi_out_name)
        self.app.set_setlist_running(True)
        self.start_button.configure(text="Stop", fg_color="#b03a3a")
        self.status.configure(text=f"Listening on {source}. Send a Program Change from your DAW.", text_color="#4aa8ff")
        self.in_menu.configure(state="disabled")

    def stop(self):
        self.player = None
        self._close_ports()
        self.app.set_setlist_running(False)
        self.start_button.configure(text="Start", fg_color="#2e8b57")
        self.status.configure(text="Stopped.", text_color="gray")
        self.in_menu.configure(state="normal")
        log.info("Setlist: stopped")
        self.refresh_rows()

    def _close_ports(self):
        mi, mo, self.midi_in, self.midi_out = self.midi_in, self.midi_out, None, None

        def close():
            for port in (mi, mo):
                if port is None: continue
                try:
                    if port is mi: port.cancel_callback()
                    port.close_port()
                except Exception:
                    log.exception("Setlist: error closing a port")
        # Closing can hang in the Windows driver: never on the GUI thread.
        threading.Thread(target=close, daemon=True).start()

    def close(self):
        if self.player: self.stop()
        self.app.setlist_window = None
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
        self.widgets = {}
        frame = ctk.CTkFrame(self); frame.pack(padx=10, pady=10, fill="both", expand=True)
        self.build_fields(frame, self.FIELDS[self.kind])
        buttons = ctk.CTkFrame(self); buttons.pack(padx=10, pady=(0, 10), fill="x")
        ctk.CTkButton(buttons, text="Save", command=self.save_changes).pack(side="left", expand=True, padx=5)
        ctk.CTkButton(buttons, text="Cancel", command=self.destroy, fg_color="gray").pack(side="right", expand=True, padx=5)
        self.populate_data()
        self.bind("<Escape>", lambda e: self.destroy())
        modal(self, parent)

    def build_fields(self, parent, field_names):
        for i, field in enumerate(field_names):
            ctk.CTkLabel(parent, text=f"{field.replace('_', ' ').capitalize()}:").grid(row=i, column=0, padx=5, pady=4, sticky="w")
            if field == "note":
                note_frame = ctk.CTkFrame(parent, fg_color="transparent"); note_frame.grid(row=i, column=1, padx=5, pady=4, sticky="ew")
                self.widgets["note_name"] = ctk.CTkOptionMenu(note_frame, values=self.NOTE_NAMES, width=70)
                self.widgets["note_name"].pack(side="left", expand=True, fill="x", padx=(0, 5))
                self.widgets["note_octave"] = ctk.CTkOptionMenu(note_frame, values=[str(o) for o in range(-1, 10)], width=70)
                self.widgets["note_octave"].pack(side="left", expand=True, fill="x")
                continue
            if field == "type": widget = ctk.CTkOptionMenu(parent, values=self.TYPES[self.kind])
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
        if "note_name" in self.widgets:
            new_data["note"] = f"{self.widgets['note_name'].get()}{self.widgets['note_octave'].get()}"
        for field, widget in self.widgets.items():
            if field in ("note_name", "note_octave"): continue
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
        self.setlist_window = None
        self.setlist_running = False

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        top = ctk.CTkFrame(self); top.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 4))
        for text, cmd in [("Load from File...", self.load_preset_from_file), ("Save to File...", self.save_preset_to_file),
                          ("Preset Info", self.edit_preset_info), ("Set Pads", self.open_pad_mapper),
                          ("Set MIDI Chn", self.open_channel_mapper), ("Clone Bank", self.open_bank_cloner),
                          ("Setlist...", self.open_setlist)]:
            ctk.CTkButton(top, text=text, command=cmd, width=110).pack(side="left", padx=4, pady=6)
        self.preset_label = ctk.CTkLabel(top, text="No preset loaded", font=ctk.CTkFont(size=14, weight="bold"))
        self.preset_label.pack(side="left", padx=16, pady=6)

        midi = ctk.CTkFrame(self); midi.grid(row=1, column=0, sticky="ew", padx=10, pady=4)
        self.get_button = ctk.CTkButton(midi, text="Get from Keyboard", command=self.get_preset_from_keyboard, width=140)
        self.get_button.pack(side="left", padx=4, pady=6)
        self.get_live_button = ctk.CTkButton(midi, text="Get live", command=self.get_live, width=90)
        self.get_live_button.pack(side="left", padx=4, pady=6)
        # Send to Keyboard and its "and load" option sit in one box: the option only affects that button.
        send_box = ctk.CTkFrame(midi, border_width=1, border_color="gray45", corner_radius=8)
        send_box.pack(side="left", padx=4, pady=4)
        self.send_button = ctk.CTkButton(send_box, text="Send to Keyboard", command=self.send_preset_to_keyboard, width=140)
        self.send_button.pack(side="left", padx=(4, 6), pady=4)
        self.load_after_send_var = ctk.BooleanVar(value=self.settings.get("load_after_send", True))
        ctk.CTkCheckBox(send_box, text="and load", variable=self.load_after_send_var, checkbox_width=18, checkbox_height=18,
                        command=self.toggle_load_after_send).pack(side="left", padx=(0, 8), pady=4)
        self.live_button = ctk.CTkButton(midi, text="Send live", command=self.send_live, width=100)
        self.live_button.pack(side="left", padx=4, pady=6)
        self.cancel_button = ctk.CTkButton(midi, text="Cancel", command=self.stop_listening, fg_color="gray", width=80)
        self.calib_button = ctk.CTkButton(midi, text="Align boxes", command=self.toggle_calibration, width=100, fg_color="gray30")
        self.calib_button.pack(side="right", padx=4, pady=6)
        ctk.CTkButton(midi, text="Diagnostics", command=lambda: DiagnosticsWindow(self), width=90, fg_color="gray30").pack(side="right", padx=4, pady=6)
        ctk.CTkButton(midi, text="MIDI Ports...", command=lambda: MidiPortsWindow(self), width=100).pack(side="right", padx=4, pady=6)
        self.status_label = ctk.CTkLabel(midi, text="Looking for the keyboard...", text_color="gray", anchor="w")
        self.status_label.pack(side="left", padx=10, pady=6, fill="x", expand=True)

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
            self.view.grid(row=2, column=0, sticky="nsew", padx=10, pady=(4, 10))
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError) as e:
            ctk.CTkLabel(self, text=f"Cannot load layout.json: {e}", text_color="orange",
                         font=ctk.CTkFont(size=16)).grid(row=2, column=0, sticky="nsew")

        self._initial_geometry()
        self.bind_all("<KeyPress>", self._on_key, add="+")
        self.bind("<F12>", lambda e: self.toggle_calibration())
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
            self.show_status(f"Only one MPK port found (in: {in_name or '-'}, out: {out_name or '-'}). Use MIDI Ports...", "orange")
        else:
            self.show_status("MPK keyboard not found. Connect it (USB) or choose the ports in MIDI Ports...", "orange")

    def _open_error(self, port, e):
        hint = ("\n\nOn Windows a MIDI port can be used by one program at a time: close Ableton or other "
                "MIDI software, or disable this port in its MIDI preferences, then try again.") if sys.platform == "win32" else ""
        messagebox.showerror("MIDI Error", f"Cannot open '{port}': {e}{hint}")

    # --- receive -----------------------------------------------------------
    # MIDI on Windows: the MPK249's 4th port must not have its input and its output
    # open at the same time (the app stops responding). So each operation opens only
    # the port it needs, and the input is closed in the background before a Send.
    def _enable_midi_buttons(self):
        state = "disabled" if self.setlist_running else "normal"
        for b in (self.get_button, self.send_button, self.live_button, self.get_live_button):
            b.configure(state=state)

    def set_setlist_running(self, on):
        """While the setlist runs it owns the keyboard's output port: Get and Send wait."""
        self.setlist_running = on
        self._enable_midi_buttons()
        if on:
            self.show_status("Setlist running: Get and Send are paused until you press Stop.", "#4aa8ff")
        else:
            self.set_ports(self.midi_in_name, self.midi_out_name)

    def open_setlist(self):
        if self.setlist_window is not None and self.setlist_window.winfo_exists():
            self.setlist_window.lift(); self.setlist_window.focus_force(); return
        if rtmidi is not None and not (self.midi_in_name or self.midi_out_name):
            self.detect_ports()
        self.setlist_window = SetlistWindow(self)

    def get_preset_from_keyboard(self):
        if self.setlist_running: return
        log.info("Get: button pressed")
        if self.listen_port is not None or self.sending is not None: return
        if not self.midi_in_name: self.detect_ports()
        if not self.midi_in_name:
            messagebox.showerror("MIDI Error", "MPK keyboard input port not found.\nConnect the keyboard or pick the port in MIDI Ports..."); return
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
        self.get_button.configure(state="disabled"); self.send_button.configure(state="disabled"); self.live_button.configure(state="disabled"); self.get_live_button.configure(state="disabled")
        self.cancel_button.pack(side="left", padx=4, pady=6, after=self.send_button.master)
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
            self._enable_midi_buttons()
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
        self.update_preset_label(); self.refresh_view()
        self.after(1000, lambda: log.info("GUI alive 1 s after the preset was shown"))
        self.after(5000, lambda: log.info("GUI alive 5 s after the preset was shown"))
        self.show_status(f"Preset received ({len(sysex_bytes)} bytes).", "#3fbf3f")
        self.warn_blank_tail()

    def warn_blank_tail(self):
        if tail_is_blank(self.preset.sysex_data):
            log.warning("Preset '%s' has a blank end table", self.preset.get_preset_name())
            self.show_status("The end table of this preset is blank (written by an older editor): Send to Keyboard will repair it.", "orange")

    # --- get live (RAM read) ----------------------------------------------------
    # Reads the active preset's RAM with SysEx 0x21. Unlike Get, this needs MIDIIN4 and
    # MIDIOUT4 open together for a moment (send a request, read the answer).
    def get_live(self):
        if self.setlist_running: return
        log.info("Get live: button pressed")
        if self.listen_port is not None or self.sending is not None: return
        if not (self.midi_in_name and self.midi_out_name): self.detect_ports()
        if not (self.midi_in_name and self.midi_out_name):
            messagebox.showerror("MIDI Error", "MPK keyboard ports not found."); return
        self.sending = {"done": False, "error": None, "start": time.monotonic(), "in": self.midi_in_name,
                        "out": self.midi_out_name, "ram": None, "slot": None}
        for b in (self.get_button, self.send_button, self.live_button, self.get_live_button): b.configure(state="disabled")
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
        for b in (self.get_button, self.send_button, self.live_button, self.get_live_button): b.configure(state="normal")
        if job["error"] is not None:
            self.set_ports(self.midi_in_name, self.midi_out_name)
            messagebox.showerror("MIDI Error", f"Get live failed: {job['error']}\n\nDetails: {LOG_FILE}"); return
        slot = job["slot"]
        template, note = self.slot_template(slot), ""
        if template is None:
            template = default_template()
            note = " (a few preset-wide settings could not be read and are defaults: a normal Get of this slot brings them)"
        dump = ram_to_dump(job["ram"], template, slot)
        self.load_preset_from_data(dump, remember=False)
        log.info("Get live: preset #%d shown", slot)
        self.show_status(f"Active preset #{slot} '{self.preset.get_preset_name()}' read from the keyboard.{note}", "#3fbf3f")
        self.warn_blank_tail()

    # --- send --------------------------------------------------------------
    def send_preset_to_keyboard(self):
        if self.setlist_running: return
        log.info("Send: button pressed (sending=%s, listening=%s)", self.sending is not None, self.listen_port is not None)
        if self.sending is not None or self.listen_port is not None: return
        if not self.preset.sysex_data:
            messagebox.showerror("Error", "No preset to send."); return
        data = bytes(self.preset.sysex_data)
        if not is_preset_dump(data):
            messagebox.showerror("Error", "This is not a valid single-preset dump, it will not be sent."); return
        if not self.midi_out_name: self.detect_ports()
        if not self.midi_out_name:
            messagebox.showerror("MIDI Error", "MPK keyboard output port not found.\nConnect the keyboard or pick the port in MIDI Ports..."); return
        num, name = self.preset.get_preset_number(), self.preset.get_preset_name()
        log.info("Send: asking confirmation for preset '%s' #%d", name, num)
        load = bool(self.load_after_send_var.get())
        blank = tail_is_blank(data)
        if not messagebox.askokcancel("Send to Keyboard", f"Write preset '{name}' into slot #{num} of the keyboard?\n"
                                                          f"The preset now in slot #{num} will be replaced."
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
                        "select": [select_preset_message(n, data[3]) for n in (num % 30 + 1, num)] if load else []}
        self.get_button.configure(state="disabled"); self.send_button.configure(state="disabled"); self.live_button.configure(state="disabled"); self.get_live_button.configure(state="disabled")
        self.show_status(f"Sending '{name}' to slot #{num}...", "#4aa8ff")
        threading.Thread(target=self._send_worker, args=(self.sending, self.input_closed, list(data)), daemon=True).start()
        self.after(50, self._send_check, name, num)

    def send_live(self):
        """Write the preset into the RAM of the keyboard's active preset: the change is
        immediate and nothing is saved (re-selecting the preset brings back the stored one)."""
        if self.setlist_running: return
        log.info("Send live: button pressed")
        if self.sending is not None or self.listen_port is not None: return
        if not self.preset.sysex_data:
            messagebox.showerror("Error", "No preset to send."); return
        data = bytes(self.preset.sysex_data)
        if not is_preset_dump(data):
            messagebox.showerror("Error", "This is not a valid single-preset dump, it will not be sent."); return
        if not self.midi_out_name: self.detect_ports()
        if not self.midi_out_name:
            messagebox.showerror("MIDI Error", "MPK keyboard output port not found.\nConnect the keyboard or pick the port in MIDI Ports..."); return
        if data[3] != 0x24:
            messagebox.showinfo("Send live", f"Send live has only been measured on the MPK249; this preset is for the "
                                f"{MODEL_IDS.get(data[3], 'unknown model')}. Use Send to Keyboard (with Load after Send)."); return
        name = self.preset.get_preset_name()
        msgs = live_messages(data, data[3])
        log.info("Send live: preset '%s', %d messages, to '%s'", name, len(msgs), self.midi_out_name)
        self.save_debug_copy("last_sent_live.syx", data)
        self.sending = {"done": False, "error": None, "port_name": self.midi_out_name, "start": time.monotonic(),
                        "select": [], "live": True}
        self.get_button.configure(state="disabled"); self.send_button.configure(state="disabled"); self.live_button.configure(state="disabled"); self.get_live_button.configure(state="disabled")
        self.show_status(f"Sending '{name}' live...", "#4aa8ff")
        threading.Thread(target=self._send_worker, args=(self.sending, self.input_closed, msgs), daemon=True).start()
        self.after(50, self._send_check, name, None)

    @staticmethod
    def _send_worker(job, input_closed, message):
        port = None
        try:
            if not input_closed.wait(5):
                log.warning("Send: the input port is still closing, sending anyway")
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
                # give it time to store the dump, step to the next slot and back to reload it.
                time.sleep(LOAD_DELAY)
                for msg in job["select"]:
                    port.send_message(msg); log.info("Send: select %s", " ".join(f"{b:02X}" for b in msg))
                    time.sleep(0.3)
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
        self._enable_midi_buttons()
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
            self.show_status(f"Preset '{name}' is now playing on the keyboard (not saved: SAVE on the keyboard would "
                             f"store it in the active slot) ({took:.1f} s).", "#3fbf3f")
            return
        loaded = " and loaded" if job["select"] else ""
        self.show_status(f"Preset '{name}' sent to slot #{num}{loaded} on {job['port_name']} ({took:.1f} s).", "#3fbf3f")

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
        self.calib_button.configure(text="Done aligning" if on else "Align boxes", fg_color=CALIB_OUTLINE if on else "gray30",
                                    text_color="black" if on else "white")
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
        self.update_preset_label(); self.refresh_view()
        self.show_status(f"Loaded {os.path.basename(path)}", "#3fbf3f")
        self.warn_blank_tail()

    def save_preset_to_file(self):
        if not self.preset.sysex_data: messagebox.showerror("Error", "No data to save."); return
        default = (self.preset.get_preset_name().strip() or "preset") + ".syx"
        path = filedialog.asksaveasfilename(defaultextension=".syx", initialfile=default, filetypes=[("SysEx files", "*.syx")])
        if not path: return
        try:
            with open(path, "wb") as fh: fh.write(self.preset.sysex_data)
            self.show_status(f"Saved {os.path.basename(path)}", "#3fbf3f")
        except OSError as e:
            messagebox.showerror("Error", f"Cannot save the file: {e}")

    def update_preset_label(self):
        p = self.preset
        self.preset_label.configure(text=f"'{p.get_preset_name()}'  #{p.get_preset_number()}  ({p.get_model()})")

    def edit_preset_info(self):
        if self.require_preset(): PresetInfoWindow(self)

    def toggle_load_after_send(self):
        self.settings["load_after_send"] = bool(self.load_after_send_var.get())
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
        if self.setlist_window is not None and self.setlist_window.winfo_exists(): self.setlist_window.close()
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
