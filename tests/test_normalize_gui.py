"""Foreign code blocks in the GUI: detection drives the preview, Mark as code, Normalize + Replace."""
import zipfile


import insert_code_gui as gui
import insert_highlighted_code as engine
import corpus
from test_editor_advanced import ready_app
from test_engine import make_docx


def _foreign_doc(tmp_path, **kw):
    """A teaching-module style document (not made by this tool) inside a valid package."""
    path = make_docx(tmp_path / "module.docx")
    _, data = engine.load(path)
    name, built, truth = corpus.report_case("t", corpus.EN_PROSE, **kw)
    infos, _ = engine.load(path)
    data["word/document.xml"] = built["word/document.xml"]
    engine.save(path, infos, data)
    return str(path), truth


def _open(app, path):
    app.doc_var.set(path)
    app.refresh()


def _block_text(path, start, count):
    return engine.code_block_text(engine.load(path)[1], start, count)


def _bytes(path):
    with zipfile.ZipFile(path) as z:
        return z.read("word/document.xml")


def test_preview_flags_a_block_that_this_tool_did_not_write(tmp_path):
    app = ready_app(tmp_path)
    path, truth = _foreign_doc(tmp_path)
    _open(app, path)
    found = len(app.code_flags & truth) / len(truth)
    assert found >= 0.85 and not (app.code_flags - truth) - {i for i in app._detection["noise"]}
    app.destroy()


def test_mark_as_code_and_not_code_survive_a_refresh_and_reset_on_another_document(tmp_path, monkeypatch):
    app = ready_app(tmp_path)
    path, truth = _foreign_doc(tmp_path)
    _open(app, path)
    prose = min(i for i in range(len(app.rows)) if i not in app.code_flags and app.rows[i][1].strip())
    inside = sorted(truth & app.code_flags)[0]
    monkeypatch.setattr(app, "_selected_para_index", lambda: prose)
    app._mark_preview_as_code()
    assert prose in app.code_flags
    monkeypatch.setattr(app, "_selected_para_index", lambda: inside)
    app._mark_preview_not_code()
    assert inside not in app.code_flags
    app.refresh()
    assert prose in app.code_flags and inside not in app.code_flags
    _open(app, make_docx(tmp_path / "other.docx"))
    assert not app._manual_code_idx and not app._manual_not_code_idx
    app.destroy()


def test_normalize_then_replace_removes_confirmed_noise_and_is_undoable(tmp_path, monkeypatch):
    app = ready_app(tmp_path)
    path, truth = _foreign_doc(tmp_path)
    _open(app, path)
    original = _bytes(path)
    app.select_row(sorted(truth)[1])
    asked = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda title, text, **k: asked.append(text) or True)
    monkeypatch.setattr(gui.messagebox, "showinfo", lambda *a, **k: None)
    app.backup_var.set(False)
    repaired, warnings, noise = app.normalize_current_block()
    assert corpus.HEADER in noise and "pass" not in noise      # the page header is offered, pass is code
    assert app.code_block_target is not None
    assert app.replace_normalized_block() is True
    assert any(corpus.HEADER in t for t in asked)
    app.refresh()
    first = sorted(truth)[0]
    start, count, _ = app._detected_range(first)
    text = _block_text(path, start, count)
    assert corpus.HEADER not in text and "pass" in text.split("\n")[-3] + text
    assert count >= len(truth) - 1
    assert _bytes(path) != original
    app.undo()
    assert _bytes(path) == original
    app.destroy()


def test_declining_the_noise_question_cancels_and_leaves_the_document_alone(tmp_path, monkeypatch):
    app = ready_app(tmp_path)
    path, truth = _foreign_doc(tmp_path)
    _open(app, path)
    original = _bytes(path)
    app.select_row(sorted(truth)[1])
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: False)
    app.normalize_current_block()
    assert app.replace_normalized_block() is False
    assert _bytes(path) == original
    app.destroy()


def test_replace_without_normalize_explains_itself(tmp_path, monkeypatch):
    app = ready_app(tmp_path)
    shown = []
    monkeypatch.setattr(gui.messagebox, "showinfo", lambda title, text, **k: shown.append(text))
    assert app.replace_normalized_block() is False and shown
    app.destroy()
