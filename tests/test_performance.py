"""Performance-oriented checks that must not change behaviour."""
import os

import pytest

from insert_highlighted_code import _get_lexer
from test_engine import gui_app_or_skip


def ready_app(tmp_path):
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    os.environ["XDG_CONFIG_HOME"] = str(tmp_path / "config")
    os.environ["APPDATA"] = str(tmp_path / "appdata")
    app = gui_app_or_skip()
    for _ in range(20):
        app.update()
    return app


def test_lexer_is_cached():
    _get_lexer.cache_clear()
    first = _get_lexer("python")
    second = _get_lexer("python")
    assert first is second
    assert _get_lexer.cache_info().hits >= 1


def test_token_cache_returns_same_result(tmp_path):
    app = ready_app(tmp_path)
    app._token_cache.clear()
    code = "def f():\n    return 'x'\n"
    first = app._tokens_for(code, "python")
    second = app._tokens_for(code, "python")
    assert first is second
    assert len(app._token_cache) == 1
    app.destroy()


def test_editor_tag_set_stays_bounded(tmp_path):
    app = ready_app(tmp_path)
    expected = len(app._editor_tags)
    snippets = [
        "def f():\n    return 'x'\n",
        "class A:\n    pass\n",
        "# comment\nimport os\n",
        "x = 123\n",
    ]
    for snippet in snippets:
        app.code_text.delete("1.0", "end")
        app.code_text.insert("1.0", snippet)
        app._highlight_code()
    assert len(app._editor_tags) == expected
    app.destroy()


def test_gutter_not_rewritten_when_line_count_unchanged(tmp_path):
    app = ready_app(tmp_path)
    app.code_text.insert("1.0", "x = 1\n")
    app._update_gutter()
    calls = []
    original = app.gutter_text.delete
    app.gutter_text.delete = lambda *args: (calls.append(args), original(*args))[1]
    app._update_gutter()
    assert calls == []
    app.destroy()


def test_para_text_computed_once_per_paragraph_and_output_identical(tmp_path, monkeypatch):
    """Per-call memoization: one _para_text_compute per paragraph per read_document; output identical."""
    import insert_highlighted_code as engine
    from test_engine import make_docx
    doc = make_docx(tmp_path / "memo.docx")
    baseline_rows, baseline_info, baseline_flags = engine.read_document(str(doc))
    calls = {"compute": 0}
    orig_compute = engine._para_text_compute
    def counting(p):
        calls["compute"] += 1
        return orig_compute(p)
    monkeypatch.setattr(engine, "_para_text_compute", counting)
    rows, info, flags = engine.read_document(str(doc))
    assert (rows, info, flags) == (baseline_rows, baseline_info, baseline_flags)
    assert calls["compute"] <= len(rows), calls
