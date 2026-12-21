r"""``.env`` lines: the one reader and writer for every part of the app that opens the file.

A line is read the way python-dotenv reads it, since python-dotenv is what
loads ``.env`` into the environment:

- ``KEY=value`` sets ``KEY``; so does ``export KEY=value``. A blank line, a
  ``#`` comment or a line without ``=`` sets nothing.
- An unquoted value ends at a ``#`` with whitespace before it
  (``KEY=value # note``). A ``#`` glued to text is part of the value:
  ``ACCENT=#ff0000`` is ``#ff0000``.
- A quoted value (``'...'`` or ``"..."``) is read whole, ``#`` and all, with
  python-dotenv's escapes (``\'`` and ``\\`` in single quotes; also
  ``\"``, ``\n``, ``\t`` and the like in double quotes). After the closing
  quote only a comment may follow; a line with anything else sets nothing.

One difference, kept on purpose: a ``#`` and whitespace right after the ``=``
(``KEY=# note``) is an empty value with a comment, where python-dotenv reads
``# note``. Import defaults once wrote such lines into ``.env`` files, and the
app has read them as empty since (see ``comment_only``).

The file is always written in place: Docker mounts ``.env`` as a single file,
and a rename onto that mount fails.
"""

from __future__ import annotations

import codecs
import contextlib
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

# Whitespace within a line, python-dotenv's ``[^\S\r\n]``.
_WS = r"[^\S\r\n]"
_ASSIGNMENT = re.compile(rf"{_WS}*(?:export{_WS}+)?+(?:'(?P<quoted_key>[^']+)'|(?P<key>[^=#\s]+)){_WS}*=(?P<gap>{_WS}*)")
_QUOTED = {
    "'": re.compile(r"'((?:\\.|[^'\\])*)'"),
    '"': re.compile(r'"((?:\\.|[^"\\])*)"'),
}
_ESCAPES = {
    "'": re.compile(r"\\[\\']"),
    '"': re.compile(r"\\[\\'\"abfnrtv]"),
}
_AFTER_QUOTE = re.compile(rf"{_WS}*(?:#.*)?")
_UNQUOTED_COMMENT = re.compile(r"\s+#")


class _Parsed(NamedTuple):
    key: str
    value: str
    comment: str
    value_start: int


def comment_only(value: str) -> bool:
    """Whether ``value``, as it stands right after a ``=``, is a comment and no value: a ``#`` and whitespace (``KEY=# note``).

    python-dotenv hands such a line to the environment as ``# note``, so the
    settings read from the environment drop it with this check too.
    """
    return value[:2] in ("# ", "#\t")


def _unescape(quote: str, text: str) -> str:
    return _ESCAPES[quote].sub(lambda match: codecs.decode(match.group(0), "unicode-escape"), text)


def _comment_at(text: str, start: int) -> str:
    """The comment that starts with the ``#`` at ``start`` of ``text``, with one whitespace character before it (a space when it had none)."""
    return text[start - 1 :] if start > 0 and text[start - 1].isspace() else " " + text[start:]


def _parse(body: str) -> _Parsed | None:
    """Read one line without its ending; None when it sets nothing."""
    match = _ASSIGNMENT.match(body)
    if match is None:
        return None
    key = match["quoted_key"] or match["key"]
    start = match.end("gap")
    rest = body[start:]
    if rest[:1] in _QUOTED:
        quoted = _QUOTED[rest[0]].match(rest)
        if quoted is None:
            return None
        after = rest[quoted.end() :]
        if _AFTER_QUOTE.fullmatch(after) is None:
            return None
        hash_at = after.find("#")
        comment = "" if hash_at < 0 else _comment_at(after, hash_at)
        return _Parsed(key, _unescape(rest[0], quoted[1]), comment, match.end() - len(match["gap"]))
    if rest.startswith("#") and (match["gap"] or comment_only(rest)):
        return _Parsed(key, "", _comment_at(body, start), match.end() - len(match["gap"]))
    cut = _UNQUOTED_COMMENT.search(rest)
    if cut is None:
        return _Parsed(key, rest.rstrip(), "", match.end() - len(match["gap"]))
    return _Parsed(key, rest[: cut.start()].rstrip(), _comment_at(rest, cut.end() - 1), match.end() - len(match["gap"]))


