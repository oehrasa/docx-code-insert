"""Preview toolbar and context-area layout checks."""
import os

import pytest

from test_engine import gui_app_or_skip


def ready_app(tmp_path):
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    os.environ["XDG_CONFIG_HOME"] = str(tmp_path / "config")
    os.environ["APPDATA"] = str(tmp_path / "appdata")
    app = gui_app_or_skip()
    for _ in range(30):
        app.update()
    return app


def test_toolbar_controls_share_find_row(tmp_path):
    app = ready_app(tmp_path)
    parent = app.zoom_in_btn.winfo_parent()
    assert app.zoom_out_btn.winfo_parent() == parent
    assert app.place_box.winfo_parent() == parent
    assert app.fold_check.winfo_parent() == parent
    assert app.skip_check.winfo_parent() == parent
    app.destroy()


def test_context_area_has_fixed_height(tmp_path):
    app = ready_app(tmp_path)
    assert app.context_frame.winfo_height() > 0
    assert app.context_frame.winfo_height() <= 80
    before = app.context_frame.winfo_height()
    app.status.set("A very long status message " * 20)
    for _ in range(10):
        app.update()
    assert app.context_frame.winfo_height() == before
    app.destroy()


def test_context_still_uses_explicit_labels(tmp_path):
    app = ready_app(tmp_path)
    from test_engine import make_docx
    doc = make_docx(tmp_path / "ctx.docx")
    app.doc_var.set(str(doc))
    app.refresh()
    app.select_row(0)
    for _ in range(10):
        app.update()
    text = app.context_var.get()
    assert "Selected #" in text
    assert "Before:" in text and "After:" in text
    assert len(text.split("\n")) == 3
    app.destroy()


def test_context_truncates_by_measured_pixels(tmp_path):
    app = ready_app(tmp_path)
    assert app.context_label.cget("wraplength") == 0
    app.context_full = ["Selected #1: " + "x" * 500, "Before: " + "y" * 500]
    app._render_context()
    for _ in range(10):
        app.update()
    lines = app.context_var.get().split("\n")
    assert len(lines) == 2
    width = app.context_label.winfo_width()
    for line in lines:
        assert line.endswith("...")
        assert app.context_font.measure(line) <= width
    app.destroy()
