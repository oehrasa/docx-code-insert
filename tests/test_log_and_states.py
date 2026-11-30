"""Tests for the relocated log control, action states, zoom and About dialog."""
import os
from types import SimpleNamespace

import pytest

from insert_code_gui import VERSION, Tooltip
from test_engine import make_docx, text_of


def isolated_app(tmp_path):
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    os.environ["XDG_CONFIG_HOME"] = str(tmp_path / "config")
    os.environ["APPDATA"] = str(tmp_path / "appdata")
    from tkinter import messagebox
    messagebox.showinfo = lambda *a, **k: None
    messagebox.showwarning = lambda *a, **k: None
    messagebox.showerror = lambda *a, **k: None
    messagebox.askyesno = lambda *a, **k: True
    import insert_code_gui as gui
    try:
        return gui.App()
    except Exception as exc:
        pytest.skip("Tk is unavailable: %s" % exc)


def test_log_history_dialog_clear_and_copy(tmp_path):
    app = isolated_app(tmp_path)
    app.status.set("First message")
    app.status.set("Second message")
    assert len(app.log_history) >= 2
    assert "Second message" in app.log_history[-1]

    app.show_log()
    dialogs = [c for c in app.winfo_children() if c.winfo_class() == "Toplevel"]
    assert dialogs, "log dialog did not open"
    dlg = dialogs[0]
    for _ in range(10):
        app.update()
    body = dlg.log_text.get("1.0", "end")
    assert "Second message" in body
    dlg.clear_log()
    assert len(app.log_history) == 1 and "Log cleared" in app.log_history[0]
    dlg.copy_log()
    assert "Log cleared" in app.clipboard_get()
    dlg.destroy()
    app.destroy()


def test_action_states_follow_available_inputs(tmp_path):
    app = isolated_app(tmp_path)
    assert str(app.insert_btn["state"]) == "disabled"

    doc = make_docx(tmp_path / "states.docx")
    app.doc_var.set(str(doc))
    app.refresh()
    app.code_text.insert("1.0", "x = 1\n")
    app._update_action_states()
    assert str(app.insert_btn["state"]) == "normal"

    def menu_state(key):
        return app.more_menu.entrycget(app.menu_index[key], "state")

    app.select_row(0)
    app.insert()
    assert menu_state("undo") in ("normal", "disabled")
    app.undo()
    app._update_action_states()
    assert menu_state("redo") == "normal"
    app.destroy()


def test_preview_zoom_persists(tmp_path):
    app = isolated_app(tmp_path)
    app.preview_zoom_var.set(11)
    app._apply_preview_zoom()
    app.save_settings()
    app.destroy()

    app2 = isolated_app(tmp_path)
    assert app2.preview_zoom_var.get() == 11
    assert str(app2.preview.cget("font")) != ""
    app2.destroy()


def test_about_dialog_and_tooltip_wrap(tmp_path):
    app = isolated_app(tmp_path)
    app.show_about()
    dialogs = [c for c in app.winfo_children() if c.winfo_class() == "Toplevel"]
    assert dialogs
    about = dialogs[0]
    for _ in range(10):
        app.update()
    assert VERSION in about.about_text.get("1.0", "end") or VERSION in str(
        about.winfo_children())
    about.destroy()

    label = None
    tip = Tooltip(app.insert_btn, "a very long tooltip that should wrap cleanly")
    tip.show(SimpleNamespace(x_root=200, y_root=200))
    for child in tip.window.winfo_children():
        if hasattr(child, "cget") and child.cget("wraplength"):
            label = child
    assert label is not None and int(label.cget("wraplength")) == 320
    tip.hide()
    app.destroy()


def test_changelog_exists():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "CHANGELOG.md")
    assert os.path.isfile(path)
    with open(path, encoding="utf-8") as handle:
        assert "1.12.0" in handle.read()
