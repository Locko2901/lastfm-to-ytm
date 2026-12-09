"""JSON answers that several route modules give alike."""

from __future__ import annotations

import logging
from typing import Any

from flask import jsonify
from flask.typing import ResponseReturnValue
from flask_babel import gettext as _

logger = logging.getLogger(__name__)


def save_failed(action: str, error: OSError, **extra: Any) -> ResponseReturnValue:
    """The 500 answer when credentials could not be written; ``action`` ("save the API secret") goes to the log with the error."""
    logger.error("Failed to %s: %s", action, error)
    return jsonify({**extra, "error": _("Failed to save credentials")}), 500
