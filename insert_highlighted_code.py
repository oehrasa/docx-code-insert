#!/usr/bin/env python3
"""Insert a syntax-highlighted Python file into a .docx document.

This module is the engine shared by the command-line tool and the GUI.

CLI usage:
  python3 insert_highlighted_code.py --list report.docx
  python3 insert_highlighted_code.py report.docx snippet.py --after-index 12
  python3 insert_highlighted_code.py report.docx snippet.py --after-text "Introduction"
  python3 insert_highlighted_code.py report.docx snippet.py --after-index 12 --no-backup

Dependencies: pip install lxml pygments PyMuPDF
"""
import argparse
import copy
import datetime
import functools
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

from lxml import etree
from pygments import lex
from pygments.lexers import PythonLexer, get_lexer_by_name, guess_lexer
from pygments.token import Token

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
NUMBERING_PART = "word/numbering.xml"
STYLES_PART = "word/styles.xml"

# Numbering formats offered by the GUI, mapped to WordprocessingML numFmt values.
NUMBERING_FORMATS = {
    "decimal": "decimal",
    "lowerLetter": "lowerLetter",
    "upperLetter": "upperLetter",
    "lowerRoman": "lowerRoman",
    "upperRoman": "upperRoman",
    "bullet": "bullet",
    "1)": "decimal",
    "(a)": "lowerLetter",
    "a.": "lowerLetter",
    "A.": "upperLetter",
    "legal": "decimal",
}


def qn(tag):
    """Turn 'w:p' into '{http://...}p'."""
    prefix, local = tag.split(":")
    return "{%s}%s" % ({"w": W}[prefix], local)


# Color palettes. Keys are Pygments token types; values are hex RGB (no '#').
THEMES = {
    "Editor (Geany-like)": {
        Token.Keyword: "0000CC",
        Token.Keyword.Namespace: "800080",
        Token.Name.Function: "800000",
        Token.Name.Class: "800000",
        Token.Name.Decorator: "800080",
        Token.Name.Exception: "800000",
        Token.Name.Builtin: "000080",
        Token.Literal.String: "008000",
        Token.Literal.Number: "0000FF",
        Token.Comment: "808080",
        Token.Operator: "000000",
        Token.Punctuation: "000000",
    },
    "Dark": {
        Token.Keyword: "569CD6",
        Token.Keyword.Namespace: "C586C0",
        Token.Name.Function: "DCDCAA",
        Token.Name.Class: "4EC9B0",
        Token.Name.Decorator: "C586C0",
        Token.Name.Exception: "4EC9B0",
        Token.Name.Builtin: "4EC9B0",
        Token.Literal.String: "CE9178",
        Token.Literal.Number: "B5CEA8",
        Token.Comment: "6A9955",
        Token.Operator: "D4D4D4",
        Token.Punctuation: "D4D4D4",
        Token.Name: "D4D4D4",
        Token.Text: "D4D4D4",
    },
    "Plain black": {},
}

def color_for(ttype, colors=None):
    """Return the hex color for a token, preferring the most specific match."""
    if colors is None:
        colors = THEMES["Editor (Geany-like)"]
    best, depth = "000000", -1
    for key, color in colors.items():
        if ttype in key:
            d = len(str(key).split("."))
            if d > depth:
                best, depth = color, d
    return best


def is_comment(ttype):
    return ttype in Token.Comment


def _append_text_content(run, text):
    """Append run content, turning \n into <w:br/> and \t into <w:tab/>.

    <w:t> pieces keep xml:space="preserve" for indentation/leading spaces.
    """
    if text is None:
        return
    parts = re.split("(\n|\t)", str(text))
    for part in parts:
        if part == "":
            continue
        if part == "\n":
            etree.SubElement(run, qn("w:br"))
        elif part == "\t":
            etree.SubElement(run, qn("w:tab"))
        else:
            node = etree.SubElement(run, qn("w:t"))
            node.set(XML_SPACE, "preserve")
            node.text = part


def make_run(text, color, font="Consolas", size=20, italic=False):
    """Create one <w:r>: a colored, monospaced piece of text."""
    run = etree.Element(qn("w:r"))
    rpr = etree.SubElement(run, qn("w:rPr"))
    fonts = etree.SubElement(rpr, etree.QName(W, "rFonts"))
    for attr in ("ascii", "hAnsi", "cs"):
        fonts.set(qn("w:" + attr), font)
    if italic:
        etree.SubElement(rpr, qn("w:i"))
    etree.SubElement(rpr, qn("w:color")).set(qn("w:val"), color)
    etree.SubElement(rpr, qn("w:sz")).set(qn("w:val"), str(size))
    etree.SubElement(rpr, qn("w:szCs")).set(qn("w:val"), str(size))
    _append_text_content(run, text)
    return run


def make_paragraph(tokens, colors=None, font="Consolas", size=20,
                   fill="F7F7F7", indent=360):
    """Create one <w:p> (one code line) containing colored runs."""
    p = etree.Element(qn("w:p"))
    ppr = etree.SubElement(p, qn("w:pPr"))
    pstyle = etree.SubElement(ppr, qn("w:pStyle"))
    pstyle.set(qn("w:val"), "CodeBlock")
    shd = etree.SubElement(ppr, qn("w:shd"))
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    spacing = etree.SubElement(ppr, qn("w:spacing"))
    for k, v in (("before", "0"), ("after", "0"), ("line", "240"), ("lineRule", "auto")):
        spacing.set(qn("w:" + k), v)
    ind = etree.SubElement(ppr, qn("w:ind"))
    ind.set(qn("w:left"), str(indent))
    ind.set(qn("w:right"), str(indent))
    for text, ttype in tokens:
        if text:
            p.append(make_run(text, color_for(ttype, colors), font, size,
                              is_comment(ttype)))
    return p


def guess_language(code, fallback="python"):
    """Guess a Pygments language name for preview highlighting."""
    if re.search(r"\b(def|class|import|from|self|elif|lambda)\b", code):
        return "python"
    try:
        return guess_lexer(code).name.lower().split()[0]
    except Exception:
        return fallback


@functools.lru_cache(maxsize=32)
def _get_lexer(language):
    """Return a cached Pygments lexer for a language name."""
    if not language or language == "python":
        return PythonLexer(stripnl=False)
    try:
        return get_lexer_by_name(language, stripnl=False)
    except TypeError:
        return get_lexer_by_name(language)
    except Exception:
        return PythonLexer(stripnl=False)


def tokenize_lines(code, language="python"):
    """Split highlighted code into lines of (text, token_type) pairs."""
    lexer = _get_lexer(language)
    lines = [[]]
    for ttype, value in lex(code, lexer):
        for i, part in enumerate(value.split("\n")):
            if i:
                lines.append([])
            if part:
                lines[-1].append((part, ttype))
    if lines and not lines[-1]:
        lines.pop()
    return lines


def paragraph_text(p):
    return "".join(t.text or "" for t in p.iter(qn("w:t")))


def load(path):
    """Read a .docx into (ZipInfo list, {name: bytes}). Validate the package."""
    path = os.fspath(path)
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        names = [info.filename for info in infos]
        if "word/document.xml" not in names:
            raise ValueError("Not a valid .docx: word/document.xml is missing")
        return infos, {name: z.read(name) for name in names}


