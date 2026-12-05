"""8.4: 30+ labelled synthetic documents varying ONE property at a time.

Synthetic only — no course material. Each case: (name, body_xml, code_indexes).
body_xml is inserted inside <w:body>; code_indexes are body-child indexes of code.
"""
NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'

CODE_LINES = [
    "def greet(name):",
    "    return 'hi ' + name",
    "    # comment",
    "for i in range(3):",
    "    print(i)",
]
JS_LINES = ["function add(a, b) {", "  return a + b;", "}", "const x = 1;", "console.log(x);"]
C_LINES = ["#include <stdio.h>", "int main(void) {", "  printf(\"hi\\n\");", "  return 0;", "}"]
SQL_LINES = ["SELECT name, age", "FROM users", "WHERE age > 18", "ORDER BY name;", "-- comment"]
BASH_LINES = ["#!/bin/sh", "cd /tmp", "echo hello", "ls -la", "sudo apt update"]


def p(text, **attrs):
    ppr = attrs.pop("ppr", "")
    rpr = attrs.pop("rpr", "")
    run_rpr = attrs.pop("run_rpr", rpr)
    body = "".join(
        '<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % (run_rpr, _esc(line))
        for line in (text if isinstance(text, list) else [text]))
    return '<w:p>%s%s</w:p>' % (ppr, body)


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def doc(body):
    return {"word/document.xml": ('<?xml version="1.0"?><w:document %s><w:body>%s</w:body></w:document>' % (NS, body)).encode("utf-8")}


PROSE = "This is ordinary prose describing the experiment and its results."
CODE_PPR_MONO = '<w:pPr><w:rPr><w:rFonts w:ascii="Courier New" w:hAnsi="Courier New"/></w:rPr></w:pPr>'
CODE_RUN_MONO = '<w:rPr><w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/></w:rPr>'
SHADED = '<w:pPr><w:shd w:val="clear" w:color="auto" w:fill="EEEEEE"/></w:pPr>'


def _code_block(lines, **attrs):
    return "".join(p(line, **attrs) for line in lines)


def _prose_body():
    return p("Introduction.") + p(PROSE) + p("Conclusion.")


