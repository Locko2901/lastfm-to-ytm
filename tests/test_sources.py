"""Which source the settings pick, the shared helpers, and the factory."""

from __future__ import annotations

import pytest

from src.config import Settings, missing_source_settings, source_from_env
from src.listens import Scrobble
from src.sources import (
    DEFAULT_SOURCE,
    LASTFM,
    LIBREFM,
    LISTENBRAINZ,
    LISTENBRAINZ_API_URL,
    SOURCE_LISTENBRAINZ,
    SOURCE_NAMES,
    SOURCES,
    AudioscrobblerClient,
    ListenBrainzClient,
    asks_for_api_secret,
    build_listenbrainz,
    build_metadata,
    build_source,
    listenbrainz_api_url,
    needs_api_secret,
    recent_with_diversity,
    same_account,
    source_capabilities,
    source_label,
    source_name,
)
from src.sources.base import SubmitEntry, between, capped, check_batch
from src.sources.http import Pacer, header_seconds, pacer_for, user_agent
from src.sources.listenbrainz import LABS_URL

pytestmark = pytest.mark.usefixtures("no_network")


@pytest.mark.parametrize(
    ("raw", "audioscrobbler_user", "key", "lb_user", "expected"),
    [
        ("librefm", "", "", "", "librefm"),
        (" LastFM ", "", "", "", "lastfm"),
        ("", "me", "KEY", "", "lastfm"),
        (None, "me", "KEY", "lbme", "listenbrainz"),
        ("", "me", "", "", "listenbrainz"),
        ("nonsense", "", "", "", "listenbrainz"),
        ("# a comment", "me", "KEY", "", "lastfm"),
    ],
)
def test_the_source_is_the_setting_or_what_the_credentials_point_to(raw, audioscrobbler_user, key, lb_user, expected):
    env = {"SCROBBLE_SOURCE": raw, "AUDIOSCROBBLER_USER": audioscrobbler_user, "AUDIOSCROBBLER_API_KEY": key, "LISTENBRAINZ_USER": lb_user}
    assert source_from_env(env) == expected
    assert source_from_env({k: v for k, v in env.items() if v}) == expected


def test_credentials_that_are_only_spaces_or_a_comment_point_nowhere():
    assert source_from_env({"AUDIOSCROBBLER_USER": " ", "AUDIOSCROBBLER_API_KEY": "KEY"}) == "listenbrainz"
    assert source_from_env({"AUDIOSCROBBLER_USER": "me", "AUDIOSCROBBLER_API_KEY": "KEY", "LISTENBRAINZ_USER": "# none"}) == "lastfm"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("listenbrainz", "listenbrainz"), (" LibreFM ", "librefm"), ("LASTFM", "lastfm"), ("", None), (None, None), ("koito", None)],
)
def test_a_source_name_ignores_case_and_spaces(raw, expected):
    assert source_name(raw) == expected


def test_each_source_names_what_it_misses():
    assert missing_source_settings("listenbrainz", {"AUDIOSCROBBLER_USER": "me", "AUDIOSCROBBLER_API_KEY": "KEY"}) == ["LISTENBRAINZ_USER"]
    assert missing_source_settings("librefm", {"AUDIOSCROBBLER_USER": "me", "AUDIOSCROBBLER_API_KEY": ""}) == []
    assert missing_source_settings("lastfm", {"LISTENBRAINZ_USER": "x", "AUDIOSCROBBLER_USER": " "}) == [
        "AUDIOSCROBBLER_USER",
        "AUDIOSCROBBLER_API_KEY",
    ]


def test_from_env_reads_listenbrainz_and_checks_the_source(monkeypatch, tmp_path):
    from src import config

    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    for key in (
        "SCROBBLE_SOURCE",
        "LISTENBRAINZ_USER",
        "LISTENBRAINZ_TOKEN",
        "LISTENBRAINZ_API_URL",
        "AUDIOSCROBBLER_USER",
        "AUDIOSCROBBLER_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LISTENBRAINZ_USER", "lbme")
    monkeypatch.setenv("LISTENBRAINZ_TOKEN", "secret-token")
    monkeypatch.setenv("LISTENBRAINZ_API_URL", "https://koito.example/apis/listenbrainz/")
    settings = Settings.from_env()
    assert (settings.scrobble_source, settings.source_user) == ("listenbrainz", "lbme")
    assert settings.listenbrainz_api_url == "https://koito.example/apis/listenbrainz"
    assert "secret-token" not in repr(settings)
    monkeypatch.setenv("SCROBBLE_SOURCE", "lastfm")
    with pytest.raises(RuntimeError, match="AUDIOSCROBBLER_USER and AUDIOSCROBBLER_API_KEY"):
        Settings.from_env()


