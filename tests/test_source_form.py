"""The listen source form, written once for the setup wizard and Settings: both forms say the same thing in the same words."""

from __future__ import annotations

import html
import re

import pytest

pytest.importorskip("flask")


def words(markup: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", markup)).replace(" .", ".").strip())


def note(form: str, select_id: str, source: str) -> str:
    """The picker's note for ``source``."""
    return words(re.search(rf'<span class="form-hint[^"]*" data-show-if="{select_id}={source}"[^>]*>(.*?)</span>', form, re.S).group(1))


def hint_after(form: str, control_id: str, marker: str = "") -> str:
    """The explanation of the row whose control is ``control_id`` (or that holds ``marker``)."""
    start = form.index(marker or f'id="{control_id}"')
    return words(re.search(r'<span class="form-hint"[^>]*>(.*?)</span>', form[start:], re.S).group(1))


@pytest.mark.parametrize("source", ["librefm", "lastfm"])
def test_the_pickers_notes_are_the_same_in_both_forms(rendered, source):
    assert note(rendered("setupModal"), "setup-source", source) == note(rendered("settingsForm"), "SCROBBLE_SOURCE", source)


def test_the_api_key_and_the_token_are_explained_in_the_same_words(rendered):
    setup, settings = rendered("setupModal"), rendered("settingsForm")
    assert hint_after(setup, "setup-audioscrobbler-key") == hint_after(settings, "AUDIOSCROBBLER_API_KEY") == "Get yours at last.fm/api"
    token = words(re.search(r'<p class="form-hint">(.*?)</p>', setup[setup.index('data-show-if="setup-source=listenbrainz"') :], re.S).group(1))
    assert token == hint_after(settings, "listenbrainzTokenInput")
    assert token.startswith("Paste your ListenBrainz user token, from listenbrainz.org/settings. Needed for scrobbling")


def test_the_api_secret_is_one_explanation_after_a_lead_that_fits_the_form(rendered):
    setup, settings = rendered("setupModal"), rendered("settingsForm")
    explanation = (
        "Last.fm shows an API account's shared secret only when the account is created; without it, create a new API account "
        "and use its key and secret together: last.fm/api/account/create"
    )
    assert hint_after(setup, "setup-audioscrobbler-secret") == f"Only needed for the history scrobbler. {explanation}"
    assert hint_after(settings, "AUDIOSCROBBLER_API_SECRET") == f"Only needed for the history scrobbler (Automation). {explanation}"
    pointer = hint_after(settings, "", marker='data-field="AUDIOSCROBBLER_API_SECRET"')
    assert pointer == f"Connecting to Last.fm needs the shared secret of your API account. {explanation}"
