import pytest

pytest.importorskip("flask")

import web.services.env as env_mod
from web.services.env import parse_env_file, update_env_file


def _point_env_file(monkeypatch, tmp_path, contents: str | None = None):
    env_file = tmp_path / ".env"
    if contents is not None:
        env_file.write_text(contents, encoding="utf-8")
    monkeypatch.setattr(env_mod, "ENV_FILE", env_file)
    return env_file


def test_parse_missing_file_returns_empty(monkeypatch, tmp_path):
    _point_env_file(monkeypatch, tmp_path)
    assert parse_env_file() == {}


def test_parse_basic_pairs(monkeypatch, tmp_path):
    _point_env_file(monkeypatch, tmp_path, "AUDIOSCROBBLER_USER=alice\nLIMIT=50\n")
    assert parse_env_file() == {"AUDIOSCROBBLER_USER": "alice", "LIMIT": "50"}


def test_parse_skips_comments_and_blanks(monkeypatch, tmp_path):
    _point_env_file(monkeypatch, tmp_path, "# a comment\n\nLIMIT=10\n")
    assert parse_env_file() == {"LIMIT": "10"}


def test_parse_strips_inline_comment(monkeypatch, tmp_path):
    _point_env_file(monkeypatch, tmp_path, "LIMIT=10 # max tracks\n")
    assert parse_env_file() == {"LIMIT": "10"}


def test_parse_preserves_hash_without_space(monkeypatch, tmp_path):
    _point_env_file(monkeypatch, tmp_path, "ACCENT=#ff0000\n")
    assert parse_env_file() == {"ACCENT": "#ff0000"}


def test_parse_comment_right_after_equals_is_empty(monkeypatch, tmp_path):
    _point_env_file(monkeypatch, tmp_path, "WEBHOOK_URL=# DEPRECATED (e.g. https://ntfy.sh/mytopic)\nB=#\tnote\n")
    assert parse_env_file() == {"WEBHOOK_URL": "", "B": ""}


def test_update_after_comment_right_after_equals_keeps_comment(monkeypatch, tmp_path):
    env_file = _point_env_file(monkeypatch, tmp_path, "WEBHOOK_URL=# DEPRECATED\n")
    update_env_file({"WEBHOOK_URL": "https://ntfy.sh/t"})
    assert env_file.read_text(encoding="utf-8").strip() == "WEBHOOK_URL=https://ntfy.sh/t # DEPRECATED"
    assert parse_env_file() == {"WEBHOOK_URL": "https://ntfy.sh/t"}


def test_update_existing_key_in_place(monkeypatch, tmp_path):
    env_file = _point_env_file(monkeypatch, tmp_path, "LIMIT=10\nAUDIOSCROBBLER_USER=alice\n")
    update_env_file({"LIMIT": "99"})
    assert parse_env_file() == {"LIMIT": "99", "AUDIOSCROBBLER_USER": "alice"}
    assert env_file.read_text(encoding="utf-8").splitlines()[0] == "LIMIT=99"


def test_update_preserves_inline_comment(monkeypatch, tmp_path):
    env_file = _point_env_file(monkeypatch, tmp_path, "LIMIT=10 # max tracks\n")
    update_env_file({"LIMIT": "42"})
    assert env_file.read_text(encoding="utf-8").strip() == "LIMIT=42 # max tracks"


def test_update_appends_new_key(monkeypatch, tmp_path):
    _point_env_file(monkeypatch, tmp_path, "LIMIT=10\n")
    update_env_file({"NEW_KEY": "value"})
    parsed = parse_env_file()
    assert parsed["LIMIT"] == "10"
    assert parsed["NEW_KEY"] == "value"


def test_update_puts_a_new_key_on_its_own_line_after_a_last_line_without_newline(monkeypatch, tmp_path):
    env_file = _point_env_file(monkeypatch, tmp_path, "LIMIT=10")
    update_env_file({"NEW_KEY": "value", "OTHER": "2"})
    assert env_file.read_text(encoding="utf-8") == "LIMIT=10\nNEW_KEY=value\nOTHER=2\n"
    assert parse_env_file() == {"LIMIT": "10", "NEW_KEY": "value", "OTHER": "2"}


