"""The import dialogs' drop zones (utils.bindFileDropzone) and their JSON preview (utils.readJsonFile)."""

from __future__ import annotations

import json

import pytest

expect = pytest.importorskip("playwright.sync_api").expect

DATA = {"overrides": {"a": 1, "b": 2}, "blacklist": {"c": 1}, "tag_overrides": {}}


def _file(name: str, content: str | bytes) -> dict:
    body = content.encode() if isinstance(content, str) else content
    return {"name": name, "mimeType": "application/octet-stream", "buffer": body}


def _drop(page, zone: str, name: str, text: str) -> None:
    """Hold a file over ``zone``, then drop it, as a browser does."""
    page.evaluate(
        """([zone, name, text]) => {
          const el = document.querySelector(zone)
          const dt = new DataTransfer()
          dt.items.add(new File([text], name, { type: 'application/json' }))
          el.dispatchEvent(new DragEvent('dragover', { dataTransfer: dt, bubbles: true, cancelable: true }))
          window.__heldOver = el.classList.contains('dragover')
          el.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true }))
        }""",
        [zone, name, text],
    )


def _open_data_import(page):
    page.evaluate("window.showExportImportModal()")
    page.wait_for_selector("#exportImportModal.active")


def test_a_picked_json_file_shows_what_it_holds(page):
    _open_data_import(page)
    with page.expect_file_chooser() as chooser:
        page.locator("#import-dropzone").click()
    chooser.value.set_files(_file("backup.json", json.dumps(DATA)))
    preview = page.locator("#import-preview")
    expect(preview).to_be_visible()
    expect(page.locator("#import-stats")).to_contain_text("backup.json")
    expect(page.locator("#import-stats")).to_contain_text("Overrides: 2")
    expect(page.locator("#import-stats")).to_contain_text("Blacklist: 1")
    # The picker is emptied, so the same file can be picked again.
    assert page.locator("#import-file-input").evaluate("el => el.value") == ""


def test_a_dropped_json_file_shows_what_it_holds(page):
    _open_data_import(page)
    _drop(page, "#import-dropzone", "dropped.json", json.dumps(DATA))
    expect(page.locator("#import-stats")).to_contain_text("dropped.json")
    assert page.evaluate("window.__heldOver") is True
    assert "dragover" not in (page.locator("#import-dropzone").get_attribute("class") or "")


def test_another_kind_of_file_or_broken_json_is_refused(page):
    _open_data_import(page)
    page.locator("#import-file-input").set_input_files(_file("notes.txt", "hello"))
    page.wait_for_selector("#toastContainer .toast.error:has-text('Please select a JSON file')")
    page.locator("#import-file-input").set_input_files(_file("broken.json", "{not json"))
    page.wait_for_selector("#toastContainer .toast.error:has-text('Invalid JSON file')")
    expect(page.locator("#import-preview")).to_be_hidden()


# One file with both dumps' keys, so a dialog that showed the other's counts would be seen.
BOTH_DUMPS = {"tables": {"tracks": [{}, {}], "syncs": [{}], "actions": []}, "scrobbles": [{}, {}, {}]}


@pytest.mark.parametrize(
    ("opener", "modal", "other", "counts", "endpoint"),
    [
        ("showHistoryDataModal", "historyDataModal", "localHistoryDataModal", "Tracks: 2 · Syncs: 1 · Actions: 0", "/api/history/import"),
        ("showLocalHistoryDataModal", "localHistoryDataModal", "historyDataModal", "Tracks: 3", "/api/listen-history/import"),
    ],
)
def test_each_history_import_has_its_own_file_picker_preview_and_import(page, opener, modal, other, counts, endpoint):
    imports = []

    def record(route, request):
        imports.append(request.url)
        route.fulfill(content_type="application/json", body=json.dumps({"imported": 0}))

    page.route("**/api/history/import", record)
    page.route("**/api/listen-history/import", record)
    # The Export / Import button's action, as a click on it runs it.
    page.evaluate(f"document.querySelector('[data-action=\"{opener}\"]').click()")
    page.wait_for_selector(f"#{modal}.active")
    with page.expect_file_chooser(timeout=2_000) as chooser:
        page.locator(f"#{modal} .import-dropzone").click()
    chooser.value.set_files(_file("dump.json", json.dumps(BOTH_DUMPS)))
    stats = page.locator(f"#{modal} .import-stats")
    expect(stats).to_contain_text("dump.json")
    expect(page.locator(f"#{modal} .import-preview")).to_be_visible()
    assert stats.inner_text().splitlines()[-1].strip() == counts
    assert page.locator(f"#{other} .import-stats").inner_text() == ""
    # Merge sends the file to this dialog's import only.
    with page.expect_request(lambda r: r.method == "POST" and r.url.endswith(endpoint)):
        page.locator(f"#{modal} .import-preview .btn-success").click()
    page.wait_for_timeout(300)
    assert [url.split("/api/", 1)[1] for url in imports] == [endpoint.removeprefix("/api/")]


def test_the_teleporter_takes_a_backup_file_and_refuses_others(page):
    page.evaluate("window.showTeleporterModal()")
    page.wait_for_selector("#teleporterModal.active")
    page.locator("#teleporter-file-input").set_input_files(_file("data.json", "{}"))
    page.wait_for_selector("#toastContainer .toast.error:has-text('Please select a .bin backup file')")
    _drop(page, "#teleporter-dropzone", "backup.bin", "x")
    expect(page.locator("#teleporter-file-name")).to_have_text("backup.bin")
    expect(page.locator("#teleporter-dropzone")).to_be_hidden()
