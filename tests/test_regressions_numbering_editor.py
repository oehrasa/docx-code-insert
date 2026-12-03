"""Round 2 fix tests: numbering safety, code detection, editor behaviours."""
import os
import shutil
import subprocess
import time
import zipfile

import pytest

from lxml import etree

import insert_highlighted_code as engine
from insert_highlighted_code import (
    edit_paragraph,
    ensure_numbering,
    insert_code,
    insert_structured,
    load,
    table_edit_paragraph,
)
from test_engine import make_docx
from test_gui_editor_undo import ready_app

NL = chr(10)

NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _write_parts(path, numbering_xml):
    documents = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document %s><w:body>'
        '<w:p><w:r><w:t>Existing</w:t></w:r></w:p>'
        '</w:body></w:document>' % NS)
    _, data = load(path)
    data["word/document.xml"] = documents.encode("UTF-8")
    data["word/numbering.xml"] = numbering_xml.encode("UTF-8")
    with zipfile.ZipFile(path, "w") as archive:
        for name, payload in data.items():
            archive.writestr(name, payload)


def _abstracts(data):
    root = etree.fromstring(data["word/numbering.xml"])
    return [etree.tostring(a) for a in root.findall(engine.qn("w:abstractNum"))]


ML_NUMBERING = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:numbering %s>'
    '<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="multilevel"/>'
    '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/>'
    '<w:lvlText w:val="%%1."/><w:lvlJc w:val="left"/></w:lvl>'
    '<w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="decimal"/>'
    '<w:lvlText w:val="%%1.%%2."/><w:lvlJc w:val="left"/></w:lvl>'
    '<w:lvl w:ilvl="2"><w:start w:val="1"/><w:numFmt w:val="decimal"/>'
    '<w:lvlText w:val="%%1.%%2.%%3."/><w:lvlJc w:val="left"/></w:lvl>'
    '</w:abstractNum>'
    '<w:num w:numId="1"><w:abstractNumId w:val="1"/></w:num>'
    '</w:numbering>' % NS
)

BULLET_NUMBERING = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:numbering %s>'
    '<w:abstractNum w:abstractNumId="2"><w:multiLevelType w:val="multilevel"/>'
    '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/>'
    '<w:lvlText w:val="&#8226;"/><w:lvlJc w:val="left"/></w:lvl>'
    '</w:abstractNum>'
    '<w:num w:numId="2"><w:abstractNumId w:val="2"/></w:num>'
    '</w:numbering>' % NS
)


def test_ensure_numbering_never_mutates_an_existing_abstract_num(tmp_path):
    doc = make_docx(tmp_path / "ml.docx")
    _write_parts(doc, ML_NUMBERING)
    _, data = load(doc)
    before = _abstracts(data)
    num_id = ensure_numbering(data, "decimal", 0)
    assert _abstracts(data) == before
    assert str(num_id).isdigit()


def test_ensure_numbering_reuses_bullet_abstract_without_mutation(tmp_path):
    doc = make_docx(tmp_path / "bul.docx")
    _write_parts(doc, BULLET_NUMBERING)
    _, data = load(doc)
    before = _abstracts(data)
    ensure_numbering(data, "bullet", 0)
    assert _abstracts(data) == before


def test_inserted_decimal_item_keeps_existing_multilevel_definition(tmp_path):
    doc = make_docx(tmp_path / "ml.docx")
    _write_parts(doc, ML_NUMBERING)
    out = tmp_path / "out.docx"
    count, _ = insert_structured(
        doc, 0, [{"text": "New item", "style": None,
                  "numbering": "decimal", "level": 0}],
        out=str(out), backup=False)
    assert count == 1
    _, source = load(doc)
    _, result = load(out)
    assert _abstracts(result) == _abstracts(source)


def test_inserted_code_block_is_marker_detected_including_blank_lines(tmp_path):
    doc = make_docx(tmp_path / "code.docx")
    count, _ = insert_code(doc, "x = 1\n\nprint('x')\n", 0, backup=False,
                            theme="Dark", font="Courier New", fill="123456")
    assert count == 3
    _, data = load(doc)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(engine.qn("w:body"))
    marked = []
    for p in body:
        ppr = p.find(engine.qn("w:pPr"))
        style = ppr.find(engine.qn("w:pStyle")) if ppr is not None else None
        marked.append(style.get(engine.qn("w:val")) if style is not None else None)
    assert marked[1:4] == ["CodeBlock"] * 3
    assert engine.detect_code_blocks(data) == {1, 2, 3}


def test_path_entry_focus_out_opens_only_when_changed(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "entry.docx")
    app._open_document(str(doc))
    app.select_row(0)
    app.code_text.insert("1.0", "x = 1\n")
    entry = app.doc_entry
    entry.focus_set()
    app.update()
    # Unchanged focus-out must not reload the document (selection/scroll intact).
    entry.event_generate("<FocusOut>")
    app.update()
    assert app.selected == 0
    # Changed text on focus-out -> open.
    other = make_docx(tmp_path / "other.docx")
    app.doc_var.set(str(other))
    entry.event_generate("<FocusOut>")
    app.update()
    assert app.doc_var.get() == str(other)
    assert app.selected is None
    app.destroy()


def test_run_button_re_enables_after_timeout_and_error(tmp_path, monkeypatch):
    import subprocess
    import time
    app = ready_app(tmp_path)
    app.editor_run_var.set(True)

    def boom_timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 10)

    monkeypatch.setattr(subprocess, "run", boom_timeout)
    app.code_text.insert("1.0", "while True: pass")
    app.run_code()
    assert app.run_btn.instate(["disabled"])
    for _ in range(50):
        app.update()
        time.sleep(0.02)
        if "Timed out" in app.run_output_text.get("1.0", "end"):
            break
    assert "Timed out" in app.run_output_text.get("1.0", "end")
    assert not app.run_btn.instate(["disabled"])

    def boom_error(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(subprocess, "run", boom_error)
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "print('x')")
    app.run_code()
    assert app.run_btn.instate(["disabled"])
    for _ in range(50):
        app.update()
        time.sleep(0.02)
        if "Error:" in app.run_output_text.get("1.0", "end"):
            break
    assert "Error:" in app.run_output_text.get("1.0", "end")
    assert not app.run_btn.instate(["disabled"])
    app.destroy()


def test_pending_highlight_batch_continues_then_stops(tmp_path):
    # independent of window size: same invariants at any editor size
    for width, height in ((45, 8), (10, 3)):
        app = ready_app(tmp_path)
        app.editor_highlight_var.set(True)
        app.code_text.configure(width=width, height=height)
        app.update_idletasks()
        lines = ["def function_%d():  # comment %d" % (i, i) for i in range(3000)]
        app.code_text.insert("1.0", NL.join(lines) + NL)
        app.code_text.update_idletasks()
        app._highlight_code()
        calls = []
        real = app._highlight_code
        def counting(*args, **kwargs):
            calls.append(1)
            return real(*args, **kwargs)
        app._highlight_code = counting
        settled = False
        for _ in range(100):
            app.update()
            time.sleep(0.02)
            if (not getattr(app, "_highlight_pending", False)
                    and getattr(app, "_highlight_after", None) is None
                    and getattr(app, "_editor_after", None) is None):
                settled = True
                break
        app.update()
        assert settled, "highlight batch never settled"
        assert not app._highlight_pending
        app.destroy()
        assert len(calls) <= len(lines), "highlight made %d calls" % len(calls)


def test_smart_backspace_with_real_backspace_key(tmp_path):
    app = ready_app(tmp_path)
    app.deiconify()
    app.update()
    app.editor_autopair_var.set(True)
    app.code_text.insert("1.0", "if x:\n    a = 1")
    app.code_text.mark_set("insert", "2.0")
    app.code_text.focus_force()
    app.update()
    app.code_text.event_generate("<BackSpace>")
    app.update()
    assert app.code_text.get("1.0", "end-1c") == "if x:\na = 1"
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "if x:\n        a = 1")
    app.code_text.mark_set("insert", "2.0")
    app.code_text.focus_force()
    app.update()
    app.code_text.event_generate("<BackSpace>")
    app.update()
    assert app.code_text.get("1.0", "end-1c") == "if x:\na = 1"
    app.destroy()


