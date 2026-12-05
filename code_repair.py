"""Round 8 item 8.5: repair + normalize a detected foreign block.

Builds on 8.4 detection. Python-only re-indentation; other languages are never
re-indented. Conservative joined-statement splitting gated on ast.parse.
"""
import ast

REPAIR_WARNING = "indentation could not be repaired, review manually"

BLOCK_OPENERS = ("if", "for", "while", "with", "try", "elif", "else", "except", "finally", "def", "class", "@", "match", "case")
ALIGN_OPENERS = ("else", "elif", "except", "finally")
TOP_LEVEL = ("def", "class")
KNOWN_CALL_OR_KEYWORD = (
    "print", "return", "if", "for", "while", "with", "assert", "raise", "yield", "import", "from",
    "def", "class", "self", "pass", "break", "continue", "elif", "else", "try", "except", "finally",
    "lambda", "global", "nonlocal", "del", "not", "and", "or", "in", "is",
)


def _first_word(line):
    s = line.strip()
    return s.split()[0].rstrip(":") if s.split() else ""


def _indent_of(line):
    return len(line) - len(line.lstrip(" \t"))


def _strip_comment(line):
    # crude: ignore trailing comments for colon detection when not in string
    in_str = None
    for i, ch in enumerate(line):
        if in_str:
            if ch == in_str and (i == 0 or line[i - 1] != "\\"):
                in_str = None
        elif ch in ("'", '"'):
            in_str = ch
        elif ch == "#":
            return line[:i]
    return line


def repair_python_indent(lines):
    """Re-indent a detected block whose depth was lost (top level or one level only).

    Output 4-space Python. If ast.parse succeeds use it; otherwise return the
    original lines + REPAIR_WARNING. Python only.
    """
    original = [l.rstrip("\n").rstrip("\r") for l in lines]
    text = "\n".join(original)
    try:
        ast.parse(text)
        return original, []  # already valid; nothing to repair
    except SyntaxError:
        pass
    candidate = _reindent_python(original)
    try:
        parsed = ast.parse("\n".join(candidate))
    except SyntaxError:
        return original, [REPAIR_WARNING]
    if _swallows_module_scope(original, parsed):
        # flattened input cannot tell whether a line is inside or outside a suite
        return original, [REPAIR_WARNING]
    return candidate, []


TERMINATORS = ("return", "pass", "raise", "break", "continue")


def _swallows_module_scope(original, parsed):
    """True when a flattened line that likely runs at module scope ends up nested.

    Ambiguous only when: a suite opener (def/class) is followed (still before the next
    def/class/@) by a line that references the opener's name, *after* the suite already
    hit a terminator (return/pass/raise/break/continue). Example:
    `def f(): / return 1 / print(f())`. A recursive call is not flagged.
    """
    import re as _re
    lines = [l.rstrip() for l in original]
    for i, line in enumerate(lines):
        m = _re.match(r"\s*(def|class)\s+(\w+)", line)
        if not m:
            continue
        name = m.group(2)
        terminated = False
        for nxt in lines[i + 1:]:
            st = nxt.strip()
            if not st:
                continue
            if m.group(1) == "class":
                if st.startswith("class "):
                    break
            elif _re.match(r"(@|def |class )", st):
                break
            if terminated and _re.search(r"\b%s\b" % _re.escape(name), st):
                return True
            if st.split()[0].rstrip(":") in TERMINATORS:
                terminated = True
    return False


def _reindent_python(lines):
    out = []
    stack = []  # (kind, level)
    ALIGN = ("else", "elif", "except", "finally")
    TOP = ("def", "class")
    for raw in lines:
        line = raw.rstrip("\n").rstrip("\r")
        if not line.strip():
            out.append("")
            continue
        stripped = line.strip()
        first = _first_word(stripped)
        code_no_comment = _strip_comment(stripped).rstrip()
        opens = code_no_comment.endswith(":") or code_no_comment.endswith("{")
        if stripped.startswith("@"):
            # decorators align with following def; don't pop
            level = len(stack)
            out.append("    " * level + stripped)
            continue
        if first in TOP:
            while stack and stack[-1][0] != "class":
                stack.pop()
            if first == "class":
                while stack and stack[-1][0] == "class":
                    stack.pop()
            level = len(stack)
            out.append("    " * level + stripped)
            if opens:
                stack.append(("class" if first == "class" else "block", level))
            continue
        if first in ALIGN:
            # align with opener
            if stack:
                stack.pop()
            level = len(stack)
            out.append("    " * level + stripped)
            if opens:
                stack.append(("block", level))
            continue
        # ordinary line
        level = len(stack)
        out.append("    " * level + stripped)
        if opens:
            stack.append(("block", level))
    return out


