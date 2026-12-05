"""Topic tests (split from test_regressions_numbering_editor.py)."""
from helpers import (
    _docx_bytes,
    _open_doc,
    edit_paragraph,
    engine,
    etree,
    load,
    make_docx,
    ready_app,
    table_edit_paragraph,
)
def test_edit_paragraph_rpr_updates_in_place_without_duplicates(tmp_path):
    doc = make_docx(tmp_path / "rpr.docx")
    edit_paragraph(doc, 0, text="Hello world", style=None, numbering=None,
                   font="Courier New", size=20, bold=False, color="FF0000", backup=False)
    edit_paragraph(doc, 0, text="Hello again", style=None, numbering=None,
                   font="Courier New", size=24, bold=False, color="00FF00", backup=False)
    _, data = load(doc)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(engine.qn("w:body"))
    run = body[0].find(engine.qn("w:r"))
    rpr = run.find(engine.qn("w:rPr"))
    sizes = rpr.findall(engine.qn("w:sz"))
    size_cs = rpr.findall(engine.qn("w:szCs"))
    assert len(sizes) == 1 and sizes[0].get(engine.qn("w:val")) == "24"
    assert len(size_cs) == 1 and size_cs[0].get(engine.qn("w:val")) == "24"
    colors = rpr.findall(engine.qn("w:color"))
    assert len(colors) == 1 and colors[0].get(engine.qn("w:val")) == "00FF00"
    assert len(rpr.findall(engine.qn("w:b"))) == 0
    fonts = rpr.findall(engine.qn("w:rFonts"))
    assert len(fonts) == 1
    for attr in ("ascii", "hAnsi", "cs"):
        assert fonts[0].get(engine.qn("w:" + attr)) == "Courier New"

def test_edit_heading_bold_creates_single_b_in_schema_order(tmp_path):
    doc = make_docx(tmp_path / "head.docx")
    for _ in range(2):
        edit_paragraph(doc, 1, text="Title", style="Heading4", numbering=None,
                       font=None, size=40, bold=True, color=None, backup=False)
    _, data = load(doc)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(engine.qn("w:body"))
    run = body[1].find(engine.qn("w:r"))
    rpr = run.find(engine.qn("w:rPr"))
    bolds = rpr.findall(engine.qn("w:b"))
    assert len(bolds) == 1
    order = [etree.QName(c.tag).localname for c in rpr]
    assert order == ["b", "sz", "szCs"]

def test_table_edit_paragraph_rpr_stays_single_and_ordered(tmp_path):
    doc = make_docx(tmp_path / "tbl.docx")
    cells = engine.list_table_paragraphs(doc)
    location = cells[0]["location"]
    for _ in range(2):
        table_edit_paragraph(doc, location, text="Changed", style="Heading4",
                              numbering=None, font="Courier New", size=24, bold=True,
                              color=None, backup=False)
    _, data = load(doc)
    root = etree.fromstring(data["word/document.xml"])
    para = engine._table_paragraph(root, location)[1]
    run = para.find(engine.qn("w:r"))
    rpr = run.find(engine.qn("w:rPr"))
    sizes = rpr.findall(engine.qn("w:sz"))
    size_cs = rpr.findall(engine.qn("w:szCs"))
    assert len(sizes) == 1 and sizes[0].get(engine.qn("w:val")) == "24"
    assert len(size_cs) == 1 and size_cs[0].get(engine.qn("w:val")) == "24"
    bolds = rpr.findall(engine.qn("w:b"))
    assert len(bolds) == 1
    order = [etree.QName(c.tag).localname for c in rpr]
    assert order == ["rFonts", "b", "sz", "szCs"]

def test_table_cell_save_as_keeps_original_and_writes_output(tmp_path):
    app = ready_app(tmp_path)
    doc = _open_doc(app, tmp_path, "table.docx")
    cells = engine.list_table_paragraphs(doc)
    out = tmp_path / "table-out.docx"
    original_cell = cells[0]["text"]
    original_bytes = _docx_bytes(doc)
    app.mode_var.set("saveas")
    app.out_var.set(str(out))
    app.update()
    from insert_code_gui import TableCellDialog
    dialog = TableCellDialog(app, doc, cells)
    dialog.text_var.set("Changed cell")
    dialog.replace_text()
    assert _docx_bytes(doc) == original_bytes, "Save-as modified the original document"
    assert out.is_file(), "Save-as output file was not written"
    out_cells = engine.list_table_paragraphs(str(out))
    assert out_cells and out_cells[0]["text"] == "Changed cell"
    assert engine.list_table_paragraphs(doc)[0]["text"] == original_cell
    app.destroy()

def test_insertion_index_clamped_before_body_sectpr(tmp_path):
    doc = make_docx(tmp_path / "sect.docx")
    # 6.3: the fixture now ends with its own body-level sectPr; the insert must clamp before it
    # structured insert at/after end -> before sectPr
    out1 = tmp_path / "s1.docx"
    engine.insert_structured(str(doc), 10**6, [{"text": "X", "style": None, "numbering": None, "level": 0}], out=str(out1), backup=False)
    _, d1 = engine.load(out1); b1 = etree.fromstring(d1["word/document.xml"]).find(engine.qn("w:body"))
    assert b1[-1].tag == engine.qn("w:sectPr"), "structured insert went after sectPr"
    assert b1[len(b1)-2].find(engine.qn("w:r")) is not None

    # code insert at/after end -> before sectPr
    out2 = tmp_path / "s2.docx"
    engine.insert_code(str(doc), "x=1\n", 10**6, out=str(out2), backup=False)
    _, d2 = engine.load(out2); b2 = etree.fromstring(d2["word/document.xml"]).find(engine.qn("w:body"))
    assert b2[-1].tag == engine.qn("w:sectPr"), "code insert went after sectPr"

    # table insert at/after end -> before sectPr
    cells = engine.list_table_paragraphs(str(doc))
    out3 = tmp_path / "s3.docx"
    engine.table_insert_code(str(doc), cells[0]["location"], "x=1\n", out=str(out3), backup=False)
    _, d3 = engine.load(out3); b3 = etree.fromstring(d3["word/document.xml"]).find(engine.qn("w:body"))
    assert b3[-1].tag == engine.qn("w:sectPr"), "table insert went after sectPr"

