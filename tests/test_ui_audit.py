"""Tests for the UI audit: before/after insertion, Open result, Redo and tooltips."""
import os
import subprocess
import sys

import pytest

from insert_highlighted_code import (
    insert_code,
    insert_structured,
    open_document,
)
from test_engine import make_docx, text_of


def body_texts(path):
    from insert_highlighted_code import describe_body
    return [row[1] for row in describe_body(path)[:-1]]


def test_insert_before_and_after(tmp_path):
    doc = make_docx(tmp_path / "place.docx")
    insert_code(doc, "AFTER_MARK\n", 0, backup=False, position="after")
    assert body_texts(doc)[1] == "AFTER_MARK"

    doc2 = make_docx(tmp_path / "place2.docx")
    insert_code(doc2, "BEFORE_MARK\n", 0, backup=False, position="before")
    assert body_texts(doc2)[0] == "BEFORE_MARK"
    assert "Hello world" in text_of(doc2)


def test_structured_insert_before_and_after(tmp_path):
    doc = make_docx(tmp_path / "structured_place.docx")
    blocks = [{"text": "AFTER_HEAD", "style": "Heading4",
               "numbering": None, "level": 0}]
    insert_structured(doc, 1, blocks, backup=False, position="after")
    assert body_texts(doc)[2] == "AFTER_HEAD"

    doc2 = make_docx(tmp_path / "structured_place2.docx")
    blocks = [{"text": "BEFORE_HEAD", "style": "Heading4",
               "numbering": None, "level": 0}]
    insert_structured(doc2, 1, blocks, backup=False, position="before")
    assert body_texts(doc2)[1] == "BEFORE_HEAD"


def test_open_document_uses_platform_command(monkeypatch, tmp_path):
    doc = make_docx(tmp_path / "open.docx")
    calls = []
    monkeypatch.setattr("insert_highlighted_code.platform.system", lambda: "Linux")
    monkeypatch.setattr("insert_highlighted_code.subprocess.Popen",
                        lambda args, **kwargs: calls.append(args))
    open_document(doc)
    assert calls and calls[0][0] == "xdg-open"


def ui_app(tmp_path):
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
    import tkinter
    try:
        app = gui.App()
    except tkinter.TclError as exc:
        pytest.skip("Tk is unavailable: %s" % exc)
    doc = make_docx(tmp_path / "ui.docx")
    app.doc_var.set(str(doc))
    app.refresh()
    return app, doc


def test_redo_restores_last_change(tmp_path):
    app, doc = ui_app(tmp_path)
    app.select_row(0)
    app.code_text.insert("1.0", "REDO_MARK = True\n")
    app.insert()
    assert "REDO_MARK" in text_of(doc)
    app.undo()
    assert "REDO_MARK" not in text_of(doc)
    app.redo()
    assert "REDO_MARK" in text_of(doc)
    app.destroy()


def test_ui_labels_tooltips_and_help(tmp_path):
    app, _ = ui_app(tmp_path)
    assert app.place_var.get() == "after"
    assert app.more_menu is not None
    values = list(app.tooltips.values())
    assert any("Insert code" in value for value in values)
    assert any("Open the result" in value for value in values)
    assert any("heading" in value.lower() for value in values)
    app.show_help()
    assert any(c.winfo_class() == "Toplevel" for c in app.winfo_children())
    app.destroy()