def _simple_reindent(lines):
    out = []
    indent = 0
    # stack to pop on dedent: store original indent of openers
    opener_orig_indents = []
    # rebuild from ':' openers; pop when a line's original indent <= opener original indent
    for raw in lines:
        line = raw.rstrip("\n").rstrip("\r")
        if not line.strip():
            out.append(""); continue
        stripped = line.strip()
        first = _first_word(stripped)
        orig_indent = _indent_of(line)
        code_no_comment = _strip_comment(stripped).rstrip()
        opens = code_no_comment.endswith(":") or code_no_comment.endswith("{")
        if first in ALIGN_OPENERS:
            indent = max(0, indent - 1)
            out.append("    " * indent + stripped)
            indent += 1
            if opens:
                pass
            # align handled; continue
            continue
        # dedent: pop openers whose original indent >= this line's original indent
        while opener_orig_indents and orig_indent <= opener_orig_indents[-1] and not first in ALIGN_OPENERS:
            opener_orig_indents.pop(); indent = max(0, indent - 1)
        out.append("    " * indent + stripped)
        if opens:
            opener_orig_indents.append(orig_indent); indent += 1
    return out


def _half_starts_known(text):
    s = text.strip()
    if not s:
        return False
    first = s.split()[0]
    base = first.split("(")[0].rstrip(".").split(".")[-1]
    return base in KNOWN_CALL_OR_KEYWORD or first in KNOWN_CALL_OR_KEYWORD


def split_joined_statements(line):
    """Conservative split of one line holding two statements joined by 2+ spaces.

    Only applied by callers when ast.parse of whole block fails before and
    succeeds after. Here returns split halves if BOTH halves begin with a known
    call/keyword; otherwise returns [line].
    """
    # find 2+ space separator not inside strings
    in_str = None
    i = 0
    n = len(line)
    while i < n - 1:
        ch = line[i]
        if in_str:
            if ch == in_str and line[i - 1] != "\\":
                in_str = None
        elif ch in ("'", '"'):
            in_str = ch
        elif ch == " " and line[i + 1] == " ":
            left = line[:i].rstrip()
            right = line[i:].lstrip()
            if left and right and _half_starts_known(left) and _half_starts_known(right):
                lead = line[:len(line) - len(line.lstrip(" \t"))]
                left_content = left.strip()
                right_content = right.strip()
                return [lead + left_content, lead + right_content]
        i += 1
    return [line]


def split_joined_statements_in_block(lines):
    """Apply split_joined_statements only if ast.parse fails before & succeeds after."""
    text = "\n".join(lines)
    try:
        ast.parse(text)
        return lines  # already parses; don't split
    except SyntaxError:
        pass
    out = []
    for line in lines:
        out.extend(split_joined_statements(line))
    try:
        ast.parse("\n".join(out))
        return out
    except SyntaxError:
        return lines


def normalize_block(code, language="python", noise_indexes=None, apply_noise_removal=False):
    """Return (repaired_code, warnings, removed_noise_indexes).

    Python only re-indent; never re-indent other languages. Noise paragraphs
    are listed; removal happens only when apply_noise_removal=True.
    """
    warnings = []
    lines = code.split("\n")
    is_python = (language or "").lower() in ("python", "py", "python3")
    removed = []
    if noise_indexes and apply_noise_removal:
        # indexes are line positions in `code`; the caller passes this only after the user confirmed
        removed = sorted({i for i in noise_indexes if 0 <= i < len(lines)})
        lines = [ln for i, ln in enumerate(lines) if i not in set(removed)]
        code = "\n".join(lines)
    if is_python:
        repaired, w = repair_python_indent(lines)
        warnings.extend(w)
        repaired = split_joined_statements_in_block(repaired)
        return "\n".join(repaired), warnings, removed
    return code, warnings, removed
