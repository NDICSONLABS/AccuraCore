from __future__ import annotations

import ast
import textwrap
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "accura"
MIN_RUN = 10


def _uncomment(run: list[str]) -> str:
    body: list[str] = []
    for line in run:
        stripped = line.lstrip()
        remainder = stripped[1:]
        if remainder.startswith(" "):
            remainder = remainder[1:]
        body.append(remainder)
    return textwrap.dedent("\n".join(body))


def _comment_runs(text: str) -> list[tuple[int, list[str]]]:
    runs: list[tuple[int, list[str]]] = []
    current: list[str] = []
    start = 0
    for number, line in enumerate(text.splitlines(), start=1):
        if line.strip().startswith("#"):
            if not current:
                start = number
            current.append(line)
            continue
        if len(current) >= MIN_RUN:
            runs.append((start, current))
        current = []
    if len(current) >= MIN_RUN:
        runs.append((start, current))
    return runs


def test_no_commented_out_definitions() -> None:
    """A commented copy of a class or function beside the live one is dead code.

    Repeatedly caused duplicate-definition and stale-copy defects. Explanatory
    comments cannot parse as a module containing def/class, so prose is safe.
    """
    violations: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for start, run in _comment_runs(text):
            try:
                tree = ast.parse(_uncomment(run))
            except SyntaxError:
                continue
            if any(
                isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
                for node in tree.body
            ):
                rel = path.relative_to(SRC)
                violations.append(f"{rel}:{start} ({len(run)} commented lines)")
    assert not violations, "Commented-out definitions found:\n" + "\n".join(violations)
