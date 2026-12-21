"""CLI entrypoint (tag playlist sync)."""

from src.main import cli
from src.main import run_tags as _run_tags


def run() -> None:
    """Entry point for tag-based custom playlist sync only."""
    cli(_run_tags, sync_type="tags")


if __name__ == "__main__":
    run()
