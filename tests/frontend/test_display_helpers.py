"""Display helpers the dashboard shares: track labels, the text for a missing value, YouTube Music links, the History rows
and the panel filters; and texts that reach the catalog."""

from __future__ import annotations

import json

import pytest

from ._app import with_translations

expect = pytest.importorskip("playwright.sync_api").expect


def _json(payload, status=200):
    def handler(route, _request):
        route.fulfill(status=status, content_type="application/json", body=json.dumps(payload))

    return handler


def _open_seed_picker(page, mode: str) -> None:
    page.evaluate("window.showCustomPlaylistModal()")
    page.wait_for_selector("#customPlaylistModal.active")
    page.select_option("#custompl-kind", "discovery")
    page.locator("#custompl-discovery-auto").uncheck()
    page.select_option("#custompl-discovery-seed", mode)
    page.locator("#custompl-seed-search").focus()


def test_a_track_label_joins_artist_and_title_with_a_middle_dot(page):
    page.route("**/api/discovery/seed-options", _json({"artists": [], "tracks": [{"artist": "Jay-Z", "title": "99 Problems"}], "source": "history"}))
    page.evaluate("window.showBlacklistModal('Jay-Z', '99 Problems', 'playlist')")
    assert page.input_value("#blacklist-display") == "Jay-Z · 99 Problems"
    page.evaluate("window.closeModal('blacklistModal')")

    _open_seed_picker(page, "tracks")
    option = page.locator("#custompl-seed-dropdown .tag-input-option")
    expect(option).to_have_text(["Jay-Z · 99 Problems"])
    option.dispatch_event("mousedown")
    expect(page.locator("#custompl-seed-pills .tag-input-pill")).to_have_text(["Jay-Z · 99 Problems"])


def test_a_missing_value_shows_n_a_and_a_present_one_its_format(page):
    texts = page.evaluate(
        """async () => {
          const { orNA, setText } = await import('/static/js/modules/utils.js')
          const el = document.createElement('span')
          el.id = 'testText'
          document.body.appendChild(el)
          setText('testText', null, v => `${v}s`)
          const missing = el.textContent
          setText('testText', 1.5, v => `${v}s`)
          return [missing, el.textContent, orNA(undefined), orNA(0), orNA('')]
        }"""
    )
    assert texts == ["n/a", "1.5s", "n/a", 0, ""]


def test_the_track_details_show_n_a_for_what_is_missing_and_when_they_fail(page):
    detail = {"video_id": None, "yt_title": None, "source": None, "tags": [], "history_times_found": None}
    page.route("**/api/track-detail*", _json(detail))
    page.evaluate("window.showTrackDetailModal('Ada', 'One', 'playlist')")
    for field in ["video-id", "yt-title", "source", "status"]:
        expect(page.locator(f"#detail-{field}")).to_have_text("n/a")

    page.unroute("**/api/track-detail*")
    page.route("**/api/track-detail*", _json({"error": "broken"}, status=500))
    page.evaluate("window.showTrackDetailModal('Ada', 'One', 'history')")
    expect(page.locator("#detail-video-id")).to_have_text("Error loading details")
    for field in ["yt-title", "source", "tags", "status", "history-seen", "history-first", "history-last", "history-actions"]:
        expect(page.locator(f"#detail-{field}")).to_have_text("n/a")


def test_a_sync_without_a_status_or_a_duration_shows_n_a(page):
    sync = {"sync_type": "main", "trigger": "manual", "status": None, "duration_secs": None, "started_at": None}
    sync |= {"tracks_resolved": 1, "tracks_total": 2, "cache_hits": 0, "cache_misses": 0}
    page.route("**/api/history/syncs/7", _json(sync))
    page.evaluate("window.showHistorySyncModal(7)")
    for field in ["status", "duration", "started", "finished"]:
        expect(page.locator(f"#history-sync-{field}")).to_have_text("n/a")


def test_youtube_music_links_come_from_one_helper(page):
    urls = page.evaluate(
        """async () => {
          const { ytmPlaylistUrl, ytmWatchUrl } = await import('/static/js/modules/utils.js')
          return [ytmWatchUrl('vidAAAAAAAA'), ytmPlaylistUrl('PL 1')]
        }"""
    )
    assert urls == ["https://music.youtube.com/watch?v=vidAAAAAAAA", "https://music.youtube.com/playlist?list=PL%201"]

    page.route("**/api/track-detail*", _json({"video_id": "vidAAAAAAAA", "tags": []}))
    page.evaluate("window.showTrackDetailModal('Ada', 'One', 'playlist')")
    link = page.locator("#detail-links a", has_text="Open in YouTube Music")
    expect(link).to_have_attribute("href", urls[0])


_ROW_PARTS = """row => ({
  info: [...row.querySelectorAll(':scope > .track-info > span')].map(s => [s.className, s.textContent.trim()]),
  right: [...row.querySelectorAll(':scope > .track-ytm > *')].map(e => e.className),
  ids: row.querySelector('.track-ytm-id').textContent.replace(/\\s+/g, ' ').trim(),
  artist: row.dataset.originalArtist || null,
  action: row.dataset.action || null,
})"""


