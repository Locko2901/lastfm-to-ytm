"""Custom Babel extractor for JavaScript files.

Extracts _("...") and _('...') calls from JS source files, and N_("...") (a text a table defines for
the catalog, translated with _() where it is shown).
"""

from __future__ import annotations

import bisect
import re
from collections.abc import Iterator
from typing import Any

_MSG_RE = re.compile(
    r"""\b(N_|_)\(\s*"""
    r"""(?:"""
    r'''"((?:[^"\\]|\\.)*)"'''  # double-quoted
    r"""|"""
    r"""'((?:[^'\\]|\\.)*)'"""  # single-quoted
    r""")"""
)


def extract_js(fileobj: Any, _keywords: Any, _comment_tags: Any, options: Any) -> Iterator[tuple[int, str, str, list[str]]]:
    """Yield (lineno, funcname, message, comments) from a JS file.

    The whole file is searched at once, so a call the formatter wrapped (``_(`` at the end of one line,
    the text on the next) is found too. Its line is the line of ``_(``.
    """
    encoding = options.get("encoding", "utf-8")
    raw = fileobj.read()
    source = raw.decode(encoding) if isinstance(raw, bytes) else raw
    line_starts = [0] + [i + 1 for i, char in enumerate(source) if char == "\n"]
    for match in _MSG_RE.finditer(source):
        msg = match.group(2) or match.group(3)
        if msg:
            msg = msg.replace('\\"', '"').replace("\\'", "'").replace("\\n", "\n")
            yield bisect.bisect_right(line_starts, match.start()), match.group(1), msg, []
