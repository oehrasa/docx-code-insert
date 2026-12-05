"""Shared helpers for the split topic test modules."""
import os
import shutil
import subprocess
import time
import zipfile

import pytest

from lxml import etree

import insert_highlighted_code as engine
from insert_highlighted_code import (
    edit_paragraph,
    ensure_numbering,
    insert_code,
    insert_structured,
    load,
    table_edit_paragraph,
)
from test_engine import make_docx
from test_gui_editor_undo import ready_app



NL = chr(10)

NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'

def _write_parts(path, numbering_xml):
    documents = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document %s><w:body>'
        '<w:p><w:r><w:t>Existing</w:t></w:r></w:p>'
        '</w:body></w:document>' % NS)
    _, data = load(path)
    data["word/document.xml"] = documents.encode("UTF-8")
    data["word/numbering.xml"] = numbering_xml.encode("UTF-8")
    with zipfile.ZipFile(path, "w") as archive:
        for name, payload in data.items():
            archive.writestr(name, payload)

def _abstracts(data):
    root = etree.fromstring(data["word/numbering.xml"])
    return [etree.tostring(a) for a in root.findall(engine.qn("w:abstractNum"))]

ML_NUMBERING = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:numbering %s>'
    '<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="multilevel"/>'
    '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/>'
    '<w:lvlText w:val="%%1."/><w:lvlJc w:val="left"/></w:lvl>'
    '<w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="decimal"/>'
    '<w:lvlText w:val="%%1.%%2."/><w:lvlJc w:val="left"/></w:lvl>'
    '<w:lvl w:ilvl="2"><w:start w:val="1"/><w:numFmt w:val="decimal"/>'
    '<w:lvlText w:val="%%1.%%2.%%3."/><w:lvlJc w:val="left"/></w:lvl>'
    '</w:abstractNum>'
    '<w:num w:numId="1"><w:abstractNumId w:val="1"/></w:num>'
    '</w:numbering>' % NS
)

BULLET_NUMBERING = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:numbering %s>'
    '<w:abstractNum w:abstractNumId="2"><w:multiLevelType w:val="multilevel"/>'
    '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/>'
    '<w:lvlText w:val="&#8226;"/><w:lvlJc w:val="left"/></w:lvl>'
    '</w:abstractNum>'
    '<w:num w:numId="2"><w:abstractNumId w:val="2"/></w:num>'
    '</w:numbering>' % NS
)

def _key(widget, sequence, keysym=None, **kw):
    app = widget
    while app.master is not None:
        app = app.master
    try:
        app.deiconify()
    except Exception:
        pass
    app.update()
    widget.focus_force()
    app.update()
    args = dict(kw)
    if keysym is not None:
        args["keysym"] = keysym
    widget.event_generate(sequence, **args)
    app.update()

DOCS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")

def _docx_bytes(path):
    with open(str(path), "rb") as fh:
        return fh.read()

def _open_doc(app, tmp_path, name="doc.docx"):
    doc = make_docx(tmp_path / name)
    app.doc_var.set(str(doc))
    app.refresh()
    return doc

EMPTY_NUMBERING = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:numbering %s></w:numbering>' % NS)

def _legal_abstract(data):
    root = etree.fromstring(data[engine.NUMBERING_PART])
    abstracts = [a for a in root.findall(engine.qn("w:abstractNum"))
                 if a.get(engine.qn("w:abstractNumId")) == "1"]
    assert len(abstracts) == 1, abstracts
    return abstracts[0]

DECIMAL_NUMBERING = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:numbering %s>'
    '<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="singleLevel"/>'
    '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/>'
    '<w:lvlText w:val="%%1."/><w:lvlJc w:val="left"/></w:lvl></w:abstractNum>'
    '<w:num w:numId="1"><w:abstractNumId w:val="1"/></w:num>'
    '</w:numbering>' % NS)

def _num_elements(data):
    root = etree.fromstring(data[engine.NUMBERING_PART])
    return [etree.tostring(n) for n in root.findall(engine.qn("w:num"))]

LEGAL_BATCH = [
    {"text": "Alpha", "style": None, "numbering": "legal", "level": 0, "start": 1},
    {"text": "Alpha sub", "style": None, "numbering": "legal", "level": 1, "start": 1},
    {"text": "deep", "style": None, "numbering": "legal", "level": 2, "start": 1},
    {"text": "Second", "style": None, "numbering": "legal", "level": 0, "start": 1},
]

def _numbered_python_docx_base(path):
    """python-docx base with a numbered paragraph (plain decimal list)."""
    docx = pytest.importorskip("docx")
    document = docx.Document()
    document.add_paragraph("Existing")
    document.add_paragraph("numbered item", style="List Number")
    document.save(str(path))
    return path

def _synthetic_decimal_base(path, legal_first=False):
    """Hand-built base: plain decimal abstract + num (+ optional legal abstract)."""
    decimal = ('<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="singleLevel"/>'
               '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/>'
               '<w:lvlText w:val="%1."/><w:lvlJc w:val="left"/></w:lvl></w:abstractNum>')
    legal_levels = "".join(
        '<w:lvl w:ilvl="%d"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:isLgl w:val="1"/>'
        '<w:lvlText w:val="%s"/><w:lvlJc w:val="left"/></w:lvl>'
        % (i, engine._lvl_text("legal", i + 1)) for i in range(9))
    legal = ('<w:abstractNum w:abstractNumId="2"><w:multiLevelType w:val="multilevel"/>'
             + legal_levels + '</w:abstractNum>')
    nums = '<w:num w:numId="1"><w:abstractNumId w:val="1"/></w:num>'
    make_docx(path)
    abstracts = (legal + decimal) if legal_first else (decimal + legal)
    # legal_first variant has NO plain decimal abstract; caller controls content
    if legal_first:
        abstracts = legal
        nums = ''
    numbering = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<w:numbering %s>%s%s</w:numbering>' % (NS, abstracts, nums))
    _write_parts(path, numbering)
    return path

__all__ = ['BULLET_NUMBERING', 'DECIMAL_NUMBERING', 'DOCS_DIR', 'EMPTY_NUMBERING', 'LEGAL_BATCH', 'ML_NUMBERING', 'NL', 'NS', '_abstracts', '_docx_bytes', '_key', '_legal_abstract', '_num_elements', '_numbered_python_docx_base', '_open_doc', '_synthetic_decimal_base', '_write_parts', 'edit_paragraph', 'engine', 'ensure_numbering', 'etree', 'insert_code', 'insert_structured', 'load', 'make_docx', 'os', 'pytest', 'ready_app', 'shutil', 'subprocess', 'table_edit_paragraph', 'time', 'zipfile']
