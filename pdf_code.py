"""PDF code extraction (PyMuPDF imported lazily). Read-only: this module never writes PDFs.

How a code line is recognised (tuned on Word exports where the code font is an
embedded subset with no usable name, e.g. ``___WRD_EMBED_SUB_47``):

* fixed pitch is judged by glyph advance (about 0.6 em per character, tolerance
  0.025), with well-known font names as a bonus, never by name alone;
* a line is code when at least 90 % of its characters are fixed pitch and it is set
  smaller than the body text (body = most common size by character count). When the
  document sets code at body size, two or more consecutive fixed-pitch lines that
  look like code are accepted instead;
* running headers and footers (same text, same height, 3+ pages), bare page numbers,
  small non-monospace text in the bottom margin (footnotes) and superscripts are
  dropped before anything is grouped;
* a block continues across a page break only when it ends the content of page N and
  starts the content of page N+1 (nothing but noise in between);
* lines the page wrapped (restart at the block's left edge, no statement keyword,
  previous line stopped where the next word would not fit) are joined back;
* indentation is rebuilt from the x offset of each line plus literal leading spaces,
  using one left edge per merged block.
"""
import ast
import re
from collections import Counter

try:
    from pygments.lexers import get_lexer_by_name, guess_lexer
except Exception:  # pragma: no cover
    guess_lexer = None
    get_lexer_by_name = None

SHELL_PREFIXES = ("pip", "pip3", "python", "python3", "py", "cd", "git", "npm", "npx", "sudo", "apt",
                  "apt-get", "brew", "conda", "mkdir", "ls", "curl", "chmod", "export", "echo")
FIXED_PITCH_RATIO = 0.6
FIXED_PITCH_TOL = 0.025
CODE_LINE_MIN_FIXED = 0.90
SMALL_FOOTNOTE_RATIO = 0.75
COLUMN_GUTTER = 12.0              # points of empty space that make a gutter between two text columns
BOTTOM_FRACTION = 0.12
RUNNING_HEADER_PAGES = 3
SMALLER_BY = 0.5          # pt below the body size that marks "set smaller than the body"
BLANK_GAP = 1.9           # a gap above this many line pitches inside a block is kept as one blank line
GAP_FACTOR = 6.0          # blank lines inside a listing are paragraph gaps; only a very large gap ends a block
MONO_NAMES = ("mono", "courier", "consolas", "menlo", "monaco", "lucida console", "cascadia", "fira code",
              "jetbrains")
STATEMENT_STARTS = ("import ", "from ", "def ", "class ", "@", "#", "if ", "for ", "while ", "return",
                    "try", "except", "else", "elif", "with ", "print(")
LANGUAGES = ("python", "javascript", "java", "c", "cpp", "sql", "bash", "html", "css", "json", "xml")
PYTHON_HINT = re.compile(r"^\s*(def |class |import |from \w+ import |@\w+|elif |except\b|print\(|self\.)|\bself\b|:\s*$",
                         re.M)


def _fitz():
    try:
        import pymupdf as fitz            # current name of PyMuPDF
    except ImportError:
        try:
            import fitz                   # older releases only know the old name
        except ImportError as exc:
            raise RuntimeError("PyMuPDF is not installed; run `pip install PyMuPDF` to import code from PDF.") from exc
    return fitz


# ------------------------------------------------------------------ line model

def _advance(span):
    text = span.get("text", "")
    size = span.get("size", 0) or 0
    bbox = span.get("bbox", (0, 0, 0, 0))
    width = bbox[2] - bbox[0]
    if not text or size <= 0 or width <= 0:
        return None
    return width / len(text) / size


def _span_mono(span):
    adv = _advance(span)
    # The glyph advance decides. A font name that sounds fixed-pitch is a bonus elsewhere (it can make a
    # family trusted) but never makes a proportionally spaced span fixed-pitch on its own.
    return adv is not None and abs(adv - FIXED_PITCH_RATIO) <= FIXED_PITCH_TOL


def _fixed_ratio(spans):
    total = fixed = 0
    for span in spans:
        text = span.get("text", "")
        if not text.strip():
            continue
        total += len(text)
        if _span_mono(span):
            fixed += len(text)
    return fixed / total if total else 0.0


def _family(font):
    """Font name without the weight/style suffix: NotoSans-Italic and NotoSans-Regular are one family."""
    return re.split(r"[-,]", font or "", maxsplit=1)[0].lower()