_COMPRESSED_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico",
    ".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm",
    ".mp3", ".m4a", ".aac", ".ogg", ".wav",  # wav sometimes compressed; safe to store
    ".zip", ".jar", ".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp",
}


def _is_compressed_media(name):
    return os.path.splitext(name.lower())[1] in _COMPRESSED_EXTS


def save(path, infos, data):
    """Write the package atomically, preserving per-entry ZIP metadata."""
    target = os.path.abspath(os.fspath(path))
    directory = os.path.dirname(target) or "."
    fd, tmp = tempfile.mkstemp(prefix=".insert-code-", suffix=".tmp", dir=directory)
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for info in infos:
                entry = zipfile.ZipInfo(info.filename)
                entry.date_time = info.date_time
                entry.compress_type = (
                    zipfile.ZIP_STORED if _is_compressed_media(info.filename)
                    else zipfile.ZIP_DEFLATED)
                entry.external_attr = info.external_attr
                entry.internal_attr = info.internal_attr
                entry.flag_bits = info.flag_bits
                entry.comment = info.comment
                entry.extra = info.extra
                entry.create_system = info.create_system
                entry.create_version = info.create_version
                entry.extract_version = info.extract_version
                z.writestr(entry, data[info.filename])
        os.replace(tmp, target)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def create_backup(source, label="change"):
    """Keep a timestamped copy in a 'backups' folder next to the document."""
    source = os.fspath(source)
    folder = os.path.join(os.path.dirname(os.path.abspath(source)), "backups")
    os.makedirs(folder, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in label)[:40]
    base = os.path.basename(source)
    path = os.path.join(folder, "%s.bak-%s-%s" % (base, stamp, safe))
    number = 1
    while os.path.exists(path):
        path = os.path.join(folder, "%s.bak-%s-%s-%d" % (base, stamp, safe, number))
        number += 1
    shutil.copyfile(source, path)
    return path


def list_backups(path):
    """Return backup files for path, newest first, with metadata."""
    path = os.fspath(path)
    folder = os.path.join(os.path.dirname(os.path.abspath(path)), "backups")
    base = os.path.basename(path)
    result = []
    latest = path + ".bak"
    if os.path.isfile(latest):
        result.append({"path": latest, "name": os.path.basename(latest),
                       "label": "latest", "time": os.path.getmtime(latest)})
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            full = os.path.join(folder, name)
            if not os.path.isfile(full) or not name.startswith(base + ".bak-"):
                continue
            stamp, _, label = name[len(base) + len(".bak-"):].rpartition("-")
            try:
                when = datetime.datetime.strptime(stamp, "%Y%m%d-%H%M%S-%f").timestamp()
            except ValueError:
                when = os.path.getmtime(full)
            result.append({"path": full, "name": name,
                           "label": label or "backup", "time": when})
    return sorted(result, key=lambda item: item["time"], reverse=True)


def _write_document(docx_path, root, infos, data, out, backup):
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return _finish_write(docx_path, out or docx_path, infos, data, backup)


def copy_paragraph_format(docx_path, source_index, target_indexes,
                          out=None, backup=True):
    """Copy paragraph style, numbering and run formatting; keep target text."""
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None or not 0 <= source_index < len(body):
        raise ValueError("Source paragraph out of range")
    source = body[source_index]
    sppr = source.find(qn("w:pPr"))
    style = sppr.find(qn("w:pStyle")) if sppr is not None else None
    numpr = sppr.find(qn("w:numPr")) if sppr is not None else None
    runs = source.findall(qn("w:r"))
    rpr = runs[0].find(qn("w:rPr")) if runs else None
    changed = 0
    for index in target_indexes:
        if not 0 <= index < len(body) or index == source_index or body[index].tag != qn("w:p"):
            continue
        p = body[index]
        ppr = p.find(qn("w:pPr"))
        if ppr is None:
            ppr = etree.Element(qn("w:pPr"))
            p.insert(0, ppr)
        for child in list(ppr):
            if child.tag in (qn("w:pStyle"), qn("w:numPr")):
                ppr.remove(child)
        if style is not None:
            ppr.insert(0, copy.deepcopy(style))
        if numpr is not None:
            ppr.append(copy.deepcopy(numpr))
        if rpr is not None:
            for run in p.findall(qn("w:r")):
                old = run.find(qn("w:rPr"))
                if old is not None:
                    run.remove(old)
                run.insert(0, copy.deepcopy(rpr))
        changed += 1
    if not changed:
        return 0, None
    backup_path = _write_document(docx_path, root, infos, data, out, backup)
    return changed, backup_path


def replace_text(docx_path, old, new, out=None, backup=True, match_case=False):
    """Replace text while preserving run order, tabs, breaks and embedded objects."""
    if not old:
        raise ValueError("Search text cannot be empty")
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    flags = 0 if match_case else re.IGNORECASE
    pattern = re.compile(re.escape(old), flags)
    changed = 0
    for paragraph in root.iter(qn("w:p")):
        runs = paragraph.findall(qn("w:r"))
        nodes = [node for run in runs for node in run.findall(qn("w:t"))]
        original = "".join(node.text or "" for node in nodes)
        matches = list(pattern.finditer(original))
        if not matches:
            continue
        matched = [False] * len(original)
        starts = set()
        for match in matches:
            starts.add(match.start())
            for i in range(match.start(), match.end()):
                matched[i] = True
        rebuilt = []
        index = 0
        for node in nodes:
            text = node.text or ""
            new_text = ""
            for local, char in enumerate(text):
                global_index = index + local
                if global_index in starts:
                    new_text += new
                if not matched[global_index]:
                    new_text += char
            rebuilt.append(new_text)
            index += len(text)
        for node, text in zip(nodes, rebuilt):
            node.text = text
        changed += 1
    if not changed:
        return 0, None
    backup_path = _write_document(docx_path, root, infos, data, out, backup)
    return changed, backup_path


def _finish_write(docx_path, target, infos, data, backup):
    """Keep backups (latest .bak plus timestamped copy), then write atomically."""
    docx_path = os.fspath(docx_path)
    target = os.fspath(target) if target is not None else target
    backup_path = None
    if backup and os.path.abspath(target) == os.path.abspath(docx_path):
        backup_path = docx_path + ".bak"
        shutil.copyfile(docx_path, backup_path)
        create_backup(docx_path, "before-change")
    save(target, infos, data)
    return backup_path


def copy_document(source, dest):
    """Atomically copy the current document to a new path ("Save As")."""
    if not os.path.isfile(source):
        raise FileNotFoundError("Document not found: " + source)
    if os.path.abspath(source) == os.path.abspath(dest):
        return False
    directory = os.path.dirname(os.path.abspath(dest)) or "."
    fd, tmp = tempfile.mkstemp(prefix=".insert-code-", suffix=".tmp", dir=directory)
    os.close(fd)
    try:
        shutil.copyfile(source, tmp)
        os.replace(tmp, dest)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return True


