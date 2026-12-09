"""The listen source's name on the Connect buttons follows the source picked, in the setup wizard and in Settings."""

from __future__ import annotations

import pytest

expect = pytest.importorskip("playwright.sync_api").expect


@pytest.mark.parametrize(("source", "label"), [("librefm", "Libre.fm"), ("lastfm", "Last.fm")])
def test_the_setup_wizard_names_the_source_picked(page, source, label):
    page.evaluate("window.showSetupWizard()")
    page.wait_for_selector("#setupModal.active")
    page.select_option("#setup-source", source)
    names = page.locator("#setupModal [data-source-name]")
    assert names.count() > 0
    for i in range(names.count()):
        expect(names.nth(i)).to_have_text(label)


@pytest.mark.parametrize(("source", "label"), [("librefm", "Libre.fm"), ("lastfm", "Last.fm")])
def test_settings_name_the_source_picked_before_any_save(page, source, label):
    page.evaluate("window.showSettingsModal()")
    page.wait_for_function("() => window._originalSettings && document.getElementById('SCROBBLE_SOURCE').value")
    page.select_option("#SCROBBLE_SOURCE", source)
    names = page.locator("#settingsForm [data-source-name]")
    assert names.count() > 0
    for i in range(names.count()):
        expect(names.nth(i)).to_have_text(label)


def test_a_label_the_page_does_not_know_shows_the_sources_name(page):
    result = page.evaluate(
        """async () => {
          const { sourceLabel } = await import('/static/js/modules/scrobbler.js')
          return [sourceLabel('listenbrainz'), sourceLabel('koito')]
        }"""
    )
    assert result == ["ListenBrainz", "koito"]


@pytest.mark.parametrize(("source", "status"), [("librefm", "Not connected"), ("lastfm", "Not connected: the API secret is missing")])
def test_settings_say_when_the_source_picked_needs_its_api_secret(page, source, status):
    page.evaluate("window.showSettingsModal()")
    page.wait_for_function("() => window._originalSettings && document.getElementById('SCROBBLE_SOURCE').value")
    page.select_option("#SCROBBLE_SOURCE", source)
    # No secret typed (the field is on another Settings page).
    page.evaluate("() => { const f = document.getElementById('AUDIOSCROBBLER_API_SECRET'); f.value = ''; f.dispatchEvent(new Event('input')) }")
    expect(page.locator('#settingsForm .scrobbler-auth[data-show-if="SCROBBLE_SOURCE=librefm|lastfm"] .auth-status-text')).to_have_text(status)