def test_the_factory_builds_the_client_of_the_source():
    lb = build_source(Settings(audioscrobbler_user="", audioscrobbler_api_key="", listenbrainz_user="lbme"))
    assert isinstance(lb, ListenBrainzClient)
    assert lb.user == "lbme"
    libre = build_source(Settings(audioscrobbler_user="me", audioscrobbler_api_key="", scrobble_source="librefm"))
    assert isinstance(libre, AudioscrobblerClient)
    assert libre.preset is LIBREFM
    assert libre.capabilities.label == "Libre.fm"
    last = build_source(Settings(audioscrobbler_user="me", audioscrobbler_api_key="KEY", scrobble_source="lastfm"))
    assert last.preset is LASTFM
    assert [source_label(n) for n in ("listenbrainz", "librefm", "lastfm", "x")] == ["ListenBrainz", "Libre.fm", "Last.fm", "x"]


def test_only_lastfm_needs_its_api_secret_before_connecting():
    assert needs_api_secret(Settings(scrobble_source="lastfm"))
    assert not needs_api_secret(Settings(scrobble_source="lastfm", audioscrobbler_api_secret="SECRET"))
    assert not needs_api_secret(Settings(scrobble_source="librefm"))
    assert not needs_api_secret(Settings(scrobble_source="listenbrainz"))


def test_only_a_source_without_a_secret_of_its_own_asks_for_the_users():
    assert [name for name in SOURCE_NAMES if asks_for_api_secret(name)] == ["lastfm"]
    assert not asks_for_api_secret("unknown")


def test_an_account_is_the_same_whatever_the_case():
    assert same_account("Me", "mE")
    assert not same_account("me", "someone")
    assert not same_account("me", "")


def test_capabilities_by_name():
    assert source_capabilities("librefm") is LIBREFM.capabilities
    assert source_capabilities("x") is None


def test_the_settings_and_the_clients_share_one_set_of_names():
    assert tuple(SOURCES) == SOURCE_NAMES == (LISTENBRAINZ.name, LIBREFM.capabilities.name, LASTFM.capabilities.name)
    assert Settings().scrobble_source == DEFAULT_SOURCE == SOURCE_LISTENBRAINZ
    assert Settings().listenbrainz_api_url == ListenBrainzClient("me").api_url == LISTENBRAINZ_API_URL


def test_the_listenbrainz_address_is_read_one_way():
    assert listenbrainz_api_url(None) == listenbrainz_api_url("  ") == LISTENBRAINZ_API_URL
    assert listenbrainz_api_url(" https://koito.example/apis/listenbrainz/ ") == "https://koito.example/apis/listenbrainz"


def test_every_listenbrainz_client_is_built_one_way_and_metadata_asks_listenbrainz_itself(monkeypatch, tmp_path):
    from src import sources

    monkeypatch.setattr(sources, "listenbrainz_transport", lambda session: ("through", session))
    session = object()
    settings = Settings(
        listenbrainz_user="me",
        listenbrainz_token="TOKEN",
        listenbrainz_api_url="https://koito.example/apis/listenbrainz",
        source_max_retries=2,
        mbid_cache_file=str(tmp_path / "mbid.json"),
    )

    def shape(client):
        return client.user, client.token, client.api_url, client.max_retries, client._transport

    koito = "https://koito.example/apis/listenbrainz"
    assert shape(build_listenbrainz(settings, session)) == ("me", "TOKEN", koito, 2, ("through", session))
    assert shape(build_listenbrainz(settings, session, token="", api_url=LABS_URL)) == ("me", "", LABS_URL, 2, ("through", session))
    meta = build_metadata(settings, session)
    assert shape(meta.lb) == ("me", "TOKEN", LISTENBRAINZ_API_URL, 2, ("through", session))
    assert shape(meta.labs) == ("me", "", LABS_URL, 2, ("through", session))


class Pages:
    def __init__(self, *pages):
        self.pages = pages
        self.read = 0

    def recent(self):
        for page in self.pages:
            self.read += 1
            yield page


def s(artist, track, ts=0):
    return Scrobble(artist, track, "", ts)


def test_recent_with_diversity_stops_at_enough_tracks_listens_or_repeats():
    pages = Pages([s("A", "1"), s("A", "2")], [s("A", "3")], [s("A", "4")])
    assert len(recent_with_diversity(pages, target_unique=3)) == 3
    assert pages.read == 2
    assert len(recent_with_diversity(Pages([s("A", "1")] * 5, [s("A", "2")]), max_raw_limit=3)) == 3
    repeats = Pages([s("A", "1")], [s("A", "1")], [s("A", "1")], [s("A", "1")], [s("A", "9")])
    assert [x.track for x in recent_with_diversity(repeats, max_consecutive_empty=2)] == ["1", "1", "1"]


