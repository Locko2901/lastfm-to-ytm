"""Helpers several places share: asking first, moving through suggestions, saving a playlist's blacklist,
reloading a cached playlist, export formats, the Teleporter's password and starting the sync console."""

from __future__ import annotations

import json

import pytest

from ._app import wait_for_app

expect = pytest.importorskip("playwright.sync_api").expect


def _json(payload, status=200):
    def handler(route, _request):
        route.fulfill(status=status, content_type="application/json", body=json.dumps(payload))

    return handler


def _toast(page, text: str, kind: str = "success") -> None:
    page.wait_for_selector(f"#toastContainer .toast.{kind}:has-text({json.dumps(text)})")


def _start(page, call: str) -> None:
    """Run ``call`` without waiting for it (it may wait for the confirm dialog this test answers)."""
    page.evaluate(f"() => {{ {call} }}")


def _requests(page, method: str, part: str) -> list:
    seen = []
    page.on("request", lambda r: seen.append(r) if r.method == method and part in r.url else None)
    return seen


@pytest.mark.parametrize(
    ("call", "message", "method", "endpoint"),
    [
        ("window.cacheClearSearchNotfound()", "Delete all not-found search cache entries?", "DELETE", "/api/cache"),
        ("window.deleteYtmPlaylist('PL1', 'Road trip')", "Delete 'Road trip' from YouTube Music? This cannot be undone.", "DELETE", "/api/playlist"),
    ],
)
def test_a_deletion_asks_first_and_does_nothing_on_cancel(page, call, message, method, endpoint):
    sent = _requests(page, method, endpoint)
    _start(page, call)
    page.wait_for_selector("#appConfirmModal.active")
    expect(page.locator("#appConfirmMessage")).to_have_text(message)
    page.locator("#appConfirmCancelBtn").click()
    page.wait_for_timeout(200)
    assert sent == []


def _selected(page, dropdown: str) -> list[int]:
    return page.eval_on_selector_all(f"{dropdown} .tag-input-option", "os => os.flatMap((o, i) => (o.classList.contains('selected') ? [i] : []))")


def test_arrow_keys_move_through_tag_suggestions_and_stop_at_the_ends(page):
    page.route("**/api/tags/suggestions*", _json({"tags": ["rock", "pop", "jazz"]}))
    page.evaluate("window.showCustomPlaylistModal()")
    page.wait_for_selector("#customPlaylistModal.active")
    field = page.locator("#custompl-tags-group .tag-input-field")
    field.fill("o")
    dropdown = "#custompl-tags-group .tag-input-dropdown"
    expect(page.locator(f"{dropdown} .tag-input-option")).to_have_text(["rock", "pop", 'Add "o"'])
    steps = ["ArrowDown", "ArrowDown", "ArrowDown", "ArrowDown", "ArrowUp", "ArrowUp", "ArrowUp"]
    seen = []
    for key in steps:
        field.press(key)
        seen.append(_selected(page, dropdown))
    assert seen == [[0], [1], [2], [2], [1], [0], [0]]


def test_arrow_keys_move_through_the_seed_picker_and_stop_at_the_ends(page):
    page.route("**/api/discovery/seed-options", _json({"artists": ["Ada", "Bea", "Cy"], "tracks": [], "source": "history"}))
    page.evaluate("window.showCustomPlaylistModal()")
    page.wait_for_selector("#customPlaylistModal.active")
    page.select_option("#custompl-kind", "discovery")
    page.locator("#custompl-discovery-auto").uncheck()
    field = page.locator("#custompl-seed-search")
    field.focus()
    field.fill("")
    field.press("a")
    dropdown = "#custompl-seed-dropdown"
    expect(page.locator(f"{dropdown} .tag-input-option")).to_have_text(["Ada", "Bea"])
    seen = []
    for key in ["ArrowDown", "ArrowDown", "ArrowDown", "ArrowUp", "ArrowUp"]:
        field.press(key)
        seen.append(_selected(page, dropdown))
    assert seen == [[0], [1], [1], [0], [0]]


