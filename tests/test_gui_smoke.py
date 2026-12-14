"""GUI smoke test: starts the real window with a fake MIDI driver.

It catches event loops that keep firing on their own (like the hover loop that
froze the app on Windows), a window that stops responding, and broken Get/Send.
Runs on the Windows and Mac build runners and on Linux under xvfb.
"""
import os
import sys
import time

import pytest

tk = pytest.importorskip("tkinter")
pytest.importorskip("customtkinter")
if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
    pytest.skip("no display (run with xvfb-run)", allow_module_level=True)

from conftest import make_dump  # noqa: E402

INS = ["MPK249 0", "MIDIIN2 (MPK249) 1", "MIDIIN3 (MPK249) 2", "MIDIIN4 (MPK249) 3"]
OUTS = ["Microsoft GS Wavetable Synth 0", "MPK249 1", "MIDIOUT2 (MPK249) 2", "MIDIOUT3 (MPK249) 3", "MIDIOUT4 (MPK249) 4"]


class FakeDriver:
    def __init__(self):
        self.state = {"in": 0, "out": 0, "both": False}
        self.inputs, self.sent = [], []
        self.responder = None   # fn(sent bytes) -> answers queued on the last input
        drv = self

        class MidiIn:
            def __init__(self): self.queue = []; drv.inputs.append(self)
            def get_ports(self): return INS
            def ignore_types(self, **k): pass
            def open_port(self, i):
                drv.state["in"] += 1; drv.state["both"] |= drv.state["out"] > 0
            def get_message(self): return (self.queue.pop(0), 0.0) if self.queue else None
            def close_port(self): drv.state["in"] -= 1

        class MidiOut:
            def get_ports(self): return OUTS
            def open_port(self, i):
                drv.state["out"] += 1; drv.state["both"] |= drv.state["in"] > 0
            def send_message(self, m):
                drv.sent.append(bytes(m))
                if drv.responder and drv.inputs:
                    for answer in drv.responder(bytes(m)): drv.inputs[-1].queue.append(list(answer))
            def close_port(self): drv.state["out"] -= 1

        self.MidiIn, self.MidiOut = MidiIn, MidiOut


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path)); monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    import mpk249_gui as g
    driver = FakeDriver()
    monkeypatch.setattr(g, "rtmidi", driver)
    monkeypatch.setattr(g.messagebox, "askokcancel", lambda *a, **k: True)
    errors = []
    monkeypatch.setattr(g.messagebox, "showerror", lambda *a, **k: errors.append(a))
    # On Windows a new Tk() in the same process sometimes fails with
    # "invalid command name tcl_findLibrary" (a Tcl init race). Try again.
    for attempt in range(3):
        try:
            a = g.App()
            break
        except tk.TclError:
            if attempt == 2:
                raise
            time.sleep(0.5)
    a.geometry("1200x800+0+0")
    a.report_callback_exception = lambda *exc: errors.append(exc)
    a.driver, a.errors, a.g = driver, errors, g
    pump(a, 0.5)
    yield a
    a.destroy()


def autoselect(app):
    """The 'select after send' option (named autoselect_var once the menus are reorganised)."""
    return getattr(app, "autoselect_var", None) or app.load_after_send_var