def build_corpus():
    cases = []

    def add(name, body, code):
        cases.append((name, doc(body), set(code)))

    # baseline: unshaded, no declared monospace, under larger body, one-space indent, one style, syntax colours
    body_size = '<w:pPr><w:rPr><w:sz w:val="24"/></w:rPr></w:pPr>'
    intro = p("Report body text here.", ppr=body_size)
    coloured = []
    colors = ["0000CC", "008000", "FF0000", "800080", "FF4500"]
    for i, line in enumerate(CODE_LINES):
        ind = " " if line.startswith("    ") else ""
        line2 = ind + line.strip()
        coloured.append('<w:p><w:pPr><w:rPr><w:sz w:val="18"/></w:rPr></w:pPr><w:r><w:rPr><w:color w:val="%s"/><w:sz w:val="18"/></w:rPr><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % (colors[i % len(colors)], _esc(line2)))
    add("unshaded_no_mono_smaller_onespace_syntaxcolour", intro + "".join(coloured) + p("after", ppr=body_size), range(1, 1 + len(CODE_LINES)))

    # monospace declared or not
    add("consolas_unshaded", _prose_body() + _code_block(CODE_LINES, run_rpr=CODE_RUN_MONO), range(3, 3 + len(CODE_LINES)))
    add("courier_new_source_code_style", _prose_body() + _code_block(CODE_LINES, ppr='<w:pPr><w:pStyle w:val="SourceCode"/></w:pPr>', run_rpr='<w:rPr><w:rFonts w:ascii="Courier New" w:hAnsi="Courier New"/></w:rPr>'), range(3, 3 + len(CODE_LINES)))
    add("no_monospace", _prose_body() + _code_block(CODE_LINES), range(3, 3 + len(CODE_LINES)))

    # size gap present or not
    big = '<w:pPr><w:rPr><w:sz w:val="24"/></w:rPr></w:pPr>'
    small = '<w:pPr><w:rPr><w:sz w:val="16"/></w:rPr></w:pPr>'
    add("size_gap", p("Body", ppr=big) + _code_block(CODE_LINES, ppr=small), range(1, 1 + len(CODE_LINES)))
    add("no_size_gap", p("Body", ppr=big) + _code_block(CODE_LINES, ppr=big), range(1, 1 + len(CODE_LINES)))

    # shading
    add("run_shading", _prose_body() + _code_block(CODE_LINES, ppr=SHADED), range(3, 3 + len(CODE_LINES)))
    add("no_shading", _prose_body() + _code_block(CODE_LINES), range(3, 3 + len(CODE_LINES)))

    # number of colours
    def colour_lines(n):
        out = []
        for i, line in enumerate(CODE_LINES):
            col = colors[i % n]
            out.append('<w:p><w:r><w:rPr><w:color w:val="%s"/></w:rPr><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % (col, _esc(line)))
        return "".join(out)
    add("three_colours", _prose_body() + colour_lines(3), range(3, 3 + len(CODE_LINES)))
    add("one_colour", _prose_body() + colour_lines(1), range(3, 3 + len(CODE_LINES)))

    # indent styles
    for name, ind in [("indent_spaces", "    "), ("indent_tabs", "\t"), ("indent_one_lone_space", " "), ("indent_none", "")]:
        lines = [(ind + line.strip()) for line in CODE_LINES]
        add(name, _prose_body() + _code_block(lines), range(3, 3 + len(lines)))

    # pasted running header inside a class (repeated 3+)
    hdr = "LAB REPORT — CHAPTER 4"
    cls = ["class Foo:", "    def a(self):", hdr, "        return 1", "    def b(self):", hdr, "        return 2", hdr]
    add("pasted_running_header_inside_class", _prose_body() + _code_block(cls), range(3, 3 + len(cls)))

    # bullets (prose) not code
    bullet = '<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>'
    add("bulleted_prose", p("items:") + p("first item", ppr=bullet) + p("second item", ppr=bullet) + p("third item", ppr=bullet), set())
    # numbered prose not code
    num = '<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>'
    add("numbered_prose", p("steps") + p("do this", ppr=num) + p("do that", ppr=num) + p("finish", ppr=num), set())

    # tables of prose not code
    table = '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>cell text</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
    add("prose_table", _prose_body() + table, set())

    # one-cell table of code
    codecell = '<w:tbl><w:tr><w:tc><w:p><w:r><w:rPr><w:rFonts w:ascii="Consolas"/></w:rPr><w:t>def f():</w:t></w:r></w:p><w:p><w:r><w:t>    return 1</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
    add("one_cell_code_table", _prose_body() + codecell, set())  # table-child not paragraph index; engine handles separately

    # inline code not a block
    inline = '<w:p><w:r><w:t>Use </w:t></w:r><w:r><w:rPr><w:rFonts w:ascii="Consolas"/></w:rPr><w:t>print(x)</w:t></w:r><w:r><w:t> in your script to output.</w:t></w:r></w:p>'
    add("inline_consolas_in_prose", _prose_body() + inline, set())

    # 9pt prose table
    smalltbl = '<w:tbl><w:tr><w:tc><w:p><w:pPr><w:rPr><w:sz w:val="18"/></w:rPr></w:pPr><w:r><w:t>ordinary cell prose text</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
    add("nine_pt_prose_table", _prose_body() + smalltbl, set())

    # languages
    add("javascript", _prose_body() + _code_block(JS_LINES), range(3, 3 + len(JS_LINES)))
    add("c_language", _prose_body() + _code_block(C_LINES), range(3, 3 + len(C_LINES)))
    add("sql", _prose_body() + _code_block(SQL_LINES), range(3, 3 + len(SQL_LINES)))
    add("bash", _prose_body() + _code_block(BASH_LINES), range(3, 3 + len(BASH_LINES)))

    # footnote reference inside code
    fnoted = CODE_LINES[:2] + ['    return x<w:r><w:footnoteReference w:id="2"/></w:r>'] + CODE_LINES[3:]
    fnote = "".join(('<w:p><w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % _esc(l)) if not l.startswith("    return x<w:r>") else ('<w:p><w:r><w:t xml:space="preserve">    return x</w:t></w:r><w:r><w:footnoteReference w:id="2"/></w:r></w:p>') for l in fnoted)
    add("footnote_reference_in_code", _prose_body() + fnote, range(3, 3 + len(CODE_LINES)))

    # style variants
    for hint in ["Code", "Source", "Preformatted", "Listing", "Verbatim", "code", "SourceCode"]:
        add("style_" + hint, _prose_body() + _code_block(CODE_LINES, ppr='<w:pPr><w:pStyle w:val="%s"/></w:pPr>' % hint), range(3, 3 + len(CODE_LINES)))

    cases.extend(realistic_cases())
    return cases


# ---------------------------------------------------------------- realistic reports (hard negatives)
EN_PROSE = [
    "In this lab we build a small payment gateway and compare two ways of structuring the classes.",
    "Read the listing below carefully, because the second class forgets to implement an important method:",
    "Students should already know how objects store data, how methods change it (and why that matters),",
    "The result is shown in the table, and every value was measured three times before averaging.",
    "Note that the constructor receives the amount (an integer) and keeps it for later use.",
]
ID_PROSE = [
    "Bayangkan kita sedang membangun sistem pembayaran untuk toko online yang memiliki banyak metode bayar.",
    "Perhatikan kode di bawah ini, ada dua celah logika yang berbahaya dan harus diperbaiki:",
    "Mahasiswa sudah memahami konsep kelas dan objek, serta cara menulis method sederhana (termasuk konstruktor),",
    "Abstraksi (Abstraction) dalam pemrograman berorientasi objek menyembunyikan detail yang tidak perlu.",
    "Setelah mengikuti modul ini, mahasiswa mampu menjelaskan konsep dasar dan membuat contoh sendiri.",
]
LIST_PROSE = [
    "\u25cf Kita tidak bisa pergi ke dealer lalu meminta kendaraan secara umum tanpa memilih jenisnya.",
    "1. Menjelaskan konsep dasar abstraksi (abstraction) dengan contoh yang mudah dipahami.",
    "a. Melarang pembuatan objek langsung dari kelas induk yang masih belum lengkap.",
]
SHORT_HEADS = ["Module Practicum:", "Learning Objectives:", "Part 2: Worked Example (Case Study)",
               "Real World Analogy", "Step 4: Building the Parent Class - Inheritance (Parent Class)",
               "Modul Praktikum:", "Tujuan Pembelajaran:", "Tahap 4: Membuat Kelas Induk (Parent Class)"]
PY_LINES = ["class Payment:", "def __init__(self, amount):", "self.amount = amount", "def pay(self):", "pass",
            "class Card(Payment):", "def pay(self):", "print(f\"card {self.amount}\")", "}", "return self.amount"]
DEPTH = [0, 1, 2, 1, 2, 0, 1, 2, 2, 2]
HEADER = "Object Oriented Programming - Lab Module"


def _rpr(size=None, color=None, mono=False, italic=False):
    parts = ""
    if mono:
        parts += '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/>'
    if italic:
        parts += "<w:i/>"
    if color:
        parts += '<w:color w:val="%s"/>' % color
    if size:
        parts += '<w:sz w:val="%d"/>' % size
    return "<w:rPr>%s</w:rPr>" % parts if parts else ""


def _para(text, size=None, color=None, mono=False, italic=False, before=None, shaded=False, style=None):
    ppr = ""
    if style:
        ppr += '<w:pStyle w:val="%s"/>' % style
    if shaded:
        ppr += '<w:shd w:val="clear" w:color="auto" w:fill="F0F0F0"/>'
    if before is not None:
        ppr += '<w:spacing w:before="%d"/>' % before
    ppr = "<w:pPr>%s</w:pPr>" % ppr if ppr else ""
    return "<w:p>%s<w:r>%s<w:t xml:space=\"preserve\">%s</w:t></w:r></w:p>" % (ppr, _rpr(size, color, mono, italic), _esc(text))


def report_case(name, prose, *, code_size=18, body_size=21, mono=False, shaded=False, colours=False,
                indent="one", header=True, caption=True, lines=None):
    """A document shaped like a real teaching module. Returns (name, data, truth_indexes)."""
    lines = lines or PY_LINES
    parts, truth = [], set()

    def add(xml, code=False):
        if code:
            truth.add(len(parts))
        parts.append(xml)

    add(_para("Module: Abstraction in Object Oriented Programming", 36, "334155"))
    add(_para("Part 1: Why do we need it?", 30, "334155"))
    for head in SHORT_HEADS:
        add(_para(head + " ", body_size, "334155", before=200))
    for text in prose[:3]:
        add(_para(text, body_size, "334155"))
    for text in LIST_PROSE:
        add(_para(text, body_size, "334155"))
    add(_para("Problematic code (without abstraction)", 24, "334155"))
    palette = ["1967D2", "B80672", "188038", "C5221F"]
    for k, line in enumerate(lines):
        if header and k == len(lines) // 2:
            add(_para("", 17, "334155", before=966))
            add(_para(HEADER + " ", body_size, "334155", before=0))
        depth = DEPTH[k % len(DEPTH)]
        lead = {"one": " " if depth else "", "four": "    " * depth, "none": ""}[indent]
        color = palette[k % 4] if colours else "37474F"
        add(_para(lead + line, code_size, color, mono=mono, shaded=shaded, before=121), code=True)
    if caption:
        add(_para("Listing 1. Class structure of the payment code", code_size, "334155", italic=True, before=121))
    for text in prose[3:]:
        add(_para(text, body_size, "334155"))
    if header:
        add(_para("", 17, "334155", before=900))
        add(_para(HEADER + " ", body_size, "334155", before=0))
        add(_para("", 17, "334155", before=700))
        add(_para(HEADER + " ", body_size, "334155", before=0))
    return name, doc("".join(parts)), truth


def realistic_cases():
    cases = []
    for lang, prose in (("en", EN_PROSE), ("id", ID_PROSE)):
        for label, kw in (
            ("plain_smaller", {}),
            ("mono", {"mono": True}),
            ("colours", {"colours": True}),
            ("no_size_gap", {"code_size": 21}),
            ("shaded_mono", {"shaded": True, "mono": True}),
            ("four_space", {"indent": "four"}),
            ("no_header", {"header": False}),
        ):
            cases.append(report_case("report_%s_%s" % (lang, label), prose, **kw))
    return cases


def synthetic_pdf_structures():
    """Reference-shaped structures for 8.4/8.6 reports (not the originals)."""
    return {
        "word_export_embedded_font": {"embedded_font": "___WRD_EMBED_SUB_47", "monospace_bit": False, "smaller_than_body": True, "running_header": True, "split_across_pages": True, "wrapped_long_lines": True},
        "pdf_to_docx_conversion": {"one_style_for_all": True, "no_shading": True, "no_monospace": True, "smaller_than_body": True, "indent_lost": True, "two_statements_joined": True, "syntax_colours": True, "header_pasted_8x": True},
    }
