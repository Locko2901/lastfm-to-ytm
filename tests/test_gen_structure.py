"""The Project Structure tree in docs/development.md (scripts/gen_structure.py) does not depend on local state."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "gen_structure.py"


@pytest.fixture
def gen_structure(monkeypatch):
    spec = importlib.util.spec_from_file_location("gen_structure", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "gen_structure", module)  # its dataclass looks itself up there
    spec.loader.exec_module(module)
    return module


def checkout(root: Path) -> Path:
    """A small project as a fresh clone has it: no runtime/, no legacy cache/."""
    root.mkdir()
    (root / "run.py").write_text('"""CLI entrypoint."""\n', encoding="utf-8")
    for package, doc in (("src", "Core sync engine"), ("src/cache", "Cache layer")):
        (root / package).mkdir(parents=True)
        (root / package / "__init__.py").write_text(f'"""{doc}."""\n', encoding="utf-8")
    (root / "config").mkdir()
    return root


def tree(gen_structure, monkeypatch, root: Path) -> str:
    monkeypatch.setattr(gen_structure, "ROOT", root)
    return gen_structure.build_block()


def test_a_fresh_clone_and_a_used_checkout_give_the_same_tree(gen_structure, monkeypatch, tmp_path):
    fresh = tree(gen_structure, monkeypatch, checkout(tmp_path / "fresh"))
    used = checkout(tmp_path / "used")
    for leftover in ("runtime", "cache", "htmlcov"):
        (used / leftover).mkdir()
    assert tree(gen_structure, monkeypatch, used) == fresh
    assert "runtime/" in fresh
    assert "cache/" in fresh  # src/cache/, a package, is still listed
    assert "htmlcov" not in fresh
