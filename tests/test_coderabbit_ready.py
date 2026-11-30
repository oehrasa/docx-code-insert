"""Tests for settings placement persistence and dialog tooltips."""
import os

import pytest

from test_engine import gui_app_or_skip, make_docx


def test_placement_is_persisted(tmp_path):
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    os.environ["XDG_CONFIG_HOME"] = str(tmp_path / "config")
    os.environ["APPDATA"] = str(tmp_path / "appdata")
    from insert_code_gui import App, load_settings

    app = App()
    app.place_var.set("before")
    app.save_settings()
    app.destroy()

    settings = load_settings()
    assert settings.get("placement") == "before"

    app2 = App()
    assert app2.place_var.get() == "before"
    app2.destroy()


def test_structured_dialog_has_tooltips(tmp_path):
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    from tkinter import messagebox
    messagebox.showinfo = lambda *a, **k: None
    messagebox.showerror = lambda *a, **k: None
    messagebox.showwarning = lambda *a, **k: None

    app = gui_app_or_skip()
    doc = make_docx(tmp_path / "tips.docx")
    app.doc_var.set(str(doc))
    app.refresh()
    app.select_row(0)
    app.open_structured()
    dialog = [c for c in app.winfo_children() if c.winfo_class() == "Toplevel"][0]
    assert any("heading" in value.lower() for value in dialog.tooltips.values())
    assert any("numbering" in value.lower() for value in dialog.tooltips.values())
    dialog.destroy()
    app.destroy()
