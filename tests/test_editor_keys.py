"""Topic tests (split from test_regressions_numbering_editor.py)."""
from helpers import (
    NL,
    _docx_bytes,
    _key,
    _open_doc,
    engine,
    make_docx,
    pytest,
    ready_app,
    time,
)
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

def test_ctrl_z_inside_text_input_leaves_document_unchanged(tmp_path):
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

def test_ctrl_y_and_ctrl_shift_z_inside_text_input_do_not_redo_document(tmp_path):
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

def test_doc_undo_redo_works_when_read_only_text_has_focus(tmp_path):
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

def test_undo_redo_three_steps_in_memory_including_after_reopening(tmp_path):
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

def test_gutter_updates_on_modified_with_aligned_font_and_scroll(tmp_path):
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

def test_tab_indent_multi_line_selection_skips_last_line_at_column_zero(tmp_path):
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

def test_ctrl_slash_comment_toggle_language_skip_restore_single_undo(tmp_path):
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

def test_no_duplicate_activate_document_no_dead_reset_state(tmp_path):
    import inspect
    import insert_code_gui as gui
    source = inspect.getsource(gui.App)
    assert source.count("def _activate_document(") == 1
    assert not hasattr(gui.App, "_reset_document_state")
    assert "_reset_document_state" not in source
    app = ready_app(tmp_path)
    app.destroy()

def test_ctrl_slash_global_toggle_skip_blanks(tmp_path):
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

def test_normalize_crlf_cr_on_paste_and_load(tmp_path):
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

def test_no_quote_pairing_after_letter_or_digit(tmp_path):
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

def test_scroll_keeps_line1_and_tags_new_window(tmp_path):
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

def test_quote_prefix_pairing(tmp_path):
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

def test_triple_quote(tmp_path):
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

def test_quote_prefix_limited_to_python(tmp_path):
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
