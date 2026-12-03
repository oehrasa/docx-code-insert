import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _null(*args, **kwargs):
    return None


@pytest.fixture(autouse=True)
def _isolate_settings(monkeypatch, tmp_path):
    """Isolate every test's settings in a temp dir (never the real home)."""
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("HOME", str(home))


@pytest.fixture(autouse=True)
def _no_blocking_dialogs(monkeypatch):
    """Mock every messagebox / simpledialog / filedialog so no test can block."""
    from tkinter import filedialog, messagebox, simpledialog

    for name in (
        "showinfo", "showwarning", "showerror", "_show",
        "askyesno", "askyesnocancel", "askokcancel", "askretrycancel",
        "askquestion",
    ):
        if hasattr(messagebox, name):
            if name.startswith("ask"):
                value = True
            else:
                value = None
            monkeypatch.setattr(messagebox, name, lambda *a, _v=value, **k: _v)

    monkeypatch.setattr(simpledialog, "askstring", lambda *a, **k: "")
    monkeypatch.setattr(simpledialog, "askinteger", lambda *a, **k: 1)
    monkeypatch.setattr(simpledialog, "askfloat", lambda *a, **k: 1.0)

    monkeypatch.setattr(filedialog, "askopenfilename", lambda *a, **k: "")
    monkeypatch.setattr(filedialog, "askopenfilenames", lambda *a, **k: ())
    monkeypatch.setattr(filedialog, "asksaveasfilename", lambda *a, **k: "")
    monkeypatch.setattr(filedialog, "askdirectory", lambda *a, **k: "")
    monkeypatch.setattr(filedialog, "askopenfile", lambda *a, **k: None)
    monkeypatch.setattr(filedialog, "askopenfiles", lambda *a, **k: [])
    monkeypatch.setattr(filedialog, "asksaveasfile", lambda *a, **k: None)