def test_the_history_sync_and_action_rows_are_laid_out_as_the_track_rows(page):
    sync = {"id": 7, "sync_type": "main", "trigger": "manual", "status": "success", "duration_secs": 2.5, "started_at": None}
    sync |= {"tracks_resolved": 1, "tracks_total": 2, "cache_hits": 1, "cache_misses": 1, "api_searches": 3}
    action = {"timestamp": None, "action_type": "blacklist_add", "artist": "Ada", "title": "One", "detail": "why", "source": "web"}
    page.route("**/api/history/syncs?*", _json({"syncs": [sync], "total": 1}))
    page.route("**/api/history/actions?*", _json({"actions": [action], "total": 1}))
    page.evaluate("window.switchTab('history')")
    page.locator('[data-history-tab="syncs"]').click()
    synced = page.locator("#historySyncList .track-item").first.evaluate(_ROW_PARTS)
    assert synced == {
        "info": [["track-artist", "n/a"], ["track-title", "main · manual"]],
        "right": ["", "track-ytm-id"],
        "ids": "Resolved: 1/2 · Cache: 1/2 · API: 3",
        "artist": None,
        "action": "showHistorySyncModal",
    }
    page.locator('[data-history-tab="actions"]').click()
    acted = page.locator("#historyActionList .track-item").first.evaluate(_ROW_PARTS)
    assert acted == {
        "info": [["track-artist", "n/a"], ["track-title", "Blacklisted"]],
        "right": ["", "track-ytm-id"],
        "ids": "why web",
        "artist": "Ada",
        "action": None,
    }


_VISIBLE = "items => items.filter(item => item.style.display !== 'none').length"


@pytest.mark.parametrize(
    ("tab", "search", "chips", "items"),
    [
        ("playlist", "#playlistSearch", ".filter-chip:not([data-panel])", "#playlistTracks .track-item"),
        ("cache", "#cacheSearch", '.filter-chip[data-panel="cache"]', ".cache-item"),
        ("tags", "#tagsSearch", '.filter-chip[data-panel="tags"]', ".tag-item"),
    ],
)
def test_each_filter_chip_shows_as_many_items_as_it_counts(page, tab, search, chips, items):
    page.evaluate(f"window.switchTab('{tab}')")
    total = page.locator(items).count()
    assert total > 1
    page.fill(search, page.locator(items).first.get_attribute("data-artist")[:2])
    searched = page.locator(items).evaluate_all(_VISIBLE)
    assert 0 < searched < total
    counted = 0
    for chip in page.locator(f"{chips}:has(.chip-count)").all():
        chip.click()
        count = chip.locator(".chip-count").text_content().strip("()")
        assert page.locator(items).evaluate_all(_VISIBLE) == int(count or 0), chip.get_attribute("data-filter")
        counted += 1
    assert counted > 1


def test_the_not_found_search_hides_what_does_not_match(page):
    page.evaluate("window.switchTab('notfound')")
    items = page.locator(".notfound-item")
    total = items.count()
    assert total > 0
    page.fill("#notfoundSearch", "no artist is called this")
    assert items.evaluate_all(_VISIBLE) == 0
    page.fill("#notfoundSearch", items.first.get_attribute("data-artist"))
    assert 0 < items.evaluate_all(_VISIBLE) <= total


@pytest.mark.parametrize(
    ("switch", "listed"),
    [
        ("document.querySelector('.tab[data-tab=\"history\"]').click()", "/api/history/tracks"),
        ("window.switchTab('history')", "/api/history/tracks"),
        ("window.switchHistoryView('syncs')", "/api/history/syncs"),
    ],
)
def test_one_switch_to_history_loads_it_once(page, switch, listed):
    sent = []
    page.on("request", lambda request: sent.append(request.url) if "/api/history/" in request.url else None)
    with page.expect_response(lambda response: listed in response.url):
        page.evaluate(f"() => {{ {switch} }}")
    page.wait_for_timeout(500)
    assert len([url for url in sent if "/api/history/status" in url]) == 1
    assert len([url for url in sent if listed in url]) == 1


def test_the_track_source_and_the_failure_details_title_are_translated(page):
    with_translations(page, {"Search": "Suche", "Custom Playlist '%(name)s' Failure Details": "Fehler in %(name)s"})
    page.route("**/api/track-detail*", _json({"source": "search", "tags": []}))
    page.evaluate("window.showTrackDetailModal('Ada', 'One', 'playlist')")
    expect(page.locator("#detail-source .badge")).to_have_text("Suche")
    page.evaluate("window.closeModal('trackDetailModal')")

    failure = {"has_failure": True, "sync_type": "tags", "playlist_name": "Road trip", "error": "boom", "timestamp": None}
    page.route("**/api/failure_log", _json(failure))
    page.evaluate("window.checkFailureLog()")
    page.wait_for_selector("#syncFailureBanner")
    page.evaluate("window.showFailureLogModal()")
    expect(page.locator("#failureLogModal .failure-modal-title")).to_have_text("Fehler in Road trip")


def test_the_empty_console_shows_the_text_the_template_gives_it(page):
    before = "el => getComputedStyle(el, '::before').content"
    output = page.locator("#syncOutput")
    assert output.evaluate(before) == '"Click \\"Run\\" to start sync..."'
    output.evaluate("el => { el.dataset.empty = 'Klicke auf Ausführen' }")
    assert output.evaluate(before) == '"Klicke auf Ausführen"'
