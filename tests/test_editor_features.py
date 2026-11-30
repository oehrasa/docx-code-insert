"""Tests for the compact code editor and preview enhancements."""
import os

import pytest

from insert_highlighted_code import guess_language, insert_code
from test_engine import make_docx


def ready_app(tmp_path):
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
        app = gui.App()
    except Exception as exc:
        pytest.skip("Tk unavailable: %s" % exc)
    for _ in range(20):
        app.update()
    return app


def test_code_language_can_be_guessed_for_preview(tmp_path):
    doc = make_docx(tmp_path / "lang.docx")
    insert_code(doc, "def f(x):\n    return x + 1\n", 0, backup=False)
    assert guess_language("def f(x):\n    return x + 1") == "python"


def test_editor_settings_default_on_and_persist(tmp_path):
    app = ready_app(tmp_path)
    assert app.editor_highlight_var.get()
    assert app.editor_lines_var.get()
    assert app.editor_autopair_var.get()
    assert app.editor_autocomplete_var.get()
    assert app.preview_highlight_var.get()
    assert app.context_lines_var.get() == 2
    app.editor_highlight_var.set(False)
    app.context_lines_var.set(0)
    app.save_settings()
    app.destroy()

    app2 = ready_app(tmp_path)
    assert not app2.editor_highlight_var.get()
    assert app2.context_lines_var.get() == 0
    app2.destroy()


def test_live_syntax_highlight_and_line_numbers(tmp_path):
    app = ready_app(tmp_path)
    app.lang_var.set("python")
    app.code_text.insert("1.0", "def f():\n    return 'x'\n")
    app._highlight_code()
    for _ in range(10):
        app.update()
    assert any(str(r) for r in app.code_text.tag_ranges("tok_Keyword"))
    assert any(tag.startswith("tok_Literal_String")
               for tag in app._editor_tags if app.code_text.tag_ranges(tag))
    assert "1" in app.gutter_text.get("1.0", "end")
    app.destroy()


def test_context_uses_explicit_labels(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "ctx.docx")
    app.doc_var.set(str(doc))
    app.refresh()
    app.select_row(0)
    for _ in range(10):
        app.update()
    text = app.context_var.get()
    assert "Selected #" in text
    assert "Before:" in text and "After:" in text
    assert "|" not in text
    app.destroy()


def test_fold_rebuild_keeps_scroll_position(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "scroll.docx")
    app.doc_var.set(str(doc))
    app.refresh()
    app.fold_var.set(True)
    app.rebuild_preview()
    for _ in range(10):
        app.update()
    app.preview.yview("moveto", 0.2)
    before = app.preview.yview()
    app._rebuild_preview_keeping_view()
    for _ in range(10):
        app.update()
    assert abs(app.preview.yview()[0] - before[0]) < 0.05
    app.destroy()


def test_autocomplete_popup(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "de")
    app.show_autocomplete()
    pops = [c for c in app.winfo_children() if c.winfo_class() == "Toplevel"]
    assert pops
    pops[0].destroy()
    app.destroy()
