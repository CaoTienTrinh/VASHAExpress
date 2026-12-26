"""Enforce direct dependency boundaries without starting either service."""
import ast
import unittest
from importlib.util import resolve_name
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = {
    "app.accounts": ("app.analytics",),
    "app.analytics": ("app.accounts", "app.persistence", "sqlalchemy", "psycopg"),
    "app.accounts.application": (
        "app.accounts.api", "app.accounts.repository", "app.persistence",
        "fastapi", "sqlalchemy", "psycopg",
    ),
    "app.analytics.application": (
        "app.analytics.adapter", "app.analytics.router", "fastapi", "httpx",
    ),
    "app.core": ("app.accounts", "app.analytics"),
    "app.persistence": ("app.accounts", "app.analytics"),
}


def imports(path):
    package = ".".join(path.parent.relative_to(ROOT).parts)
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            module = resolve_name("." * node.level + (node.module or ""), package)
            for alias in node.names:
                yield node.lineno, f"{module}.{alias.name}"


def inside(module, prefix):
    return module == prefix or module.startswith(prefix + ".")


class ArchitectureTests(unittest.TestCase):
    def test_dependency_boundaries(self):
        violations = []
        for path in sorted((ROOT / "app").rglob("*.py")):
            relative = path.relative_to(ROOT)
            module = ".".join(relative.with_suffix("").parts)
            for line, imported in imports(path):
                for layer, forbidden in RULES.items():
                    if inside(module, layer) and any(inside(imported, dep) for dep in forbidden):
                        violations.append(f"{relative}:{line} {layer} cannot import {imported}")
        self.assertFalse(violations, "\n".join(violations))
