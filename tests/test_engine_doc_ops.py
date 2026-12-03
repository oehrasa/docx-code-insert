"""Phase 1 data-safety tests."""
import zipfile

from lxml import etree

import insert_highlighted_code as engine
from insert_highlighted_code import (
    edit_paragraph,
    ensure_numbering,
    list_table_paragraphs,
    load,
    replace_text,
    table_edit_paragraph,
    tokenize_lines,
)
from test_engine import make_docx, text_of

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _runs(path):
    _, data = load(path)
    root = etree.fromstring(data["word/document.xml"])
    return root.findall(".//{%s}r" % W)


def test_replace_text_preserves_runs_tabs_and_breaks(tmp_path):
    doc = make_docx(tmp_path / "replace.docx")
    # Split "Hello world" across runs and add a tab plus a page break.
    _, data = load(doc)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find("{%s}body" % W)
    body[0].clear()
    run1 = etree.SubElement(body[0], "{%s}r" % W)
    etree.SubElement(run1, "{%s}t" % W).text = "Hel"
    run2 = etree.SubElement(body[0], "{%s}r" % W)
    etree.SubElement(run2, "{%s}tab" % W)
    run3 = etree.SubElement(body[0], "{%s}r" % W)
    etree.SubElement(run3, "{%s}t" % W).text = "lo world"
    run4 = etree.SubElement(body[0], "{%s}r" % W)
    etree.SubElement(run4, "{%s}br" % W).set("{%s}type" % W, "page")
    data["word/document.xml"] = etree.tostring(root, xml_declaration=True,
                                                encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(doc, "w") as z:
        for name, payload in data.items():
            z.writestr(name, payload)

    changed, _ = replace_text(doc, "Hello world", "Hi there", backup=False)
    assert changed == 1
    _, data = load(doc)
    root = etree.fromstring(data["word/document.xml"])
    assert engine.paragraph_text(root.find("{%s}body/{%s}p" % (W, W))) == "Hi there"
    xml = etree.tostring(root)
    assert xml.count(b"<w:tab") == 1
    assert xml.count(b"<w:br") == 1


def test_list_labels_match_their_output(tmp_path):
    doc = make_docx(tmp_path / "labels.docx")
    _, data = load(doc)
    lower = ensure_numbering(data, "lowerLetter", 0)
    upper = ensure_numbering(data, "upperLetter", 0)
    with zipfile.ZipFile(doc, "w") as z:
        for name, payload in data.items():
            z.writestr(name, payload)
    xml = load(doc)[1]["word/numbering.xml"].decode()
    assert 'w:numFmt w:val="lowerLetter"' in xml
    assert 'w:numFmt w:val="lowerLetter"' in xml
    assert 'w:lvlText w:val="%1)"' in xml
    assert 'w:numFmt w:val="upperLetter"' in xml
    assert xml.count('w:lvlText w:val="%1)"') >= 2
    assert lower != upper


def test_blank_lines_are_preserved_in_inserted_code(tmp_path):
    make_docx(tmp_path / "blanks.docx")
    lines = tokenize_lines("\nprint('x')\n\n")
    assert lines[0] == []
    assert lines[-1] == []
    assert any("print('x')" in "".join(t for t, _ in line) for line in lines)


def test_table_edit_preserves_images_and_honours_save_as(tmp_path):
    doc = make_docx(tmp_path / "table.docx")
    cells = list_table_paragraphs(doc)
    location = cells[0]["location"]
    # Add an image run to the cell paragraph.
    _, data = load(doc)
    root = etree.fromstring(data["word/document.xml"])
    table = root.find("{%s}body/{%s}tbl" % (W, W))
    cell = table.find("{%s}tr/{%s}tc" % (W, W))
    para = cell.find("{%s}p" % W)
    run = etree.SubElement(para, "{%s}r" % W)
    drawing = etree.SubElement(run, "{%s}drawing" % W)
    etree.SubElement(drawing, "{%s}inline" % W)
    data["word/document.xml"] = etree.tostring(root, xml_declaration=True,
                                               encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(doc, "w") as z:
        for name, payload in data.items():
            z.writestr(name, payload)

    output = tmp_path / "table-out.docx"
    table_edit_paragraph(doc, location, text="Changed", style=None,
                         numbering=None, out=str(output), backup=False)
    assert output.is_file()
    assert "Changed" in text_of(output)
    xml = etree.tostring(etree.fromstring(load(output)[1]["word/document.xml"]))
    assert b"<w:drawing" in xml


def test_detect_code_blocks_in_custom_background(tmp_path):
    doc = make_docx(tmp_path / "detect.docx")
    _, data = load(doc)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find("{%s}body" % W)
    # Replace the first paragraph with a custom-shaded code paragraph.
    para = body[0]
    para.clear()
    ppr = etree.SubElement(para, "{%s}pPr" % W)
    shd = etree.SubElement(ppr, "{%s}shd" % W)
    shd.set("{%s}val" % W, "clear")
    shd.set("{%s}color" % W, "auto")
    shd.set("{%s}fill" % W, "123456")
    run = etree.SubElement(para, "{%s}r" % W)
    rpr = etree.SubElement(run, "{%s}rPr" % W)
    fonts = etree.SubElement(rpr, "{%s}rFonts" % W)
    for attr in ("ascii", "hAnsi", "cs"):
        fonts.set("{%s}%s" % (W, attr), "Consolas")
    etree.SubElement(run, "{%s}t" % W).text = "x = 1"
    # Add a shaded non-code paragraph.
    para2 = etree.SubElement(body, "{%s}p" % W)
    ppr2 = etree.SubElement(para2, "{%s}pPr" % W)
    shd2 = etree.SubElement(ppr2, "{%s}shd" % W)
    shd2.set("{%s}val" % W, "clear")
    shd2.set("{%s}color" % W, "auto")
    shd2.set("{%s}fill" % W, "123456")
    run2 = etree.SubElement(para2, "{%s}r" % W)
    rpr2 = etree.SubElement(run2, "{%s}rPr" % W)
    fonts2 = etree.SubElement(rpr2, "{%s}rFonts" % W)
    for attr in ("ascii", "hAnsi", "cs"):
        fonts2.set("{%s}%s" % (W, attr), "Calibri")
    etree.SubElement(run2, "{%s}t" % W).text = "not code"
    data["word/document.xml"] = etree.tostring(root, xml_declaration=True,
                                               encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(doc, "w") as z:
        for name, payload in data.items():
            z.writestr(name, payload)

    _, data = engine.load(doc)
    assert engine.detect_code_blocks(data) == {0}


def test_structured_edit_keeps_inline_formatting(tmp_path):
    doc = make_docx(tmp_path / "inline.docx")
    # Give the first paragraph two differently formatted runs.
    _, data = load(doc)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find("{%s}body" % W)
    body[0].clear()
    run1 = etree.SubElement(body[0], "{%s}r" % W)
    rpr1 = etree.SubElement(run1, "{%s}rPr" % W)
    etree.SubElement(rpr1, "{%s}b" % W)
    etree.SubElement(run1, "{%s}t" % W).text = "Hello "
    run2 = etree.SubElement(body[0], "{%s}r" % W)
    rpr2 = etree.SubElement(run2, "{%s}rPr" % W)
    etree.SubElement(rpr2, "{%s}i" % W)
    etree.SubElement(run2, "{%s}t" % W).text = "world"
    data["word/document.xml"] = etree.tostring(root, xml_declaration=True,
                                               encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(doc, "w") as z:
        for name, payload in data.items():
            z.writestr(name, payload)

    edit_paragraph(doc, 0, text=None, style="Heading4", numbering=None, backup=False)
    xml = etree.tostring(etree.fromstring(load(doc)[1]["word/document.xml"]))
    assert b"<w:b/>" in xml
    assert b"<w:i/>" in xml
    from insert_highlighted_code import paragraph_text
    root = etree.fromstring(load(doc)[1]["word/document.xml"])
    body = root.find("{%s}body" % W)
    assert paragraph_text(body[0]) == "Hello world"
    assert b"<w:numId w:val=\"0\"" in xml

def test_save_compresses_xml_but_stores_already_compressed_media(tmp_path):
    # 5.1: random-byte PNG media stays STORED with identical bytes;
    # document.xml and other XML parts are DEFLATED; output <= 1.1x input.
    import random, zipfile, os
    doc = make_docx(tmp_path / "media.docx")
    infos, data = load(doc)
    # add random-byte PNG media (incompressible) and make XML compressible
    rng = random.Random(0)
    png_name = "word/media/image1.png"
    png_bytes = bytes(rng.getrandbits(8) for _ in range(20000))
    data[png_name] = png_bytes
    # ensure document.xml is compressible
    data["word/document.xml"] = data["word/document.xml"] + (b" " * 50000)
    infos2 = list(infos) + [zipfile.ZipInfo(png_name)]
    src = tmp_path / "src.docx"
    with zipfile.ZipFile(src, "w", zipfile.ZIP_DEFLATED) as z:
        for info in infos2:
            i = zipfile.ZipInfo(info.filename)
            i.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(i, data[info.filename])

    from insert_highlighted_code import insert_code
    insert_code(str(src), "print(1)\n", 0, backup=False)

    with zipfile.ZipFile(src) as z:
        by_name = {i.filename: i for i in z.infolist()}
        assert by_name[png_name].compress_type == zipfile.ZIP_STORED
        assert z.read(png_name) == png_bytes
        for name in ("word/document.xml", "word/styles.xml", "word/numbering.xml", "_rels/.rels"):
            if name in by_name:
                assert by_name[name].compress_type == zipfile.ZIP_DEFLATED, name
    # output should not be bloated (1.1x input)
    # src was modified in place; compare to a reference of same content
    ref = tmp_path / "ref.docx"
    with zipfile.ZipFile(ref, "w", zipfile.ZIP_DEFLATED) as z:
        for info in infos2:
            i = zipfile.ZipInfo(info.filename)
            i.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(i, data[info.filename])
    assert os.path.getsize(src) <= 1.1 * os.path.getsize(ref)