def test_parse_reads_a_quoted_hash_value_whole(monkeypatch, tmp_path):
    _point_env_file(monkeypatch, tmp_path, "PLAYLIST_NAME=\"Mix # 1\" # mine\nTIMEZONE='Europe/Berlin'\n")
    assert parse_env_file() == {"PLAYLIST_NAME": "Mix # 1", "TIMEZONE": "Europe/Berlin"}


def test_update_quotes_a_value_only_when_it_would_not_read_back_the_same(monkeypatch, tmp_path):
    from dotenv import dotenv_values

    env_file = _point_env_file(monkeypatch, tmp_path, "PLAYLIST_NAME=Recents (auto) # the main playlist\nLIMIT=10\n")
    update_env_file({"PLAYLIST_NAME": "Mix # 1", "LIMIT": "20", "PLAYLIST_DESCRIPTION": " padded "})
    assert env_file.read_text(encoding="utf-8") == 'PLAYLIST_NAME="Mix # 1" # the main playlist\nLIMIT=20\nPLAYLIST_DESCRIPTION=" padded "\n'
    expected = {"PLAYLIST_NAME": "Mix # 1", "LIMIT": "20", "PLAYLIST_DESCRIPTION": " padded "}
    assert parse_env_file() == expected
    assert dotenv_values(env_file) == expected


def test_update_creates_file_when_absent(monkeypatch, tmp_path):
    _point_env_file(monkeypatch, tmp_path)
    update_env_file({"LIMIT": "5"})
    assert parse_env_file() == {"LIMIT": "5"}


def test_update_preserves_comment_lines(monkeypatch, tmp_path):
    env_file = _point_env_file(monkeypatch, tmp_path, "# header comment\nLIMIT=10\n")
    update_env_file({"LIMIT": "20"})
    assert env_file.read_text(encoding="utf-8").splitlines()[0] == "# header comment"


def test_parse_reads_export_lines(monkeypatch, tmp_path):
    _point_env_file(monkeypatch, tmp_path, "export LIMIT=5 # max tracks\nexport WEBHOOK_URL=\n")
    assert parse_env_file() == {"LIMIT": "5", "WEBHOOK_URL": ""}


def test_update_rewrites_an_export_line_in_place(monkeypatch, tmp_path):
    env_file = _point_env_file(monkeypatch, tmp_path, "export LIMIT=5 # max tracks\nB=1\n")
    env_file.chmod(0o644)
    inode = env_file.stat().st_ino
    update_env_file({"LIMIT": "7"})
    assert env_file.read_text(encoding="utf-8") == "export LIMIT=7 # max tracks\nB=1\n"
    assert env_file.stat().st_ino == inode
    assert env_file.stat().st_mode & 0o777 == 0o600


def test_the_generated_secret_key_is_written_in_place_for_its_owner_only(monkeypatch, tmp_path):
    from web.app import _ensure_secret_key

    monkeypatch.delenv("FLASK_SECRET_KEY", raising=False)
    env_file = _point_env_file(monkeypatch, tmp_path, "LIMIT=5\n")
    env_file.chmod(0o644)
    inode = env_file.stat().st_ino

    key = _ensure_secret_key(env_file)

    assert parse_env_file() == {"LIMIT": "5", "FLASK_SECRET_KEY": key}
    assert env_file.stat().st_ino == inode
    assert env_file.stat().st_mode & 0o777 == 0o600


def test_an_exported_secret_key_is_read(monkeypatch, tmp_path):
    from web.app import _ensure_secret_key

    monkeypatch.delenv("FLASK_SECRET_KEY", raising=False)
    env_file = _point_env_file(monkeypatch, tmp_path, "export FLASK_SECRET_KEY=abc123\n")
    assert _ensure_secret_key(env_file) == "abc123"
    assert env_file.read_text(encoding="utf-8") == "export FLASK_SECRET_KEY=abc123\n"