def open_document(path):
    """Open a document in the OS default application."""
    path = os.fspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    system = platform.system()
    if system == "Windows":
        os.startfile(path)  # noqa: S606
    elif system == "Darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])
    return path


def save_current(path):
    """Atomically re-save the current document to its own path."""
    infos, data = load(path)
    save(path, infos, data)


def read_style_fonts(data):
    """Map styleId -> (font name, size in half-points) from styles.xml."""
    root = etree.fromstring(data[STYLES_PART])
    result = {}
    for style in root.iter(qn("w:style")):
        sid = style.get(qn("w:styleId"))
        if not sid:
            continue
        rpr = style.find(qn("w:rPr"))
        font, size = None, None
        if rpr is not None:
            fonts = rpr.find(qn("w:rFonts"))
            if fonts is not None:
                font = fonts.get(qn("w:ascii")) or fonts.get(qn("w:hAnsi"))
            sz = rpr.find(qn("w:sz"))
            if sz is not None and sz.get(qn("w:val")):
                size = int(sz.get(qn("w:val")))
        result[sid] = (font, size)
    return result


CODE_FONTS = {"Consolas", "Courier New", "DejaVu Sans Mono",
              "Liberation Mono", "Menlo", "Monospace", "Courier"}


def _is_code_paragraph(p):
    """A code block is marked with the CodeBlock paragraph style, or (for
    pre-existing documents) a shaded paragraph using a monospace font."""
    ppr = p.find(qn("w:pPr"))
    if ppr is None:
        return False
    pstyle = ppr.find(qn("w:pStyle"))
    if pstyle is not None and pstyle.get(qn("w:val")) == "CodeBlock":
        return True
    shd = ppr.find(qn("w:shd"))
    fill = shd.get(qn("w:fill")) if shd is not None else None
    if fill in {None, "auto", "clear", "none", "transparent",
                "ffffff", "FFFFFF", "000000"}:
        return False
    fonts = set()
    for run in p.findall(qn("w:r")):
        rpr = run.find(qn("w:rPr"))
        if rpr is None:
            continue
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is not None:
            for attr in ("ascii", "hAnsi", "cs"):
                value = rfonts.get(qn("w:" + attr))
                if value:
                    fonts.add(value)
    return bool(fonts & CODE_FONTS)


def detect_code_blocks(data):
    """Return the indexes of paragraphs belonging to an inserted code block."""
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    found = set()
    for i, p in enumerate(body):
        if _is_code_paragraph(p):
            found.add(i)
    return found


def read_heading_styles(data):
    """Return the Heading style IDs actually present in the document."""
    root = etree.fromstring(data[STYLES_PART])
    ids = []
    for style in root.iter(qn("w:style")):
        sid = style.get(qn("w:styleId"))
        if sid and sid.startswith("Heading") and sid[len("Heading"):].isdigit():
            ids.append(sid)
    return sorted(ids, key=lambda s: int(s[len("Heading"):]))


def _next_id(root, tag, attr):
    used = []
    for el in root.iter(qn(tag)):
        value = el.get(qn(attr))
        if value and value.isdigit():
            used.append(int(value))
    return max(used, default=0) + 1


def _lvl_text(fmt, level):
    if fmt == "bullet":
        return "\u2022"
    if fmt == "1)":
        return "%%%d)" % level
    if fmt == "(a)":
        return "(%%%d)" % level
    if fmt == "a.":
        return "%%%d." % level
    if fmt == "A.":
        return "%%%d." % level
    if fmt == "legal":
        # multilevel legal: 1. / 1.1 / 1.1.1 / 1.1.1.1 …
        if level <= 1:
            return "%1."
        return ".".join("%%%d" % i for i in range(1, level + 1))
    if fmt in ("lowerLetter", "upperLetter"):
        return "%%%d)" % level
    return "%%%d." % level


def _is_true_legal_abstract(abstract):
    """7.1: True when the abstract is a genuine multilevel legal list.

    A legal abstract must use multiLevelType "multilevel", mark its levels with
    w:isLgl and carry the nested lvlText patterns ("%1.", "%1.%2", "%1.%2.%3", ...).
    A plain decimal/letter/roman list must not be reused for legal numbering.
    """
    mlt = abstract.find(qn("w:multiLevelType"))
    if mlt is None or mlt.get(qn("w:val")) != "multilevel":
        return False
    levels = {}
    for lvl in abstract.findall(qn("w:lvl")):
        levels[int(lvl.get(qn("w:ilvl")) or "0")] = lvl
    for ilvl in range(0, 3):
        lvl = levels.get(ilvl)
        if lvl is None or lvl.find(qn("w:lvlText")) is None:
            return False
        if lvl.find(qn("w:lvlText")).get(qn("w:val")) != _lvl_text("legal", ilvl + 1):
            return False
    for lvl in abstract.findall(qn("w:lvl")):
        isgl = lvl.find(qn("w:isLgl"))
        if isgl is None or isgl.get(qn("w:val")) != "1":
            return False
    return True


def ensure_numbering(data, fmt, level, start=1, restart=False):
    """Return a numId for fmt at level, creating a definition if necessary.

    `start` sets the starting number; `restart=True` creates a numId with
    w:startOverride=start on every level (a new list restarting at 1/a),
    without touching any existing list.
    """
    if fmt not in NUMBERING_FORMATS:
        raise ValueError("Unsupported numbering format: %s" % fmt)
    w_fmt = NUMBERING_FORMATS[fmt]
    try:
        start = int(start)
    except (TypeError, ValueError):
        start = 1
    if NUMBERING_PART not in data:
        raise ValueError("This document has no word/numbering.xml")
    root = etree.fromstring(data[NUMBERING_PART])

    abstract = None
    for candidate in root.findall(qn("w:abstractNum")):
        chosen = None
        for lvl in candidate.findall(qn("w:lvl")):
            num_fmt_el = lvl.find(qn("w:numFmt"))
            if num_fmt_el is None or num_fmt_el.get(qn("w:val")) != w_fmt:
                continue
            if int(lvl.get(qn("w:ilvl")) or "0") != level:
                continue
            chosen = lvl
            break
        if chosen is None:
            continue
        lvl_text = chosen.find(qn("w:lvlText"))
        if (lvl_text is not None
                and lvl_text.get(qn("w:val")) == _lvl_text(fmt, level + 1)):
            if fmt == "legal":
                # 7.1: legal reuses a list only when it is a true multilevel legal list
                if not _is_true_legal_abstract(chosen):
                    continue
            elif any(lvl.find(qn("w:isLgl")) is not None for lvl in chosen.findall(qn("w:lvl"))):
                # 7.1: a plain format never reuses a legal (isLgl-marked) abstract
                continue
            abstract = candidate
            break

    if abstract is None:
        abstract_id = _next_id(root, "w:abstractNum", "w:abstractNumId")
        abstract = etree.Element(qn("w:abstractNum"))
        abstract.set(qn("w:abstractNumId"), str(abstract_id))
        multi_val = "multilevel" if fmt == "legal" else "hybridMultilevel"
        etree.SubElement(abstract, qn("w:multiLevelType")).set(qn("w:val"), multi_val)
        for i in range(9):
            lvl = etree.SubElement(abstract, qn("w:lvl"))
            lvl.set(qn("w:ilvl"), str(i))
            etree.SubElement(lvl, qn("w:start")).set(qn("w:val"), str(start))
            etree.SubElement(lvl, qn("w:numFmt")).set(qn("w:val"), w_fmt)
            if fmt == "legal":
                # 6.2: legal numbering is a true multilevel list with arabic numerals
                etree.SubElement(lvl, qn("w:isLgl")).set(qn("w:val"), "1")
            etree.SubElement(lvl, qn("w:lvlText")).set(
                qn("w:val"), _lvl_text(fmt, i + 1))
            etree.SubElement(lvl, qn("w:lvlJc")).set(qn("w:val"), "left")
            ppr = etree.SubElement(lvl, qn("w:pPr"))
            ind = etree.SubElement(ppr, qn("w:ind"))
            ind.set(qn("w:left"), str(720 * (i + 1)))
            ind.set(qn("w:hanging"), "360")
        # Schema order: all abstractNum elements must precede num elements.
        first_num = root.find(qn("w:num"))
        if first_num is not None:
            root.insert(list(root).index(first_num), abstract)
        else:
            root.append(abstract)

    num_id = _next_id(root, "w:num", "w:numId")
    num = etree.SubElement(root, qn("w:num"))
    num.set(qn("w:numId"), str(num_id))
    ref = etree.SubElement(num, qn("w:abstractNumId"))
    ref.set(qn("w:val"), abstract.get(qn("w:abstractNumId")))
    if restart or start != 1:
        for i in range(9):
            override = etree.SubElement(num, qn("w:lvlOverride"))
            override.set(qn("w:ilvl"), str(i))
            etree.SubElement(override, qn("w:startOverride")).set(qn("w:val"), str(start))
    data[NUMBERING_PART] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return str(num_id)


