"""No en or em dashes in the app's text, the docs or the translations.

The app, the docs and both catalogs (the .po files under web/translations) use colons, full stops,
commas or a middle dot instead. The only dashes allowed are the ones that match dashes in track
titles (data, not our text): one line each in the files listed in ALLOWED.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCANNED = ("web", "src", "docs")
# The characters themselves and the ways code and HTML spell them.
DASHES = ("\u2013", "\u2014", "\\u2013", "\\u2014", "&ndash;", "&mdash;", "&#8211;", "&#8212;")
SKIPPED_SUFFIXES = {".mo", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".woff", ".woff2", ".ttf"}
SKIPPED_DIRS = {"__pycache__", "node_modules"}
# File: how many lines in it may hold a dash.
ALLOWED = {
    "src/search/normalization.py": 1,  # RE_DASH
    "src/playlist/sync.py": 1,  # "Artist", en dash, "Title" in YouTube titles
}


def _text_files():
    for top in SCANNED:
        for path in sorted((ROOT / top).rglob("*")):
            if not path.is_file() or path.suffix.lower() in SKIPPED_SUFFIXES:
                continue
            if SKIPPED_DIRS.intersection(path.relative_to(ROOT).parts):
                continue
            try:
                yield path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue


def test_no_en_or_em_dashes():
    scanned, found = [], []
    for rel, text in _text_files():
        scanned.append(rel)
        lines = [f"{rel}:{n}: {line.strip()}" for n, line in enumerate(text.splitlines(), 1) if any(d in line for d in DASHES)]
        if len(lines) > ALLOWED.get(rel, 0):
            found += lines
    assert any(rel.endswith(".po") for rel in scanned), "the scan should include the translation catalogs"
    assert not found, "En or em dashes found; use a colon, a full stop, a comma or ' · ' instead:\n" + "\n".join(found)
