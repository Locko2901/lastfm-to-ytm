import dataclasses
import json
import os

import pytest

import src.config as config_mod
from src.config import (
    Settings,
    _parse_privacy,
    _parse_session_hours,
    _str_to_bool,
    _str_to_float,
    _str_to_int,
    _strip_inline_comment,
    invalid_scrobbler_interval,
    load_custom_playlists,
    parse_scrobbler_idle_minutes,
    parse_scrobbler_poll_minutes,
)
from src.envfile import read_env


def test_strip_inline_comment_keeps_a_hash_python_dotenv_left_in_the_value():
    """python-dotenv takes the comments off; a ``#`` it leaves was inside quotes (``NAME="a # b"``)."""
    assert _strip_inline_comment("a # b") == "a # b"
    assert _strip_inline_comment(" value\t# not a comment ") == "value\t# not a comment"


def test_strip_inline_comment_full_line_comment():
    assert _strip_inline_comment("# just a comment") is None
    assert _strip_inline_comment("#\tjust a comment") is None


def test_strip_inline_comment_none():
    assert _strip_inline_comment(None) is None


def test_strip_inline_comment_empty_after_strip():
    assert _strip_inline_comment("   ") is None


def test_strip_inline_comment_preserves_hash_without_space():
    assert _strip_inline_comment("c#major") == "c#major"


def test_strip_inline_comment_keeps_a_value_starting_with_hash():
    assert _strip_inline_comment("#ff0000") == "#ff0000"
    assert _strip_inline_comment("#") == "#"


def test_str_to_bool_truthy_values():
    for val in ("1", "true", "T", "yes", "y", "on", "TRUE"):
        assert _str_to_bool(val) is True


def test_str_to_bool_falsy_values():
    for val in ("0", "false", "no", "off", "anything"):
        assert _str_to_bool(val) is False


def test_str_to_bool_none_uses_default():
    assert _str_to_bool(None, default=True) is True
    assert _str_to_bool(None, default=False) is False


def test_str_to_int_valid():
    assert _str_to_int("42", 0) == 42


def test_str_to_int_invalid_uses_default():
    assert _str_to_int("not-a-number", 7) == 7


def test_str_to_int_none_uses_default():
    assert _str_to_int(None, 5) == 5


def test_str_to_float_valid():
    assert _str_to_float("0.25", 1.0) == 0.25


def test_str_to_float_invalid_uses_default():
    assert _str_to_float("abc", 2.5) == 2.5


def test_parse_privacy_explicit_values():
    assert _parse_privacy("PUBLIC") == "PUBLIC"
    assert _parse_privacy("unlisted") == "UNLISTED"
    assert _parse_privacy("Private") == "PRIVATE"


def test_parse_privacy_boolean_backcompat_true():
    assert _parse_privacy("true") == "PUBLIC"
    assert _parse_privacy("1") == "PUBLIC"
    assert _parse_privacy("yes") == "PUBLIC"


def test_parse_privacy_boolean_backcompat_false():
    assert _parse_privacy("false") == "PRIVATE"
    assert _parse_privacy("0") == "PRIVATE"
    assert _parse_privacy("off") == "PRIVATE"


def test_parse_privacy_none_uses_default():
    assert _parse_privacy(None, "PRIVATE") == "PRIVATE"


def test_parse_privacy_unknown_uses_default():
    assert _parse_privacy("maybe", "UNLISTED") == "UNLISTED"


@pytest.fixture
def clean_env(monkeypatch):
    """Isolate from_env from the real .env and OS environment.

    from_env calls load_dotenv(..., override=True), which would otherwise pull
    in the developer's actual .env and clobber the values set here.
    """
    monkeypatch.setattr(config_mod, "load_dotenv", lambda *_a, **_k: None)
    prefixes = (
        "LASTFM_",
        "AUDIOSCROBBLER_",
        "LISTENBRAINZ_",
        "SOURCE_",
        "LOCAL_HISTORY_",
        "PLAYLIST_",
        "WEEKLY_",
        "RECENCY_",
        "TAG_",
        "HISTORY_",
        "WEBHOOK_",
        "CACHE_",
        "AUTO_",
        "CUSTOM_PLAYLISTS",
        "SCROBBLER_",
    )
    extras = {
        "MAKE_PUBLIC",
        "LIMIT",
        "DEDUPLICATE",
        "SLEEP_BETWEEN_SEARCHES",
        "USE_ANON_SEARCH",
        "EARLY_TERMINATION_SCORE",
        "USE_RECENCY_WEIGHTING",
        "MAX_RAW_SCROBBLES",
        "LOG_LEVEL",
        "API_MAX_RETRIES",
        "SEARCH_MAX_WORKERS",
        "BACKFILL_PASSES",
        "YTM_AUTH_PATH",
        "TIMEZONE",
        "SCROBBLE_SOURCE",
        "FORCE_IPV4",
        "USE_LOCAL_HISTORY_DB",
        "USE_LOCAL_LASTFM_DB",
    }
    for key in list(__import__("os").environ):
        if key.startswith(prefixes) or key in extras:
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("AUDIOSCROBBLER_USER", "alice")
    monkeypatch.setenv("AUDIOSCROBBLER_API_KEY", "secret-key")
    return monkeypatch