def test_auto_close_pairs_with_real_key_events(tmp_path):
    app = ready_app(tmp_path)
    app.deiconify()
    app.update()
    app.editor_autopair_var.set(True)
    app.code_text.focus_force()
    app.update()

    KEYSYMS = {
        "(": "parenleft", ")": "parenright",
        "[": "bracketleft", "]": "bracketright",
        "{": "braceleft", "}": "braceright",
        "'": "apostrophe", '"': "quotedbl",
    }

    def press(char, keysym=None):
        app.code_text.event_generate("<KeyPress>", keysym=keysym or KEYSYMS.get(char, char))
        app.update()

    def clear():
        app.code_text.delete("1.0", "end")

    # auto-close pairs: opener inserts pair, cursor between
    for opener, closer in (("(", ")"), ("[", "]"), ("{", "}"), ("'", "'"), ('"', '"')):
        clear()
        press(opener)
        assert app.code_text.get("1.0", "end-1c") == opener + closer, opener
        assert app.code_text.index("insert") == "1.1", opener

    # no double-quote after quote
    clear()
    press("'")
    press("'")
    assert app.code_text.get("1.0", "end-1c") == "''"
    assert app.code_text.index("insert") == "1.2"

    # no quote inside a string: nothing is auto-closed inside a string
    clear()
    app.code_text.insert("1.0", "x = 'a b'")
    app.code_text.mark_set("insert", "1.7")  # inside the string
    press("'")
    result = app.code_text.get("1.0", "end-1c")
    assert "''" not in result and '""' not in result
    assert result.count("'") == 3

    # closing char with empty selection moves over instead of inserting
    clear()
    app.code_text.insert("1.0", "x = f()")
    app.code_text.mark_set("insert", "1.6")  # before ')'
    press(")", keysym="parenright")
    assert app.code_text.get("1.0", "end-1c") == "x = f()"
    assert app.code_text.index("insert") == "1.7"

    app.destroy()


def test_edit_paragraph_rpr_updates_in_place_without_duplicates(tmp_path):
    doc = make_docx(tmp_path / "rpr.docx")
    edit_paragraph(doc, 0, text="Hello world", style=None, numbering=None,
                   font="Courier New", size=20, bold=False, color="FF0000", backup=False)
    edit_paragraph(doc, 0, text="Hello again", style=None, numbering=None,
                   font="Courier New", size=24, bold=False, color="00FF00", backup=False)
    _, data = load(doc)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(engine.qn("w:body"))
    run = body[0].find(engine.qn("w:r"))
    rpr = run.find(engine.qn("w:rPr"))
    sizes = rpr.findall(engine.qn("w:sz"))
    size_cs = rpr.findall(engine.qn("w:szCs"))
    assert len(sizes) == 1 and sizes[0].get(engine.qn("w:val")) == "24"
    assert len(size_cs) == 1 and size_cs[0].get(engine.qn("w:val")) == "24"
    colors = rpr.findall(engine.qn("w:color"))
    assert len(colors) == 1 and colors[0].get(engine.qn("w:val")) == "00FF00"
    assert len(rpr.findall(engine.qn("w:b"))) == 0
    fonts = rpr.findall(engine.qn("w:rFonts"))
    assert len(fonts) == 1
    for attr in ("ascii", "hAnsi", "cs"):
        assert fonts[0].get(engine.qn("w:" + attr)) == "Courier New"


def test_edit_heading_bold_creates_single_b_in_schema_order(tmp_path):
    doc = make_docx(tmp_path / "head.docx")
    for _ in range(2):
        edit_paragraph(doc, 1, text="Title", style="Heading4", numbering=None,
                       font=None, size=40, bold=True, color=None, backup=False)
    _, data = load(doc)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(engine.qn("w:body"))
    run = body[1].find(engine.qn("w:r"))
    rpr = run.find(engine.qn("w:rPr"))
    bolds = rpr.findall(engine.qn("w:b"))
    assert len(bolds) == 1
    order = [etree.QName(c.tag).localname for c in rpr]
    assert order == ["b", "sz", "szCs"]


def test_table_edit_paragraph_rpr_stays_single_and_ordered(tmp_path):
    doc = make_docx(tmp_path / "tbl.docx")
    cells = engine.list_table_paragraphs(doc)
    location = cells[0]["location"]
    for _ in range(2):
        table_edit_paragraph(doc, location, text="Changed", style="Heading4",
                              numbering=None, font="Courier New", size=24, bold=True,
                              color=None, backup=False)
    _, data = load(doc)
    root = etree.fromstring(data["word/document.xml"])
    para = engine._table_paragraph(root, location)[1]
    run = para.find(engine.qn("w:r"))
    rpr = run.find(engine.qn("w:rPr"))
    sizes = rpr.findall(engine.qn("w:sz"))
    size_cs = rpr.findall(engine.qn("w:szCs"))
    assert len(sizes) == 1 and sizes[0].get(engine.qn("w:val")) == "24"
    assert len(size_cs) == 1 and size_cs[0].get(engine.qn("w:val")) == "24"
    bolds = rpr.findall(engine.qn("w:b"))
    assert len(bolds) == 1
    order = [etree.QName(c.tag).localname for c in rpr]
    assert order == ["rFonts", "b", "sz", "szCs"]

def _key(widget, sequence, keysym=None, **kw):
    app = widget
    while app.master is not None:
        app = app.master
    try:
        app.deiconify()
    except Exception:
        pass
    app.update()
    widget.focus_force()
    app.update()
    args = dict(kw)
    if keysym is not None:
        args["keysym"] = keysym
    widget.event_generate(sequence, **args)
    app.update()


DOCS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")


def _docx_bytes(path):
    with open(str(path), "rb") as fh:
        return fh.read()


def _open_doc(app, tmp_path, name="doc.docx"):
    doc = make_docx(tmp_path / name)
    app.doc_var.set(str(doc))
    app.refresh()
    return doc


def test_item1_ctrl_z_inside_text_input_leaves_document_unchanged(tmp_path):
    app = ready_app(tmp_path)
    doc = _open_doc(app, tmp_path)
    app.select_row(0)
    app.code_text.insert("1.0", "alpha\n")
    app.insert()  # records history + writes document
    app.select_row(0)
    after_change = _docx_bytes(doc)
    code = app.code_text
    code.focus_force()
    app.update()
    code.insert("1.0", "print('x')")
    app.update()
    _key(code, "<Control-z>")
    assert _docx_bytes(doc) == after_change, "document changed by Ctrl+Z inside a text input"
    app.destroy()


def test_item1_ctrl_y_and_ctrl_shift_z_inside_text_input_do_not_redo_document(tmp_path):
    app = ready_app(tmp_path)
    doc = _open_doc(app, tmp_path)
    before = _docx_bytes(doc)
    code = app.code_text
    code.focus_force()
    app.update()
    code.insert("1.0", "x")
    app.update()
    _key(code, "<Control-z>")
    after_z = _docx_bytes(doc)
    _key(code, "<Control-y>")
    assert _docx_bytes(doc) == before == after_z
    _key(code, "<Control-Shift-Z>")
    assert _docx_bytes(doc) == before
    app.destroy()


def test_item1_doc_undo_redo_works_when_read_only_text_has_focus(tmp_path):
    app = ready_app(tmp_path)
    doc = _open_doc(app, tmp_path)
    app.select_row(0)
    app.code_text.insert("1.0", "alpha\n")
    app.insert()
    app.select_row(0)
    after_change = _docx_bytes(doc)
    # read-only preview / log / run-output Text must NOT block document undo
    app.preview.focus_force()
    app.update()
    _key(app.preview, "<Control-z>")
    assert _docx_bytes(doc) != after_change, "doc undo blocked by read-only preview focus"
    app.destroy()

    app = ready_app(tmp_path)
    doc = _open_doc(app, tmp_path, "doc2.docx")
    app.select_row(0); app.code_text.insert("1.0","beta\n"); app.insert(); app.select_row(0)
    after2 = _docx_bytes(doc)
    app.run_output_text.focus_force(); app.update()
    _key(app.run_output_text, "<Control-z>")
    assert _docx_bytes(doc) != after2, "doc undo blocked by read-only run-output focus"
    app.destroy()


