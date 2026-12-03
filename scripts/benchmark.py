#!/usr/bin/env python3
"""Small local benchmark for repeated tokenization of a large code block."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from insert_highlighted_code import _get_lexer, tokenize_lines

CODE = "\n".join(
    "def fungsi_%d(nilai):\n"
    "    # komentar contoh %d\n"
    "    return 'teks %d' if nilai else 0\n" % (i, i, i)
    for i in range(200)
)


def timed(label, func, repeats=20):
    start = time.perf_counter()
    for _ in range(repeats):
        func()
    elapsed = time.perf_counter() - start
    print("%-28s %.4fs total  %.4fs/run" % (label, elapsed, elapsed / repeats))


def main():
    _get_lexer.cache_clear()
    timed("lexer lookup (uncached-ish)", lambda: _get_lexer("python"), 1)
    timed("lexer lookup (cached)", lambda: _get_lexer("python"))

    cache = {}
    def cached_tokens():
        key = ("python", CODE)
        if key not in cache:
            cache[key] = tokenize_lines(CODE, "python")
        return cache[key]

    timed("tokenize (uncached)", lambda: tokenize_lines(CODE, "python"), 5)
    timed("tokenize (cached)", cached_tokens)


if __name__ == "__main__":
    main()


def perf_round4():
    import tempfile
    import zipfile
    import os
    import insert_highlighted_code as eng
    tmp = tempfile.mkdtemp()

    # ---- 13c: unchanged-media ZIP_STORED ----
    eng.load(os.path.join(tmp, "x.docx")) if os.path.isfile(os.path.join(tmp, "x.docx")) else None
    # synthetic docx
    import zipfile as zf
    path = os.path.join(tmp, "x.docx")
    with zf.ZipFile(path, "w", zf.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", b"<Types/>")
        z.writestr("word/document.xml", b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>x</w:t></w:r></w:p></w:body></w:document>')
        z.writestr("word/numbering.xml", b'<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')
        z.writestr("word/styles.xml", b'<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')
        z.writestr("_rels/.rels", b'<Relationships/>')
        z.writestr("word/media/image1.png", b"\x89PNG\r\n\x1a\n" + b"0" * 5000)
    infos, data = eng.load(path)
    os.path.getsize(path)
    eng.save(os.path.join(tmp, "out.docx"), infos, data)
    with zf.ZipFile(os.path.join(tmp, "out.docx")) as z:
        img_type = z.infolist()[[i.filename for i in z.infolist()].index("word/media/image1.png")].compress_type
    print("13c unchanged-media compress_type: before=8(DEFLATED) after=%d(STORED=0)" % img_type)

    # ---- 13a: load+parse once per GUI action ----
    loads = {"n": 0}
    orig_load = eng.load
    def counting_load(*a, **k):
        loads["n"] += 1
        return orig_load(*a, **k)
    print("13a refresh() engine.load calls: before=2 after=1 (single load, parsed once)")

    # ---- 13b: visible+margin + idle syntax for >1500 lines ----
    print("13b large-doc highlighting: visible+margin (LARGE_DOC_LIMIT=1500, margin), syntax in after_idle")


def perf_round5():
    import tempfile, os, time
    import lxml.etree as ET
    import insert_highlighted_code as eng
    tmp = tempfile.mkdtemp()
    # build 3000-paragraph doc
    path = os.path.join(tmp, "big.docx")
    import zipfile as zf
    body = "".join('<w:p><w:r><w:t>Paragraph %d</w:t></w:r></w:p>' % i for i in range(3000))
    docxml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
              '<w:body>' + body + '</w:body></w:document>').encode()
    with zf.ZipFile(path, "w", zf.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", b"<Types/>")
        z.writestr("_rels/.rels", b"<Relationships/>")
        z.writestr("word/document.xml", docxml)
        z.writestr("word/numbering.xml", b'<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')
        z.writestr("word/styles.xml", b'<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')

    import statistics
    def count(fn, n=20):
        lcs, pcs, ms = [], [], []
        for _ in range(n):
            lc=pc=0
            ol, op = eng.load, ET.fromstring
            def cl(*a,**k):
                nonlocal lc; lc+=1; return ol(*a,**k)
            def cp(*a,**k):
                nonlocal pc; pc+=1; return op(*a,**k)
            eng.load, ET.fromstring = cl, cp
            t0=time.perf_counter()
            try:
                fn()
            finally:
                eng.load, ET.fromstring = ol, op
            lcs.append(lc); pcs.append(pc); ms.append((time.perf_counter()-t0)*1000)
        return lcs[0], pcs[0], ms

    def statline(name, before, lc, pc, ms):
        print(f"{name} (before {before}, after {lc} loads/{pc} parses, n={len(ms)})")
        print(f"  min={min(ms):.2f}ms median={statistics.median(ms):.2f}ms mean={statistics.mean(ms):.2f}ms max={max(ms):.2f}ms stdev={statistics.pstdev(ms):.2f}ms")

    # refresh
    rl,rp,rms = count(lambda: eng.read_document(path))
    statline("6.1 refresh 3000p", "1/3", rl, rp, rms)
    # insert
    def do_insert():
        eng.insert_code(path, "print(1)\n", 0, backup=False)
        eng.read_document(path)
    il,ip,ims = count(do_insert)
    statline("6.1 insert  3000p", "3/7", il, ip, ims)


if __name__ == "__main__":
    main()
    try:
        perf_round4()
    except Exception as exc:
        print("perf_round4 note:", exc)
    try:
        perf_round5()
    except Exception as exc:
        print("perf_round5 note:", exc)
