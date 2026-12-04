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


def test_the_history_import_shows_the_picked_file(page):
    page.evaluate("window.showHistoryDataModal()")
    page.wait_for_selector("#historyDataModal.active")
    tables = {"tables": {"tracks": [{}, {}], "syncs": [{}], "actions": []}}
    page.locator("#historyDataModal input[type=file]").set_input_files(_file("history.json", json.dumps(tables)))
    expect(page.locator("#historyDataModal .import-stats")).to_contain_text("history.json")


def test_the_teleporter_takes_a_backup_file_and_refuses_others(page):
    page.evaluate("window.showTeleporterModal()")
    page.wait_for_selector("#teleporterModal.active")
    page.locator("#teleporter-file-input").set_input_files(_file("data.json", "{}"))
    page.wait_for_selector("#toastContainer .toast.error:has-text('Please select a .bin backup file')")
    _drop(page, "#teleporter-dropzone", "backup.bin", "x")
    expect(page.locator("#teleporter-file-name")).to_have_text("backup.bin")
    expect(page.locator("#teleporter-dropzone")).to_be_hidden()
