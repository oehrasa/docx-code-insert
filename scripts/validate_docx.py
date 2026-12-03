#!/usr/bin/env python3
"""Validate a .docx package's XML parts for common Word compatibility issues.

Checks performed:

  (a) <w:sectPr> is the last child of <w:body>
  (b) <w:rPr> children follow schema order (rFonts, b, i, color, sz, szCs)
  (c) <w:pPr> children follow schema order
      (pStyle, keepNext, keepLines, numPr, shd, spacing, ind, jc)
  (d) every numId used in document.xml exists in numbering.xml, and every
      abstractNumId referenced by a w:num exists
  (e) no literal tab or newline characters inside w:t
  (f) every w:lvl with isLgl belongs to an abstractNum with
      multiLevelType="multilevel"

Usage: python3 scripts/validate_docx.py <file.docx>

Exit code is 1 when violations are found (one line per violation), 0 when clean.
"""
import sys
import zipfile

from lxml import etree

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = "{%s}" % W_NS

RPR_ORDER = ("rFonts", "b", "i", "color", "sz", "szCs")
PPR_ORDER = ("pStyle", "keepNext", "keepLines", "numPr", "shd", "spacing", "ind", "jc")


def _q(tag):
    return "{%s}%s" % (W_NS, tag)


def _attr(el, name):
    return el.get("{%s}%s" % (W_NS, name))


def _check_child_order(el, order, problems, label):
    names = [child.tag[len(W):] for child in el]
    ranks = [order.index(name) if name in order else -1 for name in names]
    for prev, cur in zip(ranks, ranks[1:]):
        if prev > cur:
            problems.append("%s children out of schema order: %s" % (label, ", ".join(names)))
            break


def validate(path):
    problems = []
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        if "word/document.xml" not in names:
            return ["missing part: word/document.xml"]
        root = etree.fromstring(archive.read("word/document.xml"))
        body = root.find(_q("body"))
        if body is None:
            return ["missing part: no <w:body> in word/document.xml"]
        if len(body) == 0 or body[-1].tag != _q("sectPr"):
            problems.append("<w:sectPr> is not the last child of <w:body>")
        for rpr in root.iter(_q("rPr")):
            _check_child_order(rpr, RPR_ORDER, problems, "rPr")
        for ppr in root.iter(_q("pPr")):
            _check_child_order(ppr, PPR_ORDER, problems, "pPr")
        for t in root.iter(_q("t")):
            text = t.text or ""
            if "\t" in text or "\n" in text or "\r" in text:
                problems.append("w:t contains a literal control character: %r" % text)
        used_num_ids = set()
        for numpr in root.iter(_q("numPr")):
            num_id = numpr.find(_q("numId"))
            if num_id is None:
                continue
            value = num_id.get("{%s}val" % W_NS)
            if value and value != "0":
                used_num_ids.add(value)
        if "word/numbering.xml" in names:
            nroot = etree.fromstring(archive.read("word/numbering.xml"))
            defined = set()
            abstract_ids = set()
            abstract_defs = set()
            for abstract in nroot.iter(_q("abstractNum")):
                abstract_ids.add(_attr(abstract, "abstractNumId"))
            for num in nroot.iter(_q("num")):
                num_id = _attr(num, "numId")
                defined.add(num_id)
                ref = num.find(_q("abstractNumId"))
                if ref is None:
                    continue
                abstract_id = ref.get("{%s}val" % W_NS)
                if abstract_id is None:
                    problems.append("w:num %s has no abstractNumId value" % num_id)
                else:
                    abstract_defs.add((num_id, abstract_id))
            for num_id, abstract_id in sorted(abstract_defs):
                if abstract_id not in abstract_ids:
                    problems.append(
                        "w:num %s references missing abstractNumId %s" % (num_id, abstract_id))
            for num_id in sorted(used_num_ids - defined - {"0"}):
                problems.append("w:numId %s is used but missing from numbering.xml" % num_id)
            # check (f): every w:lvl with isLgl belongs to a multilevel abstractNum
            for abstract in nroot.iter(_q("abstractNum")):
                mlt = abstract.find(_q("multiLevelType"))
                multilevel = mlt is not None and mlt.get("{%s}val" % W_NS) == "multilevel"
                if multilevel:
                    continue
                for lvl in abstract.iter(_q("lvl")):
                    if lvl.find(_q("isLgl")) is not None:
                        abstract_id = _attr(abstract, "abstractNumId")
                        problems.append(
                            "abstractNum %s has isLgl levels but multiLevelType is not "
                            "multilevel" % abstract_id)
                        break
    return problems


def main(argv=None):
    argv = list(sys.argv[1:]) if argv is None else list(argv)
    if len(argv) != 1:
        print("usage: validate_docx.py <file.docx>", file=sys.stderr)
        return 2
    path = argv[0]
    try:
        problems = validate(path)
    except Exception as exc:  # noqa: BLE001 - report any package defect
        print("error: %s: %s" % (path, exc))
        return 1
    for line in problems:
        print(line)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
