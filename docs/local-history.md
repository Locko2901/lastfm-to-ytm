# Local History Database

By default, the tool builds your main playlist from a **recent** slice of your
listening history at your [listen source](sources.md). The **local history
database** changes this: it reads your *entire* listening history into a small
local SQLite database and ranks the playlist by **lifetime play count +
recency** instead.

!!! warning "Playlist behaviour changes"
    Enabling this changes how the main playlist is built. Instead of "what you
    played recently", the playlist becomes "your most-played tracks, weighted
    toward ones you've returned to lately". The resulting playlist can look
    noticeably different. This is expected.

## How it works

1. **First sync (full read).** When the local database is empty, the next sync
   reads your *complete* history from the listen source and stores, for every
   unique `(artist, track)`:
    - a lifetime **play count** (how often it was played),
    - the **first** and **last** time it was played.

    From ListenBrainz this uses its **export**: ListenBrainz prepares a ZIP of
    all your listens, which needs your **user token** (paste it under
    **Settings &rarr; General &rarr; Credentials** and **Connect**; see
    [Listen Sources](sources.md#listenbrainz)). Preparing it can take a few
    minutes for a large history. A sync waits up to 20 minutes for it, and if it
    is not ready by then, the next sync picks up the same export. From the other
    sources the history is read page by page, which is very slow on Libre.fm:
    Libre.fm (and the unsupported option) only pages from the newest listen
    back, so the read goes forward in time windows there, about one call per
    100 to 200 listens and a few more to find where the first window starts.
    Progress is logged as it ingests.

2. **Follow-up syncs (incremental).** Later syncs only fetch listens newer
   than the last one ingested (no token needed; one call when fewer listens
   than a page are new). Existing tracks get their play counts bumped and their
   "last played" timestamp updated; brand-new tracks are added.

    Every read goes oldest first. A sync that stops midway (you stop it, the
    app restarts, the source stops answering) keeps the listens it stored, and
    the next sync goes on after the newest of them, so no listen is skipped.

3. **Ranking.** Tracks are scored with the same recency formula used elsewhere,
   but the play-count component uses your **lifetime** plays and recency decays
   from the **last time you played** each track:

    $$\text{score} = w_p \cdot \frac{\text{plays}}{\text{max plays}} + (1 - w_p) \cdot 0.5^{\,(\text{hours since last play}) / \text{half life}}$$

    where $w_p$ is `RECENCY_PLAY_WEIGHT` and the half-life is
    `RECENCY_HALF_LIFE_HOURS`.

The top-scoring tracks (up to your `LIMIT`) are resolved on YouTube Music and
synced to the playlist.

## Enabling it

=== "Dashboard"

    Open **Settings &rarr; Local History** and tick **Use local history
    database**, then save. The status line shows how many unique tracks and
    plays have been ingested once the first sync completes.

=== ".env"

    ```bash
    USE_LOCAL_HISTORY_DB=true
    # Optional:
    LOCAL_HISTORY_DB_FILE=runtime/listen_history.db   # where to store the DB
    LOCAL_HISTORY_DB_MAX_SCROBBLES=0                  # cap on listens read into the local DB per sync (0 = unlimited)
    ```

Run a sync afterwards to trigger the first full read.

## Settings reference

| Setting | Default | Description |
| --- | --- | --- |
| <span id="use-local-history-db"></span>`USE_LOCAL_HISTORY_DB` | `false` | Build the main and custom playlists from your full local listening history instead of your recent listens; the main playlist is then ranked by lifetime plays + recency. **Changes playlist behaviour.** |
| `LOCAL_HISTORY_DB_FILE` | `runtime/listen_history.db` | Path to the local history database file. |
| `LOCAL_HISTORY_DB_MAX_SCROBBLES` | `0` | Cap on listens read into the local DB per sync (`0` = unlimited). Useful to spread the very first read over several syncs: each sync adds the oldest listens it has not read yet, up to the cap (a few more when several listens share the second it ends in), and the next sync goes on after them, so no listen between the last sync and now is skipped. On Libre.fm (and the unsupported option) each capped sync looks again for where its first time window starts, so there a cap costs more calls in all than one read without it. |

The same `RECENCY_HALF_LIFE_HOURS`, `RECENCY_PLAY_WEIGHT`, and
`RECENCY_MIN_PLAYS` settings tune the ranking.

## Relationship to the History Database

This is a **separate** database from the [History Database](history.md), which
tracks YouTube Music lookups, sync runs, and actions for analytics.

When **both** are enabled, the History tab's **Total Tracks** stat and the
**Top Tracks** subtab are sourced from the local history database, so they
reflect your *full listening library* and *lifetime plays* rather than YouTube
Music lookup frequency. Disable the local database and those views revert to the
History Database's own data.

## Managing the database

The local history database lives alongside the
[History Database](history.md) under **Settings &rarr; Local Databases**. When the
setting is enabled, that subsection gains a **Clear Local History** button, and
a matching entry appears under **Settings &rarr; Data Management**:

- **Clear Local History**: deletes every stored listen and resets the sync
  watermark. The next sync reads your full history again.
- **Export**: downloads the entire database as a plaintext JSON dump.
- **Import**: restores a previously exported dump. **Merge** is idempotent
  (re-importing the same file changes nothing, since play counts take the
  maximum rather than summing); **Replace** wipes the database first.

It can also be bundled into an encrypted [Teleporter](teleporter.md) backup:
tick **Local history database** under *Include cache files* when exporting. On
import it is merged idempotently into the target instance (when the local
database setting is enabled there).

## Notes

- The database is lightweight: one aggregated row per unique track, no per-play
  rows. Even very large libraries stay small.
- It lives under `runtime/` and is excluded from version control like the other
  runtime files. Back it up via the [Teleporter](teleporter.md) or the Export
  button above if desired.
- Switching the setting off leaves the database in place; switching it back on
  resumes incrementally from where it left off.
- Switching the [listen source](sources.md#switching-the-source) keeps what the
  database holds and continues with the new source's listens after its newest
  one. Use **Clear Local History** to rebuild it from the new source instead.
- An install updated from 2.x keeps its database: it is renamed to
  `listen_history.db` on the first start (see
  [Migrating from 2.x](migration.md#what-the-update-does)).
