"""Phase 3 editor tests."""
import os
import time

import pytest

from test_engine import make_docx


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
        pytest.skip("Tk unavailable: %s" % exc)
    for _ in range(20):
        app.update()
    try:
        app.withdraw()
    except Exception:
        pass
    return app


def test_ctrl_z_and_ctrl_y_affect_only_code_text(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "undo.docx")
    app.doc_var.set(str(doc))
    app.refresh()
    before = len(app.rows)
    app.code_text.insert("1.0", "abc")
    app.code_text.edit_undo()
    assert app.code_text.get("1.0", "end-1c") == ""
    assert len(app.rows) == before
    app.code_text.edit_redo()
    assert app.code_text.get("1.0", "end-1c") == "abc"
    app.destroy()


def test_paste_replaces_selection_as_one_undo_step(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "hello")
    app.code_text.tag_add("sel", "1.0", "1.5")
    app.clipboard_clear()
    app.clipboard_append("bye")
    app.code_text.event_generate("<<Paste>>")
    for _ in range(10):
        app.update()
    assert app.code_text.get("1.0", "end-1c") == "bye"
    app.code_text.edit_undo()
    assert app.code_text.get("1.0", "end-1c") == "hello"
    app.destroy()


def test_indent_skips_last_line_when_selection_ends_at_column_zero(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "    a\n    b\n    c")
    app.code_text.tag_add("sel", "1.0", "3.0")
    app._unindent_selection()
    assert app.code_text.get("1.0", "end-1c") == "a\nb\n    c"
    app.destroy()


def test_run_code_timeout_and_empty_input(tmp_path, monkeypatch):
    import subprocess
    app = ready_app(tmp_path)
    app.editor_run_var.set(True)

    app.code_text.delete("1.0", "end")
    app.run_code()
    assert "No code to run" in app.run_output_text.get("1.0", "end")

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 10)

    monkeypatch.setattr(subprocess, "run", timeout)
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "while True: pass")
    app.run_code()
    for _ in range(50):
        app.update()
        time.sleep(0.02)
        if "Timed out" in app.run_output_text.get("1.0", "end"):
            break
    assert "Timed out" in app.run_output_text.get("1.0", "end")
    app.destroy()


def test_run_code_preserves_newlines(tmp_path, monkeypatch):
    import subprocess
    app = ready_app(tmp_path)
    app.editor_run_var.set(True)
    monkeypatch.setattr(
        subprocess, "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args, 0, "line1\nline2\n", ""))
    app.code_text.insert("1.0", "print('x')")
    app.run_code()
    for _ in range(50):
        app.update()
        time.sleep(0.02)
        if "line1\nline2" in app.run_output_text.get("1.0", "end"):
            break
    assert "line1\nline2" in app.run_output_text.get("1.0", "end")
    app.destroy()


def test_auto_closing_brackets_and_quotes(tmp_path):
    app = ready_app(tmp_path)
    from types import SimpleNamespace
    for char in ("(", "[", "{", '"', "'"):
        app.code_text.delete("1.0", "end")
        event = SimpleNamespace(char=char, widget=app.code_text)
        assert app._auto_pair(event) == "break"
        assert app.code_text.get("1.0", "end-1c") == char + (char if char in "\"'" else {"(": ")", "[": "]", "{": "}"}[char])
    app.destroy()


def test_ctrl_slash_toggles_comments(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "x = 1\ny = 2")
    app.code_text.tag_add("sel", "1.0", "2.end")
    app._toggle_comment()
    assert app.code_text.get("1.0", "end-1c") == "# x = 1\n# y = 2"
    app._toggle_comment()
    assert app.code_text.get("1.0", "end-1c") == "x = 1\ny = 2"
    app.destroy()


def test_find_and_goto_line(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "one\ntwo\nthree")
    app._find_in_code("two", 1)
    assert app.code_text.tag_ranges("search")
    app._goto_line(3)
    assert app.code_text.index("insert").startswith("3.")
    app.destroy()


def test_click_syntax_error_jumps_to_line(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "x\ny\nz")
    app._syntax_error_line = 2
    app._goto_line(app._syntax_error_line)
    assert app.code_text.index("insert").startswith("2.")
    app.destroy()


def test_horizontal_scrollbar_and_position_indicator(tmp_path):
    app = ready_app(tmp_path)
    assert hasattr(app, "code_hscroll")
    app.code_text.insert("1.0", "x = 1")
    app.code_text.mark_set("insert", "1.3")
    app._update_current_line()
    assert app.code_position_var.get() == "Ln 1, Col 4"
    app.destroy()