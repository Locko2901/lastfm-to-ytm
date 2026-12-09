"""Every name a JS module exports is used somewhere in the app: in a module (its own included) or a template."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
EXPORT = re.compile(r"^export (?:async )?(?:function|const|let|class) (\w+)", re.MULTILINE)


def test_no_module_exports_a_name_nothing_uses():
    modules = [path for path in (WEB / "static" / "js").rglob("*.js") if "dist" not in path.parts]
    app = [*modules, *(WEB / "templates").rglob("*.html")]
    words = Counter(word for path in app for word in re.findall(r"\w+", path.read_text(encoding="utf-8")))
    exported = [(path.name, name) for path in modules for name in EXPORT.findall(path.read_text(encoding="utf-8"))]
    # The export itself is one mention; a use is any other.
    unused = [(module, name) for module, name in exported if words[name] == 1]
    assert unused == []