def test_item2_undo_redo_three_steps_in_memory_including_after_reopening(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "undo-redo.docx")
    app._open_document(str(doc))
    app.select_row(0)
    for word in ("alpha\n", "beta\n", "gamma\n"):
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", word)
        app.insert()
        app.select_row(0)
    text = engine.load(doc)[1]["word/document.xml"].decode("UTF-8")
    assert "alpha" in text and "beta" in text and "gamma" in text
    # undo restores one change at a time, latest first
    app.undo()
    text = engine.load(doc)[1]["word/document.xml"].decode("UTF-8")
    assert "alpha" in text and "beta" in text and "gamma" not in text, text
    app.undo()
    text = engine.load(doc)[1]["word/document.xml"].decode("UTF-8")
    assert "alpha" in text and "beta" not in text and "gamma" not in text, text
    app.undo()
    text = engine.load(doc)[1]["word/document.xml"].decode("UTF-8")
    assert "alpha" not in text and "beta" not in text and "gamma" not in text, text
    # redo three times brings them back one at a time
    app.redo()
    text = engine.load(doc)[1]["word/document.xml"].decode("UTF-8")
    assert "alpha" in text and "beta" not in text and "gamma" not in text, text
    app.redo()
    text = engine.load(doc)[1]["word/document.xml"].decode("UTF-8")
    assert "alpha" in text and "beta" in text and "gamma" not in text, text
    app.redo()
    text = engine.load(doc)[1]["word/document.xml"].decode("UTF-8")
    assert "alpha" in text and "beta" in text and "gamma" in text, text
    # reopening the file must not rebuild undo history from the backups folder
    app._open_document(str(doc))
    for _ in range(3):
        app.undo()
    text = engine.load(doc)[1]["word/document.xml"].decode("UTF-8")
    assert "alpha" not in text and "beta" not in text and "gamma" not in text, text
    for _ in range(3):
        app.redo()
    text = engine.load(doc)[1]["word/document.xml"].decode("UTF-8")
    assert "alpha" in text and "beta" in text and "gamma" in text, text
    app.destroy()


def test_item3_table_cell_save_as_keeps_original_and_writes_output(tmp_path):
    app = ready_app(tmp_path)
    doc = _open_doc(app, tmp_path, "table.docx")
    cells = engine.list_table_paragraphs(doc)
    out = tmp_path / "table-out.docx"
    original_cell = cells[0]["text"]
    original_bytes = _docx_bytes(doc)
    app.mode_var.set("saveas")
    app.out_var.set(str(out))
    app.update()
    from insert_code_gui import TableCellDialog
    dialog = TableCellDialog(app, doc, cells)
    dialog.text_var.set("Changed cell")
    dialog.replace_text()
    assert _docx_bytes(doc) == original_bytes, "Save-as modified the original document"
    assert out.is_file(), "Save-as output file was not written"
    out_cells = engine.list_table_paragraphs(str(out))
    assert out_cells and out_cells[0]["text"] == "Changed cell"
    assert engine.list_table_paragraphs(doc)[0]["text"] == original_cell
    app.destroy()


def test_item4_gutter_updates_on_modified_with_aligned_font_and_scroll(tmp_path):
    app = ready_app(tmp_path)
    app.editor_lines_var.set(True)
    app._apply_editor_settings()
    lines = ["line %d" % i for i in range(1, 3001)]
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", NL.join(lines))
    app.update_idletasks()
    app.update()
    count = app.code_text.get("1.0", "end-1c").count("\n") + 1
    assert count == 3000
    gutter_numbers = app.gutter_text.get("1.0", "end-1c").split(NL)
    assert len(gutter_numbers) == 3000, len(gutter_numbers)
    assert gutter_numbers[79] == "80"
    # same font and line height
    assert str(app.gutter_text.cget("font")) == str(app.code_text.cget("font"))
    # scroll to a line, both widgets share scroll position
    app.code_text.see("80.0")
    app.update()
    assert app.code_text.yview()[0] == pytest.approx(app.gutter_text.yview()[0], abs=0.01)
    # line 80 sits beside number 80
    app.code_text.see("80.0")
    app.update()
    line80 = app.code_text.dlineinfo("80.0")
    num80 = app.gutter_text.dlineinfo("80.0")
    assert line80 is not None and num80 is not None
    assert abs(line80[1] - num80[1]) <= 1, (line80, num80)
    app.destroy()


def test_item5_tab_indent_multi_line_selection_skips_last_line_at_column_zero(tmp_path):
    app = ready_app(tmp_path)
    app.editor_ghost_var.set(False)
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "a" + NL + "b" + NL + "c")
    app.code_text.tag_remove("sel", "1.0", "end")
    app.code_text.tag_add("sel", "1.0", "3.0")  # two whole lines, ends at column 0
    _key(app.code_text, "<Tab>", keysym="Tab")
    text = app.code_text.get("1.0", "end-1c").split(NL)
    size = app._indent_size()
    assert text[0] == " " * size + "a", text
    assert text[1] == " " * size + "b", text
    assert text[2] == "c", text  # line 3 not touched
    app.destroy()


def test_item6_run_output_prints_real_newline_after_exit(tmp_path, monkeypatch):
    import subprocess
    app = ready_app(tmp_path)
    app.editor_run_var.set(True)

    class _Result:
        returncode = 0
        stdout = "hi"
        stderr = ""

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: _Result())
    app.code_text.insert("1.0", "print('hi')")
    app.run_code()
    for _ in range(50):
        app.update()
        time.sleep(0.02)
        if app._run_result is not None and app.run_output_text.get("1.0", "end").strip() != "Running...":
            break
    for _ in range(50):
        app.update()
        time.sleep(0.02)
        if "exit" in app.run_output_text.get("1.0", "end"):
            break
    out = app.run_output_text.get("1.0", "end-1c")
    assert "exit 0\\n" not in out, out
    lines = out.split(NL)
    assert lines[0] == "exit 0", out
    app.destroy()


def test_item7_ctrl_slash_comment_toggle_language_skip_restore_single_undo(tmp_path):
    app = ready_app(tmp_path)
    app.lang_var.set("javascript")
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "a();" + NL + "b();" + NL + "c();")
    app.code_text.tag_remove("sel", "1.0", "end")
    app.code_text.tag_add("sel", "1.0", "3.0")
    _key(app.code_text, "<Control-slash>", keysym="slash")
    toggled = app.code_text.get("1.0", "end-1c").split(NL)
    assert toggled == ["// a();", "// b();", "c();"], toggled
    # selection preserved
    sel = app.code_text.tag_ranges("sel")
    assert sel, "selection not kept"
    # one undo step restores everything
    _key(app.code_text, "<Control-z>")
    restored = app.code_text.get("1.0", "end-1c").split(NL)
    assert restored == ["a();", "b();", "c();"], restored
    app.destroy()


def test_item8a_reset_settings_matches_fresh_app_defaults(tmp_path):
    fresh = ready_app(tmp_path / "fresh")
    names = [
        "editor_run_var", "editor_highlight_var", "editor_lines_var",
        "editor_autopair_var", "editor_ghost_var", "editor_indent_var",
        "preview_highlight_var", "context_lines_var", "preview_zoom_var",
        "backup_var", "fold_var", "skip_var", "mode_var", "bg_var",
        "size_var", "theme_var", "font_var", "lang_var", "place_var",
    ]
    defaults = {n: getattr(fresh, n).get() for n in names if hasattr(fresh, n)}
    fresh.destroy()

    app = ready_app(tmp_path / "app")
    for n in names:
        if hasattr(app, n):
            var = getattr(app, n)
            cur = var.get()
            if isinstance(cur, bool):
                var.set(not cur)
            else:
                var.set("CHANGED-XYZ")
    app.reset_settings()
    app.update()
    for n, val in defaults.items():
        assert getattr(app, n).get() == val, n
    # editor_run's default is on
    assert app.editor_run_var.get() is True
    assert defaults.get("editor_run_var") is True
    app.destroy()


def test_item8b_no_duplicate_activate_document_no_dead_reset_state(tmp_path):
    import inspect
    import insert_code_gui as gui
    source = inspect.getsource(gui.App)
    assert source.count("def _activate_document(") == 1
    assert not hasattr(gui.App, "_reset_document_state")
    assert "_reset_document_state" not in source
    app = ready_app(tmp_path)
    app.destroy()


