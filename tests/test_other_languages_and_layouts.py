"""Round 10: code in other languages, soft-break paragraphs, one-cell tables, PDF columns and gutters.

Documents are generated with python-docx / PyMuPDF (dev-only dependencies), never committed samples."""
import io
import zipfile

import pytest
from lxml import etree

import insert_highlighted_code as engine

docx = pytest.importorskip("docx")
from docx.shared import Pt  # noqa: E402

PROSE = ["In this section we explain how the algorithm works and why it matters.",
         "The following listing shows the full implementation of the idea."]
AFTER = ["As you can see, the result is printed to the console after running.",
         "Figure 1. Output of the program shown above."]

LISTINGS = {
    "javascript": ["const express = require('express');", "const app = express();", "app.get('/', (req, res) => {",
                   "  res.send('Hello World');", "});", "app.listen(3000);"],
    "java": ["public class Main {", "    public static void main(String[] args) {",
             "        System.out.println(\"Hello\");", "    }", "}"],
    "sql": ["SELECT u.name, COUNT(o.id) AS orders", "FROM users u", "JOIN orders o ON o.user_id = u.id",
            "GROUP BY u.name", "HAVING COUNT(o.id) > 5;"],
    "html": ["<!DOCTYPE html>", "<html>", "<body>", "  <h1>Hello</h1>", "</body>", "</html>"],
    "shell": ["$ git clone https://github.com/x/y.git", "$ cd y", "$ pip install -r requirements.txt",
              "$ python main.py"],
    "python": ["import os", "def main():", "    for f in os.listdir('.'):", "        print(f)", "main()"],
}


def _data(document):
    buffer = io.BytesIO()
    document.save(buffer)
    with zipfile.ZipFile(buffer) as z:
        return {name: z.read(name) for name in z.namelist()}


def _build(lines, mono):
    d = docx.Document()
    d.add_heading("Chapter", 1)
    for text in PROSE:
        d.add_paragraph(text)
    for line in lines:
        run = d.add_paragraph().add_run(line)
        if mono:
            run.font.name, run.font.size = "Consolas", Pt(9)
    for text in AFTER:
        d.add_paragraph(text)
    return _data(d)


def _texts(data):
    body = etree.fromstring(data["word/document.xml"]).find(engine.qn("w:body"))
    return {i: engine.paragraph_text(c) for i, c in enumerate(body)}


@pytest.mark.parametrize("mono", [True, False], ids=["monospace", "body-formatting"])
@pytest.mark.parametrize("language", sorted(LISTINGS))
def test_every_listing_is_found_whole_and_prose_is_left_alone(language, mono):
    lines = LISTINGS[language]
    data = _build(lines, mono)
    found = engine.detect_code_blocks(data)
    texts = _texts(data)
    truth = {i for i, t in texts.items() if t in lines}
    missed = [texts[i] for i in truth - found]
    assert len(missed) <= 1, missed                 # a lone closing brace may be missed without neighbours
    assert not [texts[i] for i in found - truth]


@pytest.mark.parametrize("sentence", [
    "FROM the previous chapter we know that the method works.", "WHERE are we going? Nobody knows.",
    "Select the file from the menu.", "$ 100 is the price of the basic plan", "Note: this value is used later",
    "git is a version control system that tracks changes.", "Press <Enter> to continue",
])
def test_sentences_that_resemble_code_starts_are_not_code(sentence):
    assert engine._content_score(sentence) < 0.5


def test_code_typed_into_one_paragraph_with_soft_breaks_keeps_its_lines():
    d = docx.Document()
    d.add_paragraph(PROSE[0])
    paragraph = d.add_paragraph()
    for k, line in enumerate(LISTINGS["python"]):
        run = paragraph.add_run(line)
        run.font.name = "Courier New"
        if k < len(LISTINGS["python"]) - 1:
            run.add_break()
    d.add_paragraph(AFTER[0])
    data = _data(d)
    ranges, _, members, _ = engine.detect_code_block_ranges(data)
    assert members == [1]
    assert engine.code_block_text(data, 1, 1).split("\n") == LISTINGS["python"]
    # matching text for edits is unchanged: plain text without the breaks
    body = etree.fromstring(data["word/document.xml"]).find(engine.qn("w:body"))
    assert "\n" not in engine.paragraph_text(body[1])


def test_one_cell_table_listing_can_be_read_and_other_tables_are_refused():
    d = docx.Document()
    d.add_paragraph(PROSE[0])
    cell = d.add_table(rows=1, cols=1).rows[0].cells[0]
    cell.text = LISTINGS["python"][0]
    for line in LISTINGS["python"][1:]:
        cell.add_paragraph(line)
    two = d.add_table(rows=1, cols=2)
    two.rows[0].cells[0].text, two.rows[0].cells[1].text = "a", "b"
    data = _data(d)
    body = etree.fromstring(data["word/document.xml"]).find(engine.qn("w:body"))
    tables = [i for i, c in enumerate(body) if c.tag == engine.qn("w:tbl")]
    assert engine.table_code_text(data, tables[0]).split("\n") == LISTINGS["python"]
    assert engine.table_code_text(data, tables[1]) is None
    assert engine.table_code_text(data, 0) is None


