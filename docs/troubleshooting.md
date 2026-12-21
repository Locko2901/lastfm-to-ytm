# Troubleshooting

## Quick Diagnosis

Start here. Match your symptom to find the right section.

| Symptom | Go to |
|---|---|
| Sync fails with 401/403 from YouTube Music | [YouTube Music auth errors](#youtube-music-auth-errors) |
| "YouTube Music session expired" banner, or the scrobbler reports a signed-out history | [YouTube Music session signed out](#youtube-music-session-signed-out) |
| Sync fails reading the listen source (ListenBrainz, Libre.fm) | [Listen source errors](#listen-source-errors) |
| Playlist exists but isn't updating | [Playlist not updating](#playlist-not-updating) |
| Wrong track / live / remix selected | [Missing or wrong matches](#missing-or-wrong-matches) |
| Sync is slow | [Search performance issues](#search-performance-issues) |
| Frequent 429/rate limit errors | [Rate limiting or throttling](#rate-limiting-or-throttling) |
| Weekly playlist named for the wrong week | [Weekly date mismatches](#weekly-date-mismatches) |
| A cached match keeps coming back wrong | [Stale cache results](#stale-cache-results) |
| Sync console doesn't stream in real time (Chromium) | [Known Issues](#chromium-sync-console-output-appears-all-at-once) |
| Playlist is empty or has `[Deleted video]` ghosts | [Known Issues](#copyright-deleted-videos-linger-in-the-playlist) |

If none of these match, check the sync console (or `./run-docker.sh --logs`) for the first error line.

---

## Common Problems

### YouTube Music auth errors

- Ensure `browser.json` is valid (re-export via ytmusicapi or the web dashboard)
- Auth cookies expire periodically: re-authenticate if you see 401/403 errors from YouTube Music
- If using Docker, use the built-in auth flow in the web dashboard under **Settings**

### YouTube Music session signed out

`browser.json` can look valid while the session behind its cookies has been
signed out or rotated. YouTube Music then answers with a signed-out page
("Sign in to view your history") instead of an error. The
[history scrobbler](scrobbler.md) notices it on its next poll, and the
dashboard shows the auth banner **YouTube Music session expired: reconnect.**

- Click **Set Up Auth** in the banner (or **Regenerate** under **Settings
  &rarr; General &rarr; YouTube Music Auth**) and paste fresh request headers.
- Copy those headers from a **private (incognito) browser window**: sign in
  there, open music.youtube.com, copy the headers of a `/browse` request, then
  close the window without signing out. Headers copied from your everyday
  window belong to a session that normal browsing keeps rotating, which signs
  the copy in `browser.json` out again.
- **Connect** first tries the headers with one YouTube Music request and saves
  them only when it works; then the banner goes away. If the check fails
  (signed out, or YouTube Music unreachable), the dialog says why,
  `browser.json` stays as it was and the banner stays; the pasted headers stay
  in the dialog, so clicking **Connect** again retries.
- The scrobbler picks up again by itself; after failed reads it polls less
  often (up to every 30 minutes), or use **Poll now** on the Scrobbler tab.


### Listen source errors

- **`ListenBrainz answered HTTP 404`**: the username doesn't exist. Check **Listen source** and the username under **Settings &rarr; General &rarr; Credentials** (`SCROBBLE_SOURCE`, `LISTENBRAINZ_USER`).
- **An empty playlist although you listen a lot**: your listens don't reach the source. Check your profile on listenbrainz.org; your players and scrobbler apps have to send to ListenBrainz (see [Listen Sources](sources.md#listenbrainz)).
- **`Reading the whole ListenBrainz history needs your ListenBrainz token`**: the first full read of the [local history database](local-history.md) uses ListenBrainz's export. Paste your user token next to the username and **Connect**.
- **`The ListenBrainz export ... is not ready yet`**: ListenBrainz is still preparing the export of your history. Nothing to do; the next sync goes on waiting for the same export.
- **`ListenBrainz refused the token`**: the token was reset or mistyped. Copy it again from [listenbrainz.org/settings](https://listenbrainz.org/settings/) and **Connect**.
- **Libre.fm syncs take minutes or time out**: Libre.fm often takes 5 to 30 seconds per request; that's why it is [experimental](sources.md#librefm-experimental). Retries follow `SOURCE_MAX_RETRIES`.
- **`error 33: Pro required`**: you're on the [unsupported option](sources.md#lastfm-unsupported) without a paid plan. Switch to ListenBrainz; the [migration guide](migration.md) keeps your history.
- Intermittent connection problems over IPv6: keep `FORCE_IPV4=true` (the default).

### Playlist not updating

- Confirm `PLAYLIST_NAME` matches the existing playlist name exactly (case-sensitive)
- Check that `runtime/.playlist_cache.json` has the correct playlist ID
- Set `LOG_LEVEL=DEBUG` for verbose output

### Missing or wrong matches

- Toggle `USE_ANON_SEARCH`: anonymous and authenticated searches can return different results
- Increase `EARLY_TERMINATION_SCORE` for more thorough searching (0.8-0.9)
- Set `EARLY_TERMINATION_SCORE=1.0` to disable early termination entirely
- Some tracks may be region-restricted or unavailable on YouTube Music
- Use [manual overrides](overrides.md) to fix specific songs
- Check the **Not Found** tab in the web dashboard to see all unresolved tracks

### Search performance issues

- Decrease `EARLY_TERMINATION_SCORE` for faster matching (results above this score stop the search immediately)
- Set `SLEEP_BETWEEN_SEARCHES=0` for maximum speed (default is 0.25s)
- Increase `SEARCH_MAX_WORKERS` for more parallel search threads (default: 2)

### Rate limiting or throttling

- Increase `SLEEP_BETWEEN_SEARCHES` (e.g., `0.5` or `1.0`)
- Reduce `SEARCH_MAX_WORKERS` to lower API load

### Weekly date mismatches

- Listen timestamps are in UTC: set `WEEKLY_TIMEZONE` to your local timezone so week boundaries align with your expectations
- Adjust `WEEKLY_WEEK_START` if your week starts on a different day (default: `MON`)

### Stale cache results

- Cached search results expire after `CACHE_SEARCH_TTL_DAYS` (default: 30). If a video has been removed or a better match exists, open the **cache management modal** (database icon in the dashboard header, see [Web Dashboard](dashboard.md)) &rarr; *Search cache* tab and bulk-delete the affected entries, or delete `runtime/.search_cache.json` entirely.
- "Not found" entries are retried after `CACHE_NOTFOUND_TTL_DAYS` (default: 7). To force an immediate retry, clear the entry from the cache.

---

## Known Issues

### Chromium: sync console output appears all at once

In Chromium-based browsers (but **not** Chrome, Firefox, Safari, etc.), Server-Sent Events from the sync console may be buffered and only displayed after the sync finishes, rather than streaming in real time. This is a Chromium-specific SSE buffering behavior when the response doesn't meet its internal flush heuristics.

**Workaround:** Use Chrome, Firefox, or another browser for real-time sync output. The sync itself is unaffected; only the live display is delayed in Chromium.

### Copyright-deleted videos linger in the playlist

When YouTube removes a video for copyright reasons, it stays in the playlist as a hidden `[Deleted video]` entry. The YouTube Music API does not expose these ghost entries, so the sync engine cannot detect or remove them. Because we try to keep a single playlist ID, the deleted video remains and the sync simply works around it, emptying what it can and re-adding the current tracks while the orphaned entry stays behind.

**Workaround:** Manually delete the playlist and let the next sync create a fresh one.

### Sync leaves behind an empty playlist

Occasionally the sync can fail mid-run (rate limits, transient API errors, etc.) and leave the playlist in an empty or partially-filled state.

**Workaround:** Run the sync again. If the playlist is still empty after a retry, open the **cache management modal** (database icon in the dashboard header) &rarr; *Playlist cache* tab and remove the affected entry, then run the sync once more so it rebuilds from scratch. As a last resort you can delete `runtime/.playlist_cache.json` directly.