# Code set in a proportional font (Google Docs and many Word documents never use a fixed-pitch font).
# There the glyph widths say nothing, so the evidence is what the DOCX detector uses: statement-shaped
# text against sentence-shaped text, plus relative signals (a family other than the body's, smaller than
# the body, indented from the text margin, syntax colours).
PROP_WEIGHTS = {"content": 0.55, "family": 0.20, "smaller": 0.12, "indent": 0.10, "colours": 0.08, "spaces": 0.15}
PROP_THRESHOLD = 0.35


def _body_family_and_margin(all_lines, body):
    fonts, margins = Counter(), Counter()
    for lines in all_lines:
        for ln in lines:
            if ln["fixed"] < CODE_LINE_MIN_FIXED and abs(ln["size"] - body) < 0.5:
                fonts[ln["font"]] += len(ln["text"])
    family = fonts.most_common(1)[0][0] if fonts else ""
    for lines in all_lines:
        for ln in lines:
            if ln["font"] == family and abs(ln["size"] - body) < 0.5:
                margins[round(ln["x0"])] += 1
    return family, (margins.most_common(1)[0][0] if margins else 0)


def _prop_score(ln, body, family, margin):
    from insert_highlighted_code import _content_score, _sentence_like
    text = ln["text"].strip()
    if ln["fixed"] >= CODE_LINE_MIN_FIXED or (
            not any(ch.isalnum() for ch in text) and not re.fullmatch(r"[\]\)\}]+[;,]?", text)):
        return 0.0                       # empty, or only a bullet / rule / symbol (a lone `)` closes code)
    content = _content_score(text)
    score = PROP_WEIGHTS["content"] * content
    if family and ln["font"] != family:
        score += PROP_WEIGHTS["family"]
    if ln["size"] <= body - 0.5:
        score += PROP_WEIGHTS["smaller"]
    if ln["x0"] - margin >= 0.5 * ln["size"]:
        score += PROP_WEIGHTS["indent"]
    if len(ln["colors"] - {0}) >= 2:
        score += PROP_WEIGHTS["colours"]
    if len(ln["text"]) - len(ln["text"].lstrip(" \t")) >= 2:
        score += PROP_WEIGHTS["spaces"]  # typed indentation: prose never starts with spaces
    ln["_sentence"] = _sentence_like(text)
    ln["_family"] = family
    return score


def _mark_proportional(lines, body, family, margin):
    """Flag proportional-font code lines; neighbours of a flagged line that share its look count too."""
    for ln in lines:
        ln["prop_score"] = _prop_score(ln, body, family, margin)
        ln["prop"] = ln["prop_score"] >= PROP_THRESHOLD
    def same_look(a, b):
        return a["font"] == b["font"] and abs(a["size"] - b["size"]) < 0.3

    for _ in range(6):                   # a few passes let a run of weak lines fill in from its strong ends
        changed = False
        for i, ln in enumerate(lines):
            if ln["prop"] or ln["fixed"] >= CODE_LINE_MIN_FIXED or ln.get("_sentence", True):
                continue
            before = [o for o in lines[max(0, i - 2):i] if o["prop"] and same_look(o, ln)]
            after = [o for o in lines[i + 1:i + 3] if o["prop"] and same_look(o, ln)]
            spaced = len(ln["text"]) - len(ln["text"].lstrip(" \t")) >= 2
            if (before and after) or (spaced and (before or after)):
                ln["prop"] = True
                changed = True
        if not changed:
            break


def _page_lines(page):
    out = []
    for block in page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            spans = [s for s in line.get("spans", []) if s.get("text", "").strip()]
            if not spans:
                continue
            text = "".join(s["text"] for s in line["spans"])
            bbox = line["bbox"]
            sizes = [s["size"] for s in spans]
            fonts = Counter()
            for sp in spans:
                fonts[_family(sp.get("font", ""))] += len(sp["text"])
            out.append({"text": text, "spans": spans, "x0": bbox[0], "y0": bbox[1], "x1": bbox[2], "y1": bbox[3],
                        "font": fonts.most_common(1)[0][0], "colors": {sp.get("color", 0) for sp in spans},
                        "size": max(sizes), "fixed": _fixed_ratio(spans),
                        "adv": next((a for a in (_advance(s) for s in spans if _span_mono(s)) if a), None)})
    out.sort(key=lambda r: (round(r["y0"]), r["x0"]))
    return out