def test_from_env_requires_credentials(monkeypatch):
    monkeypatch.setattr(config_mod, "load_dotenv", lambda *_a, **_k: None)
    monkeypatch.delenv("AUDIOSCROBBLER_USER", raising=False)
    monkeypatch.delenv("AUDIOSCROBBLER_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        Settings.from_env()


def test_from_env_of_an_empty_environment_is_the_dataclass_defaults(monkeypatch):
    monkeypatch.setattr(config_mod, "load_dotenv", lambda *_a, **_k: None)
    monkeypatch.setattr(os, "environ", {"LISTENBRAINZ_USER": "me"})
    assert Settings.from_env() == dataclasses.replace(Settings(), listenbrainz_user="me")


@pytest.mark.usefixtures("clean_env")
def test_from_env_defaults():
    settings = Settings.from_env()
    assert settings.audioscrobbler_user == "alice"
    assert settings.limit == 100
    assert settings.deduplicate is True
    assert settings.privacy == "PRIVATE"
    assert settings.weekly_keep_weeks == 2


def test_from_env_make_public_sets_privacy(clean_env):
    clean_env.setenv("MAKE_PUBLIC", "true")
    assert Settings.from_env().privacy_status == "PUBLIC"


def test_from_env_playlist_privacy_sets_privacy(clean_env):
    clean_env.setenv("PLAYLIST_PRIVACY", "unlisted")
    assert Settings.from_env().privacy_status == "UNLISTED"


def test_from_env_playlist_privacy_takes_precedence_over_make_public(clean_env):
    clean_env.setenv("PLAYLIST_PRIVACY", "PUBLIC")
    clean_env.setenv("MAKE_PUBLIC", "PRIVATE")
    assert Settings.from_env().privacy_status == "PUBLIC"


def test_from_env_make_public_boolean_warns(clean_env, caplog):
    clean_env.setenv("MAKE_PUBLIC", "true")
    with caplog.at_level("WARNING"):
        Settings.from_env()
    assert any("deprecated" in r.message.lower() for r in caplog.records)


def test_from_env_make_public_string_does_not_warn(clean_env, caplog):
    clean_env.setenv("MAKE_PUBLIC", "PUBLIC")
    with caplog.at_level("WARNING"):
        Settings.from_env()
    assert not any("deprecated" in r.message.lower() for r in caplog.records)


def test_from_env_recency_play_weight_clamped(clean_env):
    clean_env.setenv("RECENCY_PLAY_WEIGHT", "5.0")
    assert Settings.from_env().recency_play_weight == 0.7


def test_from_env_recency_min_plays_floor(clean_env):
    clean_env.setenv("RECENCY_MIN_PLAYS", "0")
    assert Settings.from_env().recency_min_plays == 1


DEFAULT_HOURS = (1, 2)


def test_parse_session_hours_valid():
    assert _parse_session_hours("9-23", DEFAULT_HOURS) == (9, 23)
    assert _parse_session_hours("22-4", DEFAULT_HOURS) == (22, 4)
    assert _parse_session_hours("0-0", DEFAULT_HOURS) == (0, 0)


def test_parse_session_hours_invalid_uses_default():
    assert _parse_session_hours(None, DEFAULT_HOURS) == DEFAULT_HOURS
    assert _parse_session_hours("", DEFAULT_HOURS) == DEFAULT_HOURS
    assert _parse_session_hours("9", DEFAULT_HOURS) == DEFAULT_HOURS
    assert _parse_session_hours("9-24", DEFAULT_HOURS) == DEFAULT_HOURS
    assert _parse_session_hours("-1-5", DEFAULT_HOURS) == DEFAULT_HOURS
    assert _parse_session_hours("a-b", DEFAULT_HOURS) == DEFAULT_HOURS


@pytest.mark.usefixtures("clean_env")
def test_from_env_recency_new_defaults():
    settings = Settings.from_env()
    assert settings.recency_normalization == "linear"
    assert settings.recency_velocity_weight == 0.0
    assert settings.recency_session_weighting is False
    assert settings.recency_session_start == 9
    assert settings.recency_session_end == 23
    assert settings.recency_session_timezone == "UTC"


def test_from_env_recency_normalization_valid(clean_env):
    clean_env.setenv("RECENCY_NORMALIZATION", "LOG")
    assert Settings.from_env().recency_normalization == "log"


def test_from_env_recency_normalization_invalid_falls_back(clean_env):
    clean_env.setenv("RECENCY_NORMALIZATION", "bogus")
    assert Settings.from_env().recency_normalization == "linear"


def test_from_env_recency_velocity_weight_clamped(clean_env):
    clean_env.setenv("RECENCY_VELOCITY_WEIGHT", "2.0")
    assert Settings.from_env().recency_velocity_weight == 0.0
    clean_env.setenv("RECENCY_VELOCITY_WEIGHT", "0.5")
    assert Settings.from_env().recency_velocity_weight == 0.5


def test_from_env_recency_session_hours_parsed(clean_env):
    clean_env.setenv("RECENCY_SESSION_WEIGHTING", "true")
    clean_env.setenv("RECENCY_SESSION_HOURS", "20-2")
    settings = Settings.from_env()
    assert settings.recency_session_weighting is True
    assert settings.recency_session_start == 20
    assert settings.recency_session_end == 2


def test_from_env_recency_session_timezone_falls_back_to_weekly(clean_env):
    clean_env.setenv("WEEKLY_TIMEZONE", "America/New_York")
    assert Settings.from_env().recency_session_timezone == "America/New_York"


def test_from_env_recency_session_timezone_explicit_wins(clean_env):
    clean_env.setenv("WEEKLY_TIMEZONE", "America/New_York")
    clean_env.setenv("RECENCY_SESSION_TIMEZONE", "Europe/Berlin")
    assert Settings.from_env().recency_session_timezone == "Europe/Berlin"


@pytest.mark.usefixtures("clean_env")
def test_from_env_timezone_default_is_utc():
    settings = Settings.from_env()
    assert settings.timezone == "UTC"
    assert settings.weekly_timezone == "UTC"
    assert settings.recency_session_timezone == "UTC"


def test_from_env_general_timezone_inherited_by_weekly_and_session(clean_env):
    clean_env.setenv("TIMEZONE", "Europe/Berlin")
    settings = Settings.from_env()
    assert settings.timezone == "Europe/Berlin"
    assert settings.weekly_timezone == "Europe/Berlin"
    assert settings.recency_session_timezone == "Europe/Berlin"


def test_from_env_weekly_timezone_overrides_general(clean_env):
    clean_env.setenv("TIMEZONE", "Europe/Berlin")
    clean_env.setenv("WEEKLY_TIMEZONE", "America/New_York")
    settings = Settings.from_env()
    assert settings.weekly_timezone == "America/New_York"
    assert settings.recency_session_timezone == "America/New_York"


def test_from_env_session_timezone_overrides_general(clean_env):
    clean_env.setenv("TIMEZONE", "Europe/Berlin")
    clean_env.setenv("RECENCY_SESSION_TIMEZONE", "Asia/Tokyo")
    settings = Settings.from_env()
    assert settings.recency_session_timezone == "Asia/Tokyo"
    assert settings.weekly_timezone == "Europe/Berlin"


def test_from_env_local_history_db_defaults(clean_env):
    clean_env.delenv("USE_LOCAL_HISTORY_DB", raising=False)
    settings = Settings.from_env()
    assert settings.use_local_history_db is False
    assert settings.local_history_db_file.endswith("listen_history.db")
    assert settings.local_history_db_max_scrobbles == 0


def test_from_env_local_history_db_enabled(clean_env):
    clean_env.setenv("USE_LOCAL_HISTORY_DB", "true")
    clean_env.setenv("LOCAL_HISTORY_DB_MAX_SCROBBLES", "5000")
    settings = Settings.from_env()
    assert settings.use_local_history_db is True
    assert settings.local_history_db_max_scrobbles == 5000


def test_from_env_reads_the_2x_names_when_the_new_ones_are_missing(clean_env):
    """A compose file's ``environment:`` may still carry 2.x names; the new name wins when both are set."""
    clean_env.delenv("AUDIOSCROBBLER_USER")
    clean_env.delenv("AUDIOSCROBBLER_API_KEY")
    clean_env.setenv("LASTFM_USER", "old-user")
    clean_env.setenv("LASTFM_API_KEY", "old-key")
    clean_env.setenv("USE_LOCAL_LASTFM_DB", "true")
    clean_env.setenv("LASTFM_LOCAL_DB_FILE", "/data/lastfm_history.db")
    clean_env.setenv("LASTFM_MAX_RETRIES", "9")
    clean_env.setenv("SOURCE_MAX_RETRIES", "2")
    settings = Settings.from_env()
    assert (settings.audioscrobbler_user, settings.audioscrobbler_api_key) == ("old-user", "old-key")
    assert settings.scrobble_source == "lastfm"
    assert settings.use_local_history_db is True
    assert settings.local_history_db_file == "/data/lastfm_history.db"
    assert settings.source_max_retries == 2


def test_default_playlist_name_names_no_source(clean_env):
    clean_env.delenv("PLAYLIST_NAME", raising=False)
    assert Settings.from_env().playlist_name == "Recents (auto)"


def test_from_env_max_raw_scrobbles_zero_means_unlimited(clean_env):
    clean_env.setenv("MAX_RAW_SCROBBLES", "0")
    assert Settings.from_env().max_raw_scrobbles == 999999


def test_from_env_invalid_log_level_falls_back(clean_env):
    clean_env.setenv("LOG_LEVEL", "verbose")
    assert Settings.from_env().log_level == "INFO"


def test_from_env_invalid_webhook_events_falls_back(clean_env):
    clean_env.setenv("WEBHOOK_EVENTS", "sometimes")
    assert Settings.from_env().webhook_events == "error"


def test_from_env_webhook_allow_private_default_false(clean_env):
    clean_env.delenv("WEBHOOK_ALLOW_PRIVATE", raising=False)
    assert Settings.from_env().webhook_allow_private is False


def test_from_env_webhook_allow_private_true(clean_env):
    clean_env.setenv("WEBHOOK_ALLOW_PRIVATE", "true")
    assert Settings.from_env().webhook_allow_private is True


def test_from_env_apprise_urls_empty_default(clean_env):
    clean_env.delenv("APPRISE_URLS", raising=False)
    assert Settings.from_env().apprise_urls == []


def test_from_env_apprise_urls_parsed_and_deduped(clean_env):
    clean_env.setenv("APPRISE_URLS", "discord://a/b, ntfy://host/topic discord://a/b")
    assert Settings.from_env().apprise_urls == ["discord://a/b", "ntfy://host/topic"]


def test_from_env_invalid_apprise_events_falls_back(clean_env):
    clean_env.setenv("APPRISE_EVENTS", "sometimes")
    assert Settings.from_env().apprise_events == "error"


@pytest.mark.usefixtures("clean_env")
def test_from_env_scrobbler_is_off_and_dry_by_default():
    settings = Settings.from_env()
    assert settings.scrobbler_enabled is False
    assert settings.scrobbler_dry_run is True
    assert settings.scrobbler_poll_minutes == 2
    assert settings.scrobbler_idle_minutes == 10
    assert settings.scrobbler_defer_to_realtime is True
    assert settings.scrobbler_db_file.endswith("scrobbler.db")
    assert settings.audioscrobbler_api_secret == ""
    assert settings.audioscrobbler_session_key == ""


def test_from_env_scrobbler_settings(clean_env):
    clean_env.setenv("SCROBBLER_ENABLED", "true")
    clean_env.setenv("SCROBBLER_DRY_RUN", "false")
    clean_env.setenv("SCROBBLER_POLL_MINUTES", "10")
    clean_env.setenv("SCROBBLER_IDLE_MINUTES", "15")
    clean_env.setenv("SCROBBLER_DEFER_TO_REALTIME", "false")
    clean_env.setenv("AUDIOSCROBBLER_API_SECRET", "shh")
    clean_env.setenv("AUDIOSCROBBLER_SESSION_KEY", "sk")
    clean_env.setenv("AUDIOSCROBBLER_SESSION_USER", "alice")
    settings = Settings.from_env()
    assert settings.scrobbler_enabled is True
    assert settings.scrobbler_dry_run is False
    assert settings.scrobbler_poll_minutes == 10
    assert settings.scrobbler_idle_minutes == 15
    assert settings.scrobbler_defer_to_realtime is False
    assert (settings.audioscrobbler_api_secret, settings.audioscrobbler_session_key, settings.audioscrobbler_session_user) == ("shh", "sk", "alice")
    assert "shh" not in repr(settings)
    assert "sk'" not in repr(settings)


@pytest.mark.usefixtures("clean_env")
def test_from_env_reads_env_lines_as_python_dotenv_and_the_settings_page_do(tmp_path, monkeypatch):
    """Comments after a value are python-dotenv's to drop; a quoted ``#`` stays; ``KEY=# note`` is empty."""
    import dotenv

    lines = {
        "PLAYLIST_DESCRIPTION": '"Mix # 1, the best" # shown on YouTube Music',
        "SCROBBLER_ENABLED": "true  # enable",
        "LIMIT": "100 # the limit",
        "RECENCY_HALF_LIFE_HOURS": "36.5\t# half life",
        "PLAYLIST_PRIVACY": "PUBLIC # share it",
        "RECENCY_SESSION_HOURS": "18-2 # my evenings",
        "WEEKLY_PLAYLIST_PREFIX": "# DEPRECATED",
        "TIMEZONE": "'Europe/Berlin' # home",
    }
    env_file = tmp_path / ".env"
    env_file.write_text("".join(f"{key}={value}\n" for key, value in lines.items()), encoding="utf-8")
    for key in lines:
        monkeypatch.setenv(key, "")  # load_dotenv writes os.environ itself: this puts it back afterwards
    monkeypatch.setattr(config_mod, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(config_mod, "load_dotenv", dotenv.load_dotenv)

    settings = Settings.from_env()

    assert settings.playlist_description == "Mix # 1, the best"
    assert settings.scrobbler_enabled is True
    assert settings.limit == 100
    assert settings.recency_half_life_hours == 36.5
    assert settings.privacy == "PUBLIC"
    assert (settings.recency_session_start, settings.recency_session_end) == (18, 2)
    assert settings.weekly_playlist_prefix is None
    assert settings.timezone == "Europe/Berlin"
    page = read_env(env_file)
    assert page["PLAYLIST_DESCRIPTION"] == settings.playlist_description
    assert page["WEEKLY_PLAYLIST_PREFIX"] == ""


@pytest.mark.parametrize(("raw", "expected"), [("0", 1), ("1", 1), ("-3", 1), ("61", 60), ("abc", 2), (None, 2), ("15", 15)])
def test_scrobbler_poll_minutes_are_clamped(raw, expected):
    assert parse_scrobbler_poll_minutes(raw) == expected


@pytest.mark.parametrize(
    ("raw", "fastest", "expected"),
    [(None, 2, 10), ("5", 2, 5), ("15", 2, 15), ("1", 2, 2), ("61", 2, 60), ("abc", 2, 10), ("5", 15, 15), (None, 20, 20)],
)
def test_scrobbler_idle_minutes_run_from_the_fastest_interval_to_an_hour(raw, fastest, expected):
    assert parse_scrobbler_idle_minutes(raw, fastest) == expected


@pytest.mark.usefixtures("clean_env")
def test_from_env_weekly_make_public_unset_is_none():
    assert Settings.from_env().weekly_privacy_status is None


def test_from_env_weekly_make_public_set(clean_env):
    clean_env.setenv("WEEKLY_MAKE_PUBLIC", "false")
    assert Settings.from_env().weekly_privacy_status == "PRIVATE"


def test_from_env_weekly_playlist_privacy_set(clean_env):
    clean_env.setenv("WEEKLY_PLAYLIST_PRIVACY", "unlisted")
    assert Settings.from_env().weekly_privacy_status == "UNLISTED"


def test_from_env_weekly_playlist_privacy_takes_precedence(clean_env):
    clean_env.setenv("WEEKLY_PLAYLIST_PRIVACY", "PUBLIC")
    clean_env.setenv("WEEKLY_MAKE_PUBLIC", "PRIVATE")
    assert Settings.from_env().weekly_privacy_status == "PUBLIC"


def test_from_env_weekly_make_public_boolean_warns(clean_env, caplog):
    clean_env.setenv("WEEKLY_MAKE_PUBLIC", "true")
    with caplog.at_level("WARNING"):
        Settings.from_env()
    assert any("deprecated" in r.message.lower() for r in caplog.records)


def test_load_custom_playlists_missing_file(tmp_path):
    assert load_custom_playlists(str(tmp_path / "nope.json")) == []


def test_load_custom_playlists_invalid_json(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{ not json", encoding="utf-8")
    assert load_custom_playlists(str(path)) == []


def test_load_custom_playlists_parses_entries(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps(
            {
                "playlists": [
                    {
                        "name": "Rock",
                        "tags": ["Rock", "Metal"],
                        "match": "all",
                        "limit": 30,
                        "blacklist": ["Bad Artist"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    configs = load_custom_playlists(str(path))
    assert len(configs) == 1
    cfg = configs[0]
    assert cfg.name == "Rock"
    assert cfg.tags == ("rock", "metal")
    assert cfg.match == "all"
    assert cfg.limit == 30
    assert cfg.blacklist == frozenset({"bad artist"})


def test_load_custom_playlists_parses_blacklist_artists(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps(
            {
                "playlists": [
                    {
                        "name": "Rock",
                        "tags": ["rock"],
                        "blacklist_artists": ["Unwanted Artist"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    cfg = load_custom_playlists(str(path))[0]
    assert cfg.blacklist_artists == frozenset({"unwanted artist"})


def test_load_custom_playlists_skips_entries_without_tags(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(json.dumps({"playlists": [{"name": "NoTags"}]}), encoding="utf-8")
    assert load_custom_playlists(str(path)) == []


def test_load_custom_playlists_invalid_match_defaults_to_any(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps({"playlists": [{"name": "P", "tags": ["x"], "match": "weird"}]}),
        encoding="utf-8",
    )
    assert load_custom_playlists(str(path))[0].match == "any"


def test_load_custom_playlists_parses_artist_playlist(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps(
            {
                "playlists": [
                    {
                        "name": "Faves",
                        "kind": "artists",
                        "artists": ["Radiohead", "Aphex Twin"],
                        "limit": 40,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    cfg = load_custom_playlists(str(path))[0]
    assert cfg.kind == "artists"
    assert cfg.artists == ("radiohead", "aphex twin")
    assert cfg.tags == ()
    assert cfg.limit == 40


def test_load_custom_playlists_skips_artist_playlist_without_artists(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps({"playlists": [{"name": "Faves", "kind": "artists"}]}),
        encoding="utf-8",
    )
    assert load_custom_playlists(str(path)) == []


def test_load_custom_playlists_invalid_kind_defaults_to_tags(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps({"playlists": [{"name": "P", "tags": ["x"], "kind": "weird"}]}),
        encoding="utf-8",
    )
    assert load_custom_playlists(str(path))[0].kind == "tags"


def test_load_custom_playlists_parses_discovery_playlist(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps(
            {
                "playlists": [
                    {
                        "name": "Discover",
                        "kind": "discovery",
                        "discovery_seed": "tracks",
                        "limit": 25,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    cfg = load_custom_playlists(str(path))[0]
    assert cfg.kind == "discovery"
    assert cfg.discovery_seed == "tracks"
    assert cfg.tags == ()
    assert cfg.artists == ()
    assert cfg.limit == 25


def test_load_custom_playlists_discovery_needs_only_a_name(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps({"playlists": [{"name": "Discover", "kind": "discovery"}]}),
        encoding="utf-8",
    )
    cfg = load_custom_playlists(str(path))[0]
    assert cfg.kind == "discovery"
    assert cfg.discovery_seed == "artists"


def test_load_custom_playlists_invalid_discovery_seed_defaults_to_artists(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps({"playlists": [{"name": "Discover", "kind": "discovery", "discovery_seed": "bogus"}]}),
        encoding="utf-8",
    )
    assert load_custom_playlists(str(path))[0].discovery_seed == "artists"


def test_load_custom_playlists_defaults_discovery_seed_auto_true(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps({"playlists": [{"name": "Discover", "kind": "discovery"}]}),
        encoding="utf-8",
    )
    cfg = load_custom_playlists(str(path))[0]
    assert cfg.discovery_seed_auto is True
    assert cfg.discovery_seed_artists == ()
    assert cfg.discovery_seed_tracks == ()


def test_load_custom_playlists_defaults_discovery_exclude_scrobbled_true(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps({"playlists": [{"name": "Discover", "kind": "discovery"}]}),
        encoding="utf-8",
    )
    assert load_custom_playlists(str(path))[0].discovery_exclude_scrobbled is True


def test_load_custom_playlists_parses_discovery_exclude_scrobbled_false(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps({"playlists": [{"name": "Discover", "kind": "discovery", "discovery_exclude_scrobbled": False}]}),
        encoding="utf-8",
    )
    assert load_custom_playlists(str(path))[0].discovery_exclude_scrobbled is False


def test_load_custom_playlists_parses_manual_discovery_seeds(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps(
            {
                "playlists": [
                    {
                        "name": "Discover Artists",
                        "kind": "discovery",
                        "discovery_seed": "artists",
                        "discovery_seed_auto": False,
                        "discovery_seed_artists": ["Radiohead", " ", "Aphex Twin"],
                    },
                    {
                        "name": "Discover Tracks",
                        "kind": "discovery",
                        "discovery_seed": "tracks",
                        "discovery_seed_auto": False,
                        "discovery_seed_tracks": [
                            {"artist": "Radiohead", "track": "Idioteque"},
                            {"artist": " ", "track": "skip"},
                            {"artist": "Aphex Twin", "track": ""},
                        ],
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    artists_cfg, tracks_cfg = load_custom_playlists(str(path))
    assert artists_cfg.discovery_seed_auto is False
    assert artists_cfg.discovery_seed_artists == ("Radiohead", "Aphex Twin")
    assert tracks_cfg.discovery_seed_auto is False
    assert tracks_cfg.discovery_seed_tracks == (("Radiohead", "Idioteque"),)


def test_load_custom_playlists_parses_filter_playlist(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps(
            {
                "playlists": [
                    {
                        "name": "Top 30d",
                        "kind": "filter",
                        "filter_template": "top_tracks_30d",
                        "limit": 40,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    cfg = load_custom_playlists(str(path))[0]
    assert cfg.kind == "filter"
    assert cfg.filter_template == "top_tracks_30d"
    assert cfg.tags == ()
    assert cfg.artists == ()
    assert cfg.limit == 40


def test_load_custom_playlists_filter_needs_only_a_name(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps({"playlists": [{"name": "Smart", "kind": "filter"}]}),
        encoding="utf-8",
    )
    cfg = load_custom_playlists(str(path))[0]
    assert cfg.kind == "filter"
    assert cfg.filter_template == "custom"


def test_load_custom_playlists_invalid_filter_template_defaults_to_custom(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps({"playlists": [{"name": "Smart", "kind": "filter", "filter_template": "bogus"}]}),
        encoding="utf-8",
    )
    assert load_custom_playlists(str(path))[0].filter_template == "custom"


def test_load_custom_playlists_parses_custom_filters(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps(
            {
                "playlists": [
                    {
                        "name": "Summer",
                        "kind": "filter",
                        "filter_template": "custom",
                        "filters": {
                            "min_plays": 3,
                            "max_plays": -1,
                            "not_played_within_days": 90,
                            "months": [8, 6, 6, 13, 0, 7],
                            "per_artist_limit": 2,
                            "sort": "stale",
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    cfg = load_custom_playlists(str(path))[0]
    assert cfg.filters.min_plays == 3
    assert cfg.filters.max_plays == 0  # negative coerced to 0
    assert cfg.filters.not_played_within_days == 90
    assert cfg.filters.months == (6, 7, 8)  # deduped, sorted, out-of-range dropped
    assert cfg.filters.per_artist_limit == 2
    assert cfg.filters.sort == "stale"


def test_load_custom_playlists_invalid_filter_sort_defaults_to_plays(tmp_path):
    path = tmp_path / "custom.json"
    path.write_text(
        json.dumps({"playlists": [{"name": "S", "kind": "filter", "filters": {"sort": "bogus"}}]}),
        encoding="utf-8",
    )
    assert load_custom_playlists(str(path))[0].filters.sort == "plays"


def test_from_env_discovery_rediscover_days_parsed(clean_env):
    clean_env.setenv("DISCOVERY_REDISCOVER_DAYS", "365")
    assert Settings.from_env().discovery_rediscover_days == 365


def test_from_env_discovery_rediscover_days_negative_floored(clean_env):
    clean_env.setenv("DISCOVERY_REDISCOVER_DAYS", "-5")
    assert Settings.from_env().discovery_rediscover_days == 0


def test_resolve_runtime_dir_prefers_runtime_env(monkeypatch, tmp_path):
    monkeypatch.setenv("RUNTIME_DIR", str(tmp_path / "rt"))
    monkeypatch.setenv("CACHE_DIR", str(tmp_path / "legacy"))
    assert config_mod._resolve_runtime_dir() == tmp_path / "rt"


def test_resolve_runtime_dir_legacy_cache_env_is_alias(monkeypatch, tmp_path):
    monkeypatch.delenv("RUNTIME_DIR", raising=False)
    monkeypatch.setenv("CACHE_DIR", str(tmp_path / "legacy"))
    assert config_mod._resolve_runtime_dir() == tmp_path / "legacy"


def test_resolve_runtime_dir_migrates_legacy_cache(monkeypatch, tmp_path):
    monkeypatch.delenv("RUNTIME_DIR", raising=False)
    monkeypatch.delenv("CACHE_DIR", raising=False)
    legacy = tmp_path / "cache"
    legacy.mkdir()
    (legacy / "history.db").write_text("data", encoding="utf-8")
    monkeypatch.setattr(config_mod, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(config_mod, "_LEGACY_CACHE_DIR", legacy)

    result = config_mod._resolve_runtime_dir()

    assert result == tmp_path / "runtime"
    assert (tmp_path / "runtime" / "history.db").read_text(encoding="utf-8") == "data"
    assert not legacy.exists()


def test_resolve_runtime_dir_default_when_no_legacy(monkeypatch, tmp_path):
    monkeypatch.delenv("RUNTIME_DIR", raising=False)
    monkeypatch.delenv("CACHE_DIR", raising=False)
    monkeypatch.setattr(config_mod, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(config_mod, "_LEGACY_CACHE_DIR", tmp_path / "cache")
    assert config_mod._resolve_runtime_dir() == tmp_path / "runtime"


def test_remap_legacy_path_relative(monkeypatch, tmp_path):
    monkeypatch.setattr(config_mod, "RUNTIME_DIR", tmp_path / "runtime")
    monkeypatch.setattr(config_mod, "_LEGACY_CACHE_DIR", tmp_path / "cache")
    assert config_mod._remap_legacy_path("cache/history.db") == str(tmp_path / "runtime" / "history.db")


def test_remap_legacy_path_absolute(monkeypatch, tmp_path):
    legacy = tmp_path / "cache"
    monkeypatch.setattr(config_mod, "RUNTIME_DIR", tmp_path / "runtime")
    monkeypatch.setattr(config_mod, "_LEGACY_CACHE_DIR", legacy)
    assert config_mod._remap_legacy_path(str(legacy / "sub" / "db.sqlite")) == str(tmp_path / "runtime" / "sub" / "db.sqlite")


def test_remap_legacy_path_leaves_unrelated_paths(monkeypatch, tmp_path):
    monkeypatch.setattr(config_mod, "RUNTIME_DIR", tmp_path / "runtime")
    monkeypatch.setattr(config_mod, "_LEGACY_CACHE_DIR", tmp_path / "cache")
    assert config_mod._remap_legacy_path("/somewhere/else/db.sqlite") == "/somewhere/else/db.sqlite"
    assert config_mod._remap_legacy_path("runtime/history.db") == "runtime/history.db"


def test_remap_legacy_path_noop_when_pinned_to_legacy(monkeypatch, tmp_path):
    legacy = tmp_path / "cache"
    monkeypatch.setattr(config_mod, "RUNTIME_DIR", legacy)
    monkeypatch.setattr(config_mod, "_LEGACY_CACHE_DIR", legacy)
    assert config_mod._remap_legacy_path("cache/history.db") == "cache/history.db"


def _prep_env_migration(monkeypatch, tmp_path):
    monkeypatch.delenv("RUNTIME_DIR", raising=False)
    monkeypatch.delenv("CACHE_DIR", raising=False)
    monkeypatch.setattr(config_mod, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(config_mod, "_LEGACY_CACHE_DIR", tmp_path / "cache")
    return tmp_path / ".env"


def test_migrate_env_rewrites_legacy_cache_paths(monkeypatch, tmp_path):
    env_file = _prep_env_migration(monkeypatch, tmp_path)
    env_file.write_text(
        "HISTORY_DB_FILE=cache/history.db\nTAG_CACHE_FILE=cache/.tag_cache.json # tag cache\nAUDIOSCROBBLER_USER=alice\n",
        encoding="utf-8",
    )
    assert config_mod.migrate_env_to_runtime() is True
    contents = env_file.read_text(encoding="utf-8")
    assert "HISTORY_DB_FILE=runtime/history.db\n" in contents
    assert "TAG_CACHE_FILE=runtime/.tag_cache.json # tag cache\n" in contents
    assert "AUDIOSCROBBLER_USER=alice\n" in contents


def test_migrate_env_leaves_custom_paths(monkeypatch, tmp_path):
    env_file = _prep_env_migration(monkeypatch, tmp_path)
    env_file.write_text("HISTORY_DB_FILE=/data/mydb.sqlite\n", encoding="utf-8")
    assert config_mod.migrate_env_to_runtime() is False
    assert env_file.read_text(encoding="utf-8") == "HISTORY_DB_FILE=/data/mydb.sqlite\n"


def test_migrate_env_leaves_runtime_paths(monkeypatch, tmp_path):
    env_file = _prep_env_migration(monkeypatch, tmp_path)
    env_file.write_text("HISTORY_DB_FILE=runtime/history.db\n", encoding="utf-8")
    assert config_mod.migrate_env_to_runtime() is False
    assert env_file.read_text(encoding="utf-8") == "HISTORY_DB_FILE=runtime/history.db\n"


def test_migrate_env_skipped_when_custom_dir_env_set(monkeypatch, tmp_path):
    env_file = _prep_env_migration(monkeypatch, tmp_path)
    env_file.write_text("HISTORY_DB_FILE=cache/history.db\n", encoding="utf-8")
    monkeypatch.setenv("RUNTIME_DIR", str(tmp_path / "custom"))
    assert config_mod.migrate_env_to_runtime() is False
    assert env_file.read_text(encoding="utf-8") == "HISTORY_DB_FILE=cache/history.db\n"


def test_migrate_env_rewrites_in_place(monkeypatch, tmp_path):
    env_file = _prep_env_migration(monkeypatch, tmp_path)
    env_file.write_text("export HISTORY_DB_FILE=cache/history.db # db\n", encoding="utf-8")
    env_file.chmod(0o644)
    inode = env_file.stat().st_ino
    assert config_mod.migrate_env_to_runtime() is True
    assert env_file.read_text(encoding="utf-8") == "export HISTORY_DB_FILE=runtime/history.db # db\n"
    assert env_file.stat().st_ino == inode, "a rename breaks Docker's single-file mount of .env"
    assert env_file.stat().st_mode & 0o777 == 0o600


def test_migrate_env_rewrites_absolute_legacy_path(monkeypatch, tmp_path):
    env_file = _prep_env_migration(monkeypatch, tmp_path)
    legacy_abs = tmp_path / "cache" / "history.db"
    env_file.write_text(f"HISTORY_DB_FILE={legacy_abs}\n", encoding="utf-8")
    assert config_mod.migrate_env_to_runtime() is True
    expected = tmp_path / "runtime" / "history.db"
    assert env_file.read_text(encoding="utf-8") == f"HISTORY_DB_FILE={expected}\n"


def test_migrate_env_missing_file_is_noop(monkeypatch, tmp_path):
    _prep_env_migration(monkeypatch, tmp_path)
    assert config_mod.migrate_env_to_runtime() is False


def test_migrate_env_ignores_non_runtime_keys(monkeypatch, tmp_path):
    env_file = _prep_env_migration(monkeypatch, tmp_path)
    env_file.write_text("SOME_OTHER_PATH=cache/thing.json\n", encoding="utf-8")
    assert config_mod.migrate_env_to_runtime() is False
    assert env_file.read_text(encoding="utf-8") == "SOME_OTHER_PATH=cache/thing.json\n"


def _prep_env_example(monkeypatch, tmp_path):
    """Point PROJECT_ROOT at tmp_path and return (.env, .env.example) paths."""
    monkeypatch.setattr(config_mod, "PROJECT_ROOT", tmp_path)
    return tmp_path / ".env", tmp_path / ".env.example"


def test_warn_env_incomplete_logs_missing_keys(monkeypatch, tmp_path, caplog):
    env_file, example_file = _prep_env_example(monkeypatch, tmp_path)
    env_file.write_text("A=1\n", encoding="utf-8")
    example_file.write_text("A=1\nB=2\nC=3\n", encoding="utf-8")
    with caplog.at_level("WARNING"):
        config_mod.warn_env_incomplete()
    assert any("B" in r.message and "C" in r.message for r in caplog.records)


def test_warn_env_incomplete_silent_when_complete(monkeypatch, tmp_path, caplog):
    env_file, example_file = _prep_env_example(monkeypatch, tmp_path)
    env_file.write_text("A=1\nB=2\n", encoding="utf-8")
    example_file.write_text("A=x\nB=y\n", encoding="utf-8")
    with caplog.at_level("WARNING"):
        config_mod.warn_env_incomplete()
    assert not caplog.records


def test_warn_env_incomplete_noop_without_env(monkeypatch, tmp_path, caplog):
    _env_file, example_file = _prep_env_example(monkeypatch, tmp_path)
    example_file.write_text("A=1\n", encoding="utf-8")
    with caplog.at_level("WARNING"):
        config_mod.warn_env_incomplete()
    assert not caplog.records


@pytest.mark.parametrize(
    ("fastest", "idle", "problem"),
    [
        ("2", "10", None),
        ("2", "2", None),
        ("", "", None),
        ("5", "", None),
        ("20", "", None),
        ("60", "60", None),
        ("0", "10", ("fastest", 0)),
        ("61", "", ("fastest", 61)),
        ("1.5", "10", ("fastest", 0)),
        ("abc", "", ("fastest", 0)),
        ("5", "3", ("idle", 5)),
        ("2", "61", ("idle", 2)),
        ("2", "7.5", ("idle", 2)),
    ],
)
def test_poll_intervals_are_checked_as_typed(fastest, idle, problem):
    assert invalid_scrobbler_interval(fastest, idle) == problem


def test_a_relative_auth_path_is_taken_from_the_project_root(clean_env):
    clean_env.setenv("YTM_AUTH_PATH", "browser.json")
    assert Settings.from_env().ytm_auth_path == str(config_mod.PROJECT_ROOT / "browser.json")
    clean_env.setenv("YTM_AUTH_PATH", "/data/auth/browser.json")
    assert Settings.from_env().ytm_auth_path == "/data/auth/browser.json"
