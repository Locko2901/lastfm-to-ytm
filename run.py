"""CLI entrypoint (main playlist sync)."""

from src.main import cli
from src.main import run as _run


def run() -> None:
    """Entry point for scrobble-sync command."""
    cli(_run, sync_type="main")


if __name__ == "__main__":
    run()
