"""Regression: singular edit must not leak next block; extracted code must be syntactically correct."""
import ast, zipfile

from lxml import etree

import insert_highlighted_code as engine
from test_engine import make_docx
from test_gui_editor_undo import ready_app

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
def qn(t): return engine.qn(t)

def test_edit_code_block_does_not_include_next_codeblock(tmp_path):
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "two.docx")
    engine.insert_code(doc, "def a():\n    return 1\n", 0, backup=False, language="python")
    # insert second block after first block ends
    _, data = engine.load(doc); root = etree.fromstring(data["word/document.xml"]); body = root.find(qn("w:body"))
    n = len([c for c in body if c.tag == qn("w:p") and "CodeBlock" in etree.tostring(c, encoding="unicode")])
    engine.insert_code(doc, "def b():\n    return 2\n", max(1, n) + 1, backup=False, language="python")
    app.doc_var.set(str(doc)); app.refresh()
    # select inside first inserted block
    idx = app.code_flags.copy()
    first = sorted(idx)[0]
    app.select_row(first)
    app.edit_code_block()
    text = app.code_text.get("1.0", "end-1c")
    assert "def a" in text
    assert "def b" not in text, text            # not leaking next code block into left panel
    start, count = app.code_block_target
    assert count == 1 or text.count("def a") == 1
    app.destroy()

def test_edit_code_block_extracts_correct_indent_and_spaces(tmp_path):
    doc = make_docx(tmp_path / "lost.docx")
    # synthetic PDF-to-DOCX style: def + body separate runs, one leading space, no real indent
    root = etree.fromstring('<?xml version="1.0"?><w:document xmlns:w="%s"><w:body/></w:document>' % W)
    body = root.find(qn("w:body"))
    def para(txt, style="normal1"):
        p = etree.SubElement(body, qn("w:p")); ppr = etree.SubElement(p, qn("w:pPr")); etree.SubElement(ppr, qn("w:pStyle")).set(qn("w:val"), style)
        r = etree.SubElement(p, qn("w:r")); t = etree.SubElement(r, qn("w:t")); t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve"); t.text = txt
        return p
    # class + flattened def return print (lost depth)
    para("class Foo:")
    para(" def __init__(self):")
    para("self.x = 1")
    para("def bar(self):")
    para("return self.x")
    # copy package preserving other parts
    _, data = engine.load(doc); data["word/document.xml"] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(doc, "w") as z:
        for name, payload in data.items(): z.writestr(name, payload)

    app = ready_app(tmp_path); app.doc_var.set(str(doc)); app.refresh()
    # select first code paragraph; force detector range manually to block
    app.code_flags = {1,2,3,4,5}; app._detection = {"ranges": [(1,5,[1,2,3,4,5])], "noise": set()}
    app.select_row(1); app.edit_code_block()
    text = app.code_text.get("1.0", "end-1c")
    ast.parse(text)  # must not raise
    assert text.split("\n")[1].startswith("    "), repr(text)   # def indented in class
    app.destroy()
