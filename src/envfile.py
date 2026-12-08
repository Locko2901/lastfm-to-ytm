"""``.env`` lines: the one reader and writer for every part of the app that opens the file.

A line sets a key when it has a ``=`` and is neither blank nor a ``#`` comment;
``export KEY=value`` sets ``KEY``. A comment after the value starts at a ``#``
with whitespace before it (``KEY=value # note``), or at a ``# `` right after the
``=`` (``KEY=# note`` is an empty value with a comment). A ``#`` glued to text
is part of the value: ``ACCENT=#ff0000`` is ``#ff0000``.

The file is always written in place: Docker mounts ``.env`` as a single file,
and a rename onto that mount fails.
"""

from __future__ import annotations

import contextlib
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

_COMMENT = re.compile(r"[ \t]#")
_EXPORT = re.compile(r"export[ \t]+")


def split_value(raw: str) -> tuple[str, str]:
    """Split the text after a key's ``=`` into ``(value, comment)``.

    The value keeps its spaces (callers strip it). The comment starts with
    whitespace, so it can be put back after another value.
    """
    if raw[:2] in ("# ", "#\t"):
        return "", " " + raw
    match = _COMMENT.search(raw)
    if match is None:
        return raw, ""
    return raw[: match.start()], raw[match.start() :]


def split_line(line: str) -> tuple[str, str, str]:
    """Split a ``.env`` line into ``(key, value, comment)``; the key is empty when the line sets nothing."""
    body = line.rstrip("\r\n")
    stripped = body.strip()
    if not stripped or stripped.startswith("#") or "=" not in stripped:
        return "", "", ""
    key, _, raw = body.partition("=")
    key = key.strip()
    export = _EXPORT.match(key)
    if export:
        key = key[export.end() :]
    value, comment = split_value(raw)
    return key, value.strip(), comment


def set_value(line: str, value: str) -> str:
    """``line`` with its value replaced; what stands before the ``=``, the comment and the line ending stay (a newline is added when it had none)."""
    body = line.rstrip("\r\n")
    ending = line[len(body) :] or "\n"
    before, _, raw = body.partition("=")
    return f"{before}={value}{split_value(raw)[1]}{ending}"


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