def test_gui_loads_a_table_listing_into_the_code_box(tmp_path):
    from test_editor_advanced import ready_app
    d = docx.Document()
    d.add_paragraph(PROSE[0])
    cell = d.add_table(rows=1, cols=1).rows[0].cells[0]
    cell.text = "x = 1"
    cell.add_paragraph("y = 2")
    path = tmp_path / "t.docx"
    d.save(str(path))
    app = ready_app(tmp_path)
    app.doc_var.set(str(path))
    app.refresh()
    table = next(i for i, r in enumerate(app.rows) if r[1].startswith("<tbl"))
    app.select_row(table)
    assert app.load_table_as_code() is True
    assert app.code_text.get("1.0", "end-1c") == "x = 1\ny = 2"
    app.select_row(0)
    assert app.load_table_as_code() is False
    app.destroy()


# ------------------------------------------------------------------ PDF layouts

fitz = pytest.importorskip("pymupdf")
import pdf_code  # noqa: E402

PY = ["import os", "", "def main():", "    for f in os.listdir('.'):", "        print(f)", "", "main()"]


def _prose(page, y, text, x=72):
    page.insert_text((x, y), text, fontsize=11, fontname="Helvetica")


def _save(doc, path):
    doc.save(str(path))
    doc.close()
    return str(path)


def test_two_column_page_gives_one_block_per_column(tmp_path):
    doc = fitz.open()
    page = doc.new_page()
    for x, side in ((50, "left"), (320, "right")):
        _prose(page, 80, "Short %s column prose." % side, x)
        _prose(page, 95, "More %s text here." % side, x)
    for k, line in enumerate(PY[:5]):
        if line:
            page.insert_text((50, 130 + k * 13), line, fontsize=8.5, fontname="Courier")
    for k, line in enumerate(LISTINGS["javascript"][:4]):
        page.insert_text((320, 130 + k * 13), line, fontsize=8.5, fontname="Courier")
    blocks = pdf_code.extract_pdf_code(_save(doc, tmp_path / "cols.pdf"))
    assert [b["language"] for b in blocks] == ["python", "javascript"]
    assert blocks[0]["parses"] is True
    assert blocks[1]["text"].splitlines()[0] == LISTINGS["javascript"][0]      # not glued to the next line


def test_line_number_gutter_is_removed_and_blank_lines_come_back(tmp_path):
    doc = fitz.open()
    page = doc.new_page()
    _prose(page, 80, "Body prose text at full size.")
    for n, line in enumerate(PY, 1):
        page.insert_text((72, 110 + n * 13), "%2d  %s" % (n, line) if line else "%2d" % n, fontsize=8.5, fontname="Courier")
    blocks = pdf_code.extract_pdf_code(_save(doc, tmp_path / "gutter.pdf"))
    assert len(blocks) == 1
    assert blocks[0]["text"] == "\n".join(PY)
    assert blocks[0]["parses"] is True


def test_page_numbers_are_not_mistaken_for_a_gutter(tmp_path):
    doc = fitz.open()
    page = doc.new_page()
    _prose(page, 80, "Body prose text at full size.")
    for k, line in enumerate(["total = 1", "count = 2", "result = total + count"]):
        page.insert_text((72, 110 + k * 13), line, fontsize=8.5, fontname="Courier")
    blocks = pdf_code.extract_pdf_code(_save(doc, tmp_path / "nog.pdf"))
    assert blocks[0]["text"].splitlines()[0] == "total = 1"


def test_page_range_reports_real_page_numbers(tmp_path):
    doc = fitz.open()
    for k in range(3):
        page = doc.new_page()
        _prose(page, 80, "Body prose text at full size.")
        for j, line in enumerate(PY[:1] + PY[2:5]):
            page.insert_text((72, 110 + j * 13), line, fontsize=8.5, fontname="Courier")
    path = _save(doc, tmp_path / "three.pdf")
    blocks = pdf_code.extract_pdf_code(path, page_range=(1, 2))
    assert [(b["page_start"], b["page_end"]) for b in blocks] == [(1, 1), (2, 2)]


def test_statement_lines_are_never_glued_when_the_page_has_no_prose_to_measure_against(tmp_path):
    doc = fitz.open()
    page = doc.new_page()
    for k, line in enumerate(LISTINGS["javascript"][:4]):
        page.insert_text((72, 110 + k * 13), line, fontsize=8.5, fontname="Courier")
    blocks = pdf_code.extract_pdf_code(_save(doc, tmp_path / "only.pdf"))
    assert blocks[0]["text"].splitlines() == LISTINGS["javascript"][:4]


