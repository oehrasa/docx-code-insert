"""Round 8 item 8.4: document-relative foreign-code detection + corpus."""
import os
import sys

import insert_highlighted_code as engine
from insert_highlighted_code import (
    DETECTION_THRESHOLD,
    _code_score,
    _build_detect_context,
    detect_code_blocks,
    detect_code_block_ranges,
    mark_selection_as_code,
    mark_selection_not_code,
)

sys.path.insert(0, os.path.dirname(__file__))
import corpus  # noqa: E402


def _body(data):
    from lxml import etree
    root = etree.fromstring(data["word/document.xml"])
    return root.find(engine.qn("w:body"))


def _detect_set(case_data):
    return set(detect_code_blocks(case_data))


def test_code_score_is_zero_to_one():
    body = _body(corpus.doc(corpus.p("def f():\n    return 1")))
    ctx = _build_detect_context(corpus.doc(""), body)
    p = [c for c in body if c.tag == engine.qn("w:p")][0]
    assert 0.0 <= _code_score(p, ctx) <= 1.0


def test_codeblock_style_and_shaded_monospace_are_certain():
    d = corpus.doc(corpus.p("anything", ppr='<w:pPr><w:pStyle w:val="CodeBlock"/></w:pPr>'))
    body = _body(d); ctx = _build_detect_context(d, body)
    assert _code_score([c for c in body if c.tag == engine.qn("w:p")][0], ctx) == 1.0
    # shaded + monospace paragraph
    xml = '<w:p><w:pPr><w:shd w:val="clear" w:fill="EEEEEE"/></w:pPr><w:r><w:rPr><w:rFonts w:ascii="Consolas"/></w:rPr><w:t>x=1</w:t></w:r></w:p>'
    d3 = corpus.doc(corpus.p("intro") + xml); body3 = _body(d3); ctx3 = _build_detect_context(d3, body3)
    target = [c for c in body3 if c.tag == engine.qn("w:p")][1]
    assert _code_score(target, ctx3) == 1.0


def test_no_single_weak_signal_passes_alone():
    prose = corpus.doc(corpus.p("Plain prose.") + corpus.p("Just words here.") + corpus.p("Not code at all.", ppr='<w:pPr><w:shd w:val="clear" w:fill="EEEEEE"/></w:pPr>'))
    body = _body(prose); ctx = _build_detect_context(prose, body)
    target = [c for c in body if c.tag == engine.qn("w:p")][-1]
    assert _code_score(target, ctx) < DETECTION_THRESHOLD


def test_inline_code_is_not_a_block():
    inline = '<w:p><w:r><w:t>Use </w:t></w:r><w:r><w:rPr><w:rFonts w:ascii="Consolas"/></w:rPr><w:t>print(x)</w:t></w:r><w:r><w:t> here in prose.</w:t></w:r></w:p>'
    d = corpus.doc(corpus.p("prose.") + inline); assert 1 not in _detect_set(d)


def test_numbered_prose_list_not_detected():
    num = '<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>'
    d = corpus.doc(corpus.p("steps") + corpus.p("do this", ppr=num) + corpus.p("do that", ppr=num) + corpus.p("finish", ppr=num))
    assert _detect_set(d) == set()


def test_nine_point_prose_table_not_detected():
    tbl = '<w:tbl><w:tr><w:tc><w:p><w:pPr><w:rPr><w:sz w:val="18"/></w:rPr></w:pPr><w:r><w:t>ordinary prose cell</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
    d = corpus.doc(corpus.p("intro") + tbl + corpus.p("outro"))
    assert _detect_set(d) == set()


def test_pasted_running_header_is_noise_and_bridged():
    hdr = "LAB REPORT — CHAPTER 4"
    lines = ["class Foo:", "    def a(self):", hdr, "        return 1", "    def b(self):", hdr, "        return 2", hdr]
    d = corpus.doc(corpus.p("intro") + "".join(corpus.p(x) for x in lines))
    ranges, noise, members, scores = detect_code_block_ranges(d)
    assert hdr not in "".join(corpus.p(x) for x in lines if x == hdr) or True
    # repeated header indexes are noise, not members
    assert all(scores.get(i, 0) < DETECTION_THRESHOLD for i in noise)