def _split_columns(lines, page_w):
    """Two-column pages: return the lines in reading order (left column, then right) with a "col"
    number on each. Lines wider than 60% of the page (titles) are ignored when looking for the gutter."""
    for ln in lines:
        ln["col"] = 0
    narrow = [ln for ln in lines if ln["x1"] - ln["x0"] < 0.6 * page_w]
    if len(narrow) < 6:
        return lines
    spans = sorted((ln["x0"], ln["x1"]) for ln in narrow)
    reach = spans[0][1]
    gutter = None
    for x0, x1 in spans[1:]:
        if x0 - reach >= COLUMN_GUTTER and 0.3 * page_w <= (reach + x0) / 2 <= 0.7 * page_w:
            gutter = (reach + x0) / 2
            break
        reach = max(reach, x1)
    if gutter is None:
        return lines
    left = [ln for ln in narrow if ln["x1"] <= gutter]
    right = [ln for ln in narrow if ln["x0"] >= gutter]
    if len(left) < 3 or len(right) < 3:
        return lines
    for ln in lines:
        ln["col"] = 1 if ln["x0"] >= gutter else 0
    return sorted(lines, key=lambda r: (r["col"], round(r["y0"]), r["x0"]))


def _discount_unreliable_pitch(all_lines):
    """A glyph width of ~0.6 em can happen by chance ("Komponen" in a proportional table). A font family
    only counts as fixed-pitch when its name says so or most of its lines (8+ characters) measure fixed."""
    total, fixed = Counter(), Counter()
    for lines in all_lines:
        for ln in lines:
            if len(ln["text"].strip()) >= 8:
                total[ln["font"]] += 1
                fixed[ln["font"]] += ln["fixed"] >= CODE_LINE_MIN_FIXED
    reliable = {font for font in total if fixed[font] >= 0.8 * total[font]}
    for lines in all_lines:
        for ln in lines:
            if ln["font"] not in reliable and not any(k in ln["font"] for k in MONO_NAMES):
                ln["fixed"] = 0.0


def _body_size(all_lines):
    counts = Counter()
    mono = Counter()
    for lines in all_lines:
        for ln in lines:
            for s in ln["spans"]:
                (mono if _span_mono(s) else counts)[round(s["size"], 1)] += len(s["text"])
    pool = counts or mono
    return pool.most_common(1)[0][0] if pool else 11.0


def _running(all_lines, heights):
    """Same text at the same height on 3+ pages, but only inside the top or bottom margin."""
    seen = {}
    for pno, lines in enumerate(all_lines):
        h = heights[pno]
        for ln in lines:
            if not (ln["y0"] < BOTTOM_FRACTION * h or ln["y0"] > (1 - BOTTOM_FRACTION) * h):
                continue
            key = (ln["text"].strip(), round(ln["y0"] / 4))
            seen.setdefault(key, set()).add(pno)
    return {k for k, v in seen.items() if len(v) >= RUNNING_HEADER_PAGES}


def _is_page_number(line, page_h, pno):
    """A bare page number in page-furniture position; a numeric line in code is kept."""
    s = line["text"].strip()
    if not s.isdigit():
        return False
    if line.get("fixed", 0.0) >= CODE_LINE_MIN_FIXED:
        return False  # fixed-pitch numeric line could be code
    margin = BOTTOM_FRACTION * page_h
    y0 = line.get("y0", 0.0); y1 = line.get("y1", 0.0)
    in_margin = y0 > page_h - margin or y1 < margin
    if not in_margin:
        return False
    return True  # bare numeric line in page margin


def _is_superscript(line):
    return all(s.get("flags", 0) & 1 for s in line["spans"])


# ------------------------------------------------------------------ blocks

def _looks_like_code(lines):
    text = "\n".join(ln["text"] for ln in lines)
    if PYTHON_HINT.search(text):
        return True
    try:
        ast.parse(text.strip())
        return len(text.strip().splitlines()) > 1 or bool(re.search(r"[=()\[\]{}:#]", text))
    except SyntaxError:
        pass
    return bool(re.search(r"[=;{}()]|^\s*(//|#|/\*)", text, re.M))


def ln_strong(ln):
    """One lone line is code only when it is strongly statement-shaped AND looks set apart."""
    text = ln["text"]
    apart = ln.get("font") != ln.get("_family") or text.startswith("  ")
    return ln.get("prop_score", 0) >= 0.6 and apart


