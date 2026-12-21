"""What can go wrong in a poll, as English texts the dashboard translates.

A poll error carries its ``kind`` (a new kind notifies, see ``PollOutcome``),
the message it names in ``POLL_ERRORS`` and the values that fill it. The
English text goes to the log, the poll history, the notifications and
Apprise; the Scrobbler page shows the message through ``_()`` in the
dashboard's language (``web.services.scrobbler.poll_error_text``). Babel reads
the messages from this file (babel.cfg).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..i18n import N_

POLL_ERRORS: dict[str, str] = {
    "history_signed_out": N_(
        "YouTube Music answered the history read as signed out, and retrying cannot fix that. Reconnect YouTube Music in "
        "Settings, General, copying the request headers from a private browser window so that normal browsing does not "
        "rotate the session; polling picks up again by itself."
    ),
    "history_refused": N_(
        "YouTube Music refused to read the history (HTTP 401): the browser authentication has expired, and retrying "
        "cannot fix that. Reconnect YouTube Music in the dashboard; polling picks up again by itself."
    ),
    "history_unreadable": N_("Could not read the YouTube Music history: %(error)s"),
    "unexpected": N_("Unexpected error: %(error)s"),
    "no_token": N_("Not connected to %(source)s: paste your user token in Settings"),
    "token_account": N_("The %(source)s token belongs to %(owner)s, but the username is %(user)s; use the right token"),
    "no_secret": N_("Not connected to %(source)s: add the API secret and run the Connect step in Settings"),
    "no_session": N_("Not connected to %(source)s: run the Connect step in Settings"),
    "session_account": N_("The %(source)s session belongs to %(owner)s, but the username is %(user)s; reconnect with the right account"),
    "recent_unreadable": N_("Could not read recent listens from %(source)s, plays wait for the next poll: %(error)s"),
    "credentials_rejected": N_("%(source)s rejected the credentials (%(error)s); reconnect in Settings"),
    "no_answer": N_("%(source)s did not answer; the next poll checks whether these plays landed: %(error)s"),
    "plays_refused": N_("%(source)s refused %(count)s play(s): %(error)s"),
    "daily_limit": N_("%(source)s's daily scrobble limit is reached; plays will be retried"),
}


@dataclass(frozen=True, slots=True)
class PollError:
    """One error of a poll: its ``kind``, the message it names in ``POLL_ERRORS`` and the values for it."""

    kind: str
    message: str
    values: dict[str, str | int] = field(default_factory=dict)

    @property
    def text(self) -> str:
        """The English text."""
        return POLL_ERRORS[self.message] % self.values
