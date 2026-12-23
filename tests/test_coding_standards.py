"""CODING_STANDARDS.md: no code may re-parse an error's `message` or `hint` to recover structured data."""

import ast
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
TEXT_FIELDS = {"message", "hint"}
SPLITTERS = {"split", "rsplit", "partition", "rpartition", "splitlines"}
REGEX_READERS = {"search", "match", "fullmatch", "findall", "finditer", "split"}


def _names_text_field(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and node.value in TEXT_FIELDS


def _is_error_text(node: ast.AST) -> bool:
    match node:
        case ast.Attribute(attr=attr):
            return attr in TEXT_FIELDS
        case ast.Subscript(slice=key):
            return _names_text_field(key)
        case ast.Call(func=ast.Attribute(attr="get"), args=[key, *_]) if _names_text_field(key):
            return True
        case ast.Call(func=ast.Attribute(value=receiver)):
            return _is_error_text(receiver)
        case ast.BinOp(left=left, right=right):
            return _is_error_text(left) or _is_error_text(right)
        case ast.BoolOp(values=values):
            return any(map(_is_error_text, values))
    return False


def _parsed_lines(source: str) -> list[int]:
    return [
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and (
            (node.func.attr in SPLITTERS and _is_error_text(node.func.value))
            or (node.func.attr in REGEX_READERS and any(map(_is_error_text, node.args)))
        )
    ]


@pytest.mark.parametrize(
    "source",
    [
        'payload["hint"].split(", ")',
        "error.message.strip().partition(':')",
        '(error.hint or "").splitlines()',
        'payload.get("hint").split()',
        're.findall(r"\\d+", error.hint)',
        'PATTERN.search(payload["message"])',
    ],
)
def test_parsing_an_error_text_is_caught(source):
    assert _parsed_lines(source) == [1]


@pytest.mark.parametrize(
    "source",
    ['assert "Narnia" not in payload["message"] + payload["hint"]', "reply.message.content.split()", "line.split()"],
)
def test_other_uses_are_allowed(source):
    assert _parsed_lines(source) == []


def test_no_code_parses_an_error_text():
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.py"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    files = [ROOT / name for name in listed if (ROOT / name).exists()]
    assert files
    found = [f"{f.relative_to(ROOT)}:{line}" for f in files for line in _parsed_lines(f.read_text())]
    assert not found, f"put the data in a field such as `candidates` instead of parsing text: {found}"
