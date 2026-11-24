from __future__ import annotations

import ast
from pathlib import Path

MODULES_DIR = Path(__file__).resolve().parents[2] / "src" / "accura" / "modules"
INTERNAL_LAYERS = {"domain", "application", "infrastructure", "api"}
OUTER_LAYERS = {"api", "infrastructure"}
FORBIDDEN_IN_DOMAIN = {
    "pyramid",
    "sqlalchemy",
    "alembic",
    "python_accounting",
    "ziggurat_foundations",
    "accura.platform",
}


def _imported_modules(tree: ast.AST) -> list[str]:
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.append(node.module)
    return found


def test_modules_package_exists() -> None:
    assert MODULES_DIR.is_dir()


def test_module_boundaries() -> None:
    modules = [d.name for d in MODULES_DIR.iterdir() if d.is_dir()]
    violations: list[str] = []
    for module_dir in MODULES_DIR.iterdir():
        if not module_dir.is_dir():
            continue
        for py_file in module_dir.rglob("*.py"):
            if py_file.name == "public.py":
                continue
            parts = py_file.relative_to(MODULES_DIR).parts
            layer = parts[1] if len(parts) > 2 else ""
            rel = py_file.relative_to(MODULES_DIR.parent.parent)
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for imported in _imported_modules(tree):
                seg = imported.split(".")
                if imported.startswith("accura.modules."):
                    target = seg[2] if len(seg) > 2 else ""
                    target_layer = seg[3] if len(seg) > 3 else ""
                    if (
                        target in modules
                        and target != module_dir.name
                        and target_layer in INTERNAL_LAYERS
                    ):
                        violations.append(f"{rel}: cross-module internal '{imported}'")
                    if layer == "application" and target_layer in OUTER_LAYERS:
                        violations.append(f"{rel}: application imports outer '{imported}'")
                if layer == "domain":
                    for forbidden in FORBIDDEN_IN_DOMAIN:
                        if imported == forbidden or imported.startswith(forbidden + "."):
                            violations.append(f"{rel}: domain imports '{imported}'")
                if imported.startswith("python_accounting") and not (
                    module_dir.name == "accounting" and "infrastructure" in parts
                ):
                    violations.append(f"{rel}: python_accounting outside adapter")
    assert not violations, "Boundary violations:\n" + "\n".join(violations)
