"""Round 6 item 6.4: scripts/validate_docx.py Word-compatibility checks."""
import os
import subprocess
import sys

from insert_highlighted_code import (
    edit_paragraph,
    insert_code,
    insert_structured,
    list_table_paragraphs,
    table_insert_code,
)
from test_engine import make_docx

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORMATS = ("decimal", "lowerLetter", "upperRoman", "legal", "bullet")


def run_validate(path):
    return subprocess.run(
        [sys.executable, os.path.join(REPO_ROOT, "scripts", "validate_docx.py"), str(path)],
        capture_output=True, text=True, timeout=60)


def _clean(tmp_path, name):
    doc = make_docx(tmp_path / name)
    out = tmp_path / (name + "_out.docx")
    return doc, out


def test_validate_docx_passes_for_every_insert_path(tmp_path):
    # code insert path
    doc, out = _clean(tmp_path, "v_code")
    insert_code(str(doc), "print('hello')\n", 0, out=str(out), backup=False)
    outputs = [out]

    # structured insert paths with several numbering formats
    for fmt in FORMATS:
        doc, out = _clean(tmp_path, "v_struct_" + fmt)
        insert_structured(str(doc), 0,
                          [{"text": "item", "style": None, "numbering": fmt, "level": 0}],
                          out=str(out), backup=False)
        outputs.append(out)

    # edit path (rewrite paragraph text, numbering off)
    doc, out = _clean(tmp_path, "v_edit")
    edit_paragraph(str(doc), 0, text="Rewritten text", style=None, numbering=None, backup=False, out=str(out))
    outputs.append(out)

    # table insert path
    doc, out = _clean(tmp_path, "v_table")
    cells = list_table_paragraphs(str(doc))
    table_insert_code(str(doc), cells[0]["location"], "x = 1\n", out=str(out), backup=False)
    outputs.append(out)

    assert len(outputs) == len(FORMATS) + 3

    for path in outputs:
        assert path.is_file(), path
        result = run_validate(str(path))
        assert result.returncode == 0, "violations in %s: %s%s" % (path, result.stdout, result.stderr)
        assert result.stdout.strip() == "", "unexpected output: %s" % result.stdout


def test_validate_docx_check_f_islgl_requires_multilevel(tmp_path):
    # check (f): every w:lvl with isLgl belongs to a multiLevelType="multilevel" abstractNum
    legal_doc = make_docx(tmp_path / "v_legal7f")
    out = tmp_path / "v_legal7f_out.docx"
    insert_structured(str(legal_doc), 0,
                      [{"text": "item", "style": None, "numbering": "legal", "level": 0},
                       {"text": "sub", "style": None, "numbering": "legal", "level": 1}],
                      out=str(out), backup=False)
    clean = run_validate(str(out))
    assert clean.returncode == 0, clean.stdout + clean.stderr

    # doctored copy: change multiLevelType to hybridMultilevel in the numbering part
    import zipfile
    import shutil
    doctored = tmp_path / "v_legal7f_doctored.docx"
    shutil.copy(out, doctored)
    with zipfile.ZipFile(out) as zin:
        names = zin.namelist()
        payloads = {n: zin.read(n) for n in names}
    numbering = payloads["word/numbering.xml"].decode("utf-8")
    assert 'multiLevelType w:val="multilevel"' in numbering
    payloads["word/numbering.xml"] = numbering.replace(
        'w:multiLevelType w:val="multilevel"', 'w:multiLevelType w:val="hybridMultilevel"').encode("utf-8")
    with zipfile.ZipFile(doctored, "w") as zout:
        for n in names:
            zout.writestr(n, payloads[n])
    broken = run_validate(str(doctored))
    assert broken.returncode == 1, broken.stdout
    lines = [ln for ln in broken.stdout.strip().splitlines() if ln.strip()]
    assert len(lines) == 1, lines