def test_numbering_is_added_to_a_paragraph_in_schema_order():
    """numPr must come before shd/spacing/ind/jc or Word may call the file corrupt."""
    root = etree.fromstring(
        '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:pPr><w:pStyle w:val="Heading1"/>'
        '<w:spacing w:before="0"/><w:jc w:val="left"/></w:pPr><w:r><w:t>x</w:t></w:r></w:p>')
    engine._set_num_pr(root, 5, 1)
    names = [etree.QName(c).localname for c in root.find(engine.qn("w:pPr"))]
    assert names == ["pStyle", "numPr", "spacing", "jc"]
    engine._set_num_pr(root, 6, 0)                       # changing it again keeps the place
    assert [etree.QName(c).localname for c in root.find(engine.qn("w:pPr"))] == ["pStyle", "numPr", "spacing", "jc"]


# ------------------------------------------------------------------ review items 8.1 / 8.4 / 8.6

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _abstract(level0_legal, level_flag):
    levels = ""
    for i in range(9):
        text = "%1." if i == 0 else ".".join("%%%d" % (k + 1) for k in range(i + 1))
        flag = "" if (i == 0 and not level0_legal) else level_flag
        levels += ('<w:lvl w:ilvl="%d"><w:start w:val="1"/><w:numFmt w:val="decimal"/>%s<w:lvlText w:val="%s"/>'
                   '</w:lvl>' % (i, flag, text))
    return etree.fromstring('<w:abstractNum %s w:abstractNumId="9"><w:multiLevelType w:val="multilevel"/>%s'
                            '</w:abstractNum>' % (W, levels))


@pytest.mark.parametrize("level0, flag, expected", [
    (False, "<w:isLgl/>", True),                         # an external list: bare element, none on level 0
    (True, "<w:isLgl/>", True),
    (True, '<w:isLgl w:val="1"/>', True),
    (True, '<w:isLgl w:val="true"/>', True),
    (False, '<w:isLgl w:val="0"/>', False),              # explicitly off
    (False, '<w:isLgl w:val="false"/>', False),
    (False, "", False),                                  # no isLgl at all: a plain multilevel list
])
def test_legal_abstract_recognition_follows_ooxml_booleans(level0, flag, expected):
    assert engine._is_true_legal_abstract(_abstract(level0, flag)) is expected


def _para(xml):
    return etree.fromstring('<w:p %s>%s</w:p>' % (W, xml))


def test_superscript_footnote_marks_and_page_fields_do_not_leak_into_detected_text():
    sup = _para('<w:r><w:t>total = 1</w:t></w:r><w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr>'
                '<w:t>2</w:t></w:r>')
    assert engine._has_noise_ref(sup) and engine._para_text(sup) == "total = 1"
    assert engine.paragraph_text(sup) == "total = 12"             # matching text for edits is untouched
    ref = _para('<w:r><w:t>result = f(x)</w:t></w:r><w:r><w:footnoteReference w:id="1"/></w:r>')
    assert engine._has_noise_ref(ref) and engine._para_text(ref) == "result = f(x)"
    page = _para('<w:r><w:t>Page </w:t></w:r><w:r><w:fldChar w:fldCharType="begin"/></w:r>'
                 '<w:r><w:instrText> PAGE </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r>'
                 '<w:r><w:t>7</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>')
    assert engine._para_text(page) == "Page "
    simple = _para('<w:fldSimple w:instr=" PAGE "><w:r><w:t>7</w:t></w:r></w:fldSimple>')
    assert engine._para_text(simple) == ""
    plain = _para('<w:r><w:t>x = 1</w:t></w:r>')
    assert not engine._has_noise_ref(plain) and engine._para_text(plain) == "x = 1"


def test_a_page_number_line_between_code_lines_is_not_part_of_the_block():
    d = docx.Document()
    d.add_paragraph(PROSE[0])
    for line in LISTINGS["python"][:3]:
        run = d.add_paragraph().add_run(line)
        run.font.name = "Consolas"
    footer = d.add_paragraph()
    footer._p.append(etree.fromstring(
        '<w:fldSimple %s w:instr=" PAGE "><w:r><w:t>12</w:t></w:r></w:fldSimple>' % W))
    for line in LISTINGS["python"][3:]:
        run = d.add_paragraph().add_run(line)
        run.font.name = "Consolas"
    data = _data(d)
    body = etree.fromstring(data["word/document.xml"]).find(engine.qn("w:body"))
    page_index = next(i for i, c in enumerate(body) if c.find(engine.qn("w:fldSimple")) is not None)
    assert page_index not in engine.detect_code_blocks(data)


def test_name_alone_never_makes_a_span_fixed_pitch():
    proportional = {"text": "abcdef", "size": 10, "bbox": (0, 0, 30, 10), "font": "CourierNew"}
    assert pdf_code._span_mono(proportional) is False
    fixed = {"text": "abcdef", "size": 10, "bbox": (0, 0, 36, 10), "font": "___WRD_EMBED_SUB_47"}
    assert pdf_code._span_mono(fixed) is True


def test_manual_marks_can_be_cleared_between_documents():
    d = docx.Document()
    d.add_paragraph(PROSE[0])
    data = _data(d)
    body = etree.fromstring(data["word/document.xml"]).find(engine.qn("w:body"))
    engine.mark_selection_as_code(body[0])
    assert engine._build_detect_context(data, body).manual_code
    engine.clear_manual_marks()
    assert not engine._build_detect_context(data, body).manual_code
