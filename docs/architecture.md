# Architecture

The sync engine has three layers:

1. **Data Layer** (`src/sources/`, `src/listens/`): read listens from the [listen source](sources.md) (ListenBrainz, or an Audioscrobbler server) with paging and diversity targeting; tags and recommendations from ListenBrainz and MusicBrainz (`src/sources/metadata.py`)
2. **Processing Layer** (`src/recency/`, `src/search/`): weight tracks by recency/plays, search and score YouTube Music matches
3. **Sync Layer** (`src/playlist/`, `src/ytm/`): maintain playlists with minimal API calls using diff-based sync

## Cache-First Design

All track resolution follows a three-tier priority:

1. **Manual overrides** (`config/search_overrides.json`): your own fixes, checked first
2. **Search cache** (`runtime/.search_cache.json`): previously successful searches (30-day TTL)
3. **YouTube Music API**: only queried if both above miss; result is cached

This minimizes API calls and ensures consistent results across runs.

## Storage Layers Side by Side

The project keeps four distinct on-disk stores. They are easy to confuse because
two are JSON caches and two are SQLite databases, and two of them track "tracks"
in different senses. This table pins down what each one is for:

| | **Search cache** | **Playlist cache** | **History DB** | **Local history DB** |
|---|---|---|---|---|
| **File** | `runtime/.search_cache.json` | `runtime/.playlist_cache.json` | `runtime/history.db` (+ `-wal`, `-shm`) | `runtime/listen_history.db` (+ `-wal`, `-shm`) |
| **Format** | JSON (`JSONCache`) | JSON (`JSONCache`) | SQLite (WAL, thread-local) | SQLite (WAL, thread-local) |
| **Implementation** | [`src/cache/search.py`](https://github.com/Locko2901/scrobble-sync/blob/main/src/cache/search.py) | [`src/cache/playlist.py`](https://github.com/Locko2901/scrobble-sync/blob/main/src/cache/playlist.py) | [`src/history/db.py`](https://github.com/Locko2901/scrobble-sync/blob/main/src/history/db.py) | [`src/listens/local_db.py`](https://github.com/Locko2901/scrobble-sync/blob/main/src/listens/local_db.py) |
| **Enabled** | Always | Always | Opt-in (`HISTORY_DB_ENABLED`) | Opt-in (`USE_LOCAL_HISTORY_DB`) |
| **Key / grain** | `artist\|title` (lowercased) | Playlist name | Rows in `tracks` / `syncs` / `actions` / `near_misses` | One row per unique `(artist, track)` in `scrobbles` |
| **Stores** | `video_id`, `yt_title`, timestamp | Playlist `id`, desired `video_ids` template, `role`, `last_updated` | Resolutions, sync runs, user actions, near-misses | Lifetime `plays`, `first_played_uts`, `last_played_uts` |
| **Expiry** | 30-day TTL (7 days for negative `NOT_FOUND` hits) | None (desired-state template) | `HISTORY_RETENTION_DAYS` / `HISTORY_MAX_SIZE_MB` (both `0` = keep) | None (incremental watermark in `meta`) |
| **Purpose** | Skip the YTM search API on repeat lookups | Skip syncs when contents are unchanged; detect renames | Analytics & audit for the dashboard History tab | Serve as the full-library candidate pool ranked by lifetime plays + recency |
| **Written during** | Track resolution (`resolve_tracks_to_video_ids()`) | Playlist sync (`set_template()`) | Every sync + dashboard actions | Reading the listen source (first full, then incremental) |
| **Feeds** | Track resolution (tier 2) | Sync gate (`template_changed()`) | Dashboard History tab | Main-playlist ranking, custom/filter playlist pools, and the dashboard's Top Tracks + library stats |
| **Sensitivity** | Medium (viewing history) | Medium (playlist IDs) | High (full listening + action log) | High (full listening library) |

Key distinctions:

- **Search cache vs. History DB "tracks".** Both hold `artist|title -> video_id`,
  but the search cache is a *lookup accelerator* with a TTL that expires and gets
  cleaned; the History DB `tracks` table is a *cumulative audit record* (never
  TTL-expired, only size/age-pruned) with hit/miss counters and match scores. The
  search cache is required for normal operation; the History DB is a purely
  observational opt-in.
- **History DB vs. local history DB.** The History DB records what the *sync
  engine* did (lookups, runs, actions): its `times_found` ("seen") counter
  increments once per sync that encounters a track. The local history DB records
  what *you actually listened to*: its `plays` counter is your lifetime play
  count at the listen source. They deliberately disagree (see
  [History Database &rarr; "Seen" vs "Played"](history.md#seen-vs-played)).
- **Search cache vs. Playlist cache.** Both are `JSONCache` subclasses sharing
  atomic writes and `fcntl` locking, but the search cache maps *tracks to videos*
  while the playlist cache maps *playlists to their desired video-ID template* and
  never expires.

The optional [history scrobbler](scrobbler.md) keeps a fifth, separate store,
`runtime/scrobbler.db` ([`src/scrobbler/store.py`](https://github.com/Locko2901/scrobble-sync/blob/main/src/scrobbler/store.py)):
the last snapshot of the YouTube Music history, a poll log, whether a real-time
scrobbler showed the song on top as now playing at each poll, and every
detected play with its decision, which doubles as the ledger of the scrobbler's
own scrobbles. Like the history and local history databases it builds on the
shared SQLite base in `src/db.py` (a connection per thread, WAL, commit or
rollback per block).

For the on-disk security and retention properties of each store, see the
[Data & Security Model](security-model.md).

## Key Patterns

- **Atomic writes**: all cache saves use temp file + rename
- **File locking**: `fcntl.flock()` prevents concurrent cache corruption
- **Negative caching**: stores `null` results to avoid repeated failed searches
- **Template-based sync**: `PlaylistCache` stores desired state; skips sync if unchanged
- **Role-based rename detection**: each cached playlist carries a stable `role` marker so renames are detected and applied in place instead of creating duplicates (see [Playlist Sync Internals](playlist-sync-internals.md))
- **Rate limit handling**: sleep between searches, retry with exponential backoff

## RuntimeContext

`RuntimeContext` (`src/context.py`) is a dependency-injection dataclass created once per run in `_build_context()`. It holds all shared state:

| Field | Type | Description |
|---|---|---|
| `settings` | `Settings` | Parsed configuration |
| `ytm` | `YTMusic` | Authenticated client (playlist operations) |
| `ytm_search` | `YTMusic` | Search client (anonymous if `USE_ANON_SEARCH=true`, otherwise same as `ytm`) |
| `search_cache` | `SearchCache` | Track &rarr; video ID cache |
| `search_overrides` | `SearchOverrides` | Manual overrides + blacklist |
| `playlist_cache` | `PlaylistCache` | Desired playlist state |
| `tag_cache` | `TagCache` | Tag cache (MusicBrainz tags via ListenBrainz) |
| `tag_overrides` | `TagOverrides` | Manual tag fixes |

The **dual YTM client** pattern keeps search queries out of the user's YouTube search history when anonymous search is enabled, while still using authenticated credentials for playlist operations.

## Metrics

Both search and playlist operations track API usage for end-of-run logging:

**Search metrics** (`src/search/metrics.py`): total queries, songs searched, early terminations, session duration, early termination rate, queries per song, search rate (songs/sec)

**Playlist metrics** (`src/playlist/metrics.py`): per-operation counts (`get_playlist`, `add_playlist_items`, `remove_playlist_items`, `get_song`), total queries, session duration, query rate

## Failure & Run Logs

**Failure log** (`runtime/.last_failure.json`): Written by `_save_failure_log()` when a sync fails. Contains timestamp, error message, traceback, sync type, and an auto-generated **hint** (e.g., "Authentication expired" for 401 errors, "Rate limited" for 403). The web dashboard reads this to show failure banners with actionable advice.

**Run log** (`runtime/.last_run_log.json`): Written by `save_run_log()` in `src/observability/failure_log.py` after every successful sync. Stores minimal per-track data (artist, title, source); the web dashboard enriches this at display time by pulling video IDs and metadata from the search cache. Source values: `override`, `cache`, `search`, `blacklisted`, `not_found`, `not_found_cached`.

---

## Main Sync Flow

`run()` (`src/main.py`) orchestrates the full workflow:

1. **Build context**: authenticate YTM, initialize caches and overrides via `_build_context()`
2. **Fetch scrobbles**: call `fetch_recent_with_diversity()` for diversity-targeted pagination
3. **Weight & dedupe**: `collapse_recency_weighted()` (if enabled) or `dedupe_keep_latest()`
4. **Resolve to video IDs**: `resolve_tracks_to_video_ids()` with three-tier priority
5. **Backfill**: if fewer tracks than `LIMIT`, fetch more scrobbles and resolve (up to `BACKFILL_PASSES`)
6. **Reorder**: if backfill happened with recency weighting, recalculate scores over the full scrobble set and reorder
7. **Sync main playlist**: `sync_playlist()` (existing) or `create_playlist_with_items()` (new), skipped if template unchanged
8. **Sync weekly playlist**: `update_weekly_playlist()` creates/updates a weekly snapshot
9. **Finalize**: clear failure log, save run log, log metrics, fire webhook

### Backfill Algorithm

When the initial resolve yields fewer video IDs than `LIMIT`, backfill kicks in:

```
while len(video_ids) < target_count and current_pass <= BACKFILL_PASSES:
    shortage = target_count - len(video_ids)
    additional_limit = len(recents) + shortage * 2
    # Fetch deeper into history, dedupe against seen_track_keys
    # Resolve new tracks, append unique video IDs
```

- **Multi-pass**: up to `BACKFILL_PASSES` (default 3) attempts
- **Fetch expansion**: requests `shortage * 2` extra scrobbles to account for duplicates and misses
- **Deduplication**: `seen_track_keys` set prevents re-resolving tracks across passes
- **Post-backfill reorder**: when recency weighting is enabled, the entire scrobble set is re-scored and the playlist reordered by final composite scores

### Invalid Video ID Recovery

When the YTM API rejects video IDs during sync (400/409 errors):

1. `InvalidVideoIDsError` is raised with the bad IDs
2. `_evict_from_cache()` removes them from the search cache
3. The full track list is re-resolved (evicted tracks get fresh searches)
4. Sync is retried with the corrected video IDs

### Track Resolution Pipeline

`resolve_tracks_to_video_ids()` (`src/search/resolver.py`) implements the three-tier priority in a single pass over all tracks:

1. **Blacklist check**: `search_overrides.is_blacklisted()` &rarr; skip with reason logged
2. **Override lookup**: `search_overrides.get()` &rarr; use fixed video ID
3. **Cache lookup**: `search_cache.get()` &rarr; use cached result (including negative `NOT_FOUND` sentinel)
4. **API search**: `find_on_ytm()` &rarr; cache result, sleep `SLEEP_BETWEEN_SEARCHES`

Returns `(video_ids, misses, track_to_vid, run_log_mappings)` for downstream use.

---

## Diversity-Targeted Fetching

`fetch_recent_with_diversity()` (`src/listens/fetch.py`) targets **unique tracks**, not raw scrobble count:

- Fetches pages of 200 scrobbles at a time
- Counts unique `(artist.lower(), track.lower())` pairs after each page
- Stops when any of: unique tracks &ge; `target_unique`, total scrobbles &ge; `max_raw_limit`, or `max_consecutive_empty` pages with no new unique tracks
- "Now playing" tracks (no timestamp) are filtered out during parsing

**Tag fetching** is separate: `Metadata.tags()` (`src/sources/metadata.py`) matches each track to its MusicBrainz recording and takes the recording's, release group's and artist's tags from ListenBrainz; a track with no recording takes its artist's tags. When MusicBrainz sheds searches, `MusicBrainzSearch` stops them for the run (after 3 in a row failed every try) and the tracks left are not cached, so the next run looks them up. See [Where tags come from](tag-playlists.md#where-tags-come-from).

---

## Recency Weighting

`collapse_recency_weighted()` (`src/recency/weighting.py`) aggregates scrobbles into unique `WeightedTrack` objects:

**Per-track aggregation:**

- Groups by `(artist.lower(), track.lower())`
- Tracks play count and most recent timestamp per track

**Scoring formula:**

$$\text{score} = w_{\text{play}} \times \text{play\_score} + (1 - w_{\text{play}}) \times 0.5^{\text{age_hours} / \text{half_life}}$$

- `play_weight` ($w_{\text{play}}$): default `0.7` (70% plays, 30% recency, `RECENCY_PLAY_WEIGHT`)
- `half_life_hours`: default `48.0`, so a track's recency score halves every 48 hours (`RECENCY_HALF_LIFE_HOURS`)
- Sorting priority: `(-score, -ts, -plays)` for stable ordering

**Play-count normalization** (`_compute_play_scores()`, selected by `RECENCY_NORMALIZATION`): raw play counts become the `[0, 1]` `play_score` via one of three strategies:

| Strategy | Formula | Effect |
|---|---|---|
| `linear` (default) | `plays / max_plays` | A single high-play outlier flattens everything below it toward zero |
| `log` | `log1p(plays) / log1p(max_plays)` | Compresses outliers so mid-tier tracks stay competitive |
| `rank` | tie-averaged percentile position | Ignores magnitude entirely: only the *order* of play counts matters |

All three return scores in `[0, 1]`, so `RECENCY_PLAY_WEIGHT` keeps the same meaning regardless of the strategy chosen.

**Debug output**: logs top 50 tracks with per-track breakdown (play count, normalized score, age, recency score, final composite).