def find_adjacent_num_id(body, after_index):
    """Reuse the numbering instance of the paragraph before/after insertion."""
    for i in (after_index, after_index + 1):
        if 0 <= i < len(body) and body[i].tag == qn("w:p"):
            node = body[i].find(".//" + qn("w:numId"))
            if (node is not None and node.get(qn("w:val"))
                    and node.get(qn("w:val")) != "0"):
                return node.get(qn("w:val"))
    return None


def make_text_run(text, font=None, size=20, bold=False, color=None):
    """Build one formatted run for structured text."""
    run = etree.Element(qn("w:r"))
    rpr = etree.SubElement(run, qn("w:rPr"))
    if font:
        fonts = etree.SubElement(rpr, etree.QName(W, "rFonts"))
        for attr in ("ascii", "hAnsi", "cs"):
            fonts.set(qn("w:" + attr), font)
    if bold:
        etree.SubElement(rpr, qn("w:b"))
    if color:
        etree.SubElement(rpr, qn("w:color")).set(qn("w:val"), color)
    etree.SubElement(rpr, qn("w:sz")).set(qn("w:val"), str(size))
    etree.SubElement(rpr, qn("w:szCs")).set(qn("w:val"), str(size))
    _append_text_content(run, text)
    return run


def _apply_text_keep_runs(p, new_text):
    """Rewrite paragraph text with minimal diff, preserving formatting of
    unchanged parts and leaving no empty runs."""
    text_runs = [run for run in p.findall(qn("w:r"))
                 if run.find(qn("w:t")) is not None]
    original = "".join(node.text or "" for run in text_runs
                       for node in run.findall(qn("w:t")))
    new_text = "" if new_text is None else str(new_text)
    if not text_runs:
        run = etree.SubElement(p, qn("w:r"))
        node = etree.SubElement(run, qn("w:t"))
        node.set(XML_SPACE, "preserve")
        node.text = new_text
        return
    if new_text == original:
        return

    pre = 0
    n = min(len(original), len(new_text))
    while pre < n and original[pre] == new_text[pre]:
        pre += 1
    suf = 0
    m = min(len(original) - pre, len(new_text) - pre)
    while suf < m and original[len(original) - 1 - suf] == new_text[len(new_text) - 1 - suf]:
        suf += 1
    # rebuild text across runs keeping per-run rPr; unchanged prefix/suffix
    # stays in its original runs; no empty runs are left.
    _rewrite_runs_text(text_runs, original, new_text, pre, len(original) - suf if suf else len(original))
    _remove_empty_runs(p)


def _rewrite_runs_text(text_runs, original, new_text, pre, end):
    # preserve run formatting for unchanged regions outside [pre, end).
    # Find run containing `pre`, run containing `end`.
    bounds = []
    pos = 0
    for run in text_runs:
        txt = "".join(node.text or "" for node in run.findall(qn("w:t")))
        bounds.append((run, pos, pos + len(txt), txt))
        pos += len(txt)

    keep_pre = [b for b in bounds if b[2] <= pre]
    keep_suf = [b for b in bounds if b[1] >= end]
    changed = [b for b in bounds if b not in keep_pre and b not in keep_suf]

    # set changed runs to empty (removed later); put changed text in first changed/new run
    changed_text = new_text[pre:len(new_text) - (len(original) - end) if (len(original) - end) else len(new_text)]
    for run, a, b, txt in changed:
        for node in run.findall(qn("w:t")):
            node.text = ""
    if changed_text:
        if changed:
            node = changed[0][0].find(qn("w:t"))
            if node is None:
                node = etree.SubElement(changed[0][0], qn("w:t"))
            node.text = changed_text
            node.set(XML_SPACE, "preserve")
        else:
            # insert a new run before suffix runs
            run = etree.Element(qn("w:r"))
            node = etree.SubElement(run, qn("w:t"))
            node.set(XML_SPACE, "preserve")
            node.text = changed_text
            anchor = keep_suf[0][0] if keep_suf else None
            if anchor is not None:
                anchor.getparent().insert(anchor.getparent().index(anchor), run)
            else:
                changed_parent = text_runs[0].getparent() if text_runs else None
                if changed_parent is not None:
                    changed_parent.append(run)


def _remove_empty_runs(p):
    for run in list(p.findall(qn("w:r"))):
        has_text = any((node.text or "") != "" for node in run.findall(qn("w:t")))
        has_other = (run.find(qn("w:br")) is not None or run.find(qn("w:tab")) is not None
                     or run.find(qn("w:drawing")) is not None or run.find(qn("w:pict")) is not None
                     or run.find(qn("w:object")) is not None or run.find(qn("w:fldSimple")) is not None)
        if not has_text and not has_other:
            p.remove(run)


def structured_paragraph(text, style=None, num_id=None, level=0,
                         font=None, size=20, bold=False, color=None):
    """Build one paragraph for a heading or list item."""
    p = etree.Element(qn("w:p"))
    ppr = etree.SubElement(p, qn("w:pPr"))
    if style:
        etree.SubElement(ppr, qn("w:pStyle")).set(qn("w:val"), style)
    if num_id is not None:
        numpr = etree.SubElement(ppr, qn("w:numPr"))
        etree.SubElement(numpr, qn("w:ilvl")).set(qn("w:val"), str(level))
        etree.SubElement(numpr, qn("w:numId")).set(qn("w:val"), str(num_id))
    p.append(make_text_run(text, font, size, bold, color))
    return p


