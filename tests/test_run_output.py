"""Topic tests (split from test_regressions_numbering_editor.py)."""
from helpers import (
    NL,
    _open_doc,
    engine,
    make_docx,
    ready_app,
    time,
)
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

def test_run_output_prints_real_newline_after_exit(tmp_path, monkeypatch):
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

def test_refresh_loads_document_once(tmp_path):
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

def test_refresh_single_load_single_parse(tmp_path):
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
    # document.xml once, plus styles.xml once for the detector's font/size evidence
    assert len(parse_calls) <= 2, f"parses={len(parse_calls)}"
    app.destroy()

def test_insert_at_most_2_loads_2_parses(tmp_path):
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
    # insert parses document.xml once; the refresh afterwards parses document.xml + styles.xml (detector)
    assert len(parse_calls) <= 3, f"parses={len(parse_calls)}"
    app.destroy()