def test_capped_cuts_the_total_and_reads_no_page_past_it():
    read = []

    def pages():
        for page in ([s("A", "1", 1), s("A", "2", 2)], [], [s("A", "3", 3), s("A", "4", 4)], [s("A", "5", 5)]):
            read.append(len(page))
            yield page

    assert [x.track for p in capped(pages(), 3) for x in p] == ["1", "2", "3"]
    assert read == [2, 0, 2]
    assert [x.track for p in capped(pages(), 0) for x in p] == ["1", "2", "3", "4", "5"]


def test_capped_never_splits_a_second_and_a_page_ending_inside_one_waits_for_the_next():
    pages = [[s("A", "1", 1), s("A", "2", 2)], [s("A", "3", 2), s("A", "4", 3)], [s("A", "5", 3)]]
    assert [[x.track for x in p] for p in capped(iter(pages), 0)] == [["1"], ["2", "3"], ["4", "5"]]
    assert [[x.track for x in p] for p in capped(iter(pages), 2)] == [["1"], ["2", "3"]]
    assert [[x.track for x in p] for p in capped(iter(pages), 1)] == [["1"]]
    assert [[x.track for x in p] for p in capped(iter(pages), 4)] == [["1"], ["2", "3"], ["4", "5"]]


def test_between_keeps_both_ends_newest_first():
    pages = [[s("A", "late", 30), s("A", "end", 20)], [s("A", "start", 10), s("A", "early", 5)]]
    assert [x.track for x in between(pages, 10, 20)] == ["end", "start"]


def test_check_batch_tells_an_empty_submit_and_refuses_too_many():
    assert check_batch([], 2, "submit") is False
    assert check_batch([SubmitEntry("A", "T", 1)] * 2, 2, "submit") is True
    with pytest.raises(ValueError, match=r"track\.scrobble takes at most 2 plays per call"):
        check_batch([SubmitEntry("A", "T", 1)] * 3, 2, "track.scrobble")


def test_the_pacer_spaces_calls_and_holds_them():
    clock = {"t": 0.0}
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        clock["t"] += seconds

    pacer = Pacer(1.0, clock=lambda: clock["t"], sleep=sleep)
    pacer.wait()
    pacer.wait()
    pacer.hold(5)
    pacer.wait()
    assert sleeps == [1.0, 5.0]


def test_each_host_has_one_pacer_whether_named_by_host_or_url():
    from src.sources.metadata import MusicBrainzSearch

    assert pacer_for("https://libre.fm/2.0/", 0.25) is pacer_for("libre.fm", 0.25)
    assert ListenBrainzClient("me")._pacer is pacer_for("api.listenbrainz.org", 1.0)
    assert ListenBrainzClient("me", api_url="http://127.0.0.1:9/lb")._pacer is pacer_for("127.0.0.1:9", 1.0)
    assert MusicBrainzSearch()._pacer is pacer_for("musicbrainz.org", 1.1)


def test_headers_and_user_agent():
    assert header_seconds({"X-RateLimit-Reset-In": "7"}, "Retry-After", "X-RateLimit-Reset-In") == 7.0
    assert header_seconds({"Retry-After": "soon"}, "Retry-After") is None
    assert header_seconds(None, "Retry-After") is None
    assert user_agent().startswith("scrobble-sync/")
    assert "( https://github.com/" in user_agent()


def test_the_version_is_read_once_none_for_the_web_and_dev_for_the_services(monkeypatch, tmp_path):
    from src.sources import http
    from web.services import update_check

    pyproject = tmp_path / "pyproject.toml"
    monkeypatch.setattr(http, "_PYPROJECT", pyproject)
    assert (http.read_version(), http.app_version()) == (None, "dev")
    pyproject.write_text('[project]\nname = "scrobble-sync"\n', encoding="utf-8")
    assert (http.read_version(), http.app_version()) == (None, "dev")
    pyproject.write_text('[project]\nversion = "3.1.0"\n', encoding="utf-8")
    assert (http.read_version(), http.app_version()) == ("3.1.0", "3.1.0")
    assert http.user_agent() == f"scrobble-sync/3.1.0 ( {http.PROJECT_URL} )"
    monkeypatch.setattr(update_check, "_fetch_remote_info", lambda _version, _sha: None)
    monkeypatch.setattr(update_check, "_read_commit_sha", lambda: None)
    monkeypatch.setattr(update_check, "_read_channel", lambda: "stable")
    assert update_check.get_update_status()["current_version"] == "3.1.0"
    from web.services import env

    assert env._resolve_example_ref() == "v3.1.0"
    pyproject.unlink()
    assert update_check.get_update_status()["current_version"] is None