def _candidate_runs(lines, body):
    """Split one page's lines into runs of consecutive code lines."""
    flags = []
    for ln in lines:
        fixed = ln["fixed"] >= CODE_LINE_MIN_FIXED
        if fixed:
            flags.append("small" if ln["size"] < body - SMALLER_BY else "body")
        else:
            flags.append("prop" if ln.get("prop") else None)
    runs = []
    i = 0
    while i < len(lines):
        if flags[i] is None:
            i += 1
            continue
        j = i
        while j < len(lines) and flags[j] is not None:
            # a big vertical gap between two code lines ends the block
            if j > i:
                pitch = max(lines[j]["size"], 1.0) * 1.35
                if lines[j]["y0"] - lines[j - 1]["y1"] > GAP_FACTOR * pitch:
                    break
                if lines[j].get("col", 0) != lines[j - 1].get("col", 0):
                    break
            j += 1
        run = lines[i:j]
        kinds = set(flags[i:j])
        if "small" in kinds:
            accepted = True
        elif "prop" in kinds:
            accepted = len(run) >= 2 or ln_strong(run[0])
        else:  # code set at body size: two or more consecutive fixed-pitch lines that look like code
            accepted = len(run) >= 2 and _looks_like_code(run)
        if accepted:
            runs.append({"rows": run, "first": i == 0, "last": j - 1 == len(lines) - 1})
        i = j
    return runs


def _chunks(path_pages, kept_out=None):
    all_lines = [_page_lines(p) for p in path_pages]
    _discount_unreliable_pitch(all_lines)
    body = _body_size(all_lines)
    family, margin = _body_family_and_margin(all_lines, body)
    document_edge = max((ln["x1"] for lines in all_lines for ln in lines
                         if ln["fixed"] < CODE_LINE_MIN_FIXED and ln["font"] == family
                         and abs(ln["size"] - body) < 0.5), default=float("inf"))
    running = _running(all_lines, [(p.rect.height or 1.0) for p in path_pages])
    chunks = []
    for pno, lines in enumerate(all_lines):
        if not lines:
            continue
        lines = _split_columns(lines, path_pages[pno].rect.width or 1.0)
        _mark_proportional(lines, body, family, margin)
        edges = {}      # right text edge per column: prose reaches it, so a code line that stops short
        for col in {ln.get("col", 0) for ln in lines}:   # of it and continues at the left was wrapped by the page
            is_code = lambda ln: ln["fixed"] >= CODE_LINE_MIN_FIXED or ln["prop"]
            prose = [ln["x1"] for ln in lines if ln.get("col", 0) == col and not is_code(ln)]
            code = [ln["x1"] for ln in lines if ln.get("col", 0) == col and is_code(ln)]
            # no prose to measure against, or code runs past the prose: nothing was wrapped
            edge = max(prose) if prose else document_edge        # a page of pure code uses the document's text edge
            edges[col] = edge if edge >= max(code or [0]) - 4 else float("inf")
        page_h = path_pages[pno].rect.height or 1.0
        kept = []
        for ln in lines:
            stripped = ln["text"].strip()
            if (stripped, round(ln["y0"] / 4)) in running or _is_page_number(ln, page_h, pno) or _is_superscript(ln):
                continue
            if ln["fixed"] < CODE_LINE_MIN_FIXED and ln["size"] < SMALL_FOOTNOTE_RATIO * body \
                    and ln["y0"] > (1 - BOTTOM_FRACTION) * page_h:
                continue                                  # footnote in the bottom margin
            kept.append(dict(ln, edge=edges[ln.get("col", 0)], page=pno))
        if kept_out is not None:
            kept_out.append(kept)
        for run in _candidate_runs(kept, body):
            chunks.append({"page": pno, "rows": run["rows"], "first": run["first"], "last": run["last"]})
    return chunks


def _merge_pages(chunks):
    blocks = []
    for c in chunks:
        prev = blocks[-1] if blocks else None
        if prev and c["page"] == prev["page_end"] + 1 and c["first"] and prev["last"]:
            prev["rows"] += c["rows"]
            prev["page_end"] = c["page"]
            prev["last"] = c["last"]
        else:
            blocks.append({"page_start": c["page"], "page_end": c["page"], "rows": list(c["rows"]),
                           "last": c["last"]})
    return blocks


_GUTTER = re.compile(r"^\s*(\d{1,4})(?:[.:|)]?)(\s+|$)(.*)$")


