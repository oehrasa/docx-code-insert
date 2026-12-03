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
    assert not app.editor_ghost_var.get()
    assert app.preview_highlight_var.get()
    assert app.context_lines_var.get() == 2
    app.editor_highlight_var.set(False)
    app.editor_ghost_var.set(True)
    app.context_lines_var.set(0)
    app.save_settings()
    app.destroy()

    app2 = ready_app(tmp_path)
    assert not app2.editor_highlight_var.get()
    assert app2.editor_ghost_var.get()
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
    assert len(text.split("\n")) == 3
    app.destroy()


def test_clicking_folded_row_keeps_scroll_position(tmp_path):
    from types import SimpleNamespace
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "foldclick.docx")
    from insert_highlighted_code import insert_structured
    blocks = [{"text": "para %d" % i, "style": None,
               "numbering": None, "level": 0} for i in range(60)]
    insert_structured(doc, 0, blocks, backup=False)
    insert_code(doc, "\n".join("line %d" % i for i in range(30)), 30, backup=False)
    app.doc_var.set(str(doc))
    app.refresh()
    app.fold_var.set(True)
    app.rebuild_preview()
    for _ in range(20):
        app.update()
    app.preview.yview("moveto", 0.25)
    for _ in range(10):
        app.update()
    before = app.preview.yview()
    line = next(iter(app.folded_rows))
    bbox = app.preview.bbox("%d.0" % line)
    assert bbox
    app.on_preview_click(SimpleNamespace(x=bbox[0] + 5, y=bbox[1] + 5, state=0))
    for _ in range(30):
        app.update()
    assert app.preview.yview()[0] > 0.05, (before, app.preview.yview())
    app.destroy()


def test_fold_checkbox_keeps_scroll_position(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "foldtoggle.docx")
    from insert_highlighted_code import insert_structured
    blocks = [{"text": "para %d" % i, "style": None,
               "numbering": None, "level": 0} for i in range(60)]
    insert_structured(doc, 0, blocks, backup=False)
    insert_code(doc, "\n".join("line %d" % i for i in range(30)), 30, backup=False)
    app.doc_var.set(str(doc))
    app.refresh()
    for _ in range(20):
        app.update()
    app.preview.yview("moveto", 0.25)
    for _ in range(10):
        app.update()
    before = app.preview.yview()
    app.fold_var.set(True)
    app._on_fold_changed()
    for _ in range(30):
        app.update()
    assert app.preview.yview()[0] >= before[0] - 0.05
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


def test_inline_ghost_suggestion_can_be_accepted(tmp_path):
    app = ready_app(tmp_path)
    app.editor_ghost_var.set(True)
    app.code_text.focus_set()
    app.code_text.insert("1.0", "de")
    app._maybe_ghost()
    assert app.ghost_word == "def"
    assert app.code_text.tag_ranges("ghost")
    assert app._code().strip() == "de"
    app._accept_ghost()
    assert app.code_text.get("1.0", "end-1c") == "def"
    assert not app.code_text.tag_ranges("ghost")
    app.destroy()


def test_ghost_does_not_combine_with_typed_text(tmp_path):
    from types import SimpleNamespace
    app = ready_app(tmp_path)
    app.editor_ghost_var.set(True)
    app.code_text.insert("1.0", "de")
    app._on_code_editor_key(SimpleNamespace(keysym="e"))
    assert app.ghost_word == "def"
    assert app.code_text.tag_ranges("ghost")

    app.code_text.insert("insert", "x")
    app._on_code_editor_key(SimpleNamespace(keysym="x"))
    assert app.code_text.get("1.0", "end-1c").startswith("dex")
    assert app.code_text.get("1.0", "end-1c").strip() == "dex"
    assert not app.code_text.tag_ranges("ghost")
    app.destroy()


def test_ghost_does_not_block_backspace(tmp_path):
    from types import SimpleNamespace
    app = ready_app(tmp_path)
    app.editor_ghost_var.set(True)
    app.code_text.insert("1.0", "de")
    app._on_code_editor_key(SimpleNamespace(keysym="e"))
    assert app.ghost_word == "def"

    app.code_text.delete("insert-1c", "insert")
    app._on_code_editor_key(SimpleNamespace(keysym="BackSpace"))
    assert app.code_text.get("1.0", "end-1c") == "d"
    assert not app.code_text.tag_ranges("ghost")
    app.destroy()


def test_ghost_clears_on_space_and_punctuation(tmp_path):
    from types import SimpleNamespace
    app = ready_app(tmp_path)
    app.editor_ghost_var.set(True)
    app.code_text.insert("1.0", "de")
    app._on_code_editor_key(SimpleNamespace(keysym="e"))
    assert app.code_text.tag_ranges("ghost")

    app.code_text.insert("insert", " ")
    app._on_code_editor_key(SimpleNamespace(keysym="space"))
    assert app.code_text.get("1.0", "end-1c") == "de "
    assert not app.code_text.tag_ranges("ghost")
    app.destroy()


def test_inline_ghost_can_be_dismissed(tmp_path):
    app = ready_app(tmp_path)
    app.editor_ghost_var.set(True)
    app.code_text.insert("1.0", "cl")
    app._maybe_ghost()
    assert app.code_text.tag_ranges("ghost")
    app._dismiss_ghost()
    assert app.code_text.get("1.0", "end-1c") == "cl"
    assert not app.code_text.tag_ranges("ghost")
    app.destroy()


def test_clear_code_clears_the_gutter(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "x = 1\ny = 2\n")
    app._update_gutter()
    assert "2" in app.gutter_text.get("1.0", "end")
    app.clear_code()
    for _ in range(10):
        app.update()
    assert app.code_text.get("1.0", "end-1c") == ""
    assert app.gutter_text.get("1.0", "end-1c") == ""
    app.destroy()


def test_tab_indents_without_a_ghost(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "x")
    assert app._accept_ghost() == "break"
    assert app.code_text.get("1.0", "end-1c") == "x    "
    app.destroy()


def test_shift_tab_unindents(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "    x")
    assert app._unindent_selection() == "break"
    assert app.code_text.get("1.0", "end-1c") == "x"
    app.destroy()


def test_ghost_disabled_by_default_does_not_appear(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "de")
    app._maybe_ghost()
    assert not app.code_text.tag_ranges("ghost")
    app.destroy()
