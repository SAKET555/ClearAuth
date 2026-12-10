"""`core/` must stay free of LLM, network and database code, so its tests need no key and run fast."""

import ast
from pathlib import Path

ALLOWED = {
    *("collections", "dataclasses", "enum", "hashlib", "json", "pathlib", "re", "typing", "unicodedata"),
    *("core", "pydantic"),
}
CORE = Path(__file__).parent.parent / "core"


def test_core_imports_only_allowed_modules() -> None:
    for path in CORE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            for name in names:
                assert name.split(".")[0] in ALLOWED, f"{path.name} imports {name}"