def test_newlines_and_tabs_become_br_tab_preserve_space(tmp_path):
    doc = make_docx(tmp_path / "brtab.docx")
    out = tmp_path / "brtab-out.docx"
    engine.insert_structured(str(doc), 99, [{"text": "line1\nline2\tindented\n  lead", "style": None, "numbering": None, "level": 0}], out=str(out), backup=False)
    _, data = engine.load(out)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(engine.qn("w:body"))
    xml = etree.tostring(body)
    assert b"<w:br/>" in xml
    assert b"<w:tab/>" in xml
    assert b'xml:space="preserve"' in xml
    # leading spaces preserved inside w:t
    texts = [t.text or "" for t in root.iter(engine.qn("w:t"))]
    assert any(t.startswith("  lead") for t in texts) or any(t == "  lead" for t in texts)

    # code runs
    doc2 = make_docx(tmp_path / "code-br.docx")
    out2 = tmp_path / "code-br-out.docx"
    engine.insert_code(str(doc2), "\tdef x():\n    return 1\n", 99, out=str(out2), backup=False)
    _, d2 = engine.load(out2); x2 = etree.tostring(etree.fromstring(d2["word/document.xml"]))
    assert b"<w:tab/>" in x2, "code tab not converted"
    assert b'xml:space="preserve"' in x2

def test_structured_edit_keeps_unchanged_formatting_no_empty_runs(tmp_path):
    import zipfile
    doc = make_docx(tmp_path / "edit8.docx")
    _, data = engine.load(doc)
    root = etree.fromstring(data["word/document.xml"]); body = root.find(engine.qn("w:body"))
    body[0].clear()
    r1 = etree.SubElement(body[0], engine.qn("w:r")); etree.SubElement(etree.SubElement(r1, engine.qn("w:rPr")), engine.qn("w:b")); etree.SubElement(r1, engine.qn("w:t")).text = "Keep "
    r2 = etree.SubElement(body[0], engine.qn("w:r")); etree.SubElement(r2, engine.qn("w:t")).text = "middle"
    r3 = etree.SubElement(body[0], engine.qn("w:r")); etree.SubElement(etree.SubElement(r3, engine.qn("w:rPr")), engine.qn("w:i")); etree.SubElement(r3, engine.qn("w:t")).text = " end"
    data["word/document.xml"] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(str(doc), "w") as z:
        for n, p in data.items(): z.writestr(n, p)

    engine.edit_paragraph(str(doc), 0, text="Keep CHANGED end", style=None, numbering=None, backup=False)
    _, d = engine.load(doc); b = etree.fromstring(d["word/document.xml"]).find(engine.qn("w:body"))
    p = b[0]
    assert engine.paragraph_text(p) == "Keep CHANGED end"
    # no empty runs
    for run in p.findall(engine.qn("w:r")):
        has_content = run.find(engine.qn("w:t")) is not None or run.find(engine.qn("w:br")) is not None or run.find(engine.qn("w:tab")) is not None
        if run.find(engine.qn("w:t")) is not None:
            assert (run.find(engine.qn("w:t")).text or "") != "", "empty w:t in run"
        assert has_content or run.find(engine.qn("w:drawing")) is not None, "empty run left"
    # unchanged parts keep formatting
    xml = etree.tostring(p)
    assert b"<w:b/>" in xml, "unchanged bold part lost"
    assert b"<w:i/>" in xml, "unchanged italic part lost"
    assert b"Keep " in xml and b" end" in xml

def test_unchanged_media_written_zip_stored(tmp_path):
    import zipfile
    doc = make_docx(tmp_path / "media.docx")
    payload = b"\x89PNG\r\n\x1a\n" + b"0" * 100
    # build a deflated source containing a media entry
    infos, data = engine.load(doc)
    data["word/media/image1.png"] = payload
    src = tmp_path / "media-src.docx"
    with zipfile.ZipFile(str(src), "w", zipfile.ZIP_DEFLATED) as z:
        for i in infos:
            z.writestr(i, data[i.filename])
        z.writestr("word/media/image1.png", payload)
    infos, data = engine.load(src)
    out = tmp_path / "media-out.docx"
    engine.save(str(out), infos, data)
    with zipfile.ZipFile(str(out)) as z:
        img = z.infolist()[[i.filename for i in z.infolist()].index("word/media/image1.png")]
        assert img.compress_type == zipfile.ZIP_STORED

def test_rpr_schema_order(tmp_path):
    from lxml import etree
    from insert_highlighted_code import make_text_run, make_run, W
    r = make_text_run("x", font="Consolas", size=20, bold=True, color="FF0000")
    rpr = r.find("{%s}rPr" % W)
    tags = [etree.QName(c).localname for c in rpr]
    assert tags == ["rFonts", "b", "color", "sz", "szCs"]
    r2 = make_run("x", "00FF00", font="Consolas", size=20, italic=True)
    rpr2 = r2.find("{%s}rPr" % W)
    tags2 = [etree.QName(c).localname for c in rpr2]
    assert tags2 == ["rFonts", "i", "color", "sz", "szCs"]