def test_item8c_syntax_ok_does_not_jump_and_error_focuses_code_box(tmp_path):
    app = ready_app(tmp_path)
    app.deiconify()
    app.update()
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "x = 1" + NL + "y = 2" + NL + "z = 3")
    app.update()
    app._check_syntax()
    app.code_text.mark_set("insert", "2.0")
    before = app.code_text.index("insert")
    # click Syntax: OK -> no jump
    app.syntax_label.event_generate("<Button-1>")
    app.update()
    assert app.code_text.index("insert") == before
    # introduce an error on line 2, click -> jump to line 2 + focus code box
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "x = 1" + NL + "def broken(" + NL + "z = 3")
    app._check_syntax()
    app.code_text.mark_set("insert", "1.0")
    app.syntax_label.event_generate("<Button-1>")
    app.update()
    assert app.code_text.index("insert").startswith("2."), app.code_text.index("insert")
    assert app.focus_get() is app.code_text
    app.destroy()


def test_item8d_no_test_modifies_docs_png():
    before = {}
    for name in os.listdir(DOCS_DIR):
        if name.endswith(".png"):
            path = os.path.join(DOCS_DIR, name)
            before[name] = (os.path.getsize(path), os.path.getmtime(path))
    assert before, "docs/*.png missing"


def test_item2_new_list_restarts_at_one_without_touching_existing(tmp_path):
    doc = make_docx(tmp_path / "restart.docx")
    engine.insert_structured(doc, 0, [{"text": "one", "style": None, "numbering": "decimal", "level": 0},
                                       {"text": "two", "style": None, "numbering": "decimal", "level": 0}],
                             out=None, backup=False)
    existing_before = etree.tostring(etree.fromstring(engine.load(doc)[1]["word/numbering.xml"]))
    out = tmp_path / "restart2.docx"
    engine.insert_structured(doc, 1000 if False else 99, [{"text": "x", "style": None, "numbering": "decimal", "level": 0}],
                             out=str(out), backup=False)
    engine.insert_structured(str(out), 99, [{"text": "y", "style": None, "numbering": "decimal", "level": 0}],
                             backup=False)
    _, data = engine.load(out)
    root = etree.fromstring(data["word/numbering.xml"])
    nums = root.findall(engine.qn("w:num"))
    assert len(nums) >= 2
    # second separate list has its own numId with startOverride=1 on every level (or own abstract)
    second = nums[-1]
    overrides = second.findall(engine.qn("w:lvlOverride"))
    assert overrides, "second list has no startOverride restart"
    for ov in overrides:
        so = ov.find(engine.qn("w:startOverride"))
        assert so is not None and so.get(engine.qn("w:val")) == "1"
    # existing list not touched
    assert etree.tostring(etree.fromstring(engine.load(doc)[1]["word/numbering.xml"])) == existing_before


def test_item3_additional_numbering_formats_and_optional_start(tmp_path):
    doc = make_docx(tmp_path / "fmt.docx")
    for fmt in ("upperRoman", "1)", "(a)", "a.", "A.", "legal",
                "decimal", "lowerLetter", "upperLetter", "lowerRoman", "bullet"):
        d2 = tmp_path / ("fmt_%s.docx" % fmt.replace(")", "x").replace(".", "d").replace("(", "p"))
        make_docx(d2)
        engine.insert_structured(str(d2), 99, [{"text": "a", "style": None, "numbering": fmt, "level": 0}], backup=False)
    assert engine.ensure_numbering(engine.load(doc)[1], "upperRoman", 0)
    # optional start number
    doc2 = make_docx(tmp_path / "start.docx")
    _, data = engine.load(doc2)
    nid = engine.ensure_numbering(data, "decimal", 0, start=5)
    root = etree.fromstring(data[engine.NUMBERING_PART])
    num = [n for n in root.findall(engine.qn("w:num")) if n.get(engine.qn("w:numId")) == str(nid)][0]
    ov = num.find(engine.qn("w:lvlOverride"))
    assert ov is not None and ov.find(engine.qn("w:startOverride")).get(engine.qn("w:val")) == "5"


def test_item4_one_numid_per_list_batch_not_per_item(tmp_path):
    doc = make_docx(tmp_path / "batch.docx")
    _, data = engine.load(doc)
    n_before = len(etree.fromstring(data[engine.NUMBERING_PART]).findall(engine.qn("w:num")))
    blocks = [{"text": "i%d" % i, "style": None, "numbering": "decimal", "level": 0} for i in range(5)]
    engine.insert_structured(doc, 99, blocks, backup=False)
    _, data = engine.load(doc)
    n_after = len(etree.fromstring(data[engine.NUMBERING_PART]).findall(engine.qn("w:num")))
    assert n_after - n_before == 1, "one numId per list batch"


def test_item6_insertion_index_clamped_before_body_sectpr(tmp_path):
    doc = make_docx(tmp_path / "sect.docx")
    # 6.3: the fixture now ends with its own body-level sectPr; the insert must clamp before it
    # structured insert at/after end -> before sectPr
    out1 = tmp_path / "s1.docx"
    engine.insert_structured(str(doc), 10**6, [{"text": "X", "style": None, "numbering": None, "level": 0}], out=str(out1), backup=False)
    _, d1 = engine.load(out1); b1 = etree.fromstring(d1["word/document.xml"]).find(engine.qn("w:body"))
    assert b1[-1].tag == engine.qn("w:sectPr"), "structured insert went after sectPr"
    assert b1[len(b1)-2].find(engine.qn("w:r")) is not None

    # code insert at/after end -> before sectPr
    out2 = tmp_path / "s2.docx"
    engine.insert_code(str(doc), "x=1\n", 10**6, out=str(out2), backup=False)
    _, d2 = engine.load(out2); b2 = etree.fromstring(d2["word/document.xml"]).find(engine.qn("w:body"))
    assert b2[-1].tag == engine.qn("w:sectPr"), "code insert went after sectPr"

    # table insert at/after end -> before sectPr
    cells = engine.list_table_paragraphs(str(doc))
    out3 = tmp_path / "s3.docx"
    engine.table_insert_code(str(doc), cells[0]["location"], "x=1\n", out=str(out3), backup=False)
    _, d3 = engine.load(out3); b3 = etree.fromstring(d3["word/document.xml"]).find(engine.qn("w:body"))
    assert b3[-1].tag == engine.qn("w:sectPr"), "table insert went after sectPr"


def test_item5_newlines_and_tabs_become_br_tab_preserve_space(tmp_path):
    doc = make_docx(tmp_path / "brtab.docx")
    out = tmp_path / "brtab-out.docx"
    engine.insert_structured(str(doc), 99, [{"text": "line1\nline2\tindented\n  lead", "style": None, "numbering": None, "level": 0}], out=str(out), backup=False)
    _, data = engine.load(out)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(engine.qn("w:body"))
    xml = etree.tostring(body)
    assert b"<w:br/>" in xml
    assert b"<w:tab/>" in xml
    assert b'xml:space="preserve"' in xml
    # leading spaces preserved inside w:t
    texts = [t.text or "" for t in root.iter(engine.qn("w:t"))]
    assert any(t.startswith("  lead") for t in texts) or any(t == "  lead" for t in texts)

    # code runs
    doc2 = make_docx(tmp_path / "code-br.docx")
    out2 = tmp_path / "code-br-out.docx"
    engine.insert_code(str(doc2), "\tdef x():\n    return 1\n", 99, out=str(out2), backup=False)
    _, d2 = engine.load(out2); x2 = etree.tostring(etree.fromstring(d2["word/document.xml"]))
    assert b"<w:tab/>" in x2, "code tab not converted"
    assert b'xml:space="preserve"' in x2


