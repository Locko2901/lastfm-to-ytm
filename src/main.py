"""Facade for the workflow entry points.

The implementation lives in `src.workflows` and `src.observability`. This
module re-exports the public entry points (`run`, `run_tags`) and runs one
as a command (`cli`). For observability helpers, import directly from
`src.observability`.
"""

import os
import traceback
from collections.abc import Callable

from .config import Settings, configure_logging, warn_env_incomplete
from .migration import prepare_install
from .observability import extract_http_status, save_failure_log
from .workflows.main_sync import run
from .workflows.tag_sync import run_tags

__all__ = [
    "cli",
    "run",
    "run_tags",
]


def cli(workflow: Callable[..., None]) -> None:
    """Run ``workflow`` (``run`` or ``run_tags``) as a command: bring the install up to date, read the settings, and keep a failure log when it fails.

    ``SYNC_DRY_RUN=1`` makes it a dry run.
    """
    prepare_install()
    settings = Settings.from_env()
    configure_logging(settings.log_level)
    warn_env_incomplete()
    dry_run = os.environ.get("SYNC_DRY_RUN") == "1"
    try:
        workflow(settings, dry_run=dry_run)
    except Exception as e:
        error_msg = str(e)
        status = extract_http_status(error_msg)
        if status == 401 or "unauthorized" in error_msg.lower():
            save_failure_log("HTTP 401 - Authentication expired", traceback.format_exc())
        elif "Expecting value" in error_msg or "JSONDecodeError" in type(e).__name__:
            save_failure_log("Invalid auth file (browser.json may be empty or corrupted)", traceback.format_exc())
        elif status in (403, 429):
            save_failure_log(f"HTTP {status} - Access denied or rate limited", traceback.format_exc())
        else:
            save_failure_log(f"{type(e).__name__}: {error_msg}", traceback.format_exc())
        raise
