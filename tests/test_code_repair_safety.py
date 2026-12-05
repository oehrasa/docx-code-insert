"""Flattened Python must not be silently re-scoped: keep the original with a warning."""
from code_repair import REPAIR_WARNING, repair_python_indent

def test_call_after_function_keeps_module_scope():
    lines = ["def f():", "return 1", "print(f())"]
    repaired, warnings = repair_python_indent(lines)
    # whatever the indentation, the last statement must stay at module scope
    last = [l for l in repaired if l.strip() == "print(f())"][0]
    assert not last.startswith(" "), repaired
    # or, if it can't be determined, the original comes back with a warning
    if repaired == lines:
        assert REPAIR_WARNING in warnings

def test_call_after_class_keeps_module_scope():
    lines = ["class C:", "def m(self):", "return 1", "c = C()"]
    repaired, warnings = repair_python_indent(lines)
    last = [l for l in repaired if l.strip() == "c = C()"][0]
    assert not last.startswith(" "), repaired
