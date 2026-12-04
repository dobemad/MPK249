"""The help texts cover every button, field, type and setting, and docs/HELP.md is up to date."""
import os
import re

import mpk2_help
from mpk2_preset import SETTINGS_BY_KEY, FIELDS_BY_TYPE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_help_md_is_up_to_date():
    with open(os.path.join(ROOT, "docs", "HELP.md"), encoding="utf-8") as f:
        assert f.read() == mpk2_help.markdown(), "run: python mpk2_help.py > docs/HELP.md"


def test_every_button_of_the_app_has_a_tooltip():
    with open(os.path.join(ROOT, "mpk249_gui.py"), encoding="utf-8") as f:
        src = f.read()
    for key in set(re.findall(r'HELP\["(\w+)"\]', src)):
        assert mpk2_help.BUTTONS.get(key), key


def test_every_setting_has_help():
    for key in SETTINGS_BY_KEY:
        assert mpk2_help.setting_help(key), key


def test_every_field_and_type_has_help():
    for kind, types in FIELDS_BY_TYPE.items():
        for type_name, fields in types.items():
            assert type_name in mpk2_help.TYPES[kind], (kind, type_name)
            for field in fields:
                assert mpk2_help.FIELDS.get(field), field
            assert mpk2_help.field_help(kind, "type", type_name).startswith(type_name)


def test_control_help_lists_the_fields_of_each_type():
    from mpk2_preset import fields_for
    for kind, types in FIELDS_BY_TYPE.items():
        assert mpk2_help.SWITCHING[kind]
        for type_name in types:
            active = fields_for(kind, type_name)
            text = mpk2_help.control_help(kind, type_name, active)
            assert text.startswith("## " + type_name)
            for f in active[1:]:
                assert f"**{mpk2_help.field_label(f)}**" in text, (kind, type_name, f)
