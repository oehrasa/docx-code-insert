"""Tooltip must never be visible before it has been positioned."""
import os
import re
from types import SimpleNamespace

import pytest
import tkinter as tk

from insert_code_gui import Tooltip
from test_engine import gui_app_or_skip


def test_tooltip_is_positioned_before_deiconify(tmp_path, monkeypatch):
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    app = gui_app_or_skip()

    events = []
    original_geometry = tk.Toplevel.wm_geometry
    original_deiconify = tk.Toplevel.deiconify

    def recorded_geometry(self, *args):
        if args and str(args[0]).startswith("+"):
            events.append("geometry")
        return original_geometry(self, *args)

    def recorded_deiconify(self):
        events.append("deiconify")
        return original_deiconify(self)

    monkeypatch.setattr(tk.Toplevel, "wm_geometry", recorded_geometry)
    monkeypatch.setattr(tk.Toplevel, "deiconify", recorded_deiconify)

    tip = Tooltip(app.insert_btn, "Correctly positioned tooltip")
    tip.show(SimpleNamespace(x_root=300, y_root=300))

    assert "geometry" in events and "deiconify" in events
    assert events.index("geometry") < events.index("deiconify")
    tip.hide()
    app.destroy()


def test_tooltip_ignores_invalid_menu_coordinates(tmp_path):
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    app = gui_app_or_skip()
    tip = Tooltip(app.insert_btn, "Hover help")
    tip.show(SimpleNamespace(x_root=0, y_root=0))
    assert tip.window is None
    app.destroy()


def test_tooltip_clamps_and_can_be_cancelled(tmp_path):
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    app = gui_app_or_skip()
    tip = Tooltip(app.insert_btn, "Hover help that should stay on screen")
    tip.schedule_show(SimpleNamespace(x_root=99999, y_root=99999))
    assert tip.after_id is not None and tip.window is None
    tip.hide()
    assert tip.after_id is None and tip.window is None

    tip.show(SimpleNamespace(x_root=99999, y_root=99999))
    match = re.match(r"\d+x\d+\+(\d+)\+(\d+)", tip.window.wm_geometry())
    assert match
    x, y = map(int, match.groups())
    assert 0 <= x < app.winfo_screenwidth()
    assert 0 <= y < app.winfo_screenheight()
    tip.hide()
    app.destroy()