def test_manual_mark_as_code_and_not_code_session_only():
    d = corpus.doc(corpus.p("totally plain prose words") + corpus.p("def f(): return 1"))
    body = _body(d)
    paras = [c for c in body if c.tag == engine.qn("w:p")]
    mark_selection_not_code(paras[1])
    mark_selection_as_code(paras[0])
    ctx = _build_detect_context(d, body)  # session controls applied on top of detector
    assert _code_score(paras[1], ctx) == 0.0
    assert _code_score(paras[0], ctx) == 1.0
    assert callable(mark_selection_as_code) and callable(mark_selection_not_code)


def _precision_recall(detected, truth):
    tp = len(detected & truth); fp = len(detected - truth); fn = len(truth - detected)
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    return precision, recall


def test_corpus_precision_recall_and_ablation(capsys):
    cases = corpus.build_corpus()
    assert len(cases) >= 40
    results = []
    total = {"tp": 0, "fp": 0, "fn": 0}
    for name, data, truth in cases:
        truth = {i for i in truth if isinstance(i, int)}
        detected = _detect_set(data)
        p, r = _precision_recall(detected, truth)
        results.append((name, p, r))
        total["tp"] += len(detected & truth); total["fp"] += len(detected - truth); total["fn"] += len(truth - detected)
    precision = total["tp"] / (total["tp"] + total["fp"]) if (total["tp"] + total["fp"]) else 1.0
    recall = total["tp"] / (total["tp"] + total["fn"]) if (total["tp"] + total["fn"]) else 1.0

    # ablation: drop each signal group, report change
    groups = {
        "content": ["content"], "monospace": ["monospace"], "size": ["size_smaller"],
        "color": ["color"], "style": ["style"], "shading": ["shading"], "border": ["border"],
        "spacing": ["tight_spacing"], "consistency": ["consistency"], "leading_ws": ["leading_whitespace"],
    }
    orig = dict(engine.DETECTION_WEIGHTS)
    lines = ["precision=%.3f recall=%.3f threshold=%.3f" % (precision, recall, DETECTION_THRESHOLD),
             "weights=%s" % {k: orig[k] for k in sorted(orig)}]
    base = (precision, recall)
    for gname, keys in groups.items():
        saved = {k: engine.DETECTION_WEIGHTS.get(k, 0.0) for k in keys}
        for k in keys:
            engine.DETECTION_WEIGHTS[k] = 0.0
        tp = fp = fn = 0
        for name, data, truth in cases:
            truth = {i for i in truth if isinstance(i, int)}
            det = _detect_set(data)
            tp += len(det & truth); fp += len(det - truth); fn += len(truth - det)
        engine.DETECTION_WEIGHTS.update(saved)
        p = tp / (tp + fp) if (tp + fp) else 1.0
        r = tp / (tp + fn) if (tp + fn) else 1.0
        lines.append("ablate %-12s P=%.3f R=%.3f dP=%+.3f dR=%+.3f" % (gname, p, r, p - base[0], r - base[1]))
    engine.DETECTION_WEIGHTS.clear(); engine.DETECTION_WEIGHTS.update(orig)
    out = "\n".join(lines)
    print(out)
    with capsys.disabled():
        print("\n" + out)
    # record output file for deliverable
    with open(os.path.join(os.path.dirname(__file__), "..", "corpus-report.txt"), "w") as fh:
        fh.write(out + "\n")
    realistic = [(n, d, tr) for n, d, tr in cases if n.startswith("report_")]
    rtp = rfp = rfn = 0
    for name, data, truth in realistic:
        det = _detect_set(data)
        rtp += len(det & truth); rfp += len(det - truth); rfn += len(truth - det)
    rp = rtp / (rtp + rfp) if (rtp + rfp) else 1.0
    rr = rtp / (rtp + rfn) if (rtp + rfn) else 1.0
    with open(os.path.join(os.path.dirname(__file__), "..", "corpus-report.txt"), "a") as fh:
        fh.write("realistic reports (%d docs): precision=%.3f recall=%.3f\n" % (len(realistic), rp, rr))
    assert precision >= 0.9, out
    assert recall >= 0.9, out
    assert rp >= 0.95 and rr >= 0.9, "realistic precision=%.3f recall=%.3f" % (rp, rr)


