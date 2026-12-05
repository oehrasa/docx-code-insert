"""VERSION in the GUI matches the latest release tag (regression: 1.12.0 vs v1.13.0)."""
import os, re, subprocess

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _num(v):
    return tuple(int(x) for x in v.strip("v").split(".") if x.isdigit())


def test_version_matches_latest_tag():
    text = open(os.path.join(REPO, "insert_code_gui.py")).read()
    code_version = re.search(r'^VERSION = "([^"]+)"', text, re.M).group(1)
    try:
        tags = subprocess.run(["git", "tag", "--sort=-v:refname"], cwd=REPO,
                              capture_output=True, text=True, check=True).stdout.split()
    except Exception:
        tags = []
    if not tags:
        return  # no tags (source export): nothing to compare
    latest = next((t for t in tags if re.fullmatch(r"v\d+(\.\d+)+", t)), None)
    if latest is None:
        return
    assert _num(code_version) >= _num(latest), (code_version, latest)
