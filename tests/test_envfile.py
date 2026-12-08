"""The one ``.env`` line reader and writer (``src.envfile``), and the parsers that use it agreeing."""

from __future__ import annotations

import logging
import os
import stat
from datetime import UTC, datetime

import pytest

import src.config as config_mod
from src.config import Settings
from src.envfile import add_line, backup_env, missing_keys, read_env, set_value, split_line, write_env
from src.migration import migrate_install


@pytest.mark.parametrize(
    ("line", "parts"),
    [
        ("ACCENT=#ff0000", ("ACCENT", "#ff0000", "")),
        ('ACCENT="#ff0000"', ("ACCENT", '"#ff0000"', "")),
        ("SCALE=c#major", ("SCALE", "c#major", "")),
        ("LIMIT=10 # max tracks", ("LIMIT", "10", " # max tracks")),
        ("LIMIT=10\t# max tracks", ("LIMIT", "10", "\t# max tracks")),
        ("LIMIT=10\t#tab # space", ("LIMIT", "10", "\t#tab # space")),
        ("WEBHOOK_URL=", ("WEBHOOK_URL", "", "")),
        ("WEBHOOK_URL=# DEPRECATED", ("WEBHOOK_URL", "", " # DEPRECATED")),
        ("WEBHOOK_URL=     # DEPRECATED", ("WEBHOOK_URL", "", " # DEPRECATED")),
        ("export KEY=", ("KEY", "", "")),
        ("export LIMIT=5 # max", ("LIMIT", "5", " # max")),
        ("  LIMIT = 5  \r\n", ("LIMIT", "5", "")),
        ("export=1", ("export", "1", "")),
        ("# LIMIT=5", ("", "", "")),
        ("", ("", "", "")),
        ("no equals sign", ("", "", "")),
    ],
)
def test_split_line(line, parts):
    assert split_line(line) == parts


@pytest.mark.parametrize(
    ("line", "value", "expected"),
    [
        ("LIMIT=10\n", "20", "LIMIT=20\n"),
        ("export LIMIT=10 # max\r\n", "20", "export LIMIT=20 # max\r\n"),
        ("WEBHOOK_URL=# DEPRECATED", "https://ntfy.sh/t", "WEBHOOK_URL=https://ntfy.sh/t # DEPRECATED\n"),
        ("ACCENT=#ff0000\n", "#00ff00", "ACCENT=#00ff00\n"),
    ],
)
def test_set_value_keeps_the_key_the_comment_and_the_line_ending(line, value, expected):
    assert set_value(line, value) == expected


@pytest.mark.parametrize(
    ("lines", "line", "expected"),
    [
        ([], "B=2\n", ["B=2\n"]),
        (["A=1\n"], "B=2\n", ["A=1\n", "B=2\n"]),
        (["A=1"], "B=2\n", ["A=1\n", "B=2\n"]),
        (["A=1"], "B=2\r\n", ["A=1\r\n", "B=2\r\n"]),
        (["A=1"], "B=2", ["A=1\n", "B=2"]),
    ],
)
def test_add_line_puts_the_line_on_its_own(lines, line, expected):
    add_line(lines, line)
    assert lines == expected


def test_read_env_in_file_order_last_one_wins(tmp_path):
    path = tmp_path / ".env"
    path.write_text("# header\nA=1\n\nexport B=2 # inline\nC=three\nA=4\n", encoding="utf-8")
    assert read_env(path) == {"A": "4", "B": "2", "C": "three"}
    assert list(read_env(path)) == ["A", "B", "C"]


def test_read_env_of_a_missing_file_is_empty(tmp_path):
    assert read_env(tmp_path / "nope") == {}


def test_a_file_that_cannot_be_read_is_not_taken_for_an_empty_one(tmp_path):
    unreadable = tmp_path / ".env"
    unreadable.mkdir()  # there, but read_text fails
    example = tmp_path / ".env.example"
    example.write_text("A=1\n", encoding="utf-8")
    with pytest.raises(OSError):
        read_env(unreadable)
    assert missing_keys(unreadable, example) == [], "the start check never raises"


def test_write_env_writes_in_place_for_its_owner_only(tmp_path):
    path = tmp_path / ".env"
    path.write_text("A=1\n", encoding="utf-8")
    path.chmod(0o644)
    inode = path.stat().st_ino

    write_env(path, "A=2\r\nB=3\r\n")

    assert path.read_bytes() == b"A=2\r\nB=3\r\n"
    assert path.stat().st_ino == inode, "a Docker single-file mount needs the same inode"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_missing_keys_in_the_example_order(tmp_path):
    env, example = tmp_path / ".env", tmp_path / ".env.example"
    env.write_text("export A=1\nC=\n", encoding="utf-8")
    example.write_text("A=1\nB=2\nC=3\nD=#4\n", encoding="utf-8")
    assert missing_keys(env, example) == ["B", "D"]