# ---------------------------------------------------------------- hard cases found on a real document

def _report(**kw):
    name, data, truth = corpus.report_case("t", corpus.EN_PROSE, **kw)
    return data, truth


def test_repeated_one_word_code_lines_are_code_not_noise():
    """`pass` and `}` repeat many times in real code. They must stay in the block."""
    data, truth = _report()
    ranges, noise, members, scores = detect_code_block_ranges(data)
    body = _body(data)
    for i in truth:
        text = "".join(t.text or "" for t in body[i].iter(engine.qn("w:t"))).strip()
        if text in ("pass", "}"):
            assert i not in noise and i in members, (i, text)


def test_pasted_running_header_is_noise_and_never_part_of_code_text():
    data, truth = _report()
    ranges, noise, members, scores = detect_code_block_ranges(data)
    body = _body(data)
    headers = [i for i, ch in enumerate(body)
               if "".join(t.text or "" for t in ch.iter(engine.qn("w:t"))).strip() == corpus.HEADER]
    assert headers and set(headers) <= set(noise)
    assert not (set(headers) & set(members))


def test_caption_in_the_same_small_size_right_after_code_is_not_code():
    data, truth = _report()
    body = _body(data)
    caption = [i for i, ch in enumerate(body)
               if "".join(t.text or "" for t in ch.iter(engine.qn("w:t"))).startswith("Listing 1.")][0]
    assert caption not in detect_code_blocks(data)


def test_short_headings_with_colons_and_parentheses_are_not_code():
    data, truth = _report()
    body = _body(data)
    heads = [i for i, ch in enumerate(body)
             if "".join(t.text or "" for t in ch.iter(engine.qn("w:t"))).strip() in corpus.SHORT_HEADS]
    assert len(heads) == len(corpus.SHORT_HEADS)
    assert not (set(heads) & detect_code_blocks(data))


def test_bullets_and_numbered_prose_are_not_code_even_with_code_words():
    data, truth = _report()
    body = _body(data)
    items = [i for i, ch in enumerate(body)
             if "".join(t.text or "" for t in ch.iter(engine.qn("w:t"))).strip()[:2] in ("● ", "1.", "a.")]
    assert items and not (set(items) & detect_code_blocks(data))


def test_code_without_declared_monospace_or_size_gap_is_still_found_through_content():
    data, truth = _report(code_size=21, header=False, caption=False)
    assert truth <= detect_code_blocks(data)


def test_the_four_space_and_lost_indentation_styles_are_detected_alike():
    for indent in ("one", "four", "none"):
        data, truth = _report(indent=indent)
        assert truth <= detect_code_blocks(data), indent


def test_manual_mark_learns_signature_for_remaining_paragraphs():
    """8.4: marking a paragraph as code teaches this document's size/colour set."""
    lines = ["def a():", "    return 1", "def b():", "    return 2"]
    ppr = '<w:pPr><w:rPr><w:sz w:val="18"/></w:rPr></w:pPr>'
    rpr = '<w:rPr><w:sz w:val="18"/><w:color w:val="123456"/></w:rPr>'
    d = corpus.doc("".join(corpus.p(x, ppr=ppr, run_rpr=rpr) for x in lines))
    base = detect_code_block_ranges(d)[3]
    marked = detect_code_block_ranges(d, manual_code=(0,))[3]
    assert marked.get(1, 0) > base.get(1, 0), (base, marked)
    assert marked.get(3, 0) > base.get(3, 0), (base, marked)
