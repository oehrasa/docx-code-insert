"""Advanced editor behaviour tests."""
import os

import pytest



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
    return app


def test_smart_indent_python(tmp_path):
    app = ready_app(tmp_path)
    app.lang_var.set("python")
    app.code_text.insert("1.0", "class A:")
    app._auto_indent()
    assert app.code_text.get("1.0", "end-1c") == "class A:\n    "

    app.code_text.insert("end", "def f():")
    app._auto_indent()
    assert app.code_text.get("1.0", "end-1c") == "class A:\n    def f():\n        "

    app.code_text.insert("end", "return 1")
    app._auto_indent()
    assert app.code_text.get("1.0", "end-1c") == "class A:\n    def f():\n        return 1\n    "
    app.destroy()


def test_bracket_matching(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "if (x):\n    y")
    app.code_text.mark_set("insert", "1.3")
    app._update_bracket_match()
    assert "bracketmatch" in app.code_text.tag_names("1.3")
    app.destroy()


def test_editor_find_and_goto_line(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "one\ntwo\nthree")
    app._find_in_code("two", 1)
    assert app.code_text.tag_ranges("search")
    app._goto_line(3)
    assert app.code_text.index("insert").startswith("3.")
    app.destroy()


def test_run_code_output(tmp_path, monkeypatch):
    import subprocess
    import time
    app = ready_app(tmp_path)
    monkeypatch.setattr(
        subprocess, "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args, 0, "ok\n", ""))
    app.code_text.insert("1.0", "print('ok')")
    app.editor_run_var.set(True)
    app.run_code()
    for _ in range(50):
        app.update()
        time.sleep(0.02)
        if "ok" in app.run_output_text.get("1.0", "end"):
            break
    assert "ok" in app.run_output_text.get("1.0", "end")
    app.destroy()