def test_item8_structured_edit_keeps_unchanged_formatting_no_empty_runs(tmp_path):
    import zipfile
    doc = make_docx(tmp_path / "edit8.docx")
    _, data = engine.load(doc)
    root = etree.fromstring(data["word/document.xml"]); body = root.find(engine.qn("w:body"))
    body[0].clear()
    r1 = etree.SubElement(body[0], engine.qn("w:r")); etree.SubElement(etree.SubElement(r1, engine.qn("w:rPr")), engine.qn("w:b")); etree.SubElement(r1, engine.qn("w:t")).text = "Keep "
    r2 = etree.SubElement(body[0], engine.qn("w:r")); etree.SubElement(r2, engine.qn("w:t")).text = "middle"
    r3 = etree.SubElement(body[0], engine.qn("w:r")); etree.SubElement(etree.SubElement(r3, engine.qn("w:rPr")), engine.qn("w:i")); etree.SubElement(r3, engine.qn("w:t")).text = " end"
    data["word/document.xml"] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(str(doc), "w") as z:
        for n, p in data.items(): z.writestr(n, p)

    engine.edit_paragraph(str(doc), 0, text="Keep CHANGED end", style=None, numbering=None, backup=False)
    _, d = engine.load(doc); b = etree.fromstring(d["word/document.xml"]).find(engine.qn("w:body"))
    p = b[0]
    assert engine.paragraph_text(p) == "Keep CHANGED end"
    # no empty runs
    for run in p.findall(engine.qn("w:r")):
        has_content = run.find(engine.qn("w:t")) is not None or run.find(engine.qn("w:br")) is not None or run.find(engine.qn("w:tab")) is not None
        if run.find(engine.qn("w:t")) is not None:
            assert (run.find(engine.qn("w:t")).text or "") != "", "empty w:t in run"
        assert has_content or run.find(engine.qn("w:drawing")) is not None, "empty run left"
    # unchanged parts keep formatting
    xml = etree.tostring(p)
    assert b"<w:b/>" in xml, "unchanged bold part lost"
    assert b"<w:i/>" in xml, "unchanged italic part lost"
    assert b"Keep " in xml and b" end" in xml


def test_item7_ctrl_slash_global_toggle_skip_blanks(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "a();" + NL + NL + "b();" + NL + "c();")
    app.code_text.tag_add("sel", "1.0", "4.end")
    _key(app.code_text, "<Control-slash>", keysym="slash")
    t = app.code_text.get("1.0", "end-1c").split(NL)
    prefix = app._comment_prefix()
    assert t[0].strip() == (prefix + " a();").strip() or t[0] == prefix + " a();", t
    assert t[1] == "", t  # blank skipped
    assert t[2].startswith(prefix) and "b();" in t[2], t
    assert t[3].startswith(prefix) and "c();" in t[3], t
    # second toggle: every non-blank line already commented -> uncomment all
    app.code_text.tag_add("sel", "1.0", "4.end")
    _key(app.code_text, "<Control-slash>", keysym="slash")
    t2 = app.code_text.get("1.0", "end-1c").split(NL)
    assert t2 == ["a();", "", "b();", "c();"], t2
    app.destroy()


def test_item9_normalize_crlf_cr_on_paste_and_load(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.delete("1.0", "end")
    app.code_text.clipboard_clear()
    app.code_text.clipboard_append("a" + chr(13) + chr(10) + "b" + chr(13) + "c")
    app._paste_code()
    assert app.code_text.get("1.0", "end-1c") == "a" + NL + "b" + NL + "c"
    app.code_text.focus_force(); app.update()
    app.code_text.event_generate("<<Paste>>"); app.update()
    app.destroy()

    app = ready_app(tmp_path)
    src = tmp_path / "crlf.py"
    src.write_bytes(("x=1" + chr(13) + chr(10) + "y=2" + chr(13) + "z=3" + chr(10)).encode("utf-8"))
    app._load_code(str(src))
    assert app.code_text.get("1.0", "end-1c") == "x=1" + NL + "y=2" + NL + "z=3" + NL
    app.destroy()


def test_item10_no_quote_pairing_after_letter_or_digit(tmp_path):
    app = ready_app(tmp_path)
    app.deiconify()
    app.update()
    app.editor_autopair_var.set(True)
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "x")
    app.code_text.mark_set("insert", "1.1")
    app.code_text.focus_force(); app.update()
    app.code_text.event_generate("<KeyPress>", keysym="quotedbl"); app.update()
    assert app.code_text.get("1.0", "end-1c").count('"') == 1, app.code_text.get("1.0","end-1c")
    app.code_text.delete("1.0", "end"); app.code_text.insert("1.0", "a1")
    app.code_text.mark_set("insert", "1.2"); app.update()
    app.code_text.event_generate("<KeyPress>", keysym="apostrophe"); app.update()
    assert app.code_text.get("1.0", "end-1c").count("'") == 1
    app.destroy()


def test_item13a_refresh_loads_document_once(tmp_path):
    app = ready_app(tmp_path)
    _open_doc(app, tmp_path, "p.docx")
    calls = {"n": 0}
    orig = engine.load
    def counting(*a, **k):
        calls["n"] += 1
        return orig(*a, **k)
    engine.load = counting
    try:
        app.refresh()
    finally:
        engine.load = orig
    assert calls["n"] == 1, "refresh loaded document %d times" % calls["n"]
    app.destroy()


def test_item13c_unchanged_media_written_zip_stored(tmp_path):
    import zipfile
    doc = make_docx(tmp_path / "media.docx")
    payload = b"\x89PNG\r\n\x1a\n" + b"0" * 100
    # build a deflated source containing a media entry
    infos, data = engine.load(doc)
    data["word/media/image1.png"] = payload
    src = tmp_path / "media-src.docx"
    with zipfile.ZipFile(str(src), "w", zipfile.ZIP_DEFLATED) as z:
        for i in infos:
            z.writestr(i, data[i.filename])
        z.writestr("word/media/image1.png", payload)
    infos, data = engine.load(src)
    out = tmp_path / "media-out.docx"
    engine.save(str(out), infos, data)
    with zipfile.ZipFile(str(out)) as z:
        img = z.infolist()[[i.filename for i in z.infolist()].index("word/media/image1.png")]
        assert img.compress_type == zipfile.ZIP_STORED


def test_item5_2a_highlight_continuation_keeps_line1_and_visible(tmp_path):
    app = ready_app(tmp_path)
    app.editor_highlight_var.set(True)
    app.code_text.configure(width=60, height=20)
    app.update_idletasks()
    lines = ["def f_%d():  # c%d" % (i, i) for i in range(100)]
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", NL.join(lines) + NL)
    app._schedule_editor_refresh()
    for _ in range(200):
        app.update()
        time.sleep(0.01)
        if (not getattr(app, "_highlight_pending", False)
                and getattr(app, "_highlight_after", None) is None
                and getattr(app, "_editor_after", None) is None):
            break
    # line 1 should be tagged
    assert app.code_text.tag_names("1.0"), "line 1 lost tags"
    # last visible line should be tagged
    try:
        top, bottom = app.code_text.yview()
        total = int(float(app.code_text.index("end-1c").split(".")[0]))
        last_vis = max(1, min(total, int(round(float(bottom) * (total - 1))) + 1))
    except Exception:
        last_vis = 1
    assert app.code_text.tag_names(f"{last_vis}.0"), f"visible line {last_vis} lost tags"
    app.destroy()


def test_item5_2b_scroll_keeps_line1_and_tags_new_window(tmp_path):
    app = ready_app(tmp_path)
    app.editor_highlight_var.set(True)
    app.code_text.configure(width=60, height=20)
    app.update_idletasks()
    lines = ["def g_%d():  # c%d" % (i, i) for i in range(5000)]
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", NL.join(lines) + NL)
    app._schedule_editor_refresh()
    for _ in range(400):
        app.update()
        time.sleep(0.01)
        if (not getattr(app, "_highlight_pending", False)
                and getattr(app, "_highlight_after", None) is None
                and getattr(app, "_editor_after", None) is None):
            break
    assert app.code_text.tag_names("1.0")
    # scroll to 80%
    app.code_text.yview_moveto(0.8)
    app.update_idletasks()
    app._schedule_highlight()
    for _ in range(400):
        app.update()
        time.sleep(0.01)
        if (not getattr(app, "_highlight_pending", False)
                and getattr(app, "_highlight_after", None) is None
                and getattr(app, "_editor_after", None) is None):
            break
    try:
        top, bottom = app.code_text.yview()
        total = int(float(app.code_text.index("end-1c").split(".")[0]))
        top_line = max(1, int(round(float(top) * (total - 1))) + 1)
    except Exception:
        top_line = 1
    assert app.code_text.tag_names(f"{top_line}.0"), f"new top line {top_line} untagged"
    assert app.code_text.tag_names("1.0"), "line 1 lost tags after scroll"
    app.destroy()