def _num_id_at(body, i):
    if 0 <= i < len(body) and body[i].tag == qn("w:p"):
        node = body[i].find(".//" + qn("w:numId"))
        if (node is not None and node.get(qn("w:val"))
                and node.get(qn("w:val")) != "0"):
            return node.get(qn("w:val"))
    return None


def find_numbering_near(body, index):
    """Look for numbering on the paragraphs beside index (not index itself)."""
    for i in (index - 1, index + 1):
        found = _num_id_at(body, i)
        if found:
            return found
    return None


def read_paragraph_info(data, body, index):
    """Describe a paragraph for the GUI's edit mode."""
    p = body[index]
    if p.tag != qn("w:p"):
        raise ValueError("Selected element is not a text paragraph")
    style, num_id, level = None, None, 0
    ppr = p.find(qn("w:pPr"))
    if ppr is not None:
        node = ppr.find(qn("w:pStyle"))
        if node is not None:
            style = node.get(qn("w:val"))
        numpr = ppr.find(qn("w:numPr"))
        if numpr is not None:
            node = numpr.find(qn("w:numId"))
            if node is not None:
                num_id = node.get(qn("w:val"))
            node = numpr.find(qn("w:ilvl"))
            if node is not None and node.get(qn("w:val")):
                level = int(node.get(qn("w:val")))

    fmt = None
    if num_id and num_id != "0" and NUMBERING_PART in data:
        root = etree.fromstring(data[NUMBERING_PART])
        abstract_id = None
        for num in root.findall(qn("w:num")):
            if num.get(qn("w:numId")) == num_id:
                ref = num.find(qn("w:abstractNumId"))
                if ref is not None:
                    abstract_id = ref.get(qn("w:val"))
                break
        if abstract_id is not None:
            for abstract in root.findall(qn("w:abstractNum")):
                if abstract.get(qn("w:abstractNumId")) != abstract_id:
                    continue
                for lvl in abstract.findall(qn("w:lvl")):
                    if lvl.get(qn("w:ilvl")) == str(level):
                        node = lvl.find(qn("w:numFmt"))
                        if node is not None:
                            fmt = node.get(qn("w:val"))
                        break
                break
    return {"text": paragraph_text(p), "style": style, "num_id": num_id,
            "level": level, "format": fmt}


