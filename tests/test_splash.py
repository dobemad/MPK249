"""MPK Reborn welcome screen: the drawing logic (no window needed)."""
import mpk2_splash as splash


def test_frames_cover_the_whole_timeline():
    fire = splash.Fire(seed=1)
    i = 0
    while splash.timeline(i) < splash.SECONDS:
        t = splash.timeline(i)
        cells, glyphs = splash.frame(t, "2.1.1")
        assert len(cells) == 80
        assert len(glyphs) == 7
        for code in cells:
            assert len(splash.cell_rows(code, glyphs)) == 8
        pads = splash.pad_levels(t, fire)
        assert len(pads) == 16
        assert all(0 <= v <= 8 for rgb in pads for v in rgb)
        i += 1
    assert i < 80                       # about 6.5 s at 10 frames a second


def test_finished_logo_shows_reborn_and_version():
    cells, _ = splash.frame(splash.HOLD_AT, "2.1.1")
    rows = ["".join(chr(c) if 32 <= c < 127 else "#" for c in cells[r * 20:r * 20 + 20]) for r in range(4)]
    assert "REBORN" in rows[1]
    assert rows[3].endswith("Editor v2.1.1")


def test_text_uses_only_drawn_letters():
    for ch in "REBORN Editor v0123456789.":
        assert ch in splash.FONT