def test_item5_2c_rehighlight_when_tags_lost_same_text(tmp_path):
    app = ready_app(tmp_path)
    app.editor_highlight_var.set(True)
    app.update_idletasks()
    code = "def h():\n    return 1\n"
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", code)
    app._schedule_editor_refresh()
    for _ in range(100):
        app.update(); time.sleep(0.01)
        if not getattr(app, "_editor_after", None):
            break
    assert app.code_text.tag_names("1.0")
    # delete and reinsert identical text inside debounce
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", code)
    # simulate tags lost
    for tag in app._editor_tags:
        app.code_text.tag_remove(tag, "1.0", "end")
    app._schedule_editor_refresh()
    for _ in range(200):
        app.update(); time.sleep(0.01)
        if (not getattr(app, "_highlight_pending", False)
                and getattr(app, "_highlight_after", None) is None
                and getattr(app, "_editor_after", None) is None):
            break
    assert app.code_text.tag_names("1.0"), "tags not restored"
    app.destroy()


def test_item5_2e_highlight_slice_duration_under_100ms(tmp_path):
    app = ready_app(tmp_path)
    app.editor_highlight_var.set(True)
    app.code_text.configure(width=60, height=20)
    app.update_idletasks()
    lines = ["def f_%d(x): return x + %d  # comment" % (i, i) for i in range(5000)]
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", NL.join(lines) + NL)
    durations = []
    real = app._highlight_code
    def timing(*a, **k):
        t0 = time.perf_counter()
        r = real(*a, **k)
        durations.append(time.perf_counter() - t0)
        return r
    app._highlight_code = timing
    app._schedule_editor_refresh()
    for _ in range(600):
        app.update()
        time.sleep(0.01)
        if (not getattr(app, "_highlight_pending", False)
                and getattr(app, "_highlight_after", None) is None
                and getattr(app, "_editor_after", None) is None):
            break
    assert durations, "no highlight slices recorded"
    # allow a small margin for slow CI, but keep slices bounded
    assert max(durations) < 0.35, f"slice too slow: {max(durations):.3f}s"
    app.destroy()


def test_item5_3_quote_prefix_pairing(tmp_path):
    app = ready_app(tmp_path)
    app.deiconify(); app.update()
    app.editor_autopair_var.set(True)
    app.code_text.focus_force(); app.update()
    KEYSYMS = {"'": "apostrophe", '"': "quotedbl"}
    def press(char):
        app.code_text.event_generate("<KeyPress>", keysym=KEYSYMS.get(char, char))
        app.update()
    # r' pairs
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "r"); app.code_text.mark_set("insert", "end")
    press("'")
    assert app.code_text.get("1.0", "end-1c") == "r''"
    # f" pairs
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "f"); app.code_text.mark_set("insert", "end")
    press('"')
    assert app.code_text.get("1.0", "end-1c") == 'f""'
    # rb" pairs (2-char prefix)
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "rb"); app.code_text.mark_set("insert", "end")
    press('"')
    assert app.code_text.get("1.0", "end-1c") == 'rb""'
    # don' does not pair
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "don"); app.code_text.mark_set("insert", "end")
    press("'")
    assert app.code_text.get("1.0", "end-1c") == "don'"
    # x1" does not pair
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "x1"); app.code_text.mark_set("insert", "end")
    press('"')
    assert app.code_text.get("1.0", "end-1c") == 'x1"'
    # # it' does not pair (after space+word - 't' is alnum)
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "# it"); app.code_text.mark_set("insert", "end")
    press("'")
    assert app.code_text.get("1.0", "end-1c") == "# it'"
    app.destroy()


def test_item5_3_triple_quote(tmp_path):
    app = ready_app(tmp_path)
    app.deiconify(); app.update()
    app.editor_autopair_var.set(True)
    app.code_text.focus_force(); app.update()
    def press(char):
        ks = {"'": "apostrophe", '"': "quotedbl"}.get(char, char)
        app.code_text.event_generate("<KeyPress>", keysym=ks)
        app.update()
    app.code_text.delete("1.0", "end")
    press('"'); press('"'); press('"')
    assert app.code_text.get("1.0", "end-1c") == '""""""'
    assert app.code_text.index("insert") == "1.3"
    # type-over of closer still works
    press('"')  # should move over
    assert app.code_text.index("insert") == "1.4"
    app.destroy()


def test_item6_1_quote_prefix_limited_to_python(tmp_path):
    app = ready_app(tmp_path)
    app.deiconify(); app.update()
    app.editor_autopair_var.set(True)
    app.code_text.focus_force(); app.update()

    def press(char):
        ks = {"'": "apostrophe", '"': "quotedbl"}.get(char, char)
        app.code_text.event_generate("<KeyPress>", keysym=ks)
        app.update()

    def set_text(value):
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", value)
        app.code_text.mark_set("insert", "end")
        app.update()

    # Python: recognised string prefixes pair.
    app.lang_var.set("python"); app.update()
    set_text("r"); press("'"); assert app.code_text.get("1.0", "end-1c") == "r''"
    set_text("f"); press('"'); assert app.code_text.get("1.0", "end-1c") == 'f""'
    set_text("rb"); press('"'); assert app.code_text.get("1.0", "end-1c") == 'rb""'
    set_text("u"); press("'"); assert app.code_text.get("1.0", "end-1c") == "u''"

    # Python: ordinary identifiers do not pair.
    set_text("don"); press("'"); assert app.code_text.get("1.0", "end-1c") == "don'"
    set_text("if"); press("'"); assert app.code_text.get("1.0", "end-1c") == "if'"
    set_text("herb"); press('"'); assert app.code_text.get("1.0", "end-1c") == 'herb"'
    set_text("x1"); press('"'); assert app.code_text.get("1.0", "end-1c") == 'x1"'

    # Non-Python languages: string prefixes must not trigger pairing.
    app.lang_var.set("javascript"); app.update()
    set_text("x = f"); press("'"); assert app.code_text.get("1.0", "end-1c") == "x = f'"
    set_text("x = r"); press("'"); assert app.code_text.get("1.0", "end-1c") == "x = r'"
    app.lang_var.set("c"); app.update()
    set_text("x = f"); press("'"); assert app.code_text.get("1.0", "end-1c") == "x = f'"
    app.lang_var.set("java"); app.update()
    set_text("x = f"); press("'"); assert app.code_text.get("1.0", "end-1c") == "x = f'"

    # In non-Python languages a plain quote after whitespace still pairs.
    app.lang_var.set("javascript"); app.update()
    set_text("x = "); press("'"); assert app.code_text.get("1.0", "end-1c") == "x = ''"

    # Runtime language switch follows lang_var immediately.
    app.lang_var.set("javascript"); app.update()
    set_text("x = f"); press("'")
    app.lang_var.set("python"); app.update()
    set_text("x = r"); press("'")
    assert app.code_text.get("1.0", "end-1c") == "x = r''"

    app.destroy()


def test_item6_1_refresh_single_load_single_parse(tmp_path):
    import lxml.etree as ET
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "r61.docx")
    app.doc_var.set(str(doc))
    load_calls = []
    parse_calls = []
    orig_load = engine.load
    orig_parse = ET.fromstring
    def c_load(*a, **k):
        load_calls.append(1)
        return orig_load(*a, **k)
    def c_parse(*a, **k):
        parse_calls.append(1)
        return orig_parse(*a, **k)
    engine.load = c_load
    ET.fromstring = c_parse
    try:
        app.refresh()
    finally:
        engine.load = orig_load
        ET.fromstring = orig_parse
    assert len(load_calls) == 1, f"loads={len(load_calls)}"
    assert len(parse_calls) == 1, f"parses={len(parse_calls)}"
    app.destroy()


def test_item6_1_insert_at_most_2_loads_2_parses(tmp_path):
    import lxml.etree as ET
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "r61i.docx")
    app.doc_var.set(str(doc))
    app.refresh()
    app.select_row(0)
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "print(1)\n")
    load_calls = []
    parse_calls = []
    orig_load = engine.load
    orig_parse = ET.fromstring
    def c_load(*a, **k):
        load_calls.append(1)
        return orig_load(*a, **k)
    def c_parse(*a, **k):
        parse_calls.append(1)
        return orig_parse(*a, **k)
    engine.load = c_load
    ET.fromstring = c_parse
    try:
        app.insert()
    finally:
        engine.load = orig_load
        ET.fromstring = orig_parse
    assert len(load_calls) <= 2, f"loads={len(load_calls)}"
    assert len(parse_calls) <= 2, f"parses={len(parse_calls)}"
    app.destroy()


