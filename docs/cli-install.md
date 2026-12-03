# CLI Install

Run the sync engine (and optionally the web dashboard) without Docker. You manage `.env`, credentials, and scheduling yourself.

!!! tip "Most users want Docker"
    The [Docker quickstart](quickstart.md) is faster, handles scheduling, and bundles the same dashboard. Use this CLI path if you don't want Docker; you can still run the web UI manually by installing the `[web]` extras (see below).

## Prerequisites

- Python 3.10+
- A free [ListenBrainz](https://listenbrainz.org/) account that receives your listens (only its username is needed; see [Listen Sources](sources.md))
- YouTube Music auth exported for `ytmusicapi`: see the [browser setup guide](https://ytmusicapi.readthedocs.io/en/stable/setup/browser.html)
- _Optional but recommended:_ [uv](https://docs.astral.sh/uv/), a fast Python package/venv manager that replaces `python -m venv` + `pip`. Install it with `curl -LsSf https://astral.sh/uv/install.sh | sh` (macOS/Linux) or `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"` (Windows). You can also `pipx install uv` or `pip install uv`.

!!! warning
    Keep `browser.json` private. Never commit it.

---

## 1. Install

=== "Stable channel"

    === "uv (recommended)"

        ```bash
        git clone https://github.com/Locko2901/scrobble-sync.git
        cd scrobble-sync
        git checkout "$(git tag --sort=-v:refname | head -1)"   # latest release tag

        uv venv                        # creates .venv
        source .venv/bin/activate      # macOS/Linux
        # .venv\Scripts\activate       # Windows

        uv pip install .
        ```

    === "pip"

        ```bash
        git clone https://github.com/Locko2901/scrobble-sync.git
        cd scrobble-sync
        git checkout "$(git tag --sort=-v:refname | head -1)"   # latest release tag

        python -m venv .venv
        source .venv/bin/activate      # macOS/Linux
        # .venv\Scripts\activate       # Windows

        python -m pip install --upgrade pip
        pip install .
        ```

    !!! note "About `git checkout <tag>`"
        Checking out a tag leaves you in **detached HEAD** state. That's expected: you're pinning to a specific release. To update later, re-run the `git fetch --tags` + `git checkout` lines from the [Updating](#updating) section below.

=== "Dev channel"

    === "uv (recommended)"

        ```bash
        git clone https://github.com/Locko2901/scrobble-sync.git
        cd scrobble-sync

        uv venv                        # creates .venv
        source .venv/bin/activate      # macOS/Linux
        # .venv\Scripts\activate       # Windows

        uv pip install .
        ```

    === "pip"

        ```bash
        git clone https://github.com/Locko2901/scrobble-sync.git
        cd scrobble-sync

        python -m venv .venv
        source .venv/bin/activate      # macOS/Linux
        # .venv\Scripts\activate       # Windows

        python -m pip install --upgrade pip
        pip install .
        ```

See [Release Channels](channels.md) if you're unsure which to pick.

!!! tip "Want the web dashboard too?"
    Replace `pip install .` with `pip install ".[web]"` (or `uv pip install ".[web]"`), then run `pybabel compile -d web/translations` before starting the dashboard. Start it with `scrobble-sync-web` (binds to `http://localhost:2002`).

    The `pybabel compile` step is required because the compiled `.mo` translation files are gitignored; skip it and the language dropdown won't switch locales.

## 2. Create your `.env`

Copy the template and edit it with your credentials:

```bash
cp .env.example .env
$EDITOR .env   # set LISTENBRAINZ_USER at minimum
```

The minimum required keys:

```ini
SCROBBLE_SOURCE=listenbrainz
LISTENBRAINZ_USER=<your ListenBrainz username>
PLAYLIST_NAME=Recents (auto)   # whatever you want the playlist called
```

Everything else has sensible defaults. See the [full Configuration reference](configuration.md) for all available settings (search tuning, recency weighting, weekly playlists, webhooks, history database, etc.).

## 3. Export YouTube Music auth

Follow the [ytmusicapi browser setup guide](https://ytmusicapi.readthedocs.io/en/stable/setup/browser.html) once; it walks you through copying request headers from your browser's DevTools.

```bash
ytmusicapi browser   # interactive setup, writes browser.json
```

!!! warning
    Keep `browser.json` private. It contains your YouTube Music session.

## 4. Run a sync

```bash
python run.py     # or just: scrobble-sync
# uv users: uv run run.py   (no need to activate .venv first)
```

To sync your [custom playlists](tag-playlists.md) instead, run:

```bash
python run_tags.py    # or just: scrobble-sync-tags
# uv users: uv run run_tags.py
```

### Preview (dry run)

Set `SYNC_DRY_RUN=1` to resolve tracks and compute what *would* change without touching YouTube Music. Nothing is added, removed, or reordered:

```bash
SYNC_DRY_RUN=1 python run.py        # preview the main playlist (+ weekly, if enabled)
SYNC_DRY_RUN=1 python run_tags.py   # preview custom playlists
```

A per-playlist summary (added / removed / reordered) is logged to the console, and the full preview is written to `runtime/.dry_run_preview.json`, the same file the web dashboard reads for its preview view.

For what actually happens during a sync, see [How It Works](how-it-works.md).

---

## Manual Scheduling

Without the web dashboard, set up scheduling yourself.

=== "Cron (Linux/macOS)"

    ```bash
    crontab -e

    # Example: run every day at 00:05
    5 0 * * * cd /path/to/repo && /usr/bin/python3 run.py >> playlist.log 2>&1
    ```

=== "systemd (Linux)"

    ```ini
    # /etc/systemd/system/scrobble-sync.service
    [Unit]
    Description=scrobble-sync playlist update
    After=network-online.target

    [Service]
    Type=oneshot
    WorkingDirectory=/path/to/repo
    ExecStart=/usr/bin/python3 /path/to/repo/run.py

    # /etc/systemd/system/scrobble-sync.timer
    [Unit]
    Description=Run the scrobble-sync playlist update daily

    [Timer]
    OnCalendar=*-*-* 00:05:00
    Persistent=true

    [Install]
    WantedBy=timers.target
    ```

=== "Windows Task Scheduler"

    - **Program/script**: path to `python.exe`
    - **Add arguments**: `C:\path\to\repo\run.py`
    - **Start in**: `C:\path\to\repo`
    - **Trigger**: Daily at a time you prefer

!!! tip "Using uv for scheduled runs"
    You can skip the venv path entirely with `uv run`. Use an absolute path to `uv` (cron/systemd have a minimal `PATH`), e.g. `cd /path/to/repo && /path/to/uv run run.py`, or in a systemd unit `ExecStart=/path/to/uv run /path/to/repo/run.py` with `WorkingDirectory=/path/to/repo`.

---

## Updating

```bash
git fetch --tags
git checkout "$(git tag --sort=-v:refname | head -1)"   # stable; or `git checkout main` for dev
source .venv/bin/activate
pip install --upgrade ".[web]"        # drop [web] if installed without it
# uv users: uv pip install --upgrade ".[web]"
```

!!! warning "Web dashboard users: compile translations"
    If you installed with `[web]`, also run `pybabel compile -d web/translations` after upgrading. The compiled `.mo` catalogs are gitignored and Flask-Babel silently falls back to source strings without them, so the language dropdown won't switch locales.

Restart whatever runs the sync (cron, systemd, `scrobble-sync-web`, etc.) after upgrading.

Updating from 2.x? The first run of v3 migrates your `.env` and files, and the 2.x command names keep working through v3; see [Migrating from 2.x](migration.md). If your clone's folder is still called `lastfm-to-ytm`, that's fine: the folder name doesn't matter.

See [Release Channels](channels.md) for stable vs. dev and how to pin a specific release.