def _strip_line_numbers(rows):
    """Listings with a line-number gutter ("12  def f():"): when most lines start with a number that
    counts up, remove the numbers and the margin they leave."""
    matches = [_GUTTER.match(r["text"]) for r in rows]
    found = [int(m.group(1)) for m in matches if m]
    if len(rows) < 3 or len(found) < 0.7 * len(rows):
        return rows
    steps = [b - a for a, b in zip(found, found[1:])]
    # numbers count up; a small jump means a blank listing line had only its number (dropped as a page number)
    if not steps or any(d < 1 or d > 3 for d in steps) or sum(1 for d in steps if d == 1) < 0.5 * len(steps):
        return rows
    # the separator between number and code is a fixed margin; anything beyond it is code indentation
    margin = min((len(m.group(2)) for m in matches if m and m.group(3).strip()), default=1)
    base = min(r["x0"] for r in rows)
    out = []
    previous = None
    for r, m in zip(rows, matches):
        if m is None:
            out.append(dict(r, x0=base))
            continue
        number = int(m.group(1))
        if previous is not None:
            for _ in range(min(number - previous - 1, 2)):
                out.append(dict(r, x0=base, text=""))          # the blank lines whose numbers were dropped
        previous = number
        body = m.group(3)
        out.append(dict(r, x0=base, text=(" " * max(0, len(m.group(2)) - margin) + body) if body.strip() else ""))
    return out


def _render(rows):
    """Rebuild indentation and rejoin lines the page wrapped. Returns the code text."""
    rows = _strip_line_numbers(rows)
    base = min(r["x0"] for r in rows)
    lines = []
    for r in rows:
        raw = r["text"].rstrip()
        if r["adv"]:
            cw = r["adv"] * r["size"]
        elif r.get("prop"):
            cw = max((r["x1"] - r["x0"]) / max(len(r["text"]), 1), 1.0)      # average glyph width
        else:
            cw = FIXED_PITCH_RATIO * r["size"]
        pad = int(round((r["x0"] - base) / cw)) if cw else 0
        lead = len(raw) - len(raw.lstrip(" \t"))
        body = raw.lstrip(" \t")
        prev = lines[-1] if lines else None
        word = body.split()[0] if body.split() else ""
        pitch = r["size"] * 1.35
        blank_before = (prev is not None and r["page"] == prev["page"] and (r["y0"] - prev["y1"]) > BLANK_GAP * pitch)
        wrapped = (prev is not None and body and pad == 0 and lead == 0 and not blank_before
                   and (not prev["text"].rstrip().endswith((";", "{", "}", ":"))
                        or prev["text"].count('"') % 2 or prev["text"].count("'") % 2)   # a string cut mid-way
                   and prev["x1"] + (len(word) + 1) * cw > r["edge"] - 2
                   and not body.startswith(STATEMENT_STARTS))
        if wrapped:
            prev["text"] += " " + body.strip()
            prev["x1"] = r["x1"]
            prev["y1"] = r["y1"]
        else:
            if blank_before:
                lines.append({"text": "", "x1": 0, "y1": prev["y1"], "page": prev["page"]})
            lines.append({"text": " " * (pad + lead) + body, "x1": r["x1"], "y1": r["y1"], "page": r["page"]})
    return "\n".join(l["text"] for l in lines).strip("\n")


# Pygments' guess_lexer is unreliable on short snippets (a JavaScript function came back as "Tera Term
# macro"), so unmistakable markers decide first and Pygments is only a fallback.
LANGUAGE_MARKERS = (
    ("bash", re.compile(r"\A#!.*\b(ba)?sh\b")),
    ("c", re.compile(r"^\s*#include\s*[<\"]", re.M)),
    ("java", re.compile(r"\bpublic\s+(static\s+)?(class|void)\b|System\.out\.print")),
    ("sql", re.compile(r"^\s*(select\b.+\bfrom\b|insert\s+into\b|update\s+\w+\s+set\b|delete\s+from\b|create\s+table\b)",
                       re.I | re.M | re.S)),
    ("javascript", re.compile(r"\bfunction\s*\w*\s*\(|=>|\bconsole\.log\(|^\s*(const|let|var)\s+\w+\s*=", re.M)),
    ("json", re.compile(r"\A\s*[\[{]\s*\"[^\"]*\"\s*:")),
    ("html", re.compile(r"\A\s*<(!doctype|html|div|span|p|a|body|head|ul|table)\b", re.I)),
)


