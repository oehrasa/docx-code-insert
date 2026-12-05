"""Import code from PDF in the GUI: chooser, drop, language, cancel and failure paths."""
import pytest

fitz = pytest.importorskip("pymupdf")

from test_editor_advanced import ready_app            # noqa: E402
from test_pdf_code import CODE, make_pdf               # noqa: E402


def _two_listing_pdf(path):
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 80), "Body prose text at full size.", fontsize=11, fontname="Helvetica")
    for i, line in enumerate(CODE[:2]):
        page.insert_text((72, 110 + i * 13), line, fontsize=8.5, fontname="Courier")
    page.insert_text((72, 170), "Now the second listing:", fontsize=11, fontname="Helvetica")
    js = ["function add(a, b) {", "  return a + b;", "}"]
    for i, line in enumerate(js):
        page.insert_text((72, 200 + i * 13), line, fontsize=8.5, fontname="Courier")
    doc.save(str(path))
    doc.close()
    return str(path)


def test_single_block_loads_without_asking(tmp_path, monkeypatch):
    app = ready_app(tmp_path)
    monkeypatch.setattr(app, "_choose_pdf_block", lambda *a: pytest.fail("chooser must not open for one block"))
    app.import_code_from_pdf(make_pdf(tmp_path / "one.pdf", [CODE]))
    assert app.code_text.get("1.0", "end-1c") == "\n".join(CODE)
    assert app.lang_var.get() == "python"
    assert "Imported PDF block" in app.status.get()
    app.destroy()


def test_several_blocks_go_through_the_chooser_and_pick_the_right_one(tmp_path, monkeypatch):
    app = ready_app(tmp_path)
    seen = {}

    def choose(blocks, path):
        seen["languages"] = [b["language"] for b in blocks]
        return 1
    monkeypatch.setattr(app, "_choose_pdf_block", choose)
    app.import_code_from_pdf(_two_listing_pdf(tmp_path / "two.pdf"))
    assert len(seen["languages"]) == 2
    assert app.code_text.get("1.0", "end-1c").startswith("function add(a, b) {")
    assert app.lang_var.get() == "javascript"
    app.destroy()


def test_cancelling_the_chooser_leaves_the_code_box_alone(tmp_path, monkeypatch):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "keep me")
    monkeypatch.setattr(app, "_choose_pdf_block", lambda *a: None)
    app.import_code_from_pdf(_two_listing_pdf(tmp_path / "two.pdf"))
    assert app.code_text.get("1.0", "end-1c") == "keep me"
    app.destroy()


def test_import_normalizes_line_endings_and_keeps_tabs(tmp_path, monkeypatch):
    app = ready_app(tmp_path)
    import pdf_code
    monkeypatch.setattr(pdf_code, "extract_pdf_code", lambda path: [{
        "text": "if x:\r\n\treturn 1\r", "language": "python", "page_start": 0, "page_end": 0,
        "first_line": "if x:", "parses": True}])
    app.import_code_from_pdf(str(tmp_path / "fake.pdf"))
    assert app.code_text.get("1.0", "end-1c") == "if x:\n\treturn 1\n"
    app.destroy()


def test_pdf_without_code_says_so_and_changes_nothing(tmp_path, monkeypatch):
    import insert_code_gui as gui
    messages = []
    monkeypatch.setattr(gui.messagebox, "showinfo", lambda title, text, **k: messages.append(text))
    app = ready_app(tmp_path)
    monkeypatch.setattr(gui.messagebox, "showinfo", lambda title, text, **k: messages.append(text))
    doc = fitz.open()
    doc.new_page(width=595, height=842).insert_text((72, 80), "just prose", fontsize=11, fontname="Helvetica")
    path = tmp_path / "prose.pdf"
    doc.save(str(path))
    doc.close()
    app.code_text.insert("1.0", "keep me")
    app.import_code_from_pdf(str(path))
    assert messages and "No code blocks" in messages[-1]
    assert app.code_text.get("1.0", "end-1c") == "keep me"
    app.destroy()


def test_unreadable_pdf_shows_an_error_not_a_traceback(tmp_path, monkeypatch):
    import insert_code_gui as gui
    errors = []
    app = ready_app(tmp_path)
    monkeypatch.setattr(gui.messagebox, "showerror", lambda title, text, **k: errors.append(text))
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf at all")
    app.import_code_from_pdf(str(bad))
    assert errors and "Could not read this PDF" in errors[-1]
    app.destroy()


def test_missing_pymupdf_is_reported_clearly(tmp_path, monkeypatch):
    import insert_code_gui as gui
    import pdf_code
    errors = []
    app = ready_app(tmp_path)
    monkeypatch.setattr(gui.messagebox, "showerror", lambda title, text, **k: errors.append(text))

    def boom():
        raise RuntimeError("PyMuPDF is not installed; run `pip install PyMuPDF`")
    monkeypatch.setattr(pdf_code, "_fitz", boom)
    app.import_code_from_pdf(str(tmp_path / "x.pdf"))
    assert errors and "PyMuPDF" in errors[-1]
    app.destroy()


def test_dropping_a_pdf_shows_it_in_the_preview(tmp_path):
    app = ready_app(tmp_path)
    path = make_pdf(tmp_path / "drop.pdf", [CODE])

    class Event:
        data = "{" + path + "}"
    app.on_drop(Event())
    assert app.pdf_view and app.pdf_view["path"] == path
    assert [app.rows[i][1] for i in sorted(app.code_flags)] == CODE
    app.destroy()


def test_chooser_dialog_preselects_the_longest_block_and_returns_it(tmp_path):
    import insert_code_gui as gui
    app = ready_app(tmp_path)
    blocks = [
        {"text": "a", "language": "bash", "page_start": 1, "page_end": 1, "first_line": "a"},
        {"text": "x = 1\ny = 2\nz = 3", "language": "python", "page_start": 2, "page_end": 3, "first_line": "x = 1"},
    ]
    dialog = gui.PdfBlockDialog(app, blocks, "doc.pdf")
    app.update()
    assert dialog.tree.selection() == ("1",)
    assert dialog.tree.item("1", "values")[0] == "3-4"
    dialog.accept()
    assert dialog.choice == 1
    app.destroy()


def test_pdf_button_is_visible_next_to_load_file(tmp_path):
    from tkinter import ttk
    app = ready_app(tmp_path)

    def texts(widget):
        found = []
        for child in widget.winfo_children():
            if isinstance(child, ttk.Button):
                found.append(child.cget("text"))
            found += texts(child)
        return found
    labels = texts(app)
    assert "From PDF…" in labels and "Load file…" in labels
    app.destroy()
