"""I-01: domain/ must not import the MCP framework (constitution Principle VIII)."""

import ast
from pathlib import Path

import pytest

DOMAIN_DIR = Path(__file__).resolve().parents[2] / "src" / "a11y_audit" / "domain"
BANNED = {"fastmcp", "mcp"}


def _imported_top_level_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    return names


@pytest.mark.parametrize("path", sorted(DOMAIN_DIR.rglob("*.py")), ids=lambda p: str(p.relative_to(DOMAIN_DIR)))
def test_i01_domain_has_no_mcp_imports(path: Path) -> None:
    assert not (_imported_top_level_modules(path) & BANNED), f"{path.name} imports the MCP framework"