def test_enter_picks_the_highlighted_tag_suggestion_or_else_adds_what_was_typed(page):
    page.route("**/api/tags/suggestions*", _json({"tags": ["rock", "pop", "jazz"]}))
    page.evaluate("window.showCustomPlaylistModal()")
    page.wait_for_selector("#customPlaylistModal.active")
    field = page.locator("#custompl-tags-group .tag-input-field")
    field.fill("o")
    expect(page.locator("#custompl-tags-group .tag-input-dropdown .tag-input-option")).to_have_text(["rock", "pop", 'Add "o"'])
    field.press("ArrowDown")
    field.press("ArrowDown")
    field.press("Enter")
    pills = page.locator("#custompl-tags-group .tag-input-pill")
    expect(pills).to_have_text(["pop"])
    expect(field).to_have_value("")
    field.fill("blues")
    field.press("Enter")
    expect(pills).to_have_text(["pop", "blues"])
    assert page.input_value("#custompl-tags") == "pop, blues"


def test_enter_picks_the_highlighted_seed(page):
    page.route("**/api/discovery/seed-options", _json({"artists": ["Ada", "Bea", "Cy"], "tracks": [], "source": "history"}))
    page.evaluate("window.showCustomPlaylistModal()")
    page.wait_for_selector("#customPlaylistModal.active")
    page.select_option("#custompl-kind", "discovery")
    page.locator("#custompl-discovery-auto").uncheck()
    field = page.locator("#custompl-seed-search")
    field.focus()
    field.press("a")
    expect(page.locator("#custompl-seed-dropdown .tag-input-option")).to_have_text(["Ada", "Bea"])
    field.press("ArrowDown")
    field.press("ArrowDown")
    field.press("Enter")
    expect(page.locator("#custompl-seed-pills .tag-input-pill")).to_have_text(["Bea"])
    expect(field).to_have_value("")


def test_the_seed_picker_shows_its_options_once_they_arrive(page):
    held = []
    page.route("**/api/discovery/seed-options", lambda route, _request: held.append(route))
    page.evaluate("window.showCustomPlaylistModal()")
    page.wait_for_selector("#customPlaylistModal.active")
    page.select_option("#custompl-kind", "discovery")
    page.locator("#custompl-discovery-auto").uncheck()
    field = page.locator("#custompl-seed-search")
    field.focus()
    field.press("a")
    options = page.locator("#custompl-seed-dropdown .tag-input-option")
    page.wait_for_timeout(300)
    # While the options load, the picker does not claim there is no listening history.
    expect(options).to_have_count(0)
    assert held, "the seed options were not asked for"
    for route in held:
        route.fulfill(content_type="application/json", body=json.dumps({"artists": ["Ada", "Bea", "Cy"], "tracks": [], "source": "history"}))
    # They show without another key, and the arrow keys move through them.
    expect(options).to_have_text(["Ada", "Bea"])
    field.press("ArrowDown")
    field.press("ArrowDown")
    assert _selected(page, "#custompl-seed-dropdown") == [1]


def test_a_blacklist_change_is_saved_and_rolled_back_when_the_save_fails(page):
    bodies = []
    fail = {"now": False}

    def save(route, request):
        if request.method != "POST":
            route.fallback()
            return
        bodies.append(json.loads(request.post_data))
        route.fulfill(status=500 if fail["now"] else 200, content_type="application/json", body="{}")

    page.route("**/api/custom-playlists", save)
    page.evaluate("window.switchTab('custompl')")
    # The cards are in the server's HTML; the playlists' data the blacklist changes is loaded after.
    page.evaluate("window.loadPlaylistsData()")
    page.evaluate("window.blacklistFromPlaylist(0, 'Ada', 'First')")
    _toast(page, "First blacklisted from")
    assert "ada|first" in bodies[-1]["playlists"][0]["blacklist"]

    fail["now"] = True
    page.evaluate("window.unblacklistFromPlaylist(0, 'Ada', 'First')")
    _toast(page, "Failed to restore track", "error")
    fail["now"] = False
    page.evaluate("window.blacklistFromPlaylist(0, 'Bo', 'Second')")
    _toast(page, "Second blacklisted from")
    assert {"ada|first", "bo|second"} <= set(bodies[-1]["playlists"][0]["blacklist"])