def pump(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.update(); time.sleep(0.01)


def wait_for(app, cond, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.update()
        if cond(): return True
        time.sleep(0.01)
    return False


def test_ports_found(app):
    assert (app.midi_in_name, app.midi_out_name) == ("MIDIIN4 (MPK249) 3", "MIDIOUT4 (MPK249) 4")


def test_get_hover_send_get(app):
    dump = make_dump(number=30)
    app.get_preset_from_keyboard()
    app.driver.inputs[-1].queue += [list(dump[i:i + 1024]) for i in range(0, len(dump), 1024)]
    assert wait_for(app, lambda: app.preset.sysex_data is not None)
    assert app.preset.get_preset_number() == 30

    # Move the mouse over every box, then check that nothing keeps firing on its own.
    v = app.view
    calls = {"n": 0}
    real = v.describe
    v.describe = lambda *a: (calls.__setitem__("n", calls["n"] + 1), real(*a))[1]
    for group in v.GROUPS:
        for _, x, y, w, h in v.layout.boxes(group):
            sx, sy = v.to_screen(x + w / 2, y + h / 2)
            v.event_generate("<Motion>", x=int(sx), y=int(sy), warp=False)
            app.update()
    calls["n"] = 0
    pump(app, 1.0)
    assert calls["n"] == 0, f"{calls['n']} redraws with the mouse standing still: an event loop"

    # The window must stay responsive (no step longer than 0.5 s).
    ticks = []
    def tick():
        ticks.append(time.monotonic()); app.after(20, tick)
    tick(); pump(app, 1.0)
    assert max(b - a for a, b in zip(ticks, ticks[1:])) < 0.5

    autoselect(app).set(False)
    app.send_preset_to_keyboard()
    assert wait_for(app, lambda: app.driver.sent and app.sending is None)
    assert app.driver.sent[0] == bytes(app.preset.sysex_data)
    assert not app.driver.state["both"], "Send without autoselect opened MIDIIN4 and MIDIOUT4 together"

    app.get_preset_from_keyboard()
    app.driver.inputs[-1].queue.append(list(make_dump(number=12)))
    assert wait_for(app, lambda: app.preset.get_preset_number() == 12)
    assert not app.errors


def test_diagnostics_window(app):
    app.load_preset_from_data(make_dump())
    text = app.diagnostics_text()
    assert "MIDIOUT4 (MPK249) 4" in text and "Log file" in text
    w = app.g.DiagnosticsWindow(app); pump(app, 0.3); w.destroy()


def test_drawing(app):
    """The keyboard is drawn as vector graphics, with the preset on its display."""
    app.load_preset_from_data(make_dump(number=7))
    v = app.view
    assert v.style == "vector" and v.find_withtag("lcd")
    assert v.itemcget("lcd0", "text") == "Preset 7"
    assert any(v.type(i) == "oval" for i, (g, _) in v.items.items() if g == "knobs")
    assert len(v.find_withtag("box")) == 8 + 8 + 8 + 16 + 4 + 3 + 5
    assert not app.errors


def test_preset_settings_and_type_fields(app):
    """Preset Settings edits the preset-wide bytes; the control editor greys out fields the Type ignores."""
    dump = bytearray(open(os.path.join(os.path.dirname(__file__), "data", "preset01.syx"), "rb").read())
    app.load_preset_from_data(bytes(dump))
    w = app.g.PresetSettingsWindow(app); pump(app, 0.3)
    size = (w.winfo_width(), w.winfo_height())
    for name, _cols in w.TABS:     # the window keeps its size whatever tab is shown
        w.show_page(name); pump(app, 0.2)
        assert (w.winfo_width(), w.winfo_height()) == size, name
        assert w.pages[name].winfo_ismapped()
    w.show_page(w.TABS[0][0]); pump(app, 0.2)
    assert "Split" not in w.pages and "split" not in w.rows   # MPK249: no split
    f, _label, widget = w.rows["mw_cc"]
    widget.delete(0, "end"); widget.insert(0, "7")
    w.rows["fs1_type"][2].set("Sustain"); w.update_states()
    assert w.rows["fs1_cc"][2].cget("state") == "disabled"
    seq = w.rows["arp_steps"][2]
    seq.toggle(0); assert seq.get()[0] == "x"          # pattern Off: the steps are locked
    w.rows["arp_pattern"][2].set("On"); w.update_states()
    seq.toggle(0); seq.toggle(15)
    assert seq.get() == "-" + "x" * 14 + "-"
    w.save(); pump(app, 0.2)
    assert app.preset.get_settings()["arp_steps"] == "-" + "x" * 14 + "-"
    assert app.preset.get_settings()["mw_cc"] == 7
    assert app.preset.get_settings()["fs1_type"] == "Sustain"

    e = app.g.ControlEditor(app, "switch", 1, "A1"); pump(app, 0.3)
    e.widgets["type"].set("Keystroke"); e.update_states()
    assert e.widgets["key1"].cget("state") == "normal"
    assert e.widgets["cc"].cget("state") == "disabled"
    e.widgets["type"].set("CC"); e.update_states()
    assert e.widgets["cc"].cget("state") == "normal" and e.widgets["key1"].cget("state") == "disabled"
    e.destroy()
    assert not app.errors


def test_help_window_and_tooltips(app):
    app.open_help("Get and Send"); pump(app, 0.3)
    w = app.help_window
    assert w is not None and w.winfo_exists() and w.tabs.get() == "Get and Send"
    app.open_help(); pump(app, 0.1)
    assert app.help_window is w, "a second click must reuse the open Help window"
    w.destroy()

    # The tooltip appears only with the mouse on its widget, and goes away by itself
    # when the mouse is elsewhere, even without a <Leave> (modal dialogs, moved windows).
    b = app.send_button
    tip = app.g.Tooltip(b, "hello")
    tip._show(); pump(app, 0.1)
    assert tip.tip is None, "shown with the mouse elsewhere"
    app.event_generate("<Motion>", warp=True, x=b.winfo_rootx() - app.winfo_rootx() + 10,
                       y=b.winfo_rooty() - app.winfo_rooty() + 10)
    pump(app, 0.2)
    tip._show(); pump(app, 0.1)
    assert tip.tip is not None and tip.tip.winfo_exists()
    assert not tip.tip.wm_attributes("-topmost"), "a tooltip must not stay above other windows"
    app.event_generate("<Motion>", warp=True, x=5, y=app.winfo_height() - 5)
    pump(app, 0.5)
    assert tip.tip is None, "the tooltip stayed on screen with the mouse elsewhere"

    app.load_preset_from_data(make_dump())
    ed = app.g.ControlEditor(app, "switch", 1, "A1"); pump(app, 0.2)
    assert not ed.help_visible and not ed.help_box.winfo_ismapped(), "the help panel starts hidden"
    ed.toggle_help(); pump(app, 0.1)
    assert ed.help_box.winfo_ismapped() and app.settings["editor_help"] is True
    ed.widgets["type"].set("Keystroke"); ed.update_states()
    assert ed.tips["type"].text.startswith("Keystroke:")
    assert ed.help_text.get("1.0", "end").startswith("Keystroke"), "the help panel must follow the Type"
    ed.destroy()
    ed = app.g.ControlEditor(app, "fader", 1, "A1"); pump(app, 0.2)
    assert ed.help_visible, "the last choice (panel open) is remembered"
    ed.widgets["type"].set("AFTERTOUCH"); ed.update_states()
    panel = ed.help_text.get("1.0", "end")
    assert panel.startswith("AFTERTOUCH") and "Min:" in panel and "CC:" not in panel
    ed.toggle_help(); assert app.settings["editor_help"] is False
    ed.destroy()


def test_keyboard_window(app, tmp_path, monkeypatch):
    """Identify, get a stored preset, back up 30, read and write the global settings."""
    glob = bytearray(0x31); glob[2], glob[3], glob[6], glob[7], glob[8], glob[9], glob[0x0B] = 50, 4, 60, 20, 10, 10, 3

    def respond(m):
        if m[:5] == bytes([0xF0, 0x7E, 0x7F, 0x06, 0x01]):
            return [bytes.fromhex("f07e00060247240019000100020000127f7f" "41313233343536373839303132333400f7")]
        if m[4] == 0x12: return [make_dump(number=m[7])]
        if m[4] == 0x20: return [bytes([0xF0, 0x47, 0, 0x24, 0x30, 0, 0x34, 0x31, 0, 0]) + bytes(glob) + b"\xF7"]
        if m[4] == 0x30:
            glob[m[9]] = m[10]
            return [bytes([0xF0, 0x47, 0, 0x24, 0x38, 0, 4, 1, m[8], m[9], 0, 0xF7])]
        return []
    app.driver.responder = respond
    monkeypatch.setattr(app.g, "open_folder", lambda p: None)

    w = app.g.KeyboardWindow(app, "identity")      # Setup > Model and firmware: asks at once
    assert wait_for(app, lambda: w.job is None and "firmware 1" in w.info_label.cget("text"))
    assert "MPK249, firmware 1.02" in w.info_label.cget("text")
    w.close()

    app.get_stored_preset(17)                      # Get > From memory > 17
    assert wait_for(app, lambda: app.sending is None and app.preset.sysex_data is not None)
    assert app.preset.get_preset_number() == 17

    monkeypatch.setattr(app.g.filedialog, "askdirectory", lambda **k: str(tmp_path))
    app.backup_all(); pump(app, 0.3)               # Get > All 30 memories to a folder
    w = app.backup_window = [c for c in app.winfo_children() if isinstance(c, app.g.KeyboardWindow)][-1]
    assert wait_for(app, lambda: w.job is None and any(tmp_path.glob("MPK_backup_*")), timeout=10)
    folder = next(tmp_path.glob("MPK_backup_*"))
    assert len(list(folder.glob("preset_*.syx"))) == 30
    w.close()

    w = app.g.KeyboardWindow(app, "globals")       # Setup > Global settings: reads at once
    assert wait_for(app, lambda: w.job is None and w.globals_read is not None)
    assert w.global_vars["kb_curve"][0].get() == "10"
    w.global_vars["pad_threshold"][0].set("7")
    w.write_globals(False)
    assert wait_for(app, lambda: w.job is None and w.globals_read["pad_threshold"] == 7)
    assert glob[5] == 7
    assert not any(m[4] == 0x7B for m in app.driver.sent), "saved to flash without being asked"
    assert app.driver.state == {"in": 0, "out": 0, "both": True}   # both open only during the exchanges, then closed
    assert not app.errors
    w.close()


def test_menus_and_files(app, tmp_path, monkeypatch):
    """The menu bar has the six menus; Get and Send are off while the keyboard is busy; File > Save."""
    labels = [app.menubar.entrycget(i, "label") for i in range(app.menubar.index("end") + 1)]
    assert labels == ["File", "Get", "Edit", "Send", "Setup", "Help"]
    app.set_io_state("disabled")
    assert str(app.get_button.cget("state")) == "disabled"
    assert app.get_menu.entrycget(0, "state") == "disabled" and app.send_menu.entrycget(0, "state") == "disabled"
    app.set_io_state("normal")
    assert app.get_menu.entrycget(0, "state") == "normal"

    src = tmp_path / "verse.syx"; src.write_bytes(make_dump(number=4))
    monkeypatch.setattr(app.g.filedialog, "askopenfilename", lambda **k: str(src))
    app.load_preset_from_file()
    assert app.current_file == str(src) and "verse.syx" in app.title()
    assert "memory 4" in app.preset_label.cget("text")
    app.preset.set_preset_number(9)
    app.save_preset()                                  # File > Save: back into the same file, no dialog
    assert src.read_bytes()[7] == 9
    app.load_preset_from_data(make_dump(number=2))     # a preset from the keyboard has no file
    assert app.current_file is None
    out = tmp_path / "new.syx"
    monkeypatch.setattr(app.g.filedialog, "asksaveasfilename", lambda **k: str(out))
    app.save_preset()                                  # ...so Save asks for a name
    assert out.exists() and app.current_file == str(out)
    app._fill_send(app.send_menu)
    assert app.send_menu.entrycget(0, "label") == "To memory 2"
    assert not app.errors


def test_get_asks_the_chosen_preset(app):
    """Get > From memory asks for one stored preset; Shift+click on Get still only listens."""
    app.driver.responder = lambda m: [make_dump(number=m[7])] if m[4] == 0x12 else []
    app.get_stored_preset(23)
    assert wait_for(app, lambda: app.sending is None and app.preset.sysex_data is not None)
    assert app.preset.get_preset_number() == 23
    assert app.driver.sent[-1] == bytes([0xF0, 0x47, 0x00, 0x24, 0x12, 0x00, 0x01, 23, 0xF7])
    assert app.driver.state["in"] == 0 and app.driver.state["out"] == 0
    assert str(app.get_button.cget("state")) == "normal"

    n = len(app.driver.sent)
    app._get_shift = True; app.get_dropdown()          # Shift+click: the original Get, input only
    assert app.listen_port is not None and app.driver.state["out"] == 0
    app.driver.inputs[-1].queue.append(list(make_dump(number=5)))
    assert wait_for(app, lambda: app.preset.get_preset_number() == 5)
    assert len(app.driver.sent) == n, "the listening Get sent something to the keyboard"
    assert not app.errors


@pytest.mark.parametrize("active", [3, 30, None])
def test_send_autoselect_without_detour(app, active):
    """Autoselect reads the active preset first: no step through another preset."""
    def respond(m):
        if active is not None and m[4] == 0x20 and m[8:10] == bytes([0, 1]):
            return [bytes([0xF0, 0x47, 0, 0x24, 0x30, 0, 4, 1, 0, 1, active - 1, 0xF7])]
        return []
    app.driver.responder = respond
    app.g.LOAD_DELAY = 0.01
    app.load_preset_from_data(make_dump(number=30))
    autoselect(app).set(True)
    app.send_preset_to_keyboard()
    assert wait_for(app, lambda: app.sending is None, timeout=8)
    sent = app.driver.sent
    selects = [m for m in sent if m[4] == 0x30 and len(m) == 12]
    dump_i = sent.index(bytes(app.preset.sysex_data))
    if active == 3:
        assert [m[10] for m in selects] == [29]                    # straight to 30
    elif active == 30:
        assert selects == [] and any(m[4] == 0x31 for m in sent[dump_i:])   # RAM refreshed, no select
    else:
        assert [m[10] for m in selects] == [0, 29]                 # no answer: old way (via 1)
    assert app.driver.state["in"] == 0 and app.driver.state["out"] == 0
    assert not app.errors


@pytest.mark.parametrize("size", ["900x600", "1200x800", "1418x760", "1600x900", "1900x1000"])
def test_drawing_labels_do_not_overlap(app, size):
    app.geometry(size + "+0+0")
    pump(app, 0.4)
    kv = app.view
    texts = [i for i in kv.find_withtag("bg") if kv.type(i) == "text" and kv.itemcget(i, "text")]
    boxes = [(kv.itemcget(i, "text"), kv.bbox(i)) for i in texts]
    for n, (ta, a) in enumerate(boxes):
        for tb, b in boxes[n + 1:]:
            overlap = a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1
            assert not overlap, (size, ta, tb)


@pytest.mark.parametrize("size", ["1200x800", "1418x760", "1900x1000"])
def test_switch_labels_inside_the_red_strip(app, size):
    app.geometry(size + "+0+0")
    pump(app, 0.4)
    kv = app.view
    strip = next(i for i in kv.find_withtag("bg") if kv.type(i) == "rectangle"
                 and kv.itemcget(i, "fill") == app.g.mpk2_vector.ACCENT)
    _, top, _, bottom = kv.coords(strip)
    for i in kv.find_withtag("bg"):
        if kv.type(i) == "text" and kv.itemcget(i, "text") in {f"S{n}" for n in range(1, 9)}:
            _, y = kv.coords(i)
            assert abs(y - (top + bottom) / 2) <= 1, (size, kv.itemcget(i, "text"))
