"""Tests for settings reset, persisted undo and extended CLI options."""
import os
import subprocess
import sys

import pytest

from insert_code_gui import config_path, load_settings
from test_engine import gui_app_or_skip, make_docx, text_of


def test_cli_extended_options(tmp_path):
    doc = make_docx(tmp_path / "cli.docx")
    code = tmp_path / "snippet.py"
    code.write_text("x = 1\n", encoding="utf-8")
    result = subprocess.run([
        sys.executable, "insert_highlighted_code.py", str(doc), str(code),
        "--after-index", "0", "--theme", "Dark", "--font", "Courier New",
        "--size", "12", "--background", "ABCDEF", "--language", "python",
        "--no-backup",
    ], capture_output=True, text=True, cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    assert result.returncode == 0, result.stderr
    assert "Inserted" in result.stdout
    assert "x = 1" in text_of(doc)


def test_undo_history_kept_in_memory_not_rebuilt_from_backups(tmp_path):
    # Round 2 item 2: undo history is in-memory and ordered, never rebuilt from backups/.
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    from tkinter import messagebox
    messagebox.showinfo = lambda *a, **k: None
    messagebox.showerror = lambda *a, **k: None
    messagebox.showwarning = lambda *a, **k: None

    doc = make_docx(tmp_path / "undo_rebuild.docx")
    app = gui_app_or_skip()
    app._open_document(str(doc))
    app.select_row(0)
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "added = True\n")
    app.insert()
    assert "added" in text_of(doc)
    assert app.history, "undo history was not kept in memory"
    app.undo()
    assert "added" not in text_of(doc)
    app.destroy()


def test_reset_settings(tmp_path):
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    os.environ["XDG_CONFIG_HOME"] = str(tmp_path / "config")
    os.environ["APPDATA"] = str(tmp_path / "appdata")
    from tkinter import messagebox
    messagebox.askyesno = lambda *a, **k: True
    app = gui_app_or_skip()
    app.size_var.set("14")
    app.save_settings()
    assert os.path.isfile(config_path())
    app.reset_settings()
    assert not os.path.isfile(config_path())
    assert load_settings() == {}
    app.destroy()