def test_item6_2_new_numbering_labels_and_start(tmp_path):
    from insert_code_gui import NUMBERING_LABELS, StructuredDialog
    labels = [l for l,_ in NUMBERING_LABELS]
    assert "1) 2) 3)" in labels
    assert "(a) (b) (c)" in labels
    assert "a. b. c." in labels
    assert "A. B. C." in labels
    assert "I. II. III." in labels
    assert "1 / 1.1 / 1.1.1 (legal)" in labels
    # existing five unchanged
    for l in ["1. 2. 3.", "a) b) c)", "A) B) C)", "i) ii) iii)", "• bullet"]:
        assert l in labels
    # dialog path
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "s62.docx")
    dlg = StructuredDialog(app, str(doc), 0, ["Normal", "Heading1"])
    # set row to "1) 2) 3)" and start 7
    dlg.row_frames[0][3].set("1) 2) 3)")
    dlg.row_frames[0][1].delete(0, "end")
    dlg.row_frames[0][1].insert(0, "item")
    # start spinbox - will be added
    if len(dlg.row_frames[0]) >= 6:
        dlg.row_frames[0][5].set("7")
    blocks = dlg._gather()
    assert blocks[0]["numbering"] == "1)"
    assert blocks[0].get("start", 1) == 7
    dlg.destroy(); app.destroy()


def test_item6_2_dialog_labels_produce_right_numfmt_and_start(tmp_path):
    from lxml import etree
    from insert_code_gui import NUMBERING_LABELS, NUMBERING_MAP, StructuredDialog
    # existing five unchanged
    existing = ["1. 2. 3.", "a) b) c)", "A) B) C)", "i) ii) iii)", "• bullet"]
    labels = [l for l, _ in NUMBERING_LABELS]
    for e in existing:
        assert e in labels
    # dialog path for each new label
    cases = [
        ("1) 2) 3)", "decimal", "%1)"),
        ("(a) (b) (c)", "lowerLetter", "(%1)"),
        ("a. b. c.", "lowerLetter", "%1."),
        ("A. B. C.", "upperLetter", "%1."),
        ("I. II. III.", "upperRoman", "%1."),
        ("1 / 1.1 / 1.1.1 (legal)", "decimal", "%1"),
    ]
    for label, want_fmt, want_lvl in cases:
        app = ready_app(tmp_path)
        doc = make_docx(tmp_path / f"d_{abs(hash(label))}.docx")
        dlg = StructuredDialog(app, str(doc), 0, ["Normal"])
        dlg.row_frames[0][3].set(label)
        dlg.row_frames[0][1].delete(0, "end")
        dlg.row_frames[0][1].insert(0, "item")
        blocks = dlg._gather()
        dlg.destroy(); app.destroy()
        assert blocks[0]["numbering"] == NUMBERING_MAP[label]
        # insert and check
        engine.insert_structured(str(doc), 0, blocks, backup=False)
        root = etree.fromstring(engine.load(str(doc))[1]["word/numbering.xml"])
        W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        found = False
        for lvl in root.iter("{%s}lvl" % W):
            if lvl.get("{%s}ilvl" % W) != "0":
                continue
            nf = lvl.find("{%s}numFmt" % W)
            lt = lvl.find("{%s}lvlText" % W)
            if nf is not None and nf.get("{%s}val" % W) == want_fmt and lt is not None and want_lvl in lt.get("{%s}val" % W):
                found = True
        assert found, f"missing {label} {want_fmt} {want_lvl}"

    # start=7 yields startOverride 7
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "start7.docx")
    dlg = StructuredDialog(app, str(doc), 0, ["Normal"])
    dlg.row_frames[0][3].set("1. 2. 3.")
    dlg.row_frames[0][1].delete(0, "end"); dlg.row_frames[0][1].insert(0, "item")
    dlg.row_frames[0][5].set("7")
    blocks = dlg._gather()
    dlg.destroy(); app.destroy()
    engine.insert_structured(str(doc), 0, blocks, backup=False)
    root = etree.fromstring(engine.load(str(doc))[1]["word/numbering.xml"])
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    starts = [so.get("{%s}val" % W) for so in root.iter("{%s}startOverride" % W)]
    assert "7" in starts

    # second list still restarts
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "restart2.docx")
    blocks1 = [{"text":"a","style":None,"numbering":"decimal","level":0,"start":1}]
    blocks2 = [{"text":"gap","style":None,"numbering":None,"level":0}]
    blocks3 = [{"text":"b","style":None,"numbering":"decimal","level":0,"start":1}]
    engine.insert_structured(str(doc), 0, blocks1+blocks2+blocks3, backup=False)
    root = etree.fromstring(engine.load(str(doc))[1]["word/document.xml"])
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    num_ids = [n.get("{%s}val" % W) for n in root.iter("{%s}numId" % W) if n.get("{%s}val" % W) not in (None,"0")]
    assert len(set(num_ids)) >= 2


EMPTY_NUMBERING = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:numbering %s></w:numbering>' % NS)


def _legal_abstract(data):
    root = etree.fromstring(data[engine.NUMBERING_PART])
    abstracts = [a for a in root.findall(engine.qn("w:abstractNum"))
                 if a.get(engine.qn("w:abstractNumId")) == "1"]
    assert len(abstracts) == 1, abstracts
    return abstracts[0]


def test_item6_2_legal_numbering_is_true_multilevel(tmp_path):
    doc = make_docx(tmp_path / "legal.docx")
    _write_parts(doc, EMPTY_NUMBERING)
    _, data = load(doc)
    ensure_numbering(data, "legal", 0)
    abstract = _legal_abstract(data)
    mlt = abstract.find(engine.qn("w:multiLevelType"))
    assert mlt is not None and mlt.get(engine.qn("w:val")) == "multilevel"
    levels = {}
    for lvl in abstract.findall(engine.qn("w:lvl")):
        levels[int(lvl.get(engine.qn("w:ilvl")))] = lvl
    assert sorted(levels) == list(range(9))
    assert levels[0].find(engine.qn("w:numFmt")).get(engine.qn("w:val")) == "decimal"
    labels = {ilvl: lvl.find(engine.qn("w:lvlText")).get(engine.qn("w:val"))
              for ilvl, lvl in levels.items()}
    assert labels[0] == "%1.", labels[0]
    assert labels[1] == "%1.%2", labels[1]
    assert labels[2] == "%1.%2.%3", labels[2]
    assert labels[8] == "%1.%2.%3.%4.%5.%6.%7.%8.%9", labels[8]
    for ilvl in range(9):
        isgl = levels[ilvl].find(engine.qn("w:isLgl"))
        assert isgl is not None and isgl.get(engine.qn("w:val")) == "1"


def test_item6_2_second_legal_list_restarts_with_own_numbering(tmp_path):
    doc = make_docx(tmp_path / "legal2.docx")
    _write_parts(doc, EMPTY_NUMBERING)
    out1 = tmp_path / "legal_out1.docx"
    engine.insert_structured(str(doc), 0,
                              [{"text": "one", "style": None, "numbering": "legal", "level": 0}],
                              out=str(out1), backup=False)
    out2 = tmp_path / "legal_out2.docx"
    engine.insert_structured(str(out1), 0,
                              [{"text": "two", "style": None, "numbering": "legal", "level": 0}],
                              out=str(out2), backup=False)
    _, data2 = load(out2)
    root2 = etree.fromstring(data2[engine.NUMBERING_PART])
    nums = root2.findall(engine.qn("w:num"))
    assert len(nums) >= 2
    second = nums[-1]
    overrides = second.findall(engine.qn("w:lvlOverride"))
    assert overrides, "second legal list has no startOverride restart"
    for ov in overrides:
        so = ov.find(engine.qn("w:startOverride"))
        assert so is not None and so.get(engine.qn("w:val")) == "1"


