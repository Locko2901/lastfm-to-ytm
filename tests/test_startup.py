"""One start for every process: ``prepare_install`` and the CLI's ``cli``."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

import run
import run_tags
import src.config as config_mod
import src.main as main_mod
import src.migration as migration_mod

ROOT = Path(__file__).parent.parent


@pytest.fixture
def install(tmp_path, monkeypatch):
    """A 2.x install in ``tmp_path``: ``cache/`` paths and 2.x names in ``.env``."""
    monkeypatch.delenv("RUNTIME_DIR", raising=False)
    monkeypatch.delenv("CACHE_DIR", raising=False)
    for module in (config_mod, migration_mod):
        monkeypatch.setattr(module, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(config_mod, "_LEGACY_CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(migration_mod, "RUNTIME_DIR", tmp_path / "runtime")
    env = tmp_path / ".env"
    env.write_text("LASTFM_USER=bob\nLASTFM_API_KEY=k\nHISTORY_DB_FILE=cache/history.db\n", encoding="utf-8")
    return env


def test_prepare_install_rewrites_the_cache_paths_and_migrates(install):
    migration_mod.prepare_install()
    assert install.read_text(encoding="utf-8").splitlines() == [
        "SCROBBLE_SOURCE=lastfm",
        "AUDIOSCROBBLER_USER=bob",
        "AUDIOSCROBBLER_API_KEY=k",
        "HISTORY_DB_FILE=runtime/history.db",
        "PLAYLIST_NAME=Last.fm Recents (auto)",
    ]


def _load_gunicorn_conf():
    spec = importlib.util.spec_from_file_location("gunicorn_conf", ROOT / "devops" / "gunicorn.conf.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_gunicorn_prepares_the_install_and_logs_it_once(install):
    messages: list[str] = []
    server = SimpleNamespace(log=SimpleNamespace(info=messages.append, warning=messages.append))

    _load_gunicorn_conf().on_starting(server)

    assert "HISTORY_DB_FILE=runtime/history.db" in install.read_text(encoding="utf-8")
    assert messages == [], "src.config logs the cache/ rewrite itself"


@pytest.fixture
def steps(monkeypatch):
    """Record the start steps ``cli`` takes, in order, with a stub for each."""
    calls: list[str] = []
    settings = SimpleNamespace(log_level="DEBUG")
    monkeypatch.setattr(main_mod, "prepare_install", lambda: calls.append("prepare_install"))

    def from_env():
        calls.append("from_env")
        return settings

    monkeypatch.setattr(main_mod.Settings, "from_env", staticmethod(from_env))
    monkeypatch.setattr(main_mod, "configure_logging", lambda level: calls.append(f"logging {level}"))
    monkeypatch.setattr(main_mod, "warn_env_incomplete", lambda: calls.append("warn_env_incomplete"))
    monkeypatch.setattr(main_mod, "save_failure_log", lambda msg, _tb: calls.append(f"failure log: {msg}"))
    monkeypatch.delenv("SYNC_DRY_RUN", raising=False)
    return calls, settings


def test_cli_prepares_the_install_before_it_reads_the_settings(steps, monkeypatch):
    calls, settings = steps
    monkeypatch.setenv("SYNC_DRY_RUN", "1")

    main_mod.cli(lambda s, *, dry_run: calls.append(f"workflow {s is settings} dry_run={dry_run}"))

    assert calls == ["prepare_install", "from_env", "logging DEBUG", "warn_env_incomplete", "workflow True dry_run=True"]


def test_cli_keeps_a_failure_log_and_raises(steps):
    calls, _settings = steps

    def workflow(_settings, **_options):
        raise RuntimeError("HTTP 401 Unauthorized")

    with pytest.raises(RuntimeError):
        main_mod.cli(workflow)
    assert calls[-1] == "failure log: HTTP 401 - Authentication expired"


@pytest.mark.parametrize(("entry", "workflow"), [(run, main_mod.run), (run_tags, main_mod.run_tags)])
def test_each_command_runs_its_workflow_through_cli(entry, workflow, monkeypatch):
    ran: list[object] = []
    monkeypatch.setattr(entry, "cli", ran.append)
    entry.run()
    assert ran == [workflow]
