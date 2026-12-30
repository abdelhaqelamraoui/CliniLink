"""The dependency rule: inner layers know nothing of the outer ones."""

import ast
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[2] / "app"
FRAMEWORKS = ("fastapi", "starlette", "sqlalchemy", "httpx", "aio_pika", "pydantic", "jwt")


def imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            found.add(node.module or "")
    return found


@pytest.mark.parametrize(
    ("layer", "allowed"),
    [("domain", ("app.domain",)), ("application", ("app.domain", "app.application"))],
)
def test_inner_layers_import_only_inwards(layer, allowed):
    for path in (APP / layer).rglob("*.py"):
        for name in imports(path):
            assert name.split(".")[0] not in FRAMEWORKS, f"{path.name} imports {name}"
            assert name.split(".")[0] != "app" or name.startswith(allowed), (
                f"{path.name} imports {name}"
            )