def read_document(path):
    """Return (rows, para_info, code_flags) from one load and one parse."""
    _, data = load(path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    rows = []
    para_info = {}
    code_flags = set()
    for i, el in enumerate(body):
        if el.tag == qn("w:p"):
            image = any(a.endswith("}embed")
                        for node in el.iter() for a in node.attrib)
            text = paragraph_text(el)
            rows.append((i, text, image))
            ppr = el.find(qn("w:pPr"))
            style = num_id = None
            ilvl = 0
            if ppr is not None:
                node = ppr.find(qn("w:pStyle"))
                if node is not None:
                    style = node.get(qn("w:val"))
                numpr = ppr.find(qn("w:numPr"))
                if numpr is not None:
                    node = numpr.find(qn("w:numId"))
                    if node is not None:
                        num_id = node.get(qn("w:val"))
                    node = numpr.find(qn("w:ilvl"))
                    if node is not None and node.get(qn("w:val")):
                        ilvl = int(node.get(qn("w:val")))
            para_info[i] = {"text": text, "image": image, "style": style,
                            "num_id": num_id, "ilvl": ilvl}
            if _is_code_paragraph(el):
                code_flags.add(i)
        else:
            rows.append((i, "<%s>" % etree.QName(el).localname, False))
    return rows, para_info, code_flags


def describe_body(path, data=None):
    """Return [(index, text, is_image), ...] for every body child."""
    if data is None:
        _, data = load(path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    rows = []
    for i, el in enumerate(body):
        if el.tag == qn("w:p"):
            image = any(a.endswith("}embed")
                        for node in el.iter() for a in node.attrib)
            rows.append((i, paragraph_text(el), image))
        else:
            rows.append((i, "<%s>" % etree.QName(el).localname, False))
    return rows


def _insert_code_lines(body, index, lines, colors, font, size, fill, indent,
                       position="after"):
    sect_pr = body.find(qn("w:sectPr"))
    limit0 = list(body).index(sect_pr) if sect_pr is not None else len(body)
    base = max(0, min(int(index), limit0))
    start = min(base + 1, limit0) if position == "after" else base
    for offset, line in enumerate(lines):
        sect_pr = body.find(qn("w:sectPr"))
        limit = list(body).index(sect_pr) if sect_pr is not None else len(body)
        at = max(0, min(start + offset, limit))
        body.insert(at, make_paragraph(line, colors, font, size, fill, indent))


def insert_code(docx_path, code, after_index, out=None, theme="Editor (Geany-like)",
                font="Consolas", size=20, fill="F7F7F7", indent=360, backup=True,
                language="python", position="after"):
    """Insert highlighted code after a body index. Returns (line_count, backup_path).

    The document is parsed and validated before anything is written, and the new
    package is written to a temporary file then atomically moved into place, so
    a failure can never leave a half-written .docx behind.
    """
    colors = THEMES.get(theme, {})
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    children = list(body)
    if not children:
        raise IndexError("index %d out of range" % after_index)
    # insertion index is clamped to before any body-level sectPr (item 6)

    lines = tokenize_lines(code, language)
    _insert_code_lines(body, after_index, lines, colors, font, size, fill, indent,
                       position)

    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)

    target = out or docx_path
    backup_path = _finish_write(docx_path, target, infos, data, backup)
    return len(lines), backup_path


def code_block_text(data, start, count):
    """Return an inserted code block as plain text for editing."""
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None or count < 1 or not 0 <= start < len(body) or start + count > len(body):
        raise ValueError("Code block range is out of bounds")
    return "\n".join(paragraph_text(body[start + i]) for i in range(count))


def replace_code_block(docx_path, start, count, code, out=None,
                       theme="Editor (Geany-like)", font="Consolas", size=20,
                       fill="F7F7F7", indent=360, backup=True, language="python"):
    """Replace an existing highlighted code block with new highlighted code."""
    colors = THEMES.get(theme, {})
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    if count < 1 or not 0 <= start < len(body) or start + count > len(body):
        raise ValueError("Code block range is out of bounds")
    for i in range(start, start + count):
        if body[i].tag != qn("w:p"):
            raise ValueError("Code block contains a non-paragraph element")
    for _ in range(count):
        body.remove(body[start])

    lines = tokenize_lines(code, language)
    _insert_code_lines(body, start - 1 if start > 0 else -1, lines,
                       colors, font, size, fill, indent)
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    target = out or docx_path
    backup_path = _finish_write(docx_path, target, infos, data, backup)
    return len(lines), backup_path


def _insert_index(body, after_index, position="after"):
    """Clamp insertion index to before any body-level sectPr (end of body)."""
    sect_pr = body.find(qn("w:sectPr"))
    limit = list(body).index(sect_pr) if sect_pr is not None else len(body)
    base = max(0, min(int(after_index), limit))
    if position == "after":
        return min(base + 1, limit)
    return base


def insert_structured(docx_path, after_index, blocks, out=None, backup=True,
                      font=None, size=20, bold_headings=True, color=None,
                      position="after"):
    """Insert headings/list items. Returns (block_count, backup_path).

    Each block is a dict: text, style (None or a styleId), numbering
    (None, "continue", or a NUMBERING_FORMATS key), level (0-based).
    """
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    children = list(body)
    if not children:
        raise IndexError("index %d out of range" % after_index)
    # insertion index is clamped to before any body-level sectPr (item 6)

    # Numbering introduced earlier in this same batch can be continued too.
    active_num_id = find_adjacent_num_id(children, after_index)

    # One numId per list batch, not per item; each new list restarts at 1/a.
    insert_start = _insert_index(body, after_index, position)
    current_list = None  # (numbering_key, num_id) for the contiguous numbered run

    for offset, block in enumerate(blocks, start=1):
        style = block.get("style") or None
        numbering = block.get("numbering") or None
        level = int(block.get("level", 0) or 0)
        num_id = None
        if numbering == "continue":
            num_id = active_num_id
            if num_id is None:
                raise ValueError(
                    "No numbered paragraph found next to the insertion point; "
                    "choose a numbering format instead of 'Continue previous'.")
            current_list = None
        elif numbering:
            # one numId for the whole contiguous list batch, restarted per list
            if current_list is None or current_list[0] != numbering:
                start_at = int(block.get("start", 1) or 1)
                num_id = ensure_numbering(data, numbering, level, start=start_at, restart=True)
                current_list = (numbering, num_id)
            else:
                num_id = current_list[1]
            active_num_id = num_id
        else:
            # Suppress numbering inherited from a heading style (numId 0 = none).
            num_id = "0"
            current_list = None
        bold = bool(bold_headings and style and style.startswith("Heading"))
        block_font = block.get("font") or font
        block_size = int(block.get("size") or size)
        sect_pr = body.find(qn("w:sectPr"))
        limit = list(body).index(sect_pr) if sect_pr is not None else len(body)
        at = max(0, min(insert_start + offset - 1, limit))
        body.insert(at,
                    structured_paragraph(block.get("text", ""), style, num_id,
                                         level, block_font, block_size, bold, color))

    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    target = out or docx_path
    backup_path = _finish_write(docx_path, target, infos, data, backup)
    return len(blocks), backup_path


def paragraph_info(data, index):
    """Convenience wrapper used by the GUI for edit mode."""
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None or not 0 <= index < len(body):
        raise ValueError("Paragraph index out of range")
    return read_paragraph_info(data, body, index)


def edit_paragraph(docx_path, index, text=None, style=None, numbering=None,
                   level=0, font=None, size=20, bold=False, color=None,
                   italic=False, out=None, backup=True):
    """Restyle and/or rewrite an existing paragraph. Returns (True, backup_path).

    numbering: None removes numbering, "keep" preserves it, "continue" uses a
    neighbouring list, or a NUMBERING_FORMATS key creates/reuses a format.
    """
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")
    if not 0 <= index < len(body) or body[index].tag != qn("w:p"):
        raise ValueError("Selected element is not a text paragraph")
    p = body[index]
    for tag in ("w:drawing", "w:pict", "w:hyperlink", "w:object", "w:fldSimple"):
        if p.find(".//" + qn(tag)) is not None:
            raise ValueError(
                "This paragraph contains an image, link, or field and cannot be "
                "edited safely here.")

    ppr = p.find(qn("w:pPr"))
    if ppr is None:
        ppr = etree.Element(qn("w:pPr"))
        p.insert(0, ppr)
    info = read_paragraph_info(data, body, index)

    for child in list(ppr):
        if child.tag in (qn("w:pStyle"), qn("w:numPr")):
            ppr.remove(child)
    if style:
        ppr.insert(0, etree.Element(qn("w:pStyle")))
        ppr[0].set(qn("w:val"), style)

    num_id = None
    use_level = level
    if numbering == "keep":
        num_id = info["num_id"] if info["num_id"] and info["num_id"] != "0" else None
        use_level = info["level"]
    elif numbering == "continue":
        num_id = find_numbering_near(body, index)
        if num_id is None:
            raise ValueError("No neighbouring numbered paragraph found to continue.")
    elif numbering:
        num_id = ensure_numbering(data, numbering, level)
    else:
        num_id = "0"
        use_level = 0
    if num_id is not None:
        numpr = etree.SubElement(ppr, qn("w:numPr"))
        etree.SubElement(numpr, qn("w:ilvl")).set(qn("w:val"), str(use_level))
        etree.SubElement(numpr, qn("w:numId")).set(qn("w:val"), str(num_id))

    effective_bold = bool(bold and style and style.startswith("Heading"))
    if text is None:
        for run in p.findall(qn("w:r")):
            if run.find(qn("w:t")) is None:
                continue
            rpr = run.find(qn("w:rPr"))
            if rpr is None:
                rpr = etree.Element(qn("w:rPr"))
                run.insert(0, rpr)
            _update_run_rpr(rpr, font=font, size=size, bold=effective_bold, color=color, italic=italic)
    else:
        _apply_text_keep_runs(p, text)
        # formatting of unchanged parts is kept; apply requested run props to remaining runs
        for run in list(p.findall(qn("w:r"))):
            rpr = run.find(qn("w:rPr"))
            if rpr is None:
                rpr = etree.Element(qn("w:rPr"))
                run.insert(0, rpr)
            _update_run_rpr(rpr, font=font, size=size, bold=effective_bold, color=color, italic=italic)

    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    target = out or docx_path
    backup_path = _finish_write(docx_path, target, infos, data, backup)
    return True, backup_path


_RPR_MANAGED = (
    qn("w:rFonts"),
    qn("w:b"),
    qn("w:i"),
    qn("w:color"),
    qn("w:sz"),
    qn("w:szCs"),
)


def _insert_rpr_child(rpr, element, first=False):
    """Insert an rPr child, keeping the managed OOXML order (rFonts, b, i, color, sz, szCs)."""
    if first:
        rpr.insert(0, element)
        return element
    last = None
    for child in list(rpr):
        if child.tag in _RPR_MANAGED:
            last = child
    index = 0 if last is None else rpr.index(last) + 1
    rpr.insert(index, element)
    return element


def _update_run_rpr(rpr, font=None, size=20, bold=False, color=None, italic=False):
    """Update run properties in place: create only missing children, never duplicate,
    and keep the OOXML run-rPr child order (rFonts, b, i, color, sz, szCs)."""
    if font:
        fonts = rpr.find(qn("w:rFonts"))
        if fonts is None:
            fonts = _insert_rpr_child(rpr, etree.Element(qn("w:rFonts")), first=True)
        for attr in ("ascii", "hAnsi", "cs"):
            fonts.set(qn("w:" + attr), font)
    if bold:
        b = rpr.find(qn("w:b"))
        if b is None:
            _insert_rpr_child(rpr, etree.Element(qn("w:b")))
    if italic:
        i = rpr.find(qn("w:i"))
        if i is None:
            _insert_rpr_child(rpr, etree.Element(qn("w:i")))
    if color:
        color_el = rpr.find(qn("w:color"))
        if color_el is None:
            color_el = etree.Element(qn("w:color"))
            _insert_rpr_child(rpr, color_el)
        color_el.set(qn("w:val"), color)
    sz = rpr.find(qn("w:sz"))
    if sz is None:
        sz = _insert_rpr_child(rpr, etree.Element(qn("w:sz")))
    sz.set(qn("w:val"), str(size))
    szcs = rpr.find(qn("w:szCs"))
    if szcs is None:
        szcs = _insert_rpr_child(rpr, etree.Element(qn("w:szCs")))
    szcs.set(qn("w:val"), str(size))


def _set_num_pr(p, num_id, ilvl=0):
    ppr = p.find(qn("w:pPr"))
    if ppr is None:
        ppr = etree.Element(qn("w:pPr"))
        p.insert(0, ppr)
    numpr = ppr.find(qn("w:numPr"))
    if numpr is None:
        numpr = etree.SubElement(ppr, qn("w:numPr"))
    ilvl_node = numpr.find(qn("w:ilvl"))
    if ilvl_node is None:
        ilvl_node = etree.Element(qn("w:ilvl"))
        numpr.insert(0, ilvl_node)
    ilvl_node.set(qn("w:val"), str(ilvl))
    numid_node = numpr.find(qn("w:numId"))
    if numid_node is None:
        numid_node = etree.SubElement(numpr, qn("w:numId"))
    numid_node.set(qn("w:val"), str(num_id))


def fix_heading_numbering(docx_path, out=None, backup=True):
    """Unify headings of the same style onto one numbering instance.

    Returns (fixed_indexes, master_num_id). The most common numId per heading
    style wins; ties use the first heading in document order.
    """
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None:
        raise ValueError("Invalid document.xml: no <w:body> element")

    by_style = {}
    for i, p in enumerate(body):
        if p.tag != qn("w:p"):
            continue
        info = read_paragraph_info(data, body, i)
        style = info["style"] or ""
        if not style.startswith("Heading") or not info["text"].strip():
            continue
        by_style.setdefault(style, []).append((i, info))

    fixed = []
    masters = []
    for style, headings in by_style.items():
        if len(headings) < 2:
            continue
        counts = {}
        for _, info in headings:
            nid = info["num_id"]
            if nid and nid != "0":
                counts[nid] = counts.get(nid, 0) + 1
        if not counts:
            continue
        master = sorted(counts, key=lambda n: (-counts[n], n))[0]
        master_ilvl = next(info["level"] for _, info in headings
                           if info["num_id"] == master)
        masters.append((len(headings), master))
        for i, info in headings:
            if info["num_id"] != master:
                _set_num_pr(body[i], master, master_ilvl)
                fixed.append(i)

    if not fixed:
        return [], None
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    target = out or docx_path
    _finish_write(docx_path, target, infos, data, backup)
    master = max(masters)[1]
    return sorted(fixed), master


def describe_paragraphs(data):
    """Map body index -> {text, image, style, num_id, ilvl} for GUI preview."""
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    result = {}
    for i, p in enumerate(body):
        if p.tag != qn("w:p"):
            continue
        ppr = p.find(qn("w:pPr"))
        style = num_id = None
        ilvl = 0
        image = False
        if ppr is not None:
            node = ppr.find(qn("w:pStyle"))
            if node is not None:
                style = node.get(qn("w:val"))
            numpr = ppr.find(qn("w:numPr"))
            if numpr is not None:
                node = numpr.find(qn("w:numId"))
                if node is not None:
                    num_id = node.get(qn("w:val"))
                node = numpr.find(qn("w:ilvl"))
                if node is not None and node.get(qn("w:val")):
                    ilvl = int(node.get(qn("w:val")))
        image = any(a.endswith("}embed") for node in p.iter() for a in node.attrib)
        result[i] = {"text": paragraph_text(p), "image": image, "style": style,
                     "num_id": num_id, "ilvl": ilvl}
    return result


def set_paragraph_numbering(docx_path, index, num_id, ilvl=0, out=None, backup=True):
    """Re-point one paragraph at an existing numbering instance."""
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    if body is None or not 0 <= index < len(body) or body[index].tag != qn("w:p"):
        raise ValueError("Paragraph index out of range")
    p = body[index]
    ppr = p.find(qn("w:pPr"))
    if ppr is None:
        ppr = etree.Element(qn("w:pPr"))
        p.insert(0, ppr)
    numpr = ppr.find(qn("w:numPr"))
    if numpr is None:
        numpr = etree.SubElement(ppr, qn("w:numPr"))
    ilvl_node = numpr.find(qn("w:ilvl"))
    if ilvl_node is None:
        ilvl_node = etree.Element(qn("w:ilvl"))
        numpr.insert(0, ilvl_node)
    ilvl_node.set(qn("w:val"), str(ilvl))
    numid_node = numpr.find(qn("w:numId"))
    if numid_node is None:
        numid_node = etree.SubElement(numpr, qn("w:numId"))
    numid_node.set(qn("w:val"), str(num_id))
    data["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)
    target = out or docx_path
    backup_path = _finish_write(docx_path, target, infos, data, backup)
    return backup_path


def list_table_paragraphs(docx_path):
    """Return paragraphs inside tables as (table, row, col, para) locations."""
    _, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    body = root.find(qn("w:body"))
    result = []
    for t, table in enumerate(body.findall(qn("w:tbl"))):
        for r, row in enumerate(table.findall(qn("w:tr"))):
            for c, cell in enumerate(row.findall(qn("w:tc"))):
                for p, para in enumerate(cell.findall(qn("w:p"))):
                    result.append({
                        "location": (t, r, c, p),
                        "text": paragraph_text(para),
                        "table": t, "row": r, "col": c, "para": p,
                    })
    return result


def _table_paragraph(root, location):
    t, r, c, p = location
    body = root.find(qn("w:body"))
    tables = body.findall(qn("w:tbl"))
    if not 0 <= t < len(tables):
        raise ValueError("Table index out of range")
    rows = tables[t].findall(qn("w:tr"))
    if not 0 <= r < len(rows):
        raise ValueError("Row index out of range")
    cells = rows[r].findall(qn("w:tc"))
    if not 0 <= c < len(cells):
        raise ValueError("Cell index out of range")
    paragraphs = cells[c].findall(qn("w:p"))
    if not 0 <= p < len(paragraphs):
        raise ValueError("Paragraph index out of range")
    return cells[c], paragraphs[p]


def table_insert_code(docx_path, location, code, position="after",
                      out=None, theme="Editor (Geany-like)", font="Consolas",
                      size=20, fill="F7F7F7", indent=360, backup=True,
                      language="python"):
    """Insert a highlighted code block beside a paragraph in a table cell."""
    colors = THEMES.get(theme, {})
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    cell, target = _table_paragraph(root, location)
    anchor = cell.index(target)
    lines = tokenize_lines(code, language)
    for offset, line in enumerate(lines):
        para = make_paragraph(line, colors, font, size, fill, indent)
        cell.insert(anchor + (1 + offset if position == "after" else offset), para)
    backup_path = _write_document(docx_path, root, infos, data, out, backup)
    return len(lines), backup_path


def table_edit_paragraph(docx_path, location, text=None, style=None,
                         numbering=None, level=0, font=None, size=20,
                         bold=False, color=None, italic=False, out=None, backup=True):
    """Restyle or rewrite a paragraph inside a table cell."""
    infos, data = load(docx_path)
    root = etree.fromstring(data["word/document.xml"])
    _, para = _table_paragraph(root, location)
    ppr = para.find(qn("w:pPr"))
    if ppr is None:
        ppr = etree.Element(qn("w:pPr"))
        para.insert(0, ppr)
    for child in list(ppr):
        if child.tag in (qn("w:pStyle"), qn("w:numPr")):
            ppr.remove(child)
    if style:
        head = etree.Element(qn("w:pStyle"))
        head.set(qn("w:val"), style)
        ppr.insert(0, head)
    if numbering == "continue":
        raise ValueError("Numbering continuation is not supported inside table cells")
    num_id = None
    if numbering:
        num_id = ensure_numbering(data, numbering, level)
    else:
        num_id = "0"
    numpr = etree.SubElement(ppr, qn("w:numPr"))
    etree.SubElement(numpr, qn("w:ilvl")).set(qn("w:val"), str(level))
    etree.SubElement(numpr, qn("w:numId")).set(qn("w:val"), str(num_id))

    effective_bold = bool(bold and style and style.startswith("Heading"))
    if text is None:
        for run in para.findall(qn("w:r")):
            if run.find(qn("w:t")) is None:
                continue
            rpr = run.find(qn("w:rPr"))
            if rpr is None:
                rpr = etree.Element(qn("w:rPr"))
                run.insert(0, rpr)
            _update_run_rpr(rpr, font=font, size=size, bold=effective_bold, color=color, italic=italic)
    else:
        text_runs = [run for run in para.findall(qn("w:r"))
                     if run.find(qn("w:t")) is not None]
        if text_runs:
            target_run = text_runs[0]
            for run in text_runs[1:]:
                for node in run.findall(qn("w:t")):
                    node.text = ""
        else:
            target_run = etree.SubElement(para, qn("w:r"))
        target_node = target_run.find(qn("w:t"))
        if target_node is None:
            target_node = etree.SubElement(target_run, qn("w:t"))
        target_node.text = text
        rpr = target_run.find(qn("w:rPr"))
        if rpr is None:
            rpr = etree.Element(qn("w:rPr"))
            target_run.insert(0, rpr)
        _update_run_rpr(rpr, font=font, size=size, bold=effective_bold, color=color, italic=italic)

    backup_path = _write_document(docx_path, root, infos, data, out, backup)
    return backup_path


def find_libreoffice():
    """Locate LibreOffice on Windows, Linux or macOS."""
    direct = shutil.which("soffice.exe") or shutil.which("soffice") or shutil.which("libreoffice")
    if direct and os.path.isfile(direct):
        return direct
    if platform.system() == "Windows":
        roots = [os.environ.get("ProgramFiles"),
                 os.environ.get("ProgramFiles(x86)"),
                 os.environ.get("LOCALAPPDATA")]
        for root in roots:
            if root:
                candidate = os.path.join(root, "LibreOffice", "program", "soffice.exe")
                if os.path.isfile(candidate):
                    return candidate
    for candidate in ("/usr/bin/libreoffice", "/usr/bin/soffice",
                      "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
        if os.path.isfile(candidate):
            return candidate
    return None


def render_pdf(docx_path, out_dir=None):
    """Convert a .docx to PDF with a private headless LibreOffice profile."""
    exe = find_libreoffice()
    if not exe:
        raise RuntimeError("LibreOffice was not found on this system.")
    out_dir = out_dir or tempfile.mkdtemp(prefix="insert-code-preview-")
    os.makedirs(out_dir, exist_ok=True)
    profile = pathlib.Path(tempfile.mkdtemp(prefix="insert-code-lo-")).as_uri()
    command = [exe, "-env:UserInstallation=" + profile, "--headless",
               "--convert-to", "pdf", "--outdir", out_dir, docx_path]
    result = subprocess.run(command, capture_output=True, text=True, timeout=180)
    pdf = os.path.join(out_dir, os.path.splitext(os.path.basename(docx_path))[0] + ".pdf")
    if result.returncode != 0 or not os.path.isfile(pdf):
        raise RuntimeError("LibreOffice could not render the document: " +
                           (result.stderr or result.stdout or "unknown error"))
    return pdf


def render_preview_images(pdf_path, scale=1.5):
    """Render PDF pages to PNG files using PyMuPDF."""
    try:
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz
        except ImportError:
            raise RuntimeError("PyMuPDF is required for page preview (pip install PyMuPDF).")
    document = fitz.open(pdf_path)
    folder = tempfile.mkdtemp(prefix="insert-code-pages-")
    paths = []
    for number, page in enumerate(document, start=1):
        pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale))
        path = os.path.join(folder, "page-%d.png" % number)
        pixmap.save(path)
        paths.append(path)
    return paths


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("docx", help="target .docx file")
    ap.add_argument("code", nargs="?", help="Python source file to insert")
    ap.add_argument("--list", action="store_true", help="list body indexes")
    ap.add_argument("--after-index", type=int, help="insert after this body-child index")
    ap.add_argument("--after-text", help="insert after the paragraph containing this text")
    ap.add_argument("--out", help="output path (default: overwrite the input)")
    ap.add_argument("--theme", default="Editor (Geany-like)",
                    help="colour theme name")
    ap.add_argument("--font", default="Consolas", help="code font family")
    ap.add_argument("--size", type=int, default=10, help="font size in points")
    ap.add_argument("--background", default="F7F7F7",
                    help="code background hex colour (without #)")
    ap.add_argument("--language", default="python", help="Pygments language name")
    ap.add_argument("--no-backup", action="store_true",
                    help="do not create a .bak when overwriting the original")
    args = ap.parse_args()

    rows = describe_body(args.docx)
    if args.list:
        for i, text, image in rows:
            marker = " [IMAGE]" if image else ""
            print("%3d  %s%s" % (i, text[:90].replace("\n", " "), marker))
        return

    if not args.code:
        ap.error("a Python source file is required unless --list is used")

    idx = None
    if args.after_index is not None:
        idx = args.after_index
    elif args.after_text:
        for i, text, _ in rows:
            if args.after_text in text:
                idx = i
        if idx is None:
            ap.error("--after-text not found in document")
    else:
        ap.error("choose an insertion point with --after-index or --after-text")
    if not 0 <= idx < len(rows):
        ap.error("index out of range")

    with open(args.code, encoding="utf-8") as f:
        code = f.read()
    count, backup_path = insert_code(
        args.docx, code, idx, out=args.out, backup=not args.no_backup,
        theme=args.theme, font=args.font, size=args.size * 2,
        fill=args.background, language=args.language)
    print("Inserted %d highlighted lines after index %d into %s"
          % (count, idx, args.out or args.docx))
    if backup_path:
        print("Backup:", backup_path)


if __name__ == "__main__":
    sys.exit(main())