# A translation that puts the playlist first: only one message with both names can say it.
_PLAYLIST_FIRST = """
let page = {}
const extra = {
  "%(artist)s blacklisted from %(playlist)s": "In %(playlist)s blacklisted: %(artist)s",
  "%(artist)s restored in %(playlist)s": "In %(playlist)s restored: %(artist)s",
}
Object.defineProperty(window, "__i18n__", { get: () => ({ ...page, ...extra }), set: v => { page = v }, configurable: true })
"""


def test_an_artist_blacklist_change_names_the_artist_and_the_playlist_in_one_sentence(page):
    page.context.add_init_script(_PLAYLIST_FIRST)
    page.reload()
    wait_for_app(page)
    saved = []

    def save(route, request):
        if request.method != "POST":
            route.fallback()
            return
        saved.append(json.loads(request.post_data)["playlists"][0]["blacklist_artists"])
        route.fulfill(content_type="application/json", body="{}")

    page.route("**/api/custom-playlists", save)
    page.evaluate("window.switchTab('custompl')")
    page.evaluate("window.loadPlaylistsData()")
    name = page.locator('.expandable-card[data-pl-index="0"] h3').first.text_content().strip()
    page.evaluate("window.blacklistArtistFromPlaylist(0, 'Ada')")
    _toast(page, f"In {name} blacklisted: Ada")
    page.evaluate("window.blacklistArtistFromPlaylist(0, 'Ada')")
    _toast(page, "Artist already blacklisted", "info")
    page.evaluate("window.unblacklistArtistFromPlaylist(0, 'Ada')")
    _toast(page, f"In {name} restored: Ada")
    assert [("ada" in names) for names in saved] == [True, False]


def test_a_failed_save_or_delete_without_an_error_from_the_server_says_what_failed(page):
    def broken(route, request):
        if request.method in ("POST", "DELETE"):
            route.fulfill(status=500, body="oops")
        else:
            route.fallback()

    page.route("**/api/custom-playlists", broken)
    page.route("**/api/custom-playlists/0", broken)
    page.evaluate("window.switchTab('custompl')")
    page.evaluate("window.loadPlaylistsData()")
    page.evaluate("window.showCustomPlaylistModal(0)")
    page.wait_for_selector("#customPlaylistModal.active")
    page.evaluate("window.saveCustomPlaylist()")
    _toast(page, "Failed to save custom playlist", "error")
    page.evaluate("window.closeModal('customPlaylistModal')")
    page.evaluate("window.deleteCustomPlaylist(0, 'Mix')")
    page.evaluate("window.confirmDeletePlaylist()")
    _toast(page, "Failed to delete custom playlist", "error")


def test_a_cached_playlist_reloads_its_tracks_after_one_is_removed(page):
    tracks = [{"artist": "Ada", "title": "One", "video_id": "vid00000001"}, {"artist": "Bo", "title": "Two", "video_id": "vid00000002"}]
    loads = []

    def playlist_tracks(route, _request):
        loads.append(1)
        route.fulfill(content_type="application/json", body=json.dumps({"tracks": tracks[len(loads) - 1 :]}))

    summary = {
        "search": {"total": 0, "found": 0, "not_found": 0},
        "tags": {"total": 0, "with_tags": 0, "empty": 0},
        "playlists": [{"name": "Mix", "video_count": 2}],
    }
    page.route("**/api/cache/summary", _json(summary))
    page.route("**/api/cache/playlist-tracks*", playlist_tracks)
    page.route("**/api/cache/playlist/track", _json({"ok": True}))
    page.evaluate("window.showCacheAdminModal()")
    page.wait_for_selector("#cacheAdminModal.active")
    page.evaluate("window.cacheAdminTogglePlaylist('Mix')")
    expect(page.locator(".cache-admin-pl-track")).to_have_count(2)
    page.evaluate("window.cacheRemovePlaylistTrack('Mix', 'vid00000001')")
    _toast(page, "Removed track from cached template")
    expect(page.locator(".cache-admin-pl-track")).to_have_count(1)
    assert len(loads) == 2