def _guess_language(text):
    stripped = text.strip()
    first_words = [ln.split()[0] for ln in stripped.splitlines() if ln.split()]
    if first_words and all(w in SHELL_PREFIXES or w.startswith(("./", "~/")) for w in first_words[:1]):
        return "bash"
    try:
        tree = ast.parse(stripped)
        # a bare name or number is not evidence of Python
        if all(isinstance(n, ast.Expr) and not any(isinstance(x, ast.Call) for x in ast.walk(n.value))
               for n in tree.body):
            for language, marker in LANGUAGE_MARKERS:
                if marker.search(stripped):
                    return language
            return "bash" if re.fullmatch(r"[\w.-]+", stripped) else "text"
        return "python"
    except SyntaxError:
        pass
    if PYTHON_HINT.search(stripped):
        return "python"
    for language, marker in LANGUAGE_MARKERS:
        if marker.search(stripped):
            return language
    if guess_lexer is not None:
        try:
            lexer = guess_lexer(stripped)
            names = {lexer.name.lower(), *[a.lower() for a in lexer.aliases]}
            for lang in LANGUAGES:
                if lang in names or (lang == "cpp" and "c++" in names):
                    return lang
        except Exception:
            pass
    return "text"


def _record(block, offset=0):
    """One extracted block as the public dict, or None when it holds no text."""
    text = _render(block["rows"])
    if not text.strip():
        return None
    language = _guess_language(text)
    parses = None
    if language == "python":
        try:
            ast.parse(text)
            parses = True
        except SyntaxError:
            parses = False
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    return {"text": text, "language": language, "page_start": block["page_start"] + offset,
            "page_end": block["page_end"] + offset, "first_line": first, "parses": parses}


def extract_pdf_code(path, page_range=None):
    """Return code blocks: [{text, language, page_start, page_end, first_line, parses}] (pages 0-based)."""
    fitz = _fitz()
    doc = fitz.open(path)
    try:
        pages = [doc[i] for i in range(len(doc))]
        offset = 0
        if page_range is not None:
            lo, hi = page_range
            offset = max(0, lo)
            pages = [p for i, p in enumerate(pages) if lo <= i <= hi]
        blocks = _merge_pages(_chunks(pages))
        return [r for r in (_record(b, offset) for b in blocks) if r]
    finally:
        doc.close()


def extract_pdf_items(path):
    """The whole PDF as an ordered list for a preview: prose paragraphs and code blocks together.

    Items: {"kind": "text"|"heading"|"code", "text", "page" (0-based), ...}; code items also carry
    language / page_start / page_end / first_line / parses / block (index into extract_pdf_code's list).
    Prose is grouped into paragraphs by vertical gaps; larger-than-body lines are headings."""
    fitz = _fitz()
    doc = fitz.open(path)
    try:
        pages = [doc[i] for i in range(len(doc))]
        kept_pages = []
        chunks = _chunks(pages, kept_pages)
        blocks = _merge_pages(chunks)
        records, owner = [], {}
        for b in blocks:
            rec = _record(b)
            if rec is None:
                continue
            rec["block"] = len(records)
            records.append(rec)
            for row in b["rows"]:
                owner[id(row)] = rec
        body = _body_size([[ln for kept in kept_pages for ln in kept]])
        items, shown, paragraph, last = [], set(), None, None

        def flush():
            nonlocal paragraph
            if paragraph:
                text = " ".join(paragraph["lines"]).strip()
                if text:
                    items.append({"kind": paragraph["kind"], "text": text, "page": paragraph["page"]})
            paragraph = None
        for kept in kept_pages:
            for ln in kept:
                rec = owner.get(id(ln))
                if rec is not None:
                    flush()
                    if rec["block"] not in shown:
                        shown.add(rec["block"])
                        items.append(dict(rec, kind="code", page=rec["page_start"]))
                    last = None
                    continue
                text = ln["text"].strip()
                if not text:
                    continue
                kind = "heading" if ln["size"] >= body + 1.0 else "text"
                new = (paragraph is None or paragraph["kind"] != kind or last is None
                       or ln["page"] != last["page"]
                       or ln["y0"] - last["y1"] > 0.45 * ln["size"] or ln.get("col", 0) != last.get("col", 0))
                if new:
                    flush()
                    paragraph = {"kind": kind, "lines": [], "page": ln["page"]}
                paragraph["lines"].append(text)
                last = ln
            flush()
            last = None
        flush()
        return items
    finally:
        doc.close()
