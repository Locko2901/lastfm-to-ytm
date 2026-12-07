# Custom Playlists

Create automatic YouTube Music playlists that fill themselves with matching tracks from your scrobble history. Each custom playlist is one of four **types**:

- **Tag playlists**: include tracks by their tags and genres (from MusicBrainz, see [where tags come from](#where-tags-come-from)). For example, a "Breakcore Mix" playlist that only includes tracks tagged `breakcore` or `drill and bass`, or a "Chill Electronic" playlist that requires both `electronic` and `ambient`.
- **Artist playlists**: include every found track by one or more specific artists. For example, a "Radiohead & Aphex Twin" playlist that gathers all of those artists' tracks from your history.
- **Discovery playlists**: surface tracks you have **never** scrobbled, seeded from what you listen to most and recommended by ListenBrainz. For example, a "Discover Weekly" playlist that recommends new songs similar to your top artists or top tracks. See [Discovery Playlists](#discovery-playlists) below.
- **Template / filter playlists**: build from your own listening history using reusable, composable filters (top tracks in a window, forgotten favorites, seasonal, and more). See [Template / Filter Playlists](#template-filter-playlists) below.

??? example "Screenshot: Custom Playlists editor"
    ![Custom Playlists](screenshots/custom_playlists.png)

!!! tip "Related"
    Custom playlists honor the same `_overrides`, `_blacklist`, and `_blacklist_artists` you set up in [Search Overrides](overrides.md), plus **per-playlist** `blacklist`/`blacklist_artists` fields (see [Configuration](#configuration) below). Use tag overrides when a track's tags are wrong or missing; use search overrides when the *matched video* is wrong.

## Where tags come from

Tags come from [MusicBrainz](https://musicbrainz.org/), the open music encyclopedia, through ListenBrainz, whatever your [listen source](sources.md) is. MusicBrainz tags are added and voted on by its community; some of them are also official MusicBrainz *genres*.

1. **Which recording.** Each track is matched to its MusicBrainz recording: through ListenBrainz's lookup (50 tracks per request) when your ListenBrainz token is set, otherwise through the MusicBrainz search (one request per second, as MusicBrainz asks). When the search finds nothing, a second search asks for the title without "feat.", brackets or a leading artist name, by the first credited artist (so "Song (feat. Guest)" by "A and B" is also looked for as "song" by "A"). A match only counts when the title, at least one artist and the version agree, by the same rules the [history scrobbler](scrobbler.md#matching) uses, so a live version or a remix never borrows the studio track's tags. Matches are cached for 180 days and misses for 7 days (`runtime/.mbid_cache.json`), so each track is looked up once, and a track MusicBrainz didn't know is tried again a week later.
2. **Which tags.** The recording's tags and those of its release group, and its artist's tags as well (the Track Tags tab shows those as artist tags). A track MusicBrainz doesn't know gets its artist's tags when MusicBrainz knows the artist: found by name, with the exact name (or an alias) and a good search score, so a namesake whose name only contains it is not taken.
3. **How many votes.** MusicBrainz tags have few votes each (a handful, where a big service would have thousands), so `TAG_MIN_COUNT` (default `10`) is relative: a tag must have at least that share of the top tag's votes, in percent. The track's own tags and its artist's tags are measured each on their own, so an artist tag counts however many votes the track's tags have.

The Track Tags tab shows the result for every track: its tags, *No tags found* when MusicBrainz knows the track but nobody tagged it or its artist, or *Not found on MusicBrainz* when it knows neither the track nor tags for its artist. The **Not Found** chip lists exactly the tracks worth tagging by hand. Niche music is the most likely to be missing: give it tags with [tag overrides](#tag-overrides), or add it (or its tags) on musicbrainz.org so everyone benefits.

A track without tags carries links to musicbrainz.org: **Tag on MusicBrainz: Artist** goes to the artist's tags page (one artist tag reaches all of that artist's tracks, here and for everyone who uses MusicBrainz, so it is usually the best place), **Track** to the recording's, and **Find on MusicBrainz: Artist** to a search when MusicBrainz doesn't know the artist by that name. Tagging needs a free MusicBrainz account, and a new tag reaches this app through ListenBrainz's copy of MusicBrainz, which can take a little while. It shows up here when the track is looked up again: within a week for a track MusicBrainz didn't know, otherwise when its cache entry expires (`TAG_CACHE_TTL_DAYS`) or you clear it with the refresh button next to **Edit Tags**.

!!! note "Tags from 2.x"
    Tags cached by 2.x came from another service. They show an *Old tags* badge until the track is looked up again, and a playlist never mixes them with MusicBrainz tags. See [Migrating from 2.x](migration.md#5-check-your-tag-and-discovery-playlists).

## How Tags Are Resolved

Tag playlists use a cache-first approach to find each track's tags (artist and discovery playlists skip this step entirely, since they don't match on tags):

1. **Tag overrides**: check `config/tag_overrides.json` (your manual fixes). If the override mode is `"replace"`, the override tags are used directly and steps 2-3 are skipped.
2. **Tag cache**: check `runtime/.tag_cache.json` (90-day TTL, configurable via `TAG_CACHE_TTL_DAYS`). A track MusicBrainz didn't know is looked up again after 7 days, and tags cached under an older version of these rules are looked up again on the next sync.
3. **Lookup**: the recording's tags from ListenBrainz and MusicBrainz, as above, in batches of 100 tracks

!!! note "When MusicBrainz is busy"
    MusicBrainz sometimes sheds search load: for a while it answers most searches with *503, busy*, for everyone. A busy answer is tried again, so one now and then only slows the lookup down. When 3 searches in a row fail every try (busy, or no answer at all), the sync stops searching MusicBrainz for the rest of the run instead of waiting through every track: the console says *MusicBrainz is shedding searches*, and the last *Tag progress* line ends with how many tracks are left for the next run. Those tracks are not marked as not found. This run's playlists use the tags already known: MusicBrainz tags cached under an older version of these rules, your tag overrides, and ListenBrainz's lookup when your token is set. The next sync, by hand or scheduled, looks them up again. Only the MusicBrainz searches stop; the tags themselves come from ListenBrainz and are still read.

After the lookup, `"add"` mode tag overrides are merged into the result (this allows supplementing the looked up tags without replacing them entirely).

`TAG_MIN_COUNT` (default: 10 % of the top tag's votes) is applied once, when a track's tags are looked up: the tag cache keeps only the tags that pass, and matching uses every cached tag, whatever its vote count. A niche track whose top tag has a single vote still matches on it. Override tags always count. In Settings, this is **Minimum tag share (%)**.

!!! info "How `TAG_MIN_COUNT` shapes the playlist"
    This threshold decides how many tags each track is allowed to carry, which in turn decides how many tracks qualify:

    - **Raise it** (e.g. `50`) &rarr; only tags close to the top tag survive, so fewer tracks match your `tags` and the playlist gets **smaller and more precise** (and may struggle to reach `limit`, leaning harder on backfill).
    - **Lower it** (e.g. `1`) &rarr; nearly every tag counts, so **more tracks match** and the playlist grows, at the cost of the occasional off-genre song.

    A new value applies to tracks looked up after the change. To apply it to every track at once, clear the tag cache (**Clear ALL tag cache** in the cache management modal); the next tag sync looks every track up again.

If backfilling is enabled and a playlist has not reached its target track count after filtering, the tool automatically fetches more scrobbles and repeats until the limit is met or no more data is available.

---

## Discovery Playlists

Tag and artist playlists are *backward-looking*: they filter tracks you have already scrobbled. **Discovery playlists** do the opposite: they recommend songs you have **never** scrobbled, turning the tool from an archivist into a curator.

### How it works

1. **Seed**: a set of seed artists or tracks is collected (whichever you pick via `discovery_seed`). By default seeds are chosen automatically from your **most-played** artists/tracks, but you can also pick the seeds yourself (see [Choosing your own seeds](#choosing-your-own-seeds)).
2. **Expand**: each seed is matched to MusicBrainz and expanded through ListenBrainz's recommendations:
    - `discovery_seed: "artists"` &rarr; ListenBrainz's artist radio finds similar artists and their popular songs (songs credited to the seed artist itself are left out).
    - `discovery_seed: "tracks"` &rarr; finds songs similar to your top tracks directly, from ListenBrainz's similar recordings (part of its Labs, an experimental service). When it knows nothing for a seed, the artist radio stands in.
3. **Filter**: unless the playlist opts out via `discovery_exclude_scrobbled: false`, any candidate you have **already scrobbled** is dropped (that's not discovery). Anything on the playlist's `blacklist` / `blacklist_artists` is always dropped. Which scrobbles count as "already heard" depends on your history source and the [rediscover window](#the-rediscover-window), see below.
4. **Rank**: remaining candidates are ordered by aggregated similarity score, then trimmed to `limit`.
5. **Match & sync**: the surviving tracks flow through the exact same YouTube Music matching and sync engine as every other playlist.

### What happens to a song once you've listened to it?

Discovery playlists are self-rotating. The moment you play one of the recommended songs, it becomes a listen in your history. On the **next** sync:

1. That song now appears in your listening history, so it lands in the "already scrobbled" exclusion set.
2. Being excluded, it is dropped from the candidate pool: it will **not** be re-added to the playlist.
3. Its slot is filled by a fresh, still-unheard recommendation.

Over repeated syncs the playlist naturally churns *away* from songs you've adopted and *toward* things you haven't heard yet. Songs you never played simply stay (as long as they remain top recommendations), while songs you liked and played "graduate" out and can show up in your normal tag/artist playlists.

> The exclusion set is only as complete as your history source. With just the recent-scrobbles window, a song you played long ago (outside that window) can resurface. Turn on the local history database for full-history exclusion, then optionally use the [rediscover window](#the-rediscover-window) to deliberately let old favourites come back.

### Excluding tracks you've already heard

By default every discovery playlist drops candidates you've already scrobbled, so you only ever see new-to-you songs. You can turn this off **per playlist** with `discovery_exclude_scrobbled: false` (or the **Exclude tracks I have already scrobbled** toggle in the editor):

- **On (default)**: only songs you've never played are recommended; the playlist self-rotates as described above.
- **Off**: songs from your listening history are allowed back into the pool. Useful for a "more like my favourites" playlist that can include tracks you already love, rather than strictly undiscovered ones.

When the exclusion is on, the [rediscover window](#the-rediscover-window) fine-tunes *how far back* counts as "already heard".

### Full listening history (local DB)

Like the main playlist, **all** custom playlists, discovery included, use your full lifetime listening history when the local history database is enabled (`USE_LOCAL_HISTORY_DB=true`). This affects seeds and exclusions:

- **Auto seeds** are ranked by *lifetime* play counts instead of just the recent fetch window, so they reflect your all-time favourites.
- **Exclusions** cover your *entire* scrobble history, so discovery playlists won't recommend anything you've ever played (unless the [rediscover window](#the-rediscover-window) lets it back in).

When the local DB is off, custom playlists fall back to the recently fetched scrobble window (the same source the main playlist uses in recent-tracks mode).

### The rediscover window

`DISCOVERY_REDISCOVER_DAYS` (a global setting in the dashboard under **Settings &rarr; Playlists &rarr; Custom Playlists**, default `0`) lets old favourites resurface in discovery playlists that exclude already-heard tracks:

- `0` (default) &rarr; **exclude your entire history**. Anything you've ever scrobbled is treated as "already heard" and will not be recommended.
- `N > 0` &rarr; only tracks played within the **last N days** are treated as "already heard". Songs you last played more than `N` days ago become eligible to be rediscovered.

It applies whether you're using the recently-fetched window of listens or the full local history database, though it's most powerful with the local DB, since full history plus real last-played timestamps let it reach much further back. Example: `DISCOVERY_REDISCOVER_DAYS=365` resurfaces anything you haven't played in the past year. (Has no effect on playlists with `discovery_exclude_scrobbled: false`, which already keep everything.)

### Choosing your own seeds

By default, `discovery_seed_auto` is `true` and seeds come from your most-played artists/tracks. Set it to `false` to hand-pick the seeds instead:

- In the **web dashboard**, turn off **Auto-choose seeds** in the discovery playlist editor and search/select seeds from your listening history.
- In **`config/custom_playlists.json`**, set `discovery_seed_auto: false` and provide `discovery_seed_artists` (for `discovery_seed: "artists"`) or `discovery_seed_tracks` (for `discovery_seed: "tracks"`).

This lets you build focused playlists like *"Discover from Radiohead"*, *"Discover from my favourite metal tracks"*, etc., each pinned to seeds you chose. If manual mode is on but no seeds are provided, the playlist falls back to automatic seeds.

The seed picker's options come from your local history database when enabled (ranked by plays), otherwise from your resolved search cache.

### Which seed should I use?

| `discovery_seed` | Best for | Character |
|------------------|----------|-----------|
| `"artists"` (default) | Broad exploration | Pulls popular songs from artists adjacent to your taste: a wider net across new-to-you acts |
| `"tracks"` | Deep, song-level similarity | Recommends individual songs close to specific favorites; tends to stay closer to your existing sound |

### Notes & limitations

- Discovery playlists need only a `name`; no `tags` or `artists` are required.
- **Backfill does not apply.** Candidates are generated with built-in headroom up front, so the scrobble-based backfill loop is skipped (the `backfill` field is ignored).
- Recommendation quality depends on ListenBrainz's data for your seeds: seeds MusicBrainz doesn't know, or that few people listen to, may return few similar results.
- The "already scrobbled" exclusion is based on your recently fetched listens unless the local history database is enabled (then it covers your full history). Use `DISCOVERY_REDISCOVER_DAYS` to intentionally let older plays resurface, or `discovery_exclude_scrobbled: false` to disable the exclusion entirely for a playlist.


---

## Template / Filter Playlists

Filter playlists (`"kind": "filter"`) build a playlist from your **own listening history** using a small set of composable, reusable filters, rather than a hard-coded rule per playlist type. You can pick a ready-made **preset** or drop to **custom** and combine the primitives yourself.

### Presets

Each preset expands into the same underlying filter engine, so you can start from one and tweak it:

| Preset | What it selects |
| --- | --- |
| `top_tracks_7d` / `top_tracks_30d` / `top_tracks_90d` | Your most-played tracks in the last 7 / 30 / 90 days |
| `forgotten_favorites` | Genuine favourites you've drifted away from, measured **relative to your own library**: tracks in the top ~25% by play count that you've gone quiet on for longer than most of your collection. This scales naturally: it might mean "played 4 times, silent a month" for a small library or "played 280 times, silent two years" for a huge one. Tiny floors (a track must be replayed at least twice and quiet for at least ~2 weeks) only rule out single-listens and brand-new libraries; they don't set the bar for a normal collection |
| `not_played_6mo` | Tracks you haven't played in ~6 months (182 days), oldest first |
| `active_artists` | One track per artist you've listened to in the last 30 days, most recent first |
| `rediscovered_artists` | Long-known artists you've circled back to, measured **relative to your own library** (same dynamic approach as `forgotten_favorites`): tracks you first heard longer ago than most of your collection but have played again within your recent listening cohort. One track per artist, most recently revisited first. Scales from "first heard a year ago, back this month" to "first heard five years ago, back this quarter"; small floors keep it sane (can't rediscover a brand-new track; "recently" is at least ~a month) |
| `new_to_me` | Tracks you first heard in the last 30 days, newest discoveries first |
| `seasonal` | Tracks whose plays fall in the current season's months, by play count |

### Custom filters

Set `"filter_template": "custom"` and provide a `filters` object. All fields are optional and combine with AND:

| Field | Type | Meaning |
| --- | --- | --- |
| <span id="playlist-filters-min-plays"></span>`min_plays` | int | Keep tracks with at least this many lifetime plays |
| <span id="playlist-filters-max-plays"></span>`max_plays` | int | Keep tracks with at most this many plays (0 = no cap) |
| <span id="playlist-filters-played-within-days"></span>`played_within_days` | int | Last played within the last N days |
| <span id="playlist-filters-not-played-within-days"></span>`not_played_within_days` | int | *Not* played in the last N days (stale) |
| <span id="playlist-filters-first-played-within-days"></span>`first_played_within_days` | int | First heard within the last N days (new to you) |
| <span id="playlist-filters-first-played-before-days"></span>`first_played_before_days` | int | First heard more than N days ago (long-known) |
| <span id="playlist-filters-months"></span>`months` | list[int] | Keep tracks whose last play falls in these months (1 to 12) |
| <span id="playlist-filters-per-artist-limit"></span>`per_artist_limit` | int | Cap the number of tracks kept per artist (0 = unlimited) |
| <span id="playlist-filters-sort"></span>`sort` | string | Ordering: `plays`, `recent`, `stale`, `first_seen`, or `random` |

### Data source & the local DB

Time-based filters need play history. When the [local history database](local-history.md) is enabled (`USE_LOCAL_HISTORY_DB=true`), filters run over your **full history** with accurate play counts and first/last-played timestamps. When it's disabled, the engine degrades gracefully and works from the most recently fetched listens only, so windows longer than your fetch depth (and lifetime play counts) will be approximate. Enable the local DB for the best results.

### Notes & limitations

- Filter playlists need only a `name` (like discovery playlists); no `tags` or `artists`.
- **Backfill does not apply**; the candidate pool is generated up front.
- Release-date templates (decade/year and "newly released") are **not yet available** because release-date metadata isn't stored. Everything above is derived from *when you played* a track, not when it was released.

!!! note "Overlap with the main playlist is expected"
    `forgotten_favorites` (and other high-play filters) can share tracks with your **main playlist**. This is structural, not a bug: the main playlist ranks partly on lifetime play count (`RECENCY_PLAY_WEIGHT`), so with a large `LIMIT` and a play-weighted mix its long tail *is* your all-time favourites, regardless of how recently you played them. Those same heavily-played tracks are exactly what "forgotten favourites" targets, so genuine favourites you've drifted from can legitimately appear in both.

    Filter playlists are scored independently and do **not** exclude tracks already in another playlist. If you want less overlap you can lower `LIMIT`, or lower `RECENCY_PLAY_WEIGHT` so the main playlist leans more on recent listening than lifetime plays, or narrow the filter (e.g. a `custom` spec with a longer `not_played_within_days`). Some overlap is inherent to the definition and can't be fully removed by tuning alone.

Example:

```json
{
  "playlists": [
    { "name": "Top Tracks - Last 30 Days", "kind": "filter", "filter_template": "top_tracks_30d", "limit": 50 },
    { "name": "Forgotten Favorites", "kind": "filter", "filter_template": "forgotten_favorites" },
    {
      "name": "Summer Rewind",
      "kind": "filter",
      "filter_template": "custom",
      "filters": { "months": [6, 7, 8], "min_plays": 3, "sort": "plays" }
    }
  ]
}
```


---

## Configuration

**Docker**: Use the web dashboard to create and manage custom playlists. Pick the **Playlist Type** (genre tags, artists, discovery, or template/filter) in the editor. Sync can be triggered manually from the UI, or automatically after each scheduled main sync via `AUTO_TAG_SYNC_ENABLED` and `AUTO_TAG_SYNC_FREQUENCY` (see [Configuration](configuration.md)).

**CLI**: Edit `config/custom_playlists.json` directly:

### 1. Create the config file

```bash
cp config/custom_playlists.json.example config/custom_playlists.json
```

### 2. Define your playlists

```json
{
  "playlists": [
    {
      "name": "Breakcore Mix (auto)",
      "tags": ["breakcore", "drill and bass"],
      "match": "any",
      "limit": 50,
      "backfill": true,
      "blacklist": []
    },
    {
      "name": "Ambient Electronic (auto)",
      "tags": ["ambient", "electronic"],
      "match": "all",
      "limit": 30,
      "backfill": true,
      "privacy": "PUBLIC",
      "blacklist": ["artist name|unwanted track"],
      "blacklist_artists": ["unwanted artist"]
    },
    {
      "name": "My Favorite Artists (auto)",
      "kind": "artists",
      "artists": ["radiohead", "aphex twin"],
      "limit": 50,
      "backfill": true
    },
    {
      "name": "Discover Weekly (auto)",
      "kind": "discovery",
      "discovery_seed": "artists",
      "limit": 50,
      "privacy": "PRIVATE"
    },
    {
      "name": "Discover from Favourite Artists",
      "kind": "discovery",
      "discovery_seed": "artists",
      "discovery_seed_auto": false,
      "discovery_seed_artists": ["radiohead", "boards of canada"],
      "limit": 50,
      "privacy": "PRIVATE"
    }
  ]
}
```

| Field | Required | Description |
|-------|----------|-------------|
| <span id="playlist-name"></span>`name` | yes | Playlist name on YouTube Music |
| <span id="playlist-kind"></span>`kind` | no | `"tags"` (default), `"artists"`, `"discovery"`, or `"filter"` ([Template / Filter Playlists](#template-filter-playlists)) |
| <span id="playlist-description"></span>`description` | no | Optional playlist description (empty = auto-generated) |
| <span id="playlist-tags"></span>`tags` | tag playlists | Tags to match against, as MusicBrainz names them (required when `kind` is `"tags"`) |
| <span id="playlist-artists"></span>`artists` | artist playlists | Lowercase artist names to include (required when `kind` is `"artists"`) |
| <span id="playlist-discovery-seed"></span>`discovery_seed` | no | Discovery playlists only: `"artists"` (default) or `"tracks"`; see [Discovery Playlists](#discovery-playlists) |
| <span id="playlist-discovery-seed-auto"></span>`discovery_seed_auto` | no | Discovery playlists only: `true` (default) auto-seeds from your most-played artists/tracks; `false` uses the seeds you provide below |
| <span id="playlist-discovery-seed-artists"></span>`discovery_seed_artists` | no | Discovery playlists only (when `discovery_seed_auto` is `false` and `discovery_seed` is `"artists"`): list of artist names to seed from |
| <span id="playlist-discovery-seed-tracks"></span>`discovery_seed_tracks` | no | Discovery playlists only (when `discovery_seed_auto` is `false` and `discovery_seed` is `"tracks"`): list of `{ "artist": "...", "track": "..." }` objects to seed from |
| <span id="playlist-discovery-exclude-scrobbled"></span>`discovery_exclude_scrobbled` | no | Discovery playlists only: `true` (default) recommends only songs you've never scrobbled; `false` lets tracks from your listening history back into the playlist. See [Excluding tracks you've already heard](#excluding-tracks-youve-already-heard) |
| <span id="playlist-match"></span>`match` | no | `"any"` (track has at least one tag, default) or `"all"` (track has every tag). Tag playlists only. `"any"` casts a wide net &rarr; **bigger** playlist; `"all"` is strict AND logic &rarr; **smaller, tightly-filtered** playlist (e.g. `["ambient", "electronic"]` with `"all"` keeps only tracks tagged *both*) |
| <span id="playlist-limit"></span>`limit` | no | Target number of tracks (default: `50`); `0` takes as many as match (the dashboard's **No Limit**) |
| <span id="playlist-backfill"></span>`backfill` | no | Fetch more scrobbles if filtering doesn't reach the limit (default: `true`), in up to [`BACKFILL_PASSES`](configuration.md#backfill-passes) extra passes. Ignored by discovery and filter playlists |
| <span id="playlist-privacy"></span>`privacy` | no | Per-playlist visibility: `"PUBLIC"`, `"UNLISTED"`, or `"PRIVATE"` (omit/empty to inherit the global `CUSTOM_PLAYLISTS_PRIVACY` setting) |
| <span id="playlist-blacklist"></span>`blacklist` | no | Per-playlist exclusions as `"artist\|title"` (lowercase) |
| <span id="playlist-blacklist-artists"></span>`blacklist_artists` | no | Per-playlist artist exclusions (lowercase artist names) |
| <span id="playlist-filter-template"></span>`filter_template` | no | Filter playlists only: a [preset](#presets), or `"custom"` (default) for the `filters` below |
| <span id="playlist-filters"></span>`filters` | no | Filter playlists with `"custom"`: the filters to combine; see [Custom filters](#custom-filters) |
| <span id="playlist-auto-sync"></span>`auto_sync` | no | Sync this playlist during scheduled runs (default: `true`; the dashboard's **Include in auto-sync**) |

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `CUSTOM_PLAYLISTS_FILE` | `config/custom_playlists.json` | Path to playlist definitions |
| `TAG_CACHE_FILE` | `runtime/.tag_cache.json` | Path to the tag cache file |
| <span id="tag-cache-ttl-days"></span>`TAG_CACHE_TTL_DAYS` | `90` | Days before cached tags expire |
| <span id="tag-min-count"></span>`TAG_MIN_COUNT` | `10` | Minimum share of the top tag's votes, in percent, for a tag to count (MusicBrainz tags have few votes each, so this is relative). See [where tags come from](#where-tags-come-from) |
| <span id="tag-sleep-between"></span>`TAG_SLEEP_BETWEEN` | `0.25` | Seconds between tag API calls |
| <span id="custom-playlists-privacy"></span>`CUSTOM_PLAYLISTS_PRIVACY` | *(inherit)* | Default privacy for custom playlists: `PRIVATE`/`UNLISTED`/`PUBLIC` (empty = inherit `PLAYLIST_PRIVACY`). Overridable per playlist with the `privacy` field above |
| <span id="discovery-rediscover-days"></span>`DISCOVERY_REDISCOVER_DAYS` | `0` | Discovery playlists (that exclude already-heard tracks): only exclude tracks played within the last N days (`0` = exclude your entire history). Works with both recent scrobbles and `USE_LOCAL_HISTORY_DB`. Set it in the dashboard under **Settings &rarr; Playlists &rarr; Custom Playlists**. See [The rediscover window](#the-rediscover-window) |
| `TAG_OVERRIDES_FILE` | `config/tag_overrides.json` | Manual tag overrides file (see [Tag Overrides](#tag-overrides)) |

---

## Tag Overrides

When a track's tags are wrong or missing (for example *Not found on MusicBrainz* in the Track Tags tab), you can fix them by hand.

**Docker**: Use the web dashboard's tag management interface.

**CLI**: Edit `config/tag_overrides.json` directly:

### 1. Create the overrides file

```bash
cp config/tag_overrides.json.example config/tag_overrides.json
```

### 2. Add your override

```json
{
  "_overrides": {
    "artist name|song title": {
      "artist": "Artist Name",
      "title": "Song Title",
      "tags": ["breakcore", "electronic"],
      "mode": "add",
      "reason": "MusicBrainz only has 'electronic', adding 'breakcore'"
    }
  }
}
```

| Field | Description |
|-------|-------------|
| Key | `artist\|title` in **lowercase** |
| `tags` | List of tag names to apply |
| `mode` | `"add"` merges with the looked up tags, `"replace"` overwrites them entirely |
| `reason` | Optional note for your reference |

---

## Running Custom Sync

Custom playlists (tag-, artist-, and discovery-based) are synced separately from the main playlist. Use the dedicated entry point:

```bash
python run_tags.py  # or: scrobble-sync-tags
```

!!! warning
    `python run.py` only runs the main playlist sync. Custom playlists must be triggered separately via `run_tags.py` or from the web dashboard (the **Sync** / **Sync Multiple…** buttons on the **Custom Playlists** tab).

### Syncing specific playlists

The run menu's **Custom Playlist Sync** rebuilds *every* configured custom
playlist. To refresh just one (or a handful) without touching the rest, use the
**Custom Playlists** tab instead:

- Each playlist card has its own **Sync** button that rebuilds only that
  playlist.
- The **Sync Multiple…** button in the toolbar opens a dialog where you tick one
  or more playlists (or none, to sync all) and rebuild exactly those in a single
  run.

Both routes reuse the same engine as a full custom sync (they simply restrict
it to the chosen playlist names), so backfill, blacklists, and limits all behave
identically. Auto-sync exclusions are ignored for these manual runs: a playlist
marked **No Auto-sync** is still rebuilt when you sync it explicitly.
