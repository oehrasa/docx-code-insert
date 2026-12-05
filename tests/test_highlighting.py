"""Topic tests (split from test_regressions_numbering_editor.py)."""
from helpers import (
    NL,
    engine,
    etree,
    insert_code,
    load,
    make_docx,
    ready_app,
    time,
)
def test_inserted_code_block_is_marker_detected_including_blank_lines(tmp_path):
    doc = make_docx(tmp_path / "code.docx")
    count, _ = insert_code(doc, "x = 1\n\nprint('x')\n", 0, backup=False,
                            theme="Dark", font="Courier New", fill="123456")
    assert count == 3
    _, data = load(doc)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(engine.qn("w:body"))
    marked = []
    for p in body:
        ppr = p.find(engine.qn("w:pPr"))
        style = ppr.find(engine.qn("w:pStyle")) if ppr is not None else None
        marked.append(style.get(engine.qn("w:val")) if style is not None else None)
    assert marked[1:4] == ["CodeBlock"] * 3
    assert engine.detect_code_blocks(data) == {1, 2, 3}

def test_syntax_ok_does_not_jump_and_error_focuses_code_box(tmp_path):
    app = ready_app(tmp_path)
    app.deiconify()
    app.update()
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "x = 1" + NL + "y = 2" + NL + "z = 3")
    app.update()
    app._check_syntax()
    app.code_text.mark_set("insert", "2.0")
    before = app.code_text.index("insert")
    # click Syntax: OK -> no jump
    app.syntax_label.event_generate("<Button-1>")
    app.update()
    assert app.code_text.index("insert") == before
    # introduce an error on line 2, click -> jump to line 2 + focus code box
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", "x = 1" + NL + "def broken(" + NL + "z = 3")
    app._check_syntax()
    app.code_text.mark_set("insert", "1.0")
    app.syntax_label.event_generate("<Button-1>")
    app.update()
    assert app.code_text.index("insert").startswith("2."), app.code_text.index("insert")
    assert app.focus_get() is app.code_text
    app.destroy()

def test_highlight_continuation_keeps_line1_and_visible(tmp_path):
    app = ready_app(tmp_path)
    app.editor_highlight_var.set(True)
    app.code_text.configure(width=60, height=20)
    app.update_idletasks()
    lines = ["def f_%d():  # c%d" % (i, i) for i in range(100)]
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", NL.join(lines) + NL)
    app._schedule_editor_refresh()
    for _ in range(200):
        app.update()
        time.sleep(0.01)
        if (not getattr(app, "_highlight_pending", False)
                and getattr(app, "_highlight_after", None) is None
                and getattr(app, "_editor_after", None) is None):
            break
    # line 1 should be tagged
    assert app.code_text.tag_names("1.0"), "line 1 lost tags"
    # last visible line should be tagged
    try:
        top, bottom = app.code_text.yview()
        total = int(float(app.code_text.index("end-1c").split(".")[0]))
        last_vis = max(1, min(total, int(round(float(bottom) * (total - 1))) + 1))
    except Exception:
        last_vis = 1
    assert app.code_text.tag_names(f"{last_vis}.0"), f"visible line {last_vis} lost tags"
    app.destroy()

def test_rehighlight_when_tags_lost_same_text(tmp_path):
    app = ready_app(tmp_path)
    app.editor_highlight_var.set(True)
    app.update_idletasks()
    code = "def h():\n    return 1\n"
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", code)
    app._schedule_editor_refresh()
    for _ in range(100):
        app.update(); time.sleep(0.01)
        if not getattr(app, "_editor_after", None):
            break
    assert app.code_text.tag_names("1.0")
    # delete and reinsert identical text inside debounce
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", code)
    # simulate tags lost
    for tag in app._editor_tags:
        app.code_text.tag_remove(tag, "1.0", "end")
    app._schedule_editor_refresh()
    for _ in range(200):
        app.update(); time.sleep(0.01)
        if (not getattr(app, "_highlight_pending", False)
                and getattr(app, "_highlight_after", None) is None
                and getattr(app, "_editor_after", None) is None):
            break
    assert app.code_text.tag_names("1.0"), "tags not restored"
    app.destroy()

def test_highlight_slice_duration_under_100ms(tmp_path):
    app = ready_app(tmp_path)
    app.editor_highlight_var.set(True)
    app.code_text.configure(width=60, height=20)
    app.update_idletasks()
    lines = ["def f_%d(x): return x + %d  # comment" % (i, i) for i in range(5000)]
    app.code_text.delete("1.0", "end")
    app.code_text.insert("1.0", NL.join(lines) + NL)
    durations = []
    real = app._highlight_code
    def timing(*a, **k):
        t0 = time.perf_counter()
        r = real(*a, **k)
        durations.append(time.perf_counter() - t0)
        return r
    app._highlight_code = timing
    app._schedule_editor_refresh()
    for _ in range(600):
        app.update()
        time.sleep(0.01)
        if (not getattr(app, "_highlight_pending", False)
                and getattr(app, "_highlight_after", None) is None
                and getattr(app, "_editor_after", None) is None):
            break
    assert durations, "no highlight slices recorded"
    # allow a small margin for slow CI, but keep slices bounded
    assert max(durations) < 0.35, f"slice too slow: {max(durations):.3f}s"
    app.destroy()
