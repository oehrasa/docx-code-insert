"""Regression: programmatic edit_code_block load must schedule left-pane syntax highlighting."""
import insert_highlighted_code as engine
from test_engine import make_docx
from test_gui_editor_undo import ready_app

def test_edit_code_block_applies_left_pane_syntax_highlighting(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "h.docx")
    engine.insert_code(doc, "def a():\n    return 1\n", 0, backup=False, language="python")
    app.doc_var.set(str(doc)); app.refresh()
    app.editor_highlight_var.set(True)
    app.lang_var.set("python")
    first = sorted(app.code_flags)[0]; app.select_row(first)
    app.edit_code_block()
    app.update()
    app._refresh_editor()          # deterministic: run what _schedule_editor_refresh schedules
    app.update_idletasks(); app.update()
    tags = app._editor_tags
    assert any(app.code_text.tag_ranges(t) for t in tags), "no tok_* tags on left pane"
    assert app.syntax_var.get() == "Syntax: OK", app.syntax_var.get()
    app.destroy()

def test_edit_code_block_schedules_editor_refresh_not_only_syntax(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "h2.docx")
    engine.insert_code(doc, "def a():\n    return 1\n", 0, backup=False, language="python")
    app.doc_var.set(str(doc)); app.refresh()
    first = sorted(app.code_flags)[0]; app.select_row(first)
    calls = {"refresh": 0}
    app._schedule_editor_refresh = lambda: calls.__setitem__("refresh", calls["refresh"] + 1)
    app.edit_code_block()
    assert calls["refresh"] >= 1, calls
    app.destroy()

def test_clear_code_removes_left_pane_syntax_tags(tmp_path):
    app = ready_app(tmp_path)
    app.editor_highlight_var.set(True); app.lang_var.set("python")
    app.code_text.insert("1.0", "def a():\n    return 1\n")
    app._schedule_editor_refresh(); app._refresh_editor(); app.update_idletasks(); app.update()
    assert any(app.code_text.tag_ranges(t) for t in app._editor_tags)
    app.clear_code()
    app.update(); app.update_idletasks(); app.update()
    assert not any(app.code_text.tag_ranges(t) for t in app._editor_tags), "stale tok_* tags after clearing"
    app._check_syntax(); app.update_idletasks()
    assert app.syntax_var.get() == "Syntax: empty", app.syntax_var.get()
    app.destroy()

def test_clear_code_schedules_editor_refresh_not_only_syntax(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "x = 1\n")
    calls = {"refresh": 0}
    app._schedule_editor_refresh = lambda: calls.__setitem__("refresh", calls["refresh"] + 1)
    app.clear_code()
    assert calls["refresh"] >= 1, calls
    app.destroy()
