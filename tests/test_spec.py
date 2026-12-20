"""The shared preset spec (spec/, same folder in the MPK Reborn repository) still matches
what this editor reads and sends."""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = os.path.join(ROOT, "spec")


def test_spec_matches_editor(tmp_path):
    shutil.copy(os.path.join(SPEC, "data", "generic.syx"), tmp_path / "generic.syx")
    subprocess.run([sys.executable, os.path.join(SPEC, "make_expected.py"), ROOT, str(tmp_path / "generic.syx")],
                   check=True, capture_output=True)
    for name in ("generic_fields.tsv", "generic_live_VERSE.bin"):
        with open(os.path.join(SPEC, "data", name), "rb") as a, open(tmp_path / name, "rb") as b:
            assert a.read() == b.read(), "spec/data/%s no longer matches the editor: regenerate it (spec/README.md)" % name
