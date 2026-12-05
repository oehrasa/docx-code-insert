"""PDF shown in the document preview: blocks are clickable, read-only, and leaving restores the document."""
import os

import pytest

pytest.importorskip("pymupdf")
import pymupdf as fitz                                  # noqa: E402

from test_editor_advanced import ready_app            # noqa: E402
from test_engine import make_docx                     # noqa: E402
from test_pdf_code import CODE                        # noqa: E402

JS = ["function add(a, b) {", "  return a + b;", "}"]


def _two_listing_pdf(path):
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 70), "Exercise 1", fontsize=16, fontname="Helvetica-Bold")
    page.insert_text((72, 100), "Type this first.", fontsize=11, fontname="Helvetica")
    for i, line in enumerate(CODE):
        page.insert_text((72, 120 + i * 13), line, fontsize=8.5, fontname="Courier")
    page.insert_text((72, 200), "Now the second listing:", fontsize=11, fontname="Helvetica")
    for i, line in enumerate(JS):
        page.insert_text((72, 230 + i * 13), line, fontsize=8.5, fontname="Courier")
    doc.save(str(path))
    doc.close()
    return str(path)


def _line_of(app, idx):
    return app.display_rows.index(idx) + 1


def test_pdf_opens_in_the_preview_with_every_block_flagged(tmp_path):
    app = ready_app(tmp_path)
    assert app.open_pdf_source(_two_listing_pdf(tmp_path / "a.pdf")) is True
    code_rows = [app.rows[i][1] for i in sorted(app.code_flags)]
    assert code_rows == CODE + JS
    assert app.pdf_button.cget("text") == "Back to document"
    assert "2 code block(s)" in app.status.get()
    app.destroy()


def test_double_click_loads_the_block_and_sets_the_language(tmp_path):
    app = ready_app(tmp_path)
    app.fold_var.set(False)
    app.open_pdf_source(_two_listing_pdf(tmp_path / "a.pdf"))
    app.update()
    first_js = min(i for i in app.code_flags if app.rows[i][1] == JS[0])
    app.preview.see("%d.0" % _line_of(app, first_js))
    app.update()
    x, y, w, h = app.preview.bbox("%d.8" % _line_of(app, first_js))

    class Event:
        pass
    event = Event()
    event.x, event.y = x + 2, y + 2
    assert app._on_preview_double(event) == "break"
    assert app.code_text.get("1.0", "end-1c") == "\n".join(JS)
    assert app.lang_var.get() == "javascript"
    app.destroy()


def test_loading_from_a_prose_row_asks_for_a_block(tmp_path, monkeypatch):
    import insert_code_gui as gui
    shown = []
    app = ready_app(tmp_path)
    monkeypatch.setattr(gui.messagebox, "showinfo", lambda title, text, **k: shown.append(text))
    app.open_pdf_source(_two_listing_pdf(tmp_path / "a.pdf"))
    app.code_text.insert("1.0", "keep me")
    app.select_row(0)
    assert app.edit_code_block() is False and shown
    assert app.code_text.get("1.0", "end-1c") == "keep me"
    app.destroy()


def test_the_pdf_view_is_read_only_and_back_restores_the_document(tmp_path, monkeypatch):
    import insert_code_gui as gui
    shown = []
    app = ready_app(tmp_path)
    monkeypatch.setattr(gui.messagebox, "showinfo", lambda title, text, **k: shown.append(text))
    doc = make_docx(tmp_path / "doc.docx")
    app.doc_var.set(str(doc))
    app.refresh()
    document_rows = list(app.rows)
    before = open(doc, "rb").read()
    app.open_pdf_source(_two_listing_pdf(tmp_path / "a.pdf"))
    app.code_text.insert("1.0", "x = 1")
    app.select_row(0)
    app.insert()
    assert shown and "read-only" in shown[-1]
    assert app.replace_normalized_block() is False
    assert open(doc, "rb").read() == before
    app.close_pdf_source()
    assert app.pdf_view is None and app.rows == document_rows
    assert app.pdf_button.cget("text") == "PDF source…"
    app.destroy()


def test_opening_the_document_again_leaves_the_pdf_view(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "doc.docx")
    app.open_pdf_source(_two_listing_pdf(tmp_path / "a.pdf"))
    app.doc_var.set(str(doc))
    app.refresh()
    assert app.pdf_view is None and app.pdf_button.cget("text") == "PDF source…"
    app.destroy()


def test_normalize_in_the_pdf_view_loads_and_repairs_without_touching_anything(tmp_path):
    app = ready_app(tmp_path)
    app.open_pdf_source(_two_listing_pdf(tmp_path / "a.pdf"))
    app.select_row(min(app.code_flags))
    result = app.normalize_current_block()
    assert result is not None and app.code_text.get("1.0", "end-1c").startswith("def greet(name):")
    app.destroy()


def test_save_all_blocks_writes_one_file_per_block(tmp_path):
    app = ready_app(tmp_path)
    app.open_pdf_source(_two_listing_pdf(tmp_path / "a.pdf"))
    out = tmp_path / "out"
    out.mkdir()
    assert app.save_pdf_blocks(str(out)) == 2
    assert sorted(os.listdir(out)) == ["block_01_p1.py", "block_02_p1.js"]
    assert (out / "block_02_p1.js").read_text() == "\n".join(JS) + "\n"
    app.destroy()


def test_unreadable_pdf_leaves_the_current_view_alone(tmp_path, monkeypatch):
    import insert_code_gui as gui
    errors = []
    app = ready_app(tmp_path)
    monkeypatch.setattr(gui.messagebox, "showerror", lambda title, text, **k: errors.append(text))
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"nope")
    assert app.open_pdf_source(str(bad)) is False and errors and app.pdf_view is None
    app.destroy()


FUNDAMENTAL = os.path.join(os.path.dirname(__file__), "data", "Modul_Praktikum__OOP_Python_Fundamental_MHS.pdf")


@pytest.mark.skipif(not os.path.exists(FUNDAMENTAL), reason="optional real sample (course material, not committed)")
def test_real_google_docs_export_has_six_parsing_python_blocks():
    import ast
    import pdf_code
    blocks = pdf_code.extract_pdf_code(FUNDAMENTAL)
    assert [b["language"] for b in blocks] == ["python"] * 6
    for b in blocks:
        ast.parse(b["text"])
    assert "Komponen" not in "\n".join(b["text"] for b in blocks)
