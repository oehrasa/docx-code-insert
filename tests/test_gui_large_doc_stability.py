"""Phase 4 editor fixes."""
import os
import time

import pytest


NL = chr(10)
Q = chr(34)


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
        pytest.skip("Tk is unavailable: %s" % exc)
    for _ in range(20):
        app.update()
    return app


def test_enter_replaces_selection_as_one_undo_step(tmp_path):
    app = ready_app(tmp_path)
    app.editor_autopair_var.set(True)
    app.code_text.insert("1.0", "x = 1" + NL + "y = 2")
    app.code_text.tag_add("sel", "2.0", "2.5")
    app._auto_indent()
    assert app.code_text.get("1.0", "end-1c") == "x = 1" + NL + NL
    app.code_text.edit_undo()
    assert app.code_text.get("1.0", "end-1c") == "x = 1" + NL + "y = 2"
    app.destroy()


def test_loading_a_file_is_a_single_undo_step(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "previous content")
    path = tmp_path / "sample.py"
    path.write_text("a = 1" + NL, encoding="utf-8")
    app._load_code(str(path))
    assert app.code_text.get("1.0", "end-1c") == "a = 1" + NL
    app.code_text.edit_undo()
    assert app.code_text.get("1.0", "end-1c") == "previous content"
    app.destroy()


def test_highlighting_stays_aligned_with_leading_blank_lines(tmp_path):
    app = ready_app(tmp_path)
    app.editor_highlight_var.set(True)
    app.code_text.insert("1.0", NL + NL + "if True:" + NL + "    pass" + NL)
    app._highlight_code()
    assert "tok_Keyword" in app.code_text.tag_names("3.0")
    assert "tok_Keyword" in app.code_text.tag_names("4.4")
    app.destroy()


def test_bracket_matching_ignores_strings_and_comments(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "a = " + Q + "()" + Q + NL)
    app.code_text.mark_set("insert", "1.5")
    app._update_bracket_match()
    assert not app.code_text.tag_ranges("bracketmatch")
    app.code_text.insert("1.0", "a = 1  # ()" + NL)
    app.code_text.mark_set("insert", "1.10")
    app._update_bracket_match()
    assert not app.code_text.tag_ranges("bracketmatch")
    app.destroy()


def test_auto_indent_ignores_comments_and_strings(tmp_path):
    app = ready_app(tmp_path)
    app.lang_var.set("python")
    app.code_text.insert("1.0", "# fix the thing:")
    app.code_text.mark_set("insert", "1.end")
    app._auto_indent()
    assert app.code_text.get("1.0", "end-1c") == "# fix the thing:" + NL
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "# fix the thing:" + NL + "text = " + Q + "hello:" + Q)
    app.code_text.mark_set("insert", "end")
    app._auto_indent()
    assert app.code_text.get("1.0", "end-1c") == "# fix the thing:" + NL + "text = " + Q + "hello:" + Q + NL
    app.destroy()


def test_backspace_in_leading_spaces_removes_to_previous_indent_stop(tmp_path):
    app = ready_app(tmp_path)
    app.editor_autopair_var.set(True)
    app.code_text.insert("1.0", "if x:" + NL + "    a = 1")
    app.code_text.mark_set("insert", "2.0")
    app._smart_backspace()
    assert app.code_text.get("1.0", "end-1c") == "if x:" + NL + "a = 1"
    app.destroy()


def test_load_reads_utf8_bom_and_falls_back(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "old")
    bom = tmp_path / "bom.py"
    bom.write_bytes(bytes([0xEF, 0xBB, 0xBF]) + b"print(" + bytes([39]) + b"hi" + bytes([39]) + b")" + bytes([10]))
    app._load_code(str(bom))
    assert app.code_text.get("1.0", "end-1c") == "print(" + chr(39) + "hi" + chr(39) + ")" + NL
    bad = tmp_path / "bad.py"
    bad.write_bytes(b"print(" + bytes([39]) + b"caf" + bytes([0xE9]) + bytes([39]) + b")" + bytes([10]))
    app._load_code(str(bad))
    assert "caf" + chr(233) in app.code_text.get("1.0", "end-1c")
    app.destroy()


def test_highlight_performance_3000_lines(tmp_path):
    app = ready_app(tmp_path)
    app.editor_highlight_var.set(True)
    lines = ["def function_%d():  # comment %d" % (i, i) for i in range(3000)]
    app.code_text.insert("1.0", NL.join(lines) + NL)
    app.code_text.pack()
    app.update_idletasks()
    app.update()
    app._tokens_for(app._code_without_ghost(), app.lang_var.get())
    app._last_highlight_key = None
    start = time.monotonic()
    app._highlight_code()
    elapsed = time.monotonic() - start
    assert elapsed < 0.05, "highlighting blocked for %.3fs" % elapsed
    app.destroy()