def split_line(line: str) -> tuple[str, str, str]:
    """Split a ``.env`` line into ``(key, value, comment)``; the key is empty when the line sets nothing.

    The value is what the app gets (quotes and escapes resolved); the comment
    starts with whitespace, so it can be put back after another value.
    """
    parsed = _parse(line.rstrip("\r\n"))
    if parsed is None:
        return "", "", ""
    return parsed.key, parsed.value, parsed.comment


def format_value(value: str) -> str:
    """``value`` as it is written after a ``=``: as it is when a line reads it back the same, else in double quotes.

    So ``a # b``, a value with spaces at either end, one that starts with a
    quote and one with a line break are quoted; everything else is written as
    it always was.
    """
    if "\n" not in value and "\r" not in value and split_line(f"K={value}") == ("K", value, ""):
        return value
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")
    return f'"{escaped}"'


def set_value(line: str, value: str) -> str:
    """``line`` with its value replaced; what stands before the ``=``, the comment and the line ending stay (a newline is added when it had none).

    ``line`` sets a key; ``value`` is written with ``format_value``.
    """
    body = line.rstrip("\r\n")
    ending = line[len(body) :] or "\n"
    parsed = _parse(body)
    if parsed is None:
        raise ValueError(f"not a .env assignment: {body!r}")
    return f"{body[: parsed.value_start]}{format_value(value)}{parsed.comment}{ending}"


def add_line(lines: list[str], line: str) -> None:
    """Append ``line`` (with its line ending) to a file's ``lines`` on a line of its own.

    A last line without a line ending gets ``line``'s first, so a new key is
    never glued onto the value before it.
    """
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += line[len(line.rstrip("\r\n")) :] or "\n"
    lines.append(line)


def read_env(path: Path) -> dict[str, str]:
    """The keys ``path`` sets with their values, in file order (the last one wins).

    Empty when there is no such file; a file that is there but can't be read
    raises ``OSError``, so that nobody takes it for an empty one.
    """
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        key, value, _ = split_line(line)
        if key:
            values[key] = value
    return values


def write_env(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` in place (the file keeps its inode), readable by its owner only: it holds secrets."""
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    with contextlib.suppress(OSError):
        path.chmod(0o600)


def missing_keys(env_file: Path, example_file: Path) -> list[str]:
    """The keys ``example_file`` sets and ``env_file`` doesn't, in the example's order.

    Empty when either file is missing (a missing ``.env`` is a first-time
    setup, which the app handles on its own) or can't be read: every process
    checks this on start, so it never raises.
    """
    if not env_file.exists() or not example_file.exists():
        return []
    try:
        current = read_env(env_file)
        return [key for key in read_env(example_file) if key not in current]
    except OSError:
        return []


def backup_env(env_file: Path, runtime_dir: Path, label: str) -> Path:
    """Copy ``env_file`` to ``<runtime_dir>/backups/<label>-<UTC time>`` and return the copy.

    The folder is readable by its owner only (0700), and so is the copy (0600):
    ``.env`` holds secrets. Where that folder can't be written (Docker's
    ``runtime`` volume is the writable place, but a CLI install may differ), the
    copy goes next to ``env_file``. Raises ``OSError`` when neither works.
    """
    name = f"{label}-{datetime.now(UTC):%Y%m%d-%H%M%S}"
    backups = runtime_dir / "backups"
    try:
        backups.mkdir(parents=True, exist_ok=True)
        backups.chmod(0o700)
        target = Path(shutil.copy2(env_file, backups / name))
    except OSError:
        target = Path(shutil.copy2(env_file, env_file.with_name(name)))
    with contextlib.suppress(OSError):
        target.chmod(0o600)
    return target
