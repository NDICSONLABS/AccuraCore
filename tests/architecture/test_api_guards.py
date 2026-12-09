from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "accura"
MODULES = SRC / "modules"


def _string_env(tree: ast.AST) -> dict[str, str]:
    env: dict[str, str] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if (
            isinstance(target, ast.Name)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            env[target.id] = node.value.value
    return env


def _pattern_text(node: ast.expr, env: dict[str, str]) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        out = ""
        for part in node.values:
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                out += part.value
            elif isinstance(part, ast.FormattedValue) and isinstance(part.value, ast.Name):
                out += env.get(part.value.id, "{}")
            else:
                out += "{}"
        return out
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _pattern_text(node.left, env) + _pattern_text(node.right, env)
    return ""


def _route_patterns() -> dict[str, str]:
    paths = list((SRC / "composition").glob("*.py")) + list(MODULES.rglob("*routes.py"))
    patterns: dict[str, str] = {}
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        env = _string_env(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or len(node.args) < 2:
                continue
            func = node.func
            if not isinstance(func, ast.Attribute) or func.attr != "add_route":
                continue
            name = node.args[0]
            if isinstance(name, ast.Constant) and isinstance(name.value, str):
                text = _pattern_text(node.args[1], env)
                if text:
                    patterns[name.value] = text
    return patterns


def _called_names(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            target = child.func
            if isinstance(target, ast.Name):
                names.add(target.id)
            elif isinstance(target, ast.Attribute):
                names.add(target.attr)
    return names


def _authorization_calls(node: ast.AST) -> list[tuple[str, int]]:
    """(helper name, positional argument count) for each authorization call.

    authorize(request, permission, org_id)              -> 3 args, org only
    authorize(request, permission, org_id, entity_id)   -> 4 args, org and entity
    authorize_entity(request, permission, entity_id)    -> entity scoped by design
    """
    found: list[tuple[str, int]] = []
    for child in ast.walk(node):
        if (
            isinstance(child, ast.Call)
            and isinstance(child.func, ast.Name)
            and child.func.id in {"authorize", "authorize_entity"}
        ):
            found.append((child.func.id, len(child.args)))
    return found


def _view_configs(fn: ast.FunctionDef) -> list[ast.Call]:
    found: list[ast.Call] = []
    for decorator in fn.decorator_list:
        if (
            isinstance(decorator, ast.Call)
            and isinstance(decorator.func, ast.Name)
            and decorator.func.id == "view_config"
        ):
            found.append(decorator)
    return found


def _keyword(call: ast.Call, name: str) -> ast.expr | None:
    for kw in call.keywords:
        if kw.arg == name:
            return kw.value
    return None


def test_every_entity_scoped_view_authorizes_the_entity() -> None:
    """Mandate §5: never trust a client-supplied entity id without authorization.

    An entity-scoped route must either use authorize_entity, or pass the entity id
    as the fourth positional argument to authorize. Authorizing only the
    organization on an entity-scoped route is an IDOR gap and still fails.
    """
    patterns = _route_patterns()
    violations: list[str] = []
    for path in sorted(MODULES.rglob("views.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            for call in _view_configs(node):
                route_node = _keyword(call, "route_name")
                if not isinstance(route_node, ast.Constant):
                    continue
                route = route_node.value
                if not isinstance(route, str):
                    continue
                if "{entity_id}" not in patterns.get(route, ""):
                    continue
                authorized = any(
                    name == "authorize_entity" or (name == "authorize" and argc >= 4)
                    for name, argc in _authorization_calls(node)
                )
                if not authorized:
                    rel = path.relative_to(SRC)
                    violations.append(f"{rel}:{node.lineno} {node.name} ({route})")
    assert not violations, "Entity-scoped views without entity authorization:\n" + "\n".join(
        violations
    )


def test_every_document_posting_allocates_an_official_number() -> None:
    """D-11: a use case that posts to the ledger must participate in numbering."""
    violations: list[str] = []
    for path in sorted(MODULES.rglob("application/manage_*.py")):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef) or node.name != "post":
                continue
            segment = ast.get_source_segment(source, node) or ""
            if "_ledger.post" not in segment:
                continue
            if "assign_official_number" not in _called_names(node):
                rel = path.relative_to(SRC)
                violations.append(f"{rel}:{node.lineno} {node.name}")
    assert not violations, "Posting use cases without numbering:\n" + "\n".join(violations)
