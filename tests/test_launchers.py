"""run_gui launchers must prefer the project venv interpreter (regression)."""
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_run_gui_bat_prefers_venv_python():
    text = open(os.path.join(REPO, "run_gui.bat")).read()
    assert r".venv\Scripts\python.exe" in text, "Windows launcher does not prefer the venv interpreter"
    # venv path must be tried before the bare fallback
    assert text.index(r".venv\Scripts\python.exe") < text.index("py -3"), text


def test_run_gui_sh_uses_venv_python():
    text = open(os.path.join(REPO, "run_gui.sh")).read()
    assert ".venv/bin/python" in text
