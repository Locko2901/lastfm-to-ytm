"""Fields that show only when they apply (data-show-if): Settings, the setup wizard and the playlist dialog (Playwright, demo server)."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("playwright.sync_api")

# Each field with data-show-if under ``root``: its name (its id, its control's, its button's action, or
# its first words) and whether it shows (its own display, so a field on a page not open still counts).
FIELDS = """(root) => Object.fromEntries([...document.querySelector(root).querySelectorAll('[data-show-if]')].map(el => {
  const control = el.querySelector('input:not([type="hidden"]), select, textarea')
  const button = el.querySelector('button[data-action]')
  const name = el.id || control?.id || (button && [button.dataset.action, button.dataset.field].filter(Boolean).join(':'))
    || el.textContent.trim().split(/\\s+/).slice(0, 3).join(' ')
  return [name, getComputedStyle(el).display !== 'none']
}))"""

SET = """([id, value]) => {
  const el = document.getElementById(id)
  if (el.type === 'checkbox') el.checked = value
  else el.value = value
  el.dispatchEvent(new Event('change', { bubbles: true }))
}"""


def fields(page, root: str) -> dict[str, bool]:
    return page.evaluate(FIELDS, root)


def apply(page, values: dict) -> None:
    for key, value in values.items():
        page.evaluate(SET, [key, value])


def shown_now(page, root: str, names: set[str]) -> dict[str, bool]:
    """Which of ``names`` show; a name missing under ``root`` counts as missing, not hidden."""
    found = fields(page, root)
    return {name: found.get(name, "missing") for name in sorted(names)}


# Settings: each conditional field, the settings that show it, and a change that hides it again.
SETTINGS_FIELDS = [
    ("Experimental: Libre.fm often", {"SCROBBLE_SOURCE": "librefm"}, {"SCROBBLE_SOURCE": "listenbrainz"}),
    ("Unsupported: reading from", {"SCROBBLE_SOURCE": "lastfm"}, {"SCROBBLE_SOURCE": "librefm"}),
    ("LISTENBRAINZ_USER", {"SCROBBLE_SOURCE": "listenbrainz"}, {"SCROBBLE_SOURCE": "lastfm"}),
    ("listenbrainzTokenInput", {"SCROBBLE_SOURCE": "listenbrainz"}, {"SCROBBLE_SOURCE": "librefm"}),
    ("AUDIOSCROBBLER_USER", {"SCROBBLE_SOURCE": "librefm"}, {"SCROBBLE_SOURCE": "listenbrainz"}),
    ("AUDIOSCROBBLER_API_KEY", {"SCROBBLE_SOURCE": "lastfm"}, {"SCROBBLE_SOURCE": "librefm"}),
    ("AUDIOSCROBBLER_API_SECRET", {"SCROBBLE_SOURCE": "lastfm"}, {"SCROBBLE_SOURCE": "listenbrainz"}),
    ("showSettingsField:AUDIOSCROBBLER_API_SECRET", {"SCROBBLE_SOURCE": "lastfm"}, {"SCROBBLE_SOURCE": "librefm"}),
    ("showSettingsField:listenbrainzTokenInput", {"SCROBBLE_SOURCE": "listenbrainz"}, {"SCROBBLE_SOURCE": "lastfm"}),
    ("scrobblerConnect", {"SCROBBLE_SOURCE": "lastfm"}, {"SCROBBLE_SOURCE": "listenbrainz"}),
    ("NOW_PLAYING_INTERVAL", {"NOW_PLAYING_ENABLED": True}, {"NOW_PLAYING_ENABLED": False}),
    ("WEEKLY_MAKE_PUBLIC", {"WEEKLY_ENABLED": True}, {"WEEKLY_ENABLED": False}),
    ("WEEKLY_WEEK_START", {"WEEKLY_ENABLED": True}, {"WEEKLY_ENABLED": False}),
    ("WEEKLY_KEEP_WEEKS", {"WEEKLY_ENABLED": True}, {"WEEKLY_ENABLED": False}),
    ("WEEKLY_PLAYLIST_PREFIX", {"WEEKLY_ENABLED": True}, {"WEEKLY_ENABLED": False}),
    ("WEEKLY_TIMEZONE", {"WEEKLY_ENABLED": True}, {"WEEKLY_ENABLED": False}),
    ("RECENCY_HALF_LIFE_HOURS", {"USE_RECENCY_WEIGHTING": True}, {"USE_RECENCY_WEIGHTING": False}),
    ("RECENCY_PLAY_WEIGHT", {"USE_RECENCY_WEIGHTING": True}, {"USE_RECENCY_WEIGHTING": False}),
    ("RECENCY_MIN_PLAYS", {"USE_RECENCY_WEIGHTING": True}, {"USE_RECENCY_WEIGHTING": False}),
    ("RECENCY_NORMALIZATION", {"USE_RECENCY_WEIGHTING": True}, {"USE_RECENCY_WEIGHTING": False}),
    ("RECENCY_VELOCITY_WEIGHT", {"USE_RECENCY_WEIGHTING": True}, {"USE_RECENCY_WEIGHTING": False}),
    ("RECENCY_SESSION_WEIGHTING", {"USE_RECENCY_WEIGHTING": True}, {"USE_RECENCY_WEIGHTING": False}),
    ("RECENCY_SESSION_HOURS", {"USE_RECENCY_WEIGHTING": True, "RECENCY_SESSION_WEIGHTING": True}, {"RECENCY_SESSION_WEIGHTING": False}),
    ("RECENCY_SESSION_TIMEZONE", {"USE_RECENCY_WEIGHTING": True, "RECENCY_SESSION_WEIGHTING": True}, {"USE_RECENCY_WEIGHTING": False}),
    ("AUTO_TAG_SYNC_FREQUENCY", {"AUTO_TAG_SYNC_ENABLED": True}, {"AUTO_TAG_SYNC_ENABLED": False}),
    ("AUTO_SYNC_TYPE", {"AUTO_SYNC_ENABLED": True}, {"AUTO_SYNC_ENABLED": False}),
    ("AUTO_SYNC_INTERVAL_HOURS", {"AUTO_SYNC_ENABLED": True, "AUTO_SYNC_TYPE": "interval"}, {"AUTO_SYNC_TYPE": "cron"}),
    ("AUTO_SYNC_START_TIME", {"AUTO_SYNC_ENABLED": True, "AUTO_SYNC_TYPE": "interval"}, {"AUTO_SYNC_ENABLED": False}),
    ("AUTO_SYNC_CRON", {"AUTO_SYNC_ENABLED": True, "AUTO_SYNC_TYPE": "cron"}, {"AUTO_SYNC_TYPE": "interval"}),
    ("SCROBBLER_DRY_RUN", {"SCROBBLER_ENABLED": True}, {"SCROBBLER_ENABLED": False}),
    ("SCROBBLER_DEFER_TO_REALTIME", {"SCROBBLER_ENABLED": True}, {"SCROBBLER_ENABLED": False}),
    ("SCROBBLER_POLL_MINUTES", {"SCROBBLER_ENABLED": True}, {"SCROBBLER_ENABLED": False}),
    ("SCROBBLER_IDLE_MINUTES", {"SCROBBLER_ENABLED": True}, {"SCROBBLER_ENABLED": False}),
]


def open_settings(page) -> None:
    page.evaluate("window.showSettingsModal()")
    page.wait_for_selector("#settingsModal.active", state="visible")
    page.wait_for_function("() => !!window._originalSettings")


def test_every_conditional_settings_field_shows_only_when_it_applies(page):
    open_settings(page)
    assert set(fields(page, "#settingsForm")) == {name for name, _, _ in SETTINGS_FIELDS}, "add the field to SETTINGS_FIELDS"
    wrong = []
    for name, show, hide in SETTINGS_FIELDS:
        apply(page, show)
        if fields(page, "#settingsForm")[name] is not True:
            wrong.append(f"{name} hidden with {show}")
        apply(page, hide)
        if fields(page, "#settingsForm")[name] is not False:
            wrong.append(f"{name} shown with {hide}")
    assert wrong == []


# The setup wizard: what each listen source shows, in step 1 and step 3.
SETUP_FIELDS = {
    "ListenBrainz is free": {"listenbrainz"},
    "Experimental: Libre.fm often": {"librefm"},
    "Unsupported: reading from": {"lastfm"},
    "setup-listenbrainz-user": {"listenbrainz"},
    "setup-audioscrobbler-user": {"librefm", "lastfm"},
    "setup-audioscrobbler-key": {"lastfm"},
    "setup-audioscrobbler-secret": {"lastfm"},
    "setup-listenbrainz-token": {"listenbrainz"},
    "scrobblerConnect": {"librefm", "lastfm"},
    "Connecting uses the": {"lastfm"},
}


@pytest.mark.parametrize("source", ["listenbrainz", "librefm", "lastfm"])
def test_the_setup_wizard_shows_the_fields_of_the_picked_source(page, source):
    page.evaluate("window.showSetupWizard()")
    page.wait_for_selector("#setupModal.active", state="visible")
    apply(page, {"setup-source": source})
    expected = {name: source in sources for name, sources in SETUP_FIELDS.items()}
    assert shown_now(page, "#setupModal", set(SETUP_FIELDS)) == expected
    assert set(fields(page, "#setupModal")) == set(SETUP_FIELDS), "add the field to SETUP_FIELDS"


def test_the_setup_wizard_hides_with_the_class_settings_use(page):
    page.evaluate("window.showSetupWizard()")
    page.wait_for_selector("#setupModal.active", state="visible")
    apply(page, {"setup-source": "librefm"})
    hidden = page.locator("#setup-listenbrainz-user").locator("xpath=..")
    assert hidden.evaluate("el => el.classList.contains('setting-hidden') && el.style.display === ''")


# The playlist dialog: its groups for each kind, template and switch.
DIALOG_GROUPS = [
    "custompl-tags-group",
    "custompl-match-group",
    "custompl-artists-group",
    "custompl-discovery-group",
    "custompl-discovery-auto-group",
    "custompl-discovery-manual-group",
    "custompl-discovery-exclude-group",
    "custompl-filter-group",
    "custompl-filter-custom-group",
    "custompl-backfill-group",
    "custompl-limit-group",
]

DIALOG_STATES = [
    ("tags", {"custompl-kind": "tags"}, {"custompl-tags-group", "custompl-match-group", "custompl-backfill-group", "custompl-limit-group"}),
    ("artists", {"custompl-kind": "artists"}, {"custompl-artists-group", "custompl-backfill-group", "custompl-limit-group"}),
    (
        "discovery",
        {"custompl-kind": "discovery", "custompl-discovery-auto": True},
        {"custompl-discovery-group", "custompl-discovery-auto-group", "custompl-discovery-exclude-group", "custompl-limit-group"},
    ),
    (
        "discovery, seeds by hand",
        {"custompl-kind": "discovery", "custompl-discovery-auto": False},
        {
            "custompl-discovery-group",
            "custompl-discovery-auto-group",
            "custompl-discovery-manual-group",
            "custompl-discovery-exclude-group",
            "custompl-limit-group",
        },
    ),
    ("a template", {"custompl-kind": "filter", "custompl-filter-template": "top_tracks_7d"}, {"custompl-filter-group", "custompl-limit-group"}),
    (
        "custom filters",
        {"custompl-kind": "filter", "custompl-filter-template": "custom"},
        {"custompl-filter-group", "custompl-filter-custom-group", "custompl-limit-group"},
    ),
    ("no limit", {"custompl-kind": "artists", "custompl-no-limit": True}, {"custompl-artists-group", "custompl-backfill-group"}),
]


def open_new_playlist(page) -> None:
    page.evaluate("() => { window.showCustomPlaylistModal() }")
    page.wait_for_selector("#customPlaylistModal.active", state="visible")


@pytest.mark.parametrize(("state", "values", "shown"), DIALOG_STATES, ids=[state for state, _, _ in DIALOG_STATES])
def test_the_playlist_dialog_shows_the_fields_of_its_kind(page, state, values, shown):
    open_new_playlist(page)
    assert set(fields(page, "#customPlaylistModal")) == set(DIALOG_GROUPS), "add the group to DIALOG_GROUPS"
    apply(page, values)
    assert shown_now(page, "#customPlaylistModal", set(DIALOG_GROUPS)) == {group: group in shown for group in DIALOG_GROUPS}, state


def test_no_limit_hides_and_disables_the_track_limit(page):
    open_new_playlist(page)
    apply(page, {"custompl-no-limit": True})
    assert page.locator("#custompl-limit").is_disabled()
    apply(page, {"custompl-no-limit": False})
    assert page.locator("#custompl-limit").is_enabled()
    assert fields(page, "#customPlaylistModal")["custompl-limit-group"] is True


def test_seeds_by_hand_load_the_seed_picker(page):
    open_new_playlist(page)
    with page.expect_request("**/api/discovery/seed-options"):
        apply(page, {"custompl-kind": "discovery", "custompl-discovery-auto": False})


def test_editing_a_playlist_shows_the_fields_of_its_kind(page):
    page.evaluate("() => window.loadPlaylistsData()")
    open_new_playlist(page)
    apply(page, {"custompl-kind": "discovery"})
    page.evaluate("() => { window.closeModal('customPlaylistModal') }")
    page.evaluate("() => { window.editCustomPlaylist(2) }")
    page.wait_for_selector("#customPlaylistModal.active", state="visible")
    assert page.locator("#custompl-kind").input_value() == "artists"
    shown = fields(page, "#customPlaylistModal")
    assert {group for group, on in shown.items() if on} == {"custompl-artists-group", "custompl-backfill-group", "custompl-limit-group"}


@pytest.mark.parametrize(
    ("stored", "shown", "custom_fields"),
    [("no_such_template", "custom", True), (None, "custom", True), ("top_tracks_30d", "top_tracks_30d", False)],
)
def test_a_playlist_opens_with_the_template_the_server_uses(page, stored, shown, custom_fields):
    """A template the dialog does not offer (hand-edited custom_playlists.json) is "custom", as the server reads it."""
    playlist = {"name": "Hand edited", "kind": "filter", "limit": 25, "filters": {"min_plays": 3}}
    if stored:
        playlist["filter_template"] = stored
    body = json.dumps({"playlists": [playlist]})

    def playlists(route, request):
        if request.method == "GET":
            route.fulfill(status=200, content_type="application/json", body=body)
        else:
            route.fallback()

    page.route("**/api/custom-playlists", playlists)
    page.evaluate("() => window.loadPlaylistsData()")
    page.evaluate("() => { window.editCustomPlaylist(0) }")
    page.wait_for_selector("#customPlaylistModal.active", state="visible")
    assert page.locator("#custompl-filter-template").input_value() == shown
    assert fields(page, "#customPlaylistModal")["custompl-filter-custom-group"] is custom_fields
    assert page.locator("#custompl-filter-min-plays").input_value() == "3"
