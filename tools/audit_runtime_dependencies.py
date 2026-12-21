"""Report third-party imports that are not declared as runtime dependencies.

Run locally, where every package is installed, so import names can be resolved
to distribution names. Read-only: writes nothing and changes nothing.
"""

from __future__ import annotations

import ast
import re
import sys
import tomllib
from importlib.metadata import packages_distributions
from pathlib import Path

SRC = Path("src/accura")
PYPROJECT = Path("pyproject.toml")
_SPEC_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _declared() -> set[str]:
    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    names: set[str] = set()
    for spec in data.get("project", {}).get("dependencies", []):
        match = _SPEC_NAME.match(str(spec))
        if match:
            names.add(_norm(match.group(1)))
    return names


def _import_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                found.add(node.module.split(".")[0])
    return found


def main() -> None:
    declared = _declared()
    mapping = packages_distributions()
    runtime: dict[str, set[str]] = {}
    test_only: dict[str, set[str]] = {}

    for path in sorted(SRC.rglob("*.py")):
        bucket = test_only if "tests" in path.parts else runtime
        for root in _import_roots(path):
            if root in sys.stdlib_module_names or root == "accura":
                continue
            bucket.setdefault(root, set()).add(str(path))

    missing = 0
    print("=== runtime imports (outside tests) ===")
    for root in sorted(runtime):
        dists = mapping.get(root, [])
        if not dists:
            print(f"UNRESOLVED  {root}  (not installed locally?)")
            missing += 1
            continue
        covered = any(_norm(d) in declared for d in dists)
        mark = "ok" if covered else "MISSING"
        if not covered:
            missing += 1
        print(f"{mark:10}  {root}  ->  {', '.join(sorted(dists))}")
        if not covered:
            for example in sorted(runtime[root])[:3]:
                print(f"            imported by {example}")

    print()
    print("=== test-only imports (dev extras are acceptable) ===")
    for root in sorted(test_only):
        if root in runtime:
            continue
        dists = mapping.get(root, [])
        print(f"            {root}  ->  {', '.join(sorted(dists)) or 'unresolved'}")

    print()
    print(f"runtime import roots not covered by [project] dependencies: {missing}")


if __name__ == "__main__":
    main()