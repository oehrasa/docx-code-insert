"""8.4 GUI: likely (score-only) code blocks are marked and confirmed."""
import pytest

import insert_highlighted_code as engine
from test_engine import make_docx
from test_gui_editor_undo import ready_app

docx = pytest.importorskip("docx")


def _likely_doc(path):
    document = docx.Document()
    document.add_paragraph("Intro prose.")
    document.add_paragraph("def greet(name):")
    document.add_paragraph("    return 'hi ' + name")
    document.add_paragraph("for i in range(3):")
    document.add_paragraph("    print(i)")
    document.add_paragraph("Outro prose.")
    document.save(str(path))
    return path


def _certain_doc(path):
    make_docx(path)
    engine.insert_code(path, "def a():\n    return 1\n", 0, backup=False, language="python")
    return path


def test_likely_block_is_marked_in_preview(tmp_path):
    app = ready_app(tmp_path)
    doc = _likely_doc(tmp_path / "likely.docx")
    app.doc_var.set(str(doc)); app.refresh(); app.update_idletasks()
    assert app.code_flags, "score-only block was not detected at all"
    scores = app._detection.get("scores") or {}
    likely = [i for i in app.code_flags if scores.get(i, 0) < 1.0]
    assert likely, "fixture should contain a likely (score-only) block"
    preview = app.preview.get("1.0", "end")
    assert "?" in preview, "likely block is not marked differently from certain blocks"
    app.destroy()


def test_certain_block_has_no_likely_marker(tmp_path):
    app = ready_app(tmp_path)
    doc = _certain_doc(tmp_path / "certain.docx")
    app.doc_var.set(str(doc)); app.refresh(); app.update_idletasks()
    scores = app._detection.get("scores") or {}
    assert all(scores.get(i, 0) >= 1.0 for i in app.code_flags)
    preview = app.preview.get("1.0", "end")
    assert "[?" not in preview
    app.destroy()


def test_normalize_on_likely_block_asks_and_can_cancel(tmp_path, monkeypatch):
    import insert_code_gui as gui
    app = ready_app(tmp_path)
    doc = _likely_doc(tmp_path / "likely2.docx")
    app.doc_var.set(str(doc)); app.refresh(); app.update_idletasks()
    scores = app._detection.get("scores") or {}
    target = min(i for i in app.code_flags if scores.get(i, 0) < 1.0)
    app.select_row(target)
    calls = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: (calls.append(a), False)[1])
    before = app.code_text.get("1.0", "end-1c")
    result = app.normalize_current_block()
    assert calls, "no confirmation was asked for a likely block"
    assert result is None
    assert app.code_text.get("1.0", "end-1c") == before
    app.destroy()
