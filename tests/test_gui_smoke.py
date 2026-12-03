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

INS = ["MPK249 0", "MIDIIN2 (MPK249) 1", "MIDIIN3 (MPK249) 2", "MIDIIN4 (MPK249) 3", "loopMIDI Port 4"]
OUTS = ["Microsoft GS Wavetable Synth 0", "MPK249 1", "MIDIOUT2 (MPK249) 2", "MIDIOUT3 (MPK249) 3", "MIDIOUT4 (MPK249) 4"]


class FakeDriver:
    def __init__(self):
        self.state = {"in": 0, "out": 0, "both": False}
        self.inputs, self.sent, self.opened_inputs = [], [], []
        drv = self

        class MidiIn:
            def __init__(self): self.queue = []; drv.inputs.append(self)
            def get_ports(self): return INS
            def ignore_types(self, **k): pass
            def open_port(self, i):
                self.name = INS[i]; drv.opened_inputs.append(self.name)
                if "MIDIIN4" not in self.name: return       # another port (loopMIDI): not the keyboard's
                drv.state["in"] += 1; drv.state["both"] |= drv.state["out"] > 0
            def open_virtual_port(self, name): self.name = name; drv.opened_inputs.append(name)
            def set_callback(self, cb): self.callback = cb
            def cancel_callback(self): self.callback = None
            def get_message(self): return (self.queue.pop(0), 0.0) if self.queue else None
            def close_port(self):
                if "MIDIIN4" in getattr(self, "name", ""): drv.state["in"] -= 1

        class MidiOut:
            def get_ports(self): return OUTS
            def open_port(self, i):
                drv.state["out"] += 1; drv.state["both"] |= drv.state["in"] > 0
            def send_message(self, m): drv.sent.append(bytes(m))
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

    app.send_preset_to_keyboard()
    assert wait_for(app, lambda: app.driver.sent and app.sending is None)
    assert app.driver.sent[0] == bytes(app.preset.sysex_data)
    assert not app.driver.state["both"], "MIDIIN4 and MIDIOUT4 were open at the same time"

    app.get_preset_from_keyboard()
    app.driver.inputs[-1].queue.append(list(make_dump(number=12)))
    assert wait_for(app, lambda: app.preset.get_preset_number() == 12)
    assert not app.errors


def test_diagnostics_window(app):
    app.load_preset_from_data(make_dump())
    text = app.diagnostics_text()
    assert "MIDIOUT4 (MPK249) 4" in text and "Log file" in text
    w = app.g.DiagnosticsWindow(app); pump(app, 0.3); w.destroy()


def test_drawing_and_photo(app):
    """The keyboard is drawn by default; the corner switch shows the photo and back, and is remembered."""
    app.load_preset_from_data(make_dump(number=7))
    v = app.view
    assert v.style == "vector"
    assert v.itemcget("lcd0", "text") == "Preset 7"
    assert any(v.type(i) == "oval" for i, (g, _) in v.items.items() if g == "knobs")
    app.toggle_keyboard_style(); pump(app, 0.2)
    assert v.style == "photo" and v.find_withtag("bg") and not v.find_withtag("lcd")
    assert app.settings["keyboard_style"] == "photo"
    app.toggle_keyboard_style(); pump(app, 0.2)
    assert v.style == "vector" and v.find_withtag("lcd")
    assert len(v.find_withtag("box")) == 8 + 8 + 8 + 16 + 4 + 3 + 5
    assert not app.errors


def test_setlist_program_change_loads_layouts(app, tmp_path):
    """A Program Change on loopMIDI writes the layout to MIDIOUT4; MIDIIN4 is never opened."""
    from mpk2_setlist import Setlist, Entry
    import shutil
    shutil.copy(os.path.join(os.path.dirname(__file__), "data", "preset01.syx"), tmp_path / "verse.syx")
    s = Setlist(path=str(tmp_path / "show.json"))
    s.add(Entry(1, "Verse", "live", file="verse.syx", display="VERSE"))
    s.add(Entry(2, "Drop", "slot", slot=12))
    s.save(str(tmp_path / "show.json"))

    app.open_setlist(); pump(app, 0.3)
    w = app.setlist_window
    assert w.load(str(tmp_path / "show.json")); w.refresh_rows()
    assert "MIDIIN4 (MPK249) 3" not in w.input_choices()
    w.in_var.set("loopMIDI Port 4")
    w.start(); pump(app, 0.2)
    assert app.setlist_running and app.get_button.cget("state") == "disabled"
    port = app.driver.inputs[-1]
    assert port.name == "loopMIDI Port 4"

    port.callback(([0xC0, 0], 0.0), None)            # PC 1: live layout
    assert wait_for(app, lambda: len(app.driver.sent) >= 24)
    assert all(m[4] == 0x31 for m in app.driver.sent)
    assert app.driver.sent[0][10:18] == b"VERSE   "
    app.driver.sent.clear()
    port.callback(([0xC0, 1], 0.0), None)            # PC 2: stored preset 12
    assert wait_for(app, lambda: app.driver.sent)
    assert app.driver.sent[0] == bytes([0xF0, 0x47, 0x00, 0x24, 0x30, 0x00, 0x04, 0x01, 0x00, 0x01, 11, 0xF7])
    pump(app, 0.3)
    assert "Drop" in w.status.cget("text")

    w.stop(); pump(app, 0.3)
    assert not app.setlist_running and app.get_button.cget("state") == "normal"
    assert "MIDIIN4 (MPK249) 3" not in app.driver.opened_inputs
    assert not app.driver.state["both"]
    w.close()
    assert not app.errors
