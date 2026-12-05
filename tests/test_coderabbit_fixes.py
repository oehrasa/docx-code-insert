"""Regressions for CodeRabbit findings (test-first)."""
import os

def test_wrapped_not_joined_across_blank_gap():
    import pdf_code
    rows = [
        {"text": "x = 1", "x0": 10.0, "x1": 590.0, "y0": 100.0, "y1": 108.0, "page": 0, "size": 8.0, "adv": 0.6, "prop": False, "edge": 595.0},
        {"text": "x = 2", "x0": 10.0, "x1": 50.0, "y0": 130.0, "y1": 138.0, "page": 0, "size": 8.0, "adv": 0.6, "prop": False, "edge": 595.0},
    ]
    out = pdf_code._render(rows)
    assert out.split("\n")[0] == "x = 1"
    assert out.split("\n")[1].strip() == "x = 2" or out.endswith("x = 2")
    assert "x = 1 x = 2" not in out  # not appended across blank gap

def test_split_joined_statements_preserves_indentation():
    import code_repair
    line = "    print(1)    print(2)"
    out = code_repair.split_joined_statements(line)
    assert out == ["    print(1)", "    print(2)"], out
    # inside a def, both stay in the suite
    block = ["def f():", line]
    repaired = code_repair.split_joined_statements_in_block(block)
    assert repaired == ["def f():", "    print(1)", "    print(2)"] or repaired == ["def f():", "    print(1)", "    print(2)"], repaired

def test_save_pdf_blocks_no_overwrite(tmp_path):
    from insert_code_gui import App
    app = App.__new__(App)
    app.pdf_view = {"items": [
        {"kind": "code", "page_start": 0, "page_end": 0, "language": "python", "text": "x=1\n"},
        {"kind": "code", "page_start": 0, "page_end": 0, "language": "python", "text": "y=2\n"},
    ]}
    app._last_code_dir = None
    app.status = type("S", (), {"set": lambda self, s: None})()
    outdir = tmp_path / "out"; outdir.mkdir()
    app.save_pdf_blocks(str(outdir))
    files = sorted(os.listdir(outdir))
    assert len(files) == 2, files  # second not truncating first