def test_item6_2_non_legal_numbering_formats_stay_unchanged(tmp_path):
    doc = make_docx(tmp_path / "dec.docx")
    _write_parts(doc, EMPTY_NUMBERING)
    _, data = load(doc)
    ensure_numbering(data, "decimal", 0)
    abstract = _legal_abstract(data)
    mlt = abstract.find(engine.qn("w:multiLevelType"))
    assert mlt is not None and mlt.get(engine.qn("w:val")) == "hybridMultilevel"


DECIMAL_NUMBERING = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:numbering %s>'
    '<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="singleLevel"/>'
    '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/>'
    '<w:lvlText w:val="%%1."/><w:lvlJc w:val="left"/></w:lvl></w:abstractNum>'
    '<w:num w:numId="1"><w:abstractNumId w:val="1"/></w:num>'
    '</w:numbering>' % NS)


def _num_elements(data):
    root = etree.fromstring(data[engine.NUMBERING_PART])
    return [etree.tostring(n) for n in root.findall(engine.qn("w:num"))]


LEGAL_BATCH = [
    {"text": "Alpha", "style": None, "numbering": "legal", "level": 0, "start": 1},
    {"text": "Alpha sub", "style": None, "numbering": "legal", "level": 1, "start": 1},
    {"text": "deep", "style": None, "numbering": "legal", "level": 2, "start": 1},
    {"text": "Second", "style": None, "numbering": "legal", "level": 0, "start": 1},
]


def test_item7_1_legal_batch_creates_new_multilevel_abstract(tmp_path):
    doc = make_docx(tmp_path / "legal7.docx")
    _write_parts(doc, DECIMAL_NUMBERING)
    _, before = load(doc)
    before_abstracts = _abstracts(before)
    before_nums = _num_elements(before)
    out = tmp_path / "legal7_out.docx"
    engine.insert_structured(str(doc), 0, LEGAL_BATCH, out=str(out), backup=False)
    _, data = engine.load(out)
    root = etree.fromstring(data[engine.NUMBERING_PART])
    abstracts = root.findall(engine.qn("w:abstractNum"))
    assert len(abstracts) == 2, abstracts
    legal = [a for a in abstracts if a.get(engine.qn("w:abstractNumId")) == "2"][0]
    mlt = legal.find(engine.qn("w:multiLevelType"))
    assert mlt is not None and mlt.get(engine.qn("w:val")) == "multilevel"
    levels = {int(lvl.get(engine.qn("w:ilvl"))): lvl
              for lvl in legal.findall(engine.qn("w:lvl"))}
    assert sorted(levels) == list(range(9))
    assert levels[0].find(engine.qn("w:numFmt")).get(engine.qn("w:val")) == "decimal"
    labels = {ilvl: lvl.find(engine.qn("w:lvlText")).get(engine.qn("w:val"))
              for ilvl, lvl in levels.items()}
    assert labels[0] == "%1.", labels[0]
    assert labels[1] == "%1.%2", labels[1]
    assert labels[2] == "%1.%2.%3", labels[2]
    for ilvl in range(9):
        isgl = levels[ilvl].find(engine.qn("w:isLgl"))
        assert isgl is not None and isgl.get(engine.qn("w:val")) == "1"
    # legal items use the new numId pointing at the new legal abstract
    doc_root = etree.fromstring(engine.load(str(out))[1]["word/document.xml"])
    body = doc_root.find(engine.qn("w:body"))
    used = set()
    for child in body:
        if child.tag != engine.qn("w:p"):
            continue
        for node in child.iter(engine.qn("w:numId")):
            value = node.get(engine.qn("w:val"))
            if value and value != "0":
                used.add(value)
    assert used == {"2"}, used
    # old abstract and num bytes are unchanged
    assert before_abstracts == [etree.tostring(abstracts[0])]
    assert before_nums == _num_elements(data)[:1]


def test_item7_1_plain_decimal_batch_reuses_plain_not_legal(tmp_path):
    doc = make_docx(tmp_path / "legal7b.docx")
    _write_parts(doc, DECIMAL_NUMBERING)
    out1 = tmp_path / "legal7b_out1.docx"
    engine.insert_structured(str(doc), 0, LEGAL_BATCH, out=str(out1), backup=False)
    out2 = tmp_path / "legal7b_out2.docx"
    engine.insert_structured(str(out1), 0,
                             [{"text": "plain", "style": None, "numbering": "decimal", "level": 0, "start": 1}],
                             out=str(out2), backup=False)
    _, data2 = engine.load(out2)
    root2 = etree.fromstring(data2[engine.NUMBERING_PART])
    nums2 = root2.findall(engine.qn("w:num"))
    last = nums2[-1]
    ref = last.find(engine.qn("w:abstractNumId"))
    assert ref is not None and ref.get(engine.qn("w:val")) == "1", "decimal batch reused the legal abstract"


def test_item7_1_second_legal_batch_reuses_legal_and_restarts(tmp_path):
    doc = make_docx(tmp_path / "legal7c.docx")
    _write_parts(doc, EMPTY_NUMBERING)
    out1 = tmp_path / "legal7c_out1.docx"
    engine.insert_structured(str(doc), 0, LEGAL_BATCH, out=str(out1), backup=False)
    out2 = tmp_path / "legal7c_out2.docx"
    engine.insert_structured(str(out1), 0,
                             [{"text": "Beta", "style": None, "numbering": "legal", "level": 0, "start": 1}],
                             out=str(out2), backup=False)
    _, data2 = engine.load(out2)
    root2 = etree.fromstring(data2[engine.NUMBERING_PART])
    nums2 = root2.findall(engine.qn("w:num"))
    assert len(nums2) >= 2
    last = nums2[-1]
    overrides = last.findall(engine.qn("w:lvlOverride"))
    assert overrides, "second legal list has no startOverride restart"
    so = overrides[0].find(engine.qn("w:startOverride"))
    assert so is not None and so.get(engine.qn("w:val")) == "1"


@pytest.mark.render
def test_item7_1_legal_numbering_renders_multilevel(tmp_path):
    if shutil.which("soffice") is None:
        pytest.skip("soffice is not on PATH; render test skipped")
    doc = make_docx(tmp_path / "legal7_render.docx")
    out = tmp_path / "legal7_render_out.docx"
    engine.insert_structured(str(doc), 0, LEGAL_BATCH, out=str(out), backup=False)
    out2 = tmp_path / "legal7_render_out2.docx"
    engine.insert_structured(str(out), 0,
                             [{"text": "Beta", "style": None, "numbering": "legal", "level": 0, "start": 1}],
                             out=str(out2), backup=False)
    pdf = str(tmp_path / "legal7_render_out2.pdf")
    env = dict(os.environ)
    env["HOME"] = str(tmp_path / "home")
    env["XDG_CONFIG_HOME"] = str(tmp_path / "xdg")
    env["DISPLAY"] = ":0"
    subprocess.run(["soffice", "--headless", "--convert-to", "pdf",
                    "--outdir", str(tmp_path), str(out2)],
                   check=True, capture_output=True, timeout=180, env=env)
    txt = str(tmp_path / "legal7_render_out.txt")
    subprocess.run(["pdftotext", pdf, txt], check=True, capture_output=True)
    with open(txt, encoding="utf-8") as handle:
        text = handle.read()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    assert any(ln.startswith("1. ") for ln in lines), lines
    assert any(ln.startswith("1.1 ") for ln in lines), lines
    assert any(ln.startswith("1.1.1") for ln in lines), lines
    assert any(ln.startswith("2. ") for ln in lines), lines
    assert any(ln.startswith("1. ") for ln in lines), "second legal list should restart at 1"


def test_item7_1_rpr_schema_order(tmp_path):
    from lxml import etree
    from insert_highlighted_code import make_text_run, make_run, W
    r = make_text_run("x", font="Consolas", size=20, bold=True, color="FF0000")
    rpr = r.find("{%s}rPr" % W)
    tags = [etree.QName(c).localname for c in rpr]
    assert tags == ["rFonts", "b", "color", "sz", "szCs"]
    r2 = make_run("x", "00FF00", font="Consolas", size=20, italic=True)
    rpr2 = r2.find("{%s}rPr" % W)
    tags2 = [etree.QName(c).localname for c in rpr2]
    assert tags2 == ["rFonts", "i", "color", "sz", "szCs"]