def test_missing_keys_is_empty_without_either_file(tmp_path):
    env, example = tmp_path / ".env", tmp_path / ".env.example"
    example.write_text("A=1\n", encoding="utf-8")
    assert missing_keys(env, example) == []
    env.write_text("B=1\n", encoding="utf-8")
    example.unlink()
    assert missing_keys(env, example) == []


ENV_TEXT = "export LISTENBRAINZ_USER=me\nPLAYLIST_DESCRIPTION=#1 hits\nPLAYLIST_NAME=   # set later\nLIMIT=40 # tracks\n"
EXPECTED = {"LISTENBRAINZ_USER": "me", "PLAYLIST_DESCRIPTION": "#1 hits", "PLAYLIST_NAME": "", "LIMIT": "40"}


def test_the_app_reads_a_hash_value_and_export_like_the_settings_page(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text(ENV_TEXT, encoding="utf-8")
    monkeypatch.setattr(config_mod, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(os, "environ", {k: v for k, v in os.environ.items() if k not in {*EXPECTED, "SCROBBLE_SOURCE"}})

    settings = Settings.from_env()

    assert read_env(env) == EXPECTED
    assert settings.listenbrainz_user == "me"
    assert settings.playlist_description == "#1 hits"
    assert settings.limit == 40


def test_the_migration_reads_a_hash_value(tmp_path):
    env, runtime = tmp_path / ".env", tmp_path / "runtime"
    env.write_text("LASTFM_USER=alice\nLASTFM_API_KEY=#k3y\nPLAYLIST_NAME=Mine\n", encoding="utf-8")

    report = migrate_install(env_file=env, runtime_dir=runtime)

    assert report.source == "lastfm", "an API key that starts with # is a key, not an empty value"


def test_the_start_warning_counts_export_lines(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(config_mod, "PROJECT_ROOT", tmp_path)
    (tmp_path / ".env").write_text("export A=1\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text("A=1\n", encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        config_mod.warn_env_incomplete()
    assert not caplog.records


def _stamp(name: str) -> datetime:
    return datetime.strptime(name.rsplit("-", 2)[-2] + name.rsplit("-", 1)[-1], "%Y%m%d%H%M%S").replace(tzinfo=UTC)


def test_backup_env_goes_to_runtime_backups_for_its_owner_only(tmp_path):
    env = tmp_path / ".env"
    env.write_text("A=1\n", encoding="utf-8")

    backup = backup_env(env, tmp_path / "runtime", "env-before-v3")

    assert backup.parent == tmp_path / "runtime" / "backups"
    assert backup.name.startswith("env-before-v3-")
    assert abs((_stamp(backup.name) - datetime.now(UTC)).total_seconds()) < 120, "the time in the name is UTC"
    assert backup.read_text(encoding="utf-8") == "A=1\n"
    assert stat.S_IMODE(backup.stat().st_mode) == 0o600
    assert stat.S_IMODE(backup.parent.stat().st_mode) == 0o700


def test_backup_env_falls_back_next_to_env(tmp_path):
    env = tmp_path / ".env"
    env.write_text("A=1\n", encoding="utf-8")
    (tmp_path / "runtime").write_text("not a folder", encoding="utf-8")

    backup = backup_env(env, tmp_path / "runtime", ".env.bak")

    assert backup.parent == tmp_path
    assert backup.name.startswith(".env.bak-")
    assert backup.read_text(encoding="utf-8") == "A=1\n"


def test_backup_env_raises_when_nothing_can_be_written(tmp_path):
    with pytest.raises(OSError):
        backup_env(tmp_path / "missing" / ".env", tmp_path / "runtime", ".env.bak")


def test_an_old_env_with_tag_sleep_between_still_works_without_a_warning(tmp_path, monkeypatch, caplog):
    env, example = tmp_path / ".env", tmp_path / ".env.example"
    env.write_text("LISTENBRAINZ_USER=me\nTAG_SLEEP_BETWEEN=0.25                 # Delay between tag API calls in seconds\n", encoding="utf-8")
    example.write_text("LISTENBRAINZ_USER=\n", encoding="utf-8")
    monkeypatch.setattr(config_mod, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(os, "environ", {k: v for k, v in os.environ.items() if k not in {"LISTENBRAINZ_USER", "SCROBBLE_SOURCE"}})

    with caplog.at_level(logging.WARNING):
        settings = Settings.from_env()
        config_mod.warn_env_incomplete()

    assert settings.listenbrainz_user == "me"
    assert not hasattr(settings, "tag_sleep_between")
    assert caplog.records == []
