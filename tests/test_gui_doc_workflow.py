"""GUI data-safety tests for the current working document."""
import os
import zipfile
from lxml import etree

import pytest

from insert_code_gui import config_path, default_font
import insert_highlighted_code as engine
from insert_highlighted_code import load
from test_engine import gui_app_or_skip, make_docx, text_of

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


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
    return gui_app_or_skip()


def test_save_as_makes_the_output_the_active_document(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "original.docx")
    output = tmp_path / "result.docx"
    app.doc_var.set(str(doc))
    app.refresh()
    app.select_row(0)
    app.code_text.insert("1.0", "class X:\n    pass\n")
    app.mode_var.set("saveas")
    app.out_var.set(str(output))
    app.insert()
    assert os.path.isfile(output)
    assert "class X:" in text_of(output)
    assert "class X:" not in text_of(doc)
    assert app.doc_var.get() == str(output)
    assert app.mode_var.get() == "backup"
    assert app.out_var.get() == ""
    app.destroy()


def test_insert_replace_normal_docx_text(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "replace.docx")
    app.doc_var.set(str(doc))
    app.refresh()
    app.select_row(0)
    app.code_text.insert("1.0", "Replaced world\n")
    app.place_var.set("replace")
    app.insert()
    assert "Replaced world" in text_of(doc)
    assert "Hello world" not in text_of(doc)
    app.destroy()


def test_opening_a_document_resets_transient_state(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "first.docx")
    app.doc_var.set(str(doc))
    app.refresh()
    app.multi_selection.add(5)
    app.code_block_target = (1, 2)
    app.doc_var.set(str(make_docx(tmp_path / "second.docx")))
    app._open_document_from_entry()
    assert app.code_block_target is None
    assert app.multi_selection == set()
    app.destroy()


def test_reset_settings_restores_visible_values(tmp_path):
    app = ready_app(tmp_path)
    app.theme_var.set("Dark")
    app.font_var.set("Times New Roman")
    app.lang_var.set("c")
    app.place_var.set("before")
    app.size_var.set("12")
    app.bg_var.set("ABCDEF")
    app.mode_var.set("saveas")
    app.backup_var.set(False)
    app.fold_var.set(True)
    app.skip_var.set(True)
    app.preview_zoom_var.set(12)
    app.editor_ghost_var.set(True)
    app.context_lines_var.set(0)
    app.save_settings()
    from tkinter import messagebox
    messagebox.askyesno = lambda *a, **k: True
    app.reset_settings()
    assert app.theme_var.get() == "Editor (Geany-like)"
    assert app.font_var.get() == default_font()
    assert app.lang_var.get() == "python"
    assert app.place_var.get() == "after"
    assert app.size_var.get() == "10"
    assert app.bg_var.get() == "F7F7F7"
    assert app.mode_var.get() == "backup"
    assert app.backup_var.get() is True
    assert app.fold_var.get() is False
    assert app.skip_var.get() is False
    assert app.preview_zoom_var.get() == 9
    assert app.editor_ghost_var.get() is False
    assert app.context_lines_var.get() == 2
    assert not os.path.isfile(config_path())
    app.destroy()


def test_clear_and_load_cancel_code_block_editing(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "cancel.docx")
    engine.insert_code(doc, "a = 1\n", 0, backup=False)
    app.doc_var.set(str(doc))
    app.refresh()
    app.select_row(1)
    app.edit_code_block()
    assert app.code_block_target == (1, 1)
    assert app.insert_btn.cget("text") == "Replace block"
    app.clear_code()
    assert app.code_block_target is None
    assert app.insert_btn.cget("text") == "Insert code"
    code_file = tmp_path / "extra.py"
    code_file.write_text("b = 2\n", encoding="utf-8")
    app._load_code(str(code_file))
    assert app.code_block_target is None
    assert app.insert_btn.cget("text") == "Insert code"
    app.destroy()


def test_three_edits_undo_and_redo(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "undo-redo.docx")
    app.doc_var.set(str(doc))
    app.refresh()
    app.select_row(0)
    app.code_text.insert("1.0", "alpha\n")
    app.insert()
    app.select_row(0)
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "beta\n")
    app.insert()
    app.select_row(0)
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "gamma\n")
    app.insert()

    assert "alpha" in text_of(doc)
    assert "beta" in text_of(doc)
    assert "gamma" in text_of(doc)
    app.undo()
    app.undo()
    app.undo()
    assert "alpha" not in text_of(doc)
    assert "beta" not in text_of(doc)
    assert "gamma" not in text_of(doc)
    app.redo()
    app.redo()
    app.redo()
    assert "alpha" in text_of(doc)
    assert "beta" in text_of(doc)
    assert "gamma" in text_of(doc)
    app.destroy()


def test_structured_edit_preserves_inline_formatting(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "inline-gui.docx")
    _, data = load(doc)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find("{%s}body" % W)
    body[0].clear()
    run1 = etree.SubElement(body[0], "{%s}r" % W)
    etree.SubElement(etree.SubElement(run1, "{%s}rPr" % W), "{%s}b" % W)
    etree.SubElement(run1, "{%s}t" % W).text = "Hello "
    run2 = etree.SubElement(body[0], "{%s}r" % W)
    etree.SubElement(etree.SubElement(run2, "{%s}rPr" % W), "{%s}i" % W)
    etree.SubElement(run2, "{%s}t" % W).text = "world"
    data["word/document.xml"] = etree.tostring(root, xml_declaration=True,
                                               encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(doc, "w") as z:
        for name, payload in data.items():
            z.writestr(name, payload)

    app.doc_var.set(str(doc))
    app.refresh()
    app.select_row(0)
    app.open_structured()
    dialog = [c for c in app.winfo_children() if c.winfo_class() == "Toplevel"][0]
    for _ in range(10):
        app.update()
    dialog.mode_var.set("edit")
    dialog._apply_mode()
    dialog.insert()
    app.update()
    xml = etree.tostring(etree.fromstring(load(app.doc_var.get())[1]["word/document.xml"]))
    assert b"<w:b/>" in xml
    assert b"<w:i/>" in xml
    from insert_highlighted_code import paragraph_text
    body = etree.fromstring(load(app.doc_var.get())[1]["word/document.xml"]).find("{%s}body" % W)
    assert paragraph_text(body[0]) == "Hello world"
    app.destroy()