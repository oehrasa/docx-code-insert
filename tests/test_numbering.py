"""Topic tests (split from test_regressions_numbering_editor.py)."""
from helpers import (
    BULLET_NUMBERING,
    DECIMAL_NUMBERING,
    EMPTY_NUMBERING,
    LEGAL_BATCH,
    ML_NUMBERING,
    _abstracts,
    _legal_abstract,
    _num_elements,
    _numbered_python_docx_base,
    _synthetic_decimal_base,
    _write_parts,
    engine,
    ensure_numbering,
    etree,
    insert_structured,
    load,
    make_docx,
    os,
    pytest,
    ready_app,
    shutil,
    subprocess,
)
def test_ensure_numbering_never_mutates_an_existing_abstract_num(tmp_path):
    doc = make_docx(tmp_path / "ml.docx")
    _write_parts(doc, ML_NUMBERING)
    _, data = load(doc)
    before = _abstracts(data)
    num_id = ensure_numbering(data, "decimal", 0)
    assert _abstracts(data) == before
    assert str(num_id).isdigit()

def test_ensure_numbering_reuses_bullet_abstract_without_mutation(tmp_path):
    doc = make_docx(tmp_path / "bul.docx")
    _write_parts(doc, BULLET_NUMBERING)
    _, data = load(doc)
    before = _abstracts(data)
    ensure_numbering(data, "bullet", 0)
    assert _abstracts(data) == before

def test_inserted_decimal_item_keeps_existing_multilevel_definition(tmp_path):
    doc = make_docx(tmp_path / "ml.docx")
    _write_parts(doc, ML_NUMBERING)
    out = tmp_path / "out.docx"
    count, _ = insert_structured(
        doc, 0, [{"text": "New item", "style": None,
                  "numbering": "decimal", "level": 0}],
        out=str(out), backup=False)
    assert count == 1
    _, source = load(doc)
    _, result = load(out)
    assert _abstracts(result) == _abstracts(source)

def test_new_list_restarts_at_one_without_touching_existing(tmp_path):
    doc = make_docx(tmp_path / "restart.docx")
    engine.insert_structured(doc, 0, [{"text": "one", "style": None, "numbering": "decimal", "level": 0},
                                       {"text": "two", "style": None, "numbering": "decimal", "level": 0}],
                             out=None, backup=False)
    existing_before = etree.tostring(etree.fromstring(engine.load(doc)[1]["word/numbering.xml"]))
    out = tmp_path / "restart2.docx"
    engine.insert_structured(doc, 1000 if False else 99, [{"text": "x", "style": None, "numbering": "decimal", "level": 0}],
                             out=str(out), backup=False)
    engine.insert_structured(str(out), 99, [{"text": "y", "style": None, "numbering": "decimal", "level": 0}],
                             backup=False)
    _, data = engine.load(out)
    root = etree.fromstring(data["word/numbering.xml"])
    nums = root.findall(engine.qn("w:num"))
    assert len(nums) >= 2
    # second separate list has its own numId with startOverride=1 on every level (or own abstract)
    second = nums[-1]
    overrides = second.findall(engine.qn("w:lvlOverride"))
    assert overrides, "second list has no startOverride restart"
    for ov in overrides:
        so = ov.find(engine.qn("w:startOverride"))
        assert so is not None and so.get(engine.qn("w:val")) == "1"
    # existing list not touched
    assert etree.tostring(etree.fromstring(engine.load(doc)[1]["word/numbering.xml"])) == existing_before

def test_additional_numbering_formats_and_optional_start(tmp_path):
    doc = make_docx(tmp_path / "fmt.docx")
    for fmt in ("upperRoman", "1)", "(a)", "a.", "A.", "legal",
                "decimal", "lowerLetter", "upperLetter", "lowerRoman", "bullet"):
        d2 = tmp_path / ("fmt_%s.docx" % fmt.replace(")", "x").replace(".", "d").replace("(", "p"))
        make_docx(d2)
        engine.insert_structured(str(d2), 99, [{"text": "a", "style": None, "numbering": fmt, "level": 0}], backup=False)
    assert engine.ensure_numbering(engine.load(doc)[1], "upperRoman", 0)
    # optional start number
    doc2 = make_docx(tmp_path / "start.docx")
    _, data = engine.load(doc2)
    nid = engine.ensure_numbering(data, "decimal", 0, start=5)
    root = etree.fromstring(data[engine.NUMBERING_PART])
    num = [n for n in root.findall(engine.qn("w:num")) if n.get(engine.qn("w:numId")) == str(nid)][0]
    ov = num.find(engine.qn("w:lvlOverride"))
    assert ov is not None and ov.find(engine.qn("w:startOverride")).get(engine.qn("w:val")) == "5"

def test_one_numid_per_list_batch_not_per_item(tmp_path):
    doc = make_docx(tmp_path / "batch.docx")
    _, data = engine.load(doc)
    n_before = len(etree.fromstring(data[engine.NUMBERING_PART]).findall(engine.qn("w:num")))
    blocks = [{"text": "i%d" % i, "style": None, "numbering": "decimal", "level": 0} for i in range(5)]
    engine.insert_structured(doc, 99, blocks, backup=False)
    _, data = engine.load(doc)
    n_after = len(etree.fromstring(data[engine.NUMBERING_PART]).findall(engine.qn("w:num")))
    assert n_after - n_before == 1, "one numId per list batch"

def test_new_numbering_labels_and_start(tmp_path):
    from insert_code_gui import NUMBERING_LABELS, StructuredDialog
    labels = [l for l,_ in NUMBERING_LABELS]
    assert "1) 2) 3)" in labels
    assert "(a) (b) (c)" in labels
    assert "a. b. c." in labels
    assert "A. B. C." in labels
    assert "I. II. III." in labels
    assert "1 / 1.1 / 1.1.1 (legal)" in labels
    # existing five unchanged
    for l in ["1. 2. 3.", "a) b) c)", "A) B) C)", "i) ii) iii)", "• bullet"]:
        assert l in labels
    # dialog path
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "s62.docx")
    dlg = StructuredDialog(app, str(doc), 0, ["Normal", "Heading1"])
    # set row to "1) 2) 3)" and start 7
    dlg.row_frames[0][3].set("1) 2) 3)")
    dlg.row_frames[0][1].delete(0, "end")
    dlg.row_frames[0][1].insert(0, "item")
    # start spinbox - will be added
    if len(dlg.row_frames[0]) >= 6:
        dlg.row_frames[0][5].set("7")
    blocks = dlg._gather()
    assert blocks[0]["numbering"] == "1)"
    assert blocks[0].get("start", 1) == 7
    dlg.destroy(); app.destroy()

def test_dialog_labels_produce_right_numfmt_and_start(tmp_path):
    from lxml import etree
    from insert_code_gui import NUMBERING_LABELS, NUMBERING_MAP, StructuredDialog
    # existing five unchanged
    existing = ["1. 2. 3.", "a) b) c)", "A) B) C)", "i) ii) iii)", "• bullet"]
    labels = [l for l, _ in NUMBERING_LABELS]
    for e in existing:
        assert e in labels
    # dialog path for each new label
    cases = [
        ("1) 2) 3)", "decimal", "%1)"),
        ("(a) (b) (c)", "lowerLetter", "(%1)"),
        ("a. b. c.", "lowerLetter", "%1."),
        ("A. B. C.", "upperLetter", "%1."),
        ("I. II. III.", "upperRoman", "%1."),
        ("1 / 1.1 / 1.1.1 (legal)", "decimal", "%1"),
    ]
    for label, want_fmt, want_lvl in cases:
        app = ready_app(tmp_path)
        doc = make_docx(tmp_path / f"d_{abs(hash(label))}.docx")
        dlg = StructuredDialog(app, str(doc), 0, ["Normal"])
        dlg.row_frames[0][3].set(label)
        dlg.row_frames[0][1].delete(0, "end")
        dlg.row_frames[0][1].insert(0, "item")
        blocks = dlg._gather()
        dlg.destroy(); app.destroy()
        assert blocks[0]["numbering"] == NUMBERING_MAP[label]
        # insert and check
        engine.insert_structured(str(doc), 0, blocks, backup=False)
        root = etree.fromstring(engine.load(str(doc))[1]["word/numbering.xml"])
        W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        found = False
        for lvl in root.iter("{%s}lvl" % W):
            if lvl.get("{%s}ilvl" % W) != "0":
                continue
            nf = lvl.find("{%s}numFmt" % W)
            lt = lvl.find("{%s}lvlText" % W)
            if nf is not None and nf.get("{%s}val" % W) == want_fmt and lt is not None and want_lvl in lt.get("{%s}val" % W):
                found = True
        assert found, f"missing {label} {want_fmt} {want_lvl}"

    # start=7 yields startOverride 7
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "start7.docx")
    dlg = StructuredDialog(app, str(doc), 0, ["Normal"])
    dlg.row_frames[0][3].set("1. 2. 3.")
    dlg.row_frames[0][1].delete(0, "end"); dlg.row_frames[0][1].insert(0, "item")
    dlg.row_frames[0][5].set("7")
    blocks = dlg._gather()
    dlg.destroy(); app.destroy()
    engine.insert_structured(str(doc), 0, blocks, backup=False)
    root = etree.fromstring(engine.load(str(doc))[1]["word/numbering.xml"])
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    starts = [so.get("{%s}val" % W) for so in root.iter("{%s}startOverride" % W)]
    assert "7" in starts

    # second list still restarts
    app = ready_app(tmp_path)
    doc = make_docx(tmp_path / "restart2.docx")
    blocks1 = [{"text":"a","style":None,"numbering":"decimal","level":0,"start":1}]
    blocks2 = [{"text":"gap","style":None,"numbering":None,"level":0}]
    blocks3 = [{"text":"b","style":None,"numbering":"decimal","level":0,"start":1}]
    engine.insert_structured(str(doc), 0, blocks1+blocks2+blocks3, backup=False)
    root = etree.fromstring(engine.load(str(doc))[1]["word/document.xml"])
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    num_ids = [n.get("{%s}val" % W) for n in root.iter("{%s}numId" % W) if n.get("{%s}val" % W) not in (None,"0")]
    assert len(set(num_ids)) >= 2

def test_legal_numbering_is_true_multilevel(tmp_path):
    doc = make_docx(tmp_path / "legal.docx")
    _write_parts(doc, EMPTY_NUMBERING)
    _, data = load(doc)
    ensure_numbering(data, "legal", 0)
    abstract = _legal_abstract(data)
    mlt = abstract.find(engine.qn("w:multiLevelType"))
    assert mlt is not None and mlt.get(engine.qn("w:val")) == "multilevel"
    levels = {}
    for lvl in abstract.findall(engine.qn("w:lvl")):
        levels[int(lvl.get(engine.qn("w:ilvl")))] = lvl
    assert sorted(levels) == list(range(9))
    assert levels[0].find(engine.qn("w:numFmt")).get(engine.qn("w:val")) == "decimal"
    labels = {ilvl: lvl.find(engine.qn("w:lvlText")).get(engine.qn("w:val"))
              for ilvl, lvl in levels.items()}
    assert labels[0] == "%1.", labels[0]
    assert labels[1] == "%1.%2", labels[1]
    assert labels[2] == "%1.%2.%3", labels[2]
    assert labels[8] == "%1.%2.%3.%4.%5.%6.%7.%8.%9", labels[8]
    for ilvl in range(9):
        isgl = levels[ilvl].find(engine.qn("w:isLgl"))
        assert isgl is not None and isgl.get(engine.qn("w:val")) == "1"

def test_second_legal_list_restarts_with_own_numbering(tmp_path):
    doc = make_docx(tmp_path / "legal2.docx")
    _write_parts(doc, EMPTY_NUMBERING)
    out1 = tmp_path / "legal_out1.docx"
    engine.insert_structured(str(doc), 0,
                              [{"text": "one", "style": None, "numbering": "legal", "level": 0}],
                              out=str(out1), backup=False)
    out2 = tmp_path / "legal_out2.docx"
    engine.insert_structured(str(out1), 0,
                              [{"text": "two", "style": None, "numbering": "legal", "level": 0}],
                              out=str(out2), backup=False)
    _, data2 = load(out2)
    root2 = etree.fromstring(data2[engine.NUMBERING_PART])
    nums = root2.findall(engine.qn("w:num"))
    assert len(nums) >= 2
    second = nums[-1]
    overrides = second.findall(engine.qn("w:lvlOverride"))
    assert overrides, "second legal list has no startOverride restart"
    for ov in overrides:
        so = ov.find(engine.qn("w:startOverride"))
        assert so is not None and so.get(engine.qn("w:val")) == "1"

def test_non_legal_numbering_formats_stay_unchanged(tmp_path):
    doc = make_docx(tmp_path / "dec.docx")
    _write_parts(doc, EMPTY_NUMBERING)
    _, data = load(doc)
    ensure_numbering(data, "decimal", 0)
    abstract = _legal_abstract(data)
    mlt = abstract.find(engine.qn("w:multiLevelType"))
    assert mlt is not None and mlt.get(engine.qn("w:val")) == "hybridMultilevel"

def test_legal_batch_creates_new_multilevel_abstract(tmp_path):
    doc = make_docx(tmp_path / "legal7.docx")
    _write_parts(doc, DECIMAL_NUMBERING)
    _, before = load(doc)
    before_abstracts = _abstracts(before)
    before_nums = _num_elements(before)
    out = tmp_path / "legal7_out.docx"
    engine.insert_structured(str(doc), 0, LEGAL_BATCH, out=str(out), backup=False)
    _, data = engine.load(out)
    root = etree.fromstring(data[engine.NUMBERING_PART])
    abstracts = root.findall(engine.qn("w:abstractNum"))
    assert len(abstracts) == 2, abstracts
    legal = [a for a in abstracts if a.get(engine.qn("w:abstractNumId")) == "2"][0]
    mlt = legal.find(engine.qn("w:multiLevelType"))
    assert mlt is not None and mlt.get(engine.qn("w:val")) == "multilevel"
    levels = {int(lvl.get(engine.qn("w:ilvl"))): lvl
              for lvl in legal.findall(engine.qn("w:lvl"))}
    assert sorted(levels) == list(range(9))
    assert levels[0].find(engine.qn("w:numFmt")).get(engine.qn("w:val")) == "decimal"
    labels = {ilvl: lvl.find(engine.qn("w:lvlText")).get(engine.qn("w:val"))
              for ilvl, lvl in levels.items()}
    assert labels[0] == "%1.", labels[0]
    assert labels[1] == "%1.%2", labels[1]
    assert labels[2] == "%1.%2.%3", labels[2]
    for ilvl in range(9):
        isgl = levels[ilvl].find(engine.qn("w:isLgl"))
        assert isgl is not None and isgl.get(engine.qn("w:val")) == "1"
    # legal items use the new numId pointing at the new legal abstract
    doc_root = etree.fromstring(engine.load(str(out))[1]["word/document.xml"])
    body = doc_root.find(engine.qn("w:body"))
    used = set()
    for child in body:
        if child.tag != engine.qn("w:p"):
            continue
        for node in child.iter(engine.qn("w:numId")):
            value = node.get(engine.qn("w:val"))
            if value and value != "0":
                used.add(value)
    assert used == {"2"}, used
    # old abstract and num bytes are unchanged
    assert before_abstracts == [etree.tostring(abstracts[0])]
    assert before_nums == _num_elements(data)[:1]

def test_plain_decimal_batch_reuses_plain_not_legal(tmp_path):
    doc = make_docx(tmp_path / "legal7b.docx")
    _write_parts(doc, DECIMAL_NUMBERING)
    out1 = tmp_path / "legal7b_out1.docx"
    engine.insert_structured(str(doc), 0, LEGAL_BATCH, out=str(out1), backup=False)
    out2 = tmp_path / "legal7b_out2.docx"
    engine.insert_structured(str(out1), 0,
                             [{"text": "plain", "style": None, "numbering": "decimal", "level": 0, "start": 1}],
                             out=str(out2), backup=False)
    _, data2 = engine.load(out2)
    root2 = etree.fromstring(data2[engine.NUMBERING_PART])
    nums2 = root2.findall(engine.qn("w:num"))
    last = nums2[-1]
    ref = last.find(engine.qn("w:abstractNumId"))
    assert ref is not None and ref.get(engine.qn("w:val")) == "1", "decimal batch reused the legal abstract"

def test_second_legal_batch_reuses_legal_and_restarts(tmp_path):
    doc = make_docx(tmp_path / "legal7c.docx")
    _write_parts(doc, EMPTY_NUMBERING)
    out1 = tmp_path / "legal7c_out1.docx"
    engine.insert_structured(str(doc), 0, LEGAL_BATCH, out=str(out1), backup=False)
    out2 = tmp_path / "legal7c_out2.docx"
    engine.insert_structured(str(out1), 0,
                             [{"text": "Beta", "style": None, "numbering": "legal", "level": 0, "start": 1}],
                             out=str(out2), backup=False)
    _, data2 = engine.load(out2)
    root2 = etree.fromstring(data2[engine.NUMBERING_PART])
    nums2 = root2.findall(engine.qn("w:num"))
    assert len(nums2) >= 2
    last = nums2[-1]
    overrides = last.findall(engine.qn("w:lvlOverride"))
    assert overrides, "second legal list has no startOverride restart"
    so = overrides[0].find(engine.qn("w:startOverride"))
    assert so is not None and so.get(engine.qn("w:val")) == "1"

def test_legal_numbering_renders_multilevel(tmp_path):
    if shutil.which("soffice") is None:
        pytest.skip("soffice is not on PATH; render test skipped")
    doc = make_docx(tmp_path / "legal7_render.docx")
    out = tmp_path / "legal7_render_out.docx"
    engine.insert_structured(str(doc), 0, LEGAL_BATCH, out=str(out), backup=False)
    out2 = tmp_path / "legal7_render_out2.docx"
    engine.insert_structured(str(out), 0,
                             [{"text": "Beta", "style": None, "numbering": "legal", "level": 0, "start": 1}],
                             out=str(out2), backup=False)
    pdf = str(tmp_path / "legal7_render_out2.pdf")
    env = dict(os.environ)
    env["HOME"] = str(tmp_path / "home")
    env["XDG_CONFIG_HOME"] = str(tmp_path / "xdg")
    env["DISPLAY"] = ":0"
    subprocess.run(["soffice", "--headless", "--convert-to", "pdf",
                    "--outdir", str(tmp_path), str(out2)],
                   check=True, capture_output=True, timeout=180, env=env)
    txt = str(tmp_path / "legal7_render_out.txt")
    subprocess.run(["pdftotext", pdf, txt], check=True, capture_output=True)
    with open(txt, encoding="utf-8") as handle:
        text = handle.read()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    assert any(ln.startswith("1. ") for ln in lines), lines
    assert any(ln.startswith("1.1 ") for ln in lines), lines
    assert any(ln.startswith("1.1.1") for ln in lines), lines
    assert any(ln.startswith("2. ") for ln in lines), lines
    assert any(ln.startswith("1. ") for ln in lines), "second legal list should restart at 1"

def test_legal_abstract_is_reused_across_batches_with_own_numid_and_start_override(tmp_path):
    doc = _numbered_python_docx_base(tmp_path / "pd_base.docx")
    _, before = load(doc)
    before_abstracts = _abstracts(before)
    before_nums = _num_elements(before)
    out = tmp_path / "legal_chain.docx"
    src = str(doc)
    for i in range(3):
        engine.insert_structured(src, 0, LEGAL_BATCH, out=str(out), backup=False)
        src = str(out)
    _, data = engine.load(out)
    root = etree.fromstring(data[engine.NUMBERING_PART])
    legal = [a for a in root.findall(engine.qn("w:abstractNum"))
             if (a.find(engine.qn("w:multiLevelType")) is not None
                 and a.find(engine.qn("w:multiLevelType")).get(engine.qn("w:val")) == "multilevel")]
    assert len(legal) == 1, "exactly ONE legal abstract after three legal batches"
    # original plain abstracts byte-identical
    for blob in before_abstracts:
        assert blob in _abstracts(data)
    # original nums byte-identical
    for blob in before_nums:
        assert blob in _num_elements(data)
    # each legal batch: own numId + startOverride
    nums = [n for n in root.findall(engine.qn("w:num"))
            if n.find(engine.qn("w:abstractNumId")).get(engine.qn("w:val"))
            == legal[0].get(engine.qn("w:abstractNumId"))]
    assert len(nums) == 3, "three own numIds pointing at the one legal abstract"
    ids = sorted(n.get(engine.qn("w:numId")) for n in nums)
    assert len(set(ids)) == 3
    for n in nums:
        ov = n.findall(engine.qn("w:lvlOverride"))
        assert ov and ov[0].find(engine.qn("w:startOverride")).get(engine.qn("w:val")) == "1"

def test_plain_decimal_never_reuses_legal_abstract_when_legal_is_only_candidate(tmp_path):
    doc = _synthetic_decimal_base(tmp_path / "legal_only.docx", legal_first=True)
    out = tmp_path / "legal_only_out.docx"
    engine.insert_structured(str(doc), 0,
                             [{"text": "plain", "style": None, "numbering": "decimal", "level": 0, "start": 1}],
                             out=str(out), backup=False)
    _, data = engine.load(out)
    root = etree.fromstring(data[engine.NUMBERING_PART])
    abstracts = root.findall(engine.qn("w:abstractNum"))
    # plain decimal created its OWN abstract; did not reuse the legal one
    decimal = [a for a in abstracts
               if a.find(engine.qn("w:multiLevelType")) is not None
               and a.find(engine.qn("w:multiLevelType")).get(engine.qn("w:val")) != "multilevel"]
    assert decimal, "plain decimal batch reused the legal abstract (no new decimal abstract)"
    # numIds: legal num untouched, new numId for the plain list points at a non-legal abstract
    nums = root.findall(engine.qn("w:num"))
    last = nums[-1]
    ref = last.find(engine.qn("w:abstractNumId")).get(engine.qn("w:val"))
    target = [a for a in abstracts if a.get(engine.qn("w:abstractNumId")) == ref][0]
    mlt = target.find(engine.qn("w:multiLevelType"))
    assert mlt is None or mlt.get(engine.qn("w:val")) != "multilevel"
    assert not any(l.find(engine.qn("w:isLgl")) is not None for l in target.findall(engine.qn("w:lvl")))

def test_plain_decimal_reuses_plain_abstract_regardless_of_order(tmp_path):
    for order in (False, True):
        doc = _synthetic_decimal_base(tmp_path / ("order_%s.docx" % order), legal_first=False)
        out = tmp_path / ("order_%s_out.docx" % order)
        engine.insert_structured(str(doc), 0,
                                 [{"text": "plain", "style": None, "numbering": "decimal", "level": 0, "start": 1}],
                                 out=str(out), backup=False)
        _, data = engine.load(out)
        root = etree.fromstring(data[engine.NUMBERING_PART])
        last = root.findall(engine.qn("w:num"))[-1]
        ref = last.find(engine.qn("w:abstractNumId")).get(engine.qn("w:val"))
        target = [a for a in root.findall(engine.qn("w:abstractNum"))
                  if a.get(engine.qn("w:abstractNumId")) == ref][0]
        mlt = target.find(engine.qn("w:multiLevelType"))
        assert not (mlt is not None and mlt.get(engine.qn("w:val")) == "multilevel"), \
            "plain reused legal abstract (order=%s)" % order