def test_an_export_format_is_deleted_after_asking_and_a_draft_needs_a_template(page):
    formats = [{"name": "Mine", "template": "{artist}", "extension": "txt"}]
    puts = []

    def export_formats(route, request):
        if request.method == "PUT":
            puts.append(json.loads(request.post_data))
            route.fulfill(content_type="application/json", body=json.dumps({"formats": []}))
        else:
            route.fulfill(content_type="application/json", body=json.dumps({"formats": formats}))

    page.route("**/api/export-formats", export_formats)
    page.evaluate("import('/static/js/modules/customExport.js').then(m => m.loadExportFormats())")
    _start(page, "window.deleteExportFormatByName('Mine')")
    page.wait_for_selector("#appConfirmModal.active")
    expect(page.locator("#appConfirmMessage")).to_have_text('Delete the export format "Mine"?')
    page.locator("#appConfirmAcceptBtn").click()
    _toast(page, "Export format deleted")
    assert puts == [{"formats": []}]

    page.evaluate("window.showCustomExportModal(document.body)")
    page.wait_for_selector("#customExportModal.active")
    page.locator("#customExportModal textarea").first.fill("")
    page.evaluate("window.downloadCustomExport()")
    _toast(page, "Template cannot be empty", "error")


def test_the_teleporter_needs_a_password_and_sends_it_with_the_backup(page):
    sent = []

    def preview(route, request):
        sent.append(request.post_data_buffer)
        route.fulfill(content_type="application/json", body=json.dumps({"files": [".env"], "file_count": 1}))

    page.route("**/api/teleporter/preview", preview)
    page.evaluate("window.showTeleporterModal()")
    page.wait_for_selector("#teleporterModal.active")
    page.locator("#teleporter-file-input").set_input_files({"name": "backup.bin", "mimeType": "application/octet-stream", "buffer": b"BIN"})
    page.evaluate("window.teleporterPreview()")
    _toast(page, "Enter the decryption password", "error")
    assert sent == []
    page.locator("#teleporter-import-password").fill("s3cret-pass")
    page.evaluate("window.teleporterPreview()")
    expect(page.locator("#teleporter-preview")).to_be_visible()
    body = sent[0]
    assert b'name="password"' in body and b"s3cret-pass" in body and b'filename="backup.bin"' in body


def test_a_new_run_opens_an_empty_console_in_its_running_state(page):
    pending = []
    page.route("**/run_sync", lambda route, _request: pending.append(route))
    page.evaluate("document.getElementById('syncOutput').textContent = 'old lines'")
    page.evaluate("import('/static/js/modules/sync.js').then(m => { m.runSync('run.py', null, { dryRun: true }) })")
    page.wait_for_function("() => document.getElementById('syncStatusText').textContent === 'Previewing...'")
    assert page.text_content("#syncOutput") == ""
    assert "running" in page.get_attribute("#syncIndicator", "class")
    assert page.locator("#runSyncBtn").is_hidden() and page.locator("#stopSyncBtn").is_visible()
    pending[0].fulfill(status=500, content_type="application/json", body=json.dumps({"error": "busy"}))
    page.wait_for_function("() => document.getElementById('syncStatusText').textContent === 'Error: busy'")
    assert page.locator("#runSyncBtn").is_visible()
