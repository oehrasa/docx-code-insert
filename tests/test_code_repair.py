"""Round 8 item 8.5: code_repair.py."""
import ast

import insert_highlighted_code as engine
from code_repair import (
    REPAIR_WARNING,
    normalize_block,
    repair_python_indent,
    split_joined_statements,
    split_joined_statements_in_block,
)

SYNTHETIC_LOST = [
    "class Foo:",
    "def a(self):",
    "return 1",
    "def b(self):",
    "return 2",
]

JS = ["function f(){", "return 1;", "}", "const x=2;"]


def test_synthetic_python_reindents_parses_and_roundtrips():
    repaired, warnings = repair_python_indent(SYNTHETIC_LOST)
    assert warnings == []
    text = "\n".join(repaired)
    ast.parse(text)  # parses
    # round-trip through the engine produces a valid insertable block
    blocks = engine.tokenize_lines(text, "python")
    assert blocks
    reparsed, w2 = repair_python_indent(text.split("\n"))
    assert "\n".join(reparsed) == text  # round-trips stable


def test_colon_opens_block_and_align_else_elif_except_finally():
    lines = ["if x:", "y()", "else:", "z()"]
    repaired, w = repair_python_indent(lines)
    ast.parse("\n".join(repaired))
    txt = "\n".join(repaired)
    assert "else:" in txt
    # else aligns with if (same indent)
    ifl = [l for l in repaired if l.strip() == "if x:"][0]
    el = [l for l in repaired if l.strip() == "else:"][0]
    assert (len(ifl) - len(ifl.lstrip())) == (len(el) - len(el.lstrip()))
    # try/except/finally align
    t = repair_python_indent(["try:", "a()", "except:", "b()", "finally:", "c()"])[0]
    ast.parse("\n".join(t))


def test_unrepairable_returns_original_plus_warning():
    bad = ["def f(:", "    return", "}}}", "   x = ", "class"]
    repaired, warnings = repair_python_indent(bad)
    assert repaired == bad
    assert REPAIR_WARNING in warnings
    assert warnings == ["indentation could not be repaired, review manually"]


def test_javascript_is_never_reindented():
    out, warnings, removed = normalize_block("\n".join(JS), language="javascript")
    assert out == "\n".join(JS)
    assert warnings == []


def test_decorators_align_with_following_def():
    lines = ["class C:", "@deco", "def m(self):", "return 1"]
    repaired, w = repair_python_indent(lines)
    ast.parse("\n".join(repaired))  # parses
    assert any("@deco" in l for l in repaired)


def test_split_joined_statements_conservative_and_gated_on_ast():
    line = "print(1)    print(2)"
    halves = split_joined_statements(line)
    assert halves == ["print(1)", "print(2)"]
    # already-parses block not split
    out = split_joined_statements_in_block(["print(1)", "print(2)"])
    assert out == ["print(1)", "print(2)"]
    # not split when halves aren't known calls/keywords
    assert split_joined_statements("hello    world") == ["hello    world"]
    # not split when already parses
    assert split_joined_statements_in_block(["x = 1    # comment two  spaces"]) == ["x = 1    # comment two  spaces"]


def test_normalize_lists_noise_and_removes_only_after_confirmation():
    code = "def f():\n    Page header text\n    return 1\n    Page header text"
    kept, _, removed = normalize_block(code, language="python", noise_indexes=[1, 3], apply_noise_removal=False)
    assert removed == [] and "Page header text" in kept          # nothing is removed without confirmation
    out, _, removed = normalize_block(code, language="python", noise_indexes=[1, 3, 99], apply_noise_removal=True)
    assert removed == [1, 3] and out == "def f():\n    return 1"      # out-of-range indexes are ignored


def test_noise_removal_also_applies_to_other_languages():
    code = "int main() {\nFooter 3\n  return 0;\n}"
    out, _, removed = normalize_block(code, language="c", noise_indexes=[1], apply_noise_removal=True)
    assert removed == [1] and out == "int main() {\n  return 0;\n}"
