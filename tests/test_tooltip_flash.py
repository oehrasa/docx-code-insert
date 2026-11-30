"""Tooltip positioning should not flash at the screen corner for menu hovers."""
import os
import re
from types import SimpleNamespace

import pytest

from insert_code_gui import Tooltip
from test_engine import gui_app_or_skip


def test_tooltip_ignores_invalid_menu_coordinates(tmp_path):
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    app = gui_app_or_skip()
    tip = Tooltip(app.insert_btn, "Hover help")
    tip.show(SimpleNamespace(x_root=0, y_root=0))
    assert tip.window is None, "tooltip should not appear at 0,0"
    app.destroy()


def test_tooltip_clamps_valid_coordinates_to_screen(tmp_path):
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    app = gui_app_or_skip()
    tip = Tooltip(app.insert_btn, "Hover help that should stay on screen")
    tip.show(SimpleNamespace(x_root=99999, y_root=99999))
    assert tip.window is not None
    match = re.match(r"\d+x\d+\+(\d+)\+(\d+)", tip.window.wm_geometry())
    assert match, tip.window.wm_geometry()
    x, y = map(int, match.groups())
    assert x >= 0 and y >= 0
    assert x < app.winfo_screenwidth() and y < app.winfo_screenheight()
    tip.hide()
    app.destroy()


def test_tooltip_show_is_delayed_and_cancelable(tmp_path):
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    app = gui_app_or_skip()
    tip = Tooltip(app.insert_btn, "Delayed help")
    tip.schedule_show(SimpleNamespace(x_root=200, y_root=200))
    assert tip.after_id is not None
    assert tip.window is None
    tip.hide()
    assert tip.after_id is None
    app.destroy()
