"""Self-contained tests for the DOCX engine. No external files are required."""
import os
import shutil
import subprocess
import zipfile

import pytest

from insert_highlighted_code import (
    describe_body,
    describe_paragraphs,
    edit_paragraph,
    fix_heading_numbering,
    insert_code,
    list_backups,
    list_table_paragraphs,
    load,
    replace_code_block,
    replace_text,
    table_edit_paragraph,
    table_insert_code,
)

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = 'xmlns:w="%s"' % W


def _xml(body):
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document %s><w:body>%s</w:body></w:document>' % (NS, body))


def make_docx(path):
    documents = _xml(
        '<w:p><w:r><w:t>Hel</w:t></w:r><w:r><w:t>lo world</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:pStyle w:val="Heading4"/><w:numPr>'
        '<w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>'
        '<w:r><w:t>First heading</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:pStyle w:val="Heading4"/><w:numPr>'
        '<w:ilvl w:val="0"/><w:numId w:val="2"/></w:numPr></w:pPr>'
        '<w:r><w:t>Second heading</w:t></w:r></w:p>'
        '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Cell text</w:t></w:r></w:p>'
        '</w:tc></w:tr></w:tbl>'
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr>')
    numbering = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:numbering %s>'
        '<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="hybridMultilevel"/>'
        '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="upperLetter"/>'
        '<w:lvlText w:val="%%1."/><w:lvlJc w:val="left"/></w:lvl></w:abstractNum>'
        '<w:num w:numId="1"><w:abstractNumId w:val="1"/></w:num>'
        '<w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num>'
        '</w:numbering>' % NS)
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:styles %s><w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
        '<w:name w:val="Normal"/><w:qFormat/></w:style>'
        '<w:style w:type="paragraph" w:styleId="Heading4">'
        '<w:name w:val="Heading 4"/><w:rPr><w:sz w:val="26"/></w:rPr>'
        '</w:style></w:styles>' % NS)
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>'
        '</Types>')
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>')
    document_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>'
        '</Relationships>')
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", root_rels)
        archive.writestr("word/document.xml", documents)
        archive.writestr("word/_rels/document.xml.rels", document_rels)
        archive.writestr("word/styles.xml", styles)
        archive.writestr("word/numbering.xml", numbering)
    return path


def gui_app_or_skip():
    import tkinter
    import insert_code_gui
    try:
        return insert_code_gui.App()
    except (tkinter.TclError, RuntimeError) as exc:
        pytest.skip("Tk is unavailable: %s" % exc)


def text_of(path):
    _, data = load(path)
    from lxml import etree
    root = etree.fromstring(data["word/document.xml"])
    return "".join(node.text or "" for node in root.iter("{%s}t" % W))


def test_invalid_package_is_rejected(tmp_path):
    bad = tmp_path / "bad.docx"
    bad.write_text("not a docx")
    with pytest.raises(Exception):
        load(bad)


def test_insert_code_and_retained_backup(tmp_path):
    doc = make_docx(tmp_path / "report.docx")
    count, backup = insert_code(doc, "print('hi')\n", 0, backup=True)
    assert count >= 1 and backup == str(doc) + ".bak"
    assert len(list_backups(doc)) >= 1
    assert "print('hi')" in text_of(doc)


def test_replace_text_across_runs(tmp_path):
    doc = make_docx(tmp_path / "report.docx")
    changed, _ = replace_text(doc, "Hello world", "Hi there", backup=False)
    assert changed == 1
    assert "Hi there" in text_of(doc)


def test_table_paragraphs_can_be_listed_and_edited(tmp_path):
    doc = make_docx(tmp_path / "report.docx")
    cells = list_table_paragraphs(doc)
    assert len(cells) == 1 and cells[0]["text"] == "Cell text"
    location = cells[0]["location"]
    table_edit_paragraph(doc, location, text="Changed", style="Heading4",
                         numbering="upperLetter", backup=False)
    assert "Changed" in text_of(doc)
    count, _ = table_insert_code(doc, location, "x = 1\n", backup=False)
    assert count >= 1 and "x = 1" in text_of(doc)


def test_heading_numbering_can_be_unified(tmp_path):
    doc = make_docx(tmp_path / "report.docx")
    fixed, master = fix_heading_numbering(doc, backup=False)
    assert len(fixed) == 1 and master in ("1", "2")
    info = describe_paragraphs(load(doc)[1])
    assert info[1]["num_id"] == info[2]["num_id"] == master


def test_edit_and_replace_code_block(tmp_path):
    doc = make_docx(tmp_path / "report.docx")
    count, _ = insert_code(doc, "a = 1\n", 0, backup=False)
    edit_paragraph(doc, 1, text="Edited", style="Heading4", numbering=None, backup=False)
    assert "Edited" in text_of(doc)
    replace_code_block(doc, 1, count, "b = 2\n", backup=False)
    assert "b = 2" in text_of(doc)


def test_describe_body(tmp_path):
    doc = make_docx(tmp_path / "report.docx")
    rows = describe_body(doc)
    assert rows and rows[0][1] == "Hello world"


@pytest.mark.render
def test_insert_rendered_to_pdf_contains_inserted_text(tmp_path):
    if shutil.which("soffice") is None:
        pytest.skip("soffice is not on PATH; render test skipped")
    doc = make_docx(tmp_path / "render.docx")
    out = tmp_path / "render_out.docx"
    insert_code(str(doc), "print('hello')\n", 0, out=str(out), backup=False)
    pdf = str(tmp_path / "render_out.pdf")
    env = dict(os.environ)
    env["HOME"] = str(tmp_path / "home")
    env["XDG_CONFIG_HOME"] = str(tmp_path / "xdg")
    env["DISPLAY"] = ":0"
    subprocess.run(["soffice", "--headless", "--convert-to", "pdf",
                    "--outdir", str(tmp_path), str(out)],
                   check=True, capture_output=True, timeout=180, env=env)
    txt = str(tmp_path / "render_out.txt")
    subprocess.run(["pdftotext", pdf, txt], check=True, capture_output=True)
    with open(txt, encoding="utf-8") as handle:
        assert "print('hello')" in handle.read()


def test_gui_smoke():
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    app = gui_app_or_skip()
    app.destroy()


def test_table_cell_dialog():
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    import tempfile
    folder = tempfile.mkdtemp()
    doc = make_docx(os.path.join(folder, "table.docx"))
    app = gui_app_or_skip()
    app.doc_var.set(doc)
    app.refresh()
    app.open_table_cell()
    assert any(c.winfo_class() == "Toplevel" for c in app.winfo_children())
    app.destroy()
