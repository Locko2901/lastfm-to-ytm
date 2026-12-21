"""No en or em dashes in any tracked text file: code, tests, docs, the translations, config and CI.

We use colons, full stops, commas or a middle dot instead. The only dashes allowed are data, not our
text: the character class that matches dashes in track titles, and a real YouTube title in the
screenshot fixture, one line each in the files listed in ALLOWED.
"""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
EN_DASH, EM_DASH = chr(0x2013), chr(0x2014)
# The characters themselves and the ways code and HTML spell them (built here so this file holds none).
DASHES = (EN_DASH, EM_DASH, "\\" + "u2013", "\\" + "u2014", "&" + "ndash;", "&" + "mdash;", "&#" + "8211;", "&#" + "8212;")
SKIPPED_SUFFIXES = {".mo", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".woff", ".woff2", ".ttf", ".zip", ".db"}
# File: how many lines in it may hold a dash.
ALLOWED = {
    "src/search/normalization.py": 1,  # RE_DASH
    "tests/screenshots/fixtures/cache/.search_cache.json": 1,  # a YouTube title as YouTube spells it
}


def _tracked_files() -> list[str]:
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("needs a git checkout to list the tracked files")
    return sorted(name for name in out.decode("utf-8").split("\0") if name)


def _text_files():
    for rel in _tracked_files():
        path = ROOT / rel
        if path.is_symlink() or not path.is_file() or path.suffix.lower() in SKIPPED_SUFFIXES:
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue
        try:
            yield rel, data.decode("utf-8")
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
    assert "tests/test_no_dashes.py" in scanned, "the scan should include the tests"
    assert not found, "En or em dashes found; use a colon, a full stop, a comma or ' · ' instead:\n" + "\n".join(found)
