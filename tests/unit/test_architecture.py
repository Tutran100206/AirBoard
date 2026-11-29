"""Enforce inward dependencies across all implemented modules (NF-01)."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[2] / "src" / "airboard"


@pytest.mark.parametrize("layer", ["domain", "application", "infrastructure", "presentation"])
def test_import_boundaries(layer: str) -> None:
    allowed = {
        "domain": {"domain"},
        "application": {"application", "domain"},
        "infrastructure": {"infrastructure", "application", "domain", "config"},
        "presentation": {"presentation", "application", "domain"},
    }
    for path in (SOURCE / layer).glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            modules = []
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 0, f"Use explicit absolute layer imports: {path}"
                modules = [node.module or ""]
            for module in modules:
                parts = module.split(".")
                if parts[0] == "airboard" and len(parts) > 1:
                    assert parts[1] in allowed[layer], f"Forbidden dependency: {path} -> {module}"
                elif layer in {"domain", "application"}:
                    assert parts[0] in sys.stdlib_module_names, (
                        f"External dependency: {path} -> {module}"
                    )
