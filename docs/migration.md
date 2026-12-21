# Migrating from 2.x

Version 3 renames the project from **lastfm-to-ytm** to **scrobble-sync** and reads your listening history from [ListenBrainz](https://listenbrainz.org/) instead of Last.fm.

**Why:** Last.fm has made core functions of its API paid. Reading a listening history through it now needs Last.fm Pro, and without Pro every read fails with *error 33, Pro required*. I want this to be free open source software that anyone can run without a subscription, so scrobble-sync no longer supports Last.fm. ListenBrainz is free and open, run by the non-profit MetaBrainz Foundation, and serves everything the app needs.

Your playlists, overrides, blacklists, caches and settings carry over. The update itself takes care of the files; the part only you can do is getting your listens to ListenBrainz, which takes a few minutes plus some waiting for the import.

!!! tip "Before you update"
    Make a copy of your install folder (`.env`, `browser.json`, `config/`, `runtime/`), or a [Teleporter](teleporter.md) backup. Going back to 2.x needs it: v3 renames settings and files, and 2.x can't read v3's scrobbler database.

## What the update does on its own { #what-the-update-does }

The first start of v3 migrates the install in place, and every later start checks again, so nothing is left half done. It only touches what still has a 2.x name, and it logs one line saying what it changed.

- **`.env`**: every 2.x setting is renamed in its own line; values, comments, order and line endings stay as they are. Before the first change the file is copied to `runtime/backups/env-before-v3-<time>` (the time in UTC, readable only by you; next to `.env` when `runtime/backups/` can't be written). Settings that are set under their old names in a compose file's `environment:` keep working too.
- **The listen source** is written down as `SCROBBLE_SOURCE`: an install with Last.fm credentials stays on Last.fm, now the [unsupported option](sources.md#lastfm-unsupported), and the dashboard shows a notice about it until you switch. Without Last.fm credentials it becomes ListenBrainz.
- **The playlist name**: v3's default is `Recents (auto)`. If your `.env` had no `PLAYLIST_NAME`, the update writes 2.x's default `Last.fm Recents (auto)` into it, so your existing playlist keeps syncing instead of a second one appearing. Rename it in Settings whenever you like.
- **The local history database** `runtime/lastfm_history.db` becomes `runtime/listen_history.db` (a custom path is left alone).
- **The scrobbler database** keeps every play and decision under the new names.
- **Commands**: `scrobble-sync`, `scrobble-sync-tags` and `scrobble-sync-web`; the 2.x names `lastfm-ytm-sync`, `lastfm-ytm-tags` and `lastfm-ytm-web` still work through v3.
- **Teleporter** restores 2.x backups, and a restored 2.x `.env` is migrated the same way.

Renamed settings:

| 2.x | v3 |
|---|---|
| `LASTFM_USER` | `AUDIOSCROBBLER_USER` |
| `LASTFM_API_KEY` | `AUDIOSCROBBLER_API_KEY` |
| `LASTFM_API_SECRET` | `AUDIOSCROBBLER_API_SECRET` |
| `LASTFM_SESSION_KEY` | `AUDIOSCROBBLER_SESSION_KEY` |
| `LASTFM_SESSION_USER` | `AUDIOSCROBBLER_SESSION_USER` |
| `LASTFM_MAX_RETRIES` | `SOURCE_MAX_RETRIES` |
| `LASTFM_MAX_CONSECUTIVE_EMPTY` | `SOURCE_MAX_CONSECUTIVE_EMPTY` |
| `LASTFM_FORCE_IPV4` | `FORCE_IPV4` |
| `USE_LOCAL_LASTFM_DB` | `USE_LOCAL_HISTORY_DB` |
| `LASTFM_LOCAL_DB_FILE` | `LOCAL_HISTORY_DB_FILE` |
| `LASTFM_LOCAL_DB_MAX_SCROBBLES` | `LOCAL_HISTORY_DB_MAX_SCROBBLES` |

New settings: `SCROBBLE_SOURCE`, `LISTENBRAINZ_USER`, `LISTENBRAINZ_TOKEN` (set by **Connect**), `LISTENBRAINZ_TOKEN_USER` and `LISTENBRAINZ_API_URL`. The dashboard offers to add them with **Import defaults**.

## The steps

1. [Update, under the new image name](#the-image-name).
2. [Bring your history over to ListenBrainz](#2-bring-your-history-over).
3. [Send your new listens to ListenBrainz, and switch the import off](#3-send-new-listens-to-listenbrainz).
4. [Switch scrobble-sync to ListenBrainz](#4-switch-scrobble-sync-to-listenbrainz).
5. [Check your tag and discovery playlists](#5-check-your-tag-and-discovery-playlists).

### 1. The image name { #the-image-name }

The image is now **`ghcr.io/locko2901/scrobble-sync`**, the compose service and container are called `scrobble-sync`, and the repository is [Locko2901/scrobble-sync](https://github.com/Locko2901/scrobble-sync).

For the transition, every build is also published under the old name `ghcr.io/locko2901/lastfm-to-ytm` **until 2027-03-31**. An install on the old name therefore still gets v3 and migrates, and its dashboard shows a notice with that date. After it, the old name stops getting updates; whatever version it has keeps running, it just won't move any more.

**Pulling from Docker Hub (`lockooo/lastfm-to-ytm`)?** I publish v3 only on GHCR. The Docker Hub image stays at 2.x and won't update to v3, so switch to `ghcr.io/locko2901/scrobble-sync` as below. `run-docker.sh` no longer takes `--registry` or `YTMT_REGISTRY`: `--pull` always pulls from GHCR.

To switch, change the image and start again. Your data lives in the mounted folders and files (`runtime/`, `config/`, `.env`, `browser.json`), so it stays where it is.

=== "Installer / run-docker.sh"

    Get the current launcher, then start as usual. In the folder you installed into:

    ```bash
    curl -fsSL https://raw.githubusercontent.com/Locko2901/scrobble-sync/main/run-docker.sh -o run-docker.sh
    curl -fsSL https://raw.githubusercontent.com/Locko2901/scrobble-sync/main/devops/docker-compose.yml -o devops/docker-compose.yml
    ./run-docker.sh --pull
    ```

    If you cloned the repository instead, `git pull` does the same. The new launcher removes the old container (`lastfm-to-ytm`) before it starts `scrobble-sync`, so the port is free.

=== "Docker Compose / Portainer / Unraid"

    In your compose file or stack, change the image line and keep everything else:

    ```yaml
    services:
      scrobble-sync:
        image: ghcr.io/locko2901/scrobble-sync:latest   # was ghcr.io/locko2901/lastfm-to-ytm
        container_name: scrobble-sync
    ```

    Then pull and recreate (`docker compose pull && docker compose up -d`, or **Update the stack** with *Re-pull image* in Portainer). If you rename the service or container, stop the old container first so port 2002 is free.

=== "docker run"

    ```bash
    docker stop lastfm-to-ytm && docker rm lastfm-to-ytm
    docker run -d --name scrobble-sync ... ghcr.io/locko2901/scrobble-sync:latest
    ```

    with the same `-p` and `-v` options as before.

Watchtower and similar updaters follow the image named in your compose file or `docker run` command, so they move to the new name once you change it there.

### 2. Bring your history over { #2-bring-your-history-over }

1. Create a free account on [listenbrainz.org](https://listenbrainz.org/) and verify your email address on your [MetaBrainz profile](https://metabrainz.org/profile) (ListenBrainz asks for that before you connect services).
2. On Last.fm, make sure *Hide recent listening information* is off in your privacy settings, or the import can't read your scrobbles.
3. In ListenBrainz, open the **[Connect services](https://listenbrainz.org/settings/music-services/details/)** settings, enter your Last.fm username on the Last.FM card, and choose **Connect to Last.FM**. ListenBrainz imports your whole Last.fm history with its own access to Last.fm, so you don't need Pro for this.
4. Wait until the import has caught up. For a large history that can take hours; the card's **Import status** shows how many listens arrived, the date of the last one, and *Synced* once it is through.

While the import is connected, ListenBrainz keeps copying your new Last.fm scrobbles, but **late**: measured on public profiles in December 2026, usually a few hours, sometimes a day or more. That's fine for bringing the past over, not for day to day use, which is why step 3 exists.

### 3. Send new listens to ListenBrainz { #3-send-new-listens-to-listenbrainz }

Point the scrobblers you use (your desktop player, a browser extension such as Web Scrobbler, phone apps) at ListenBrainz, with your ListenBrainz user token. Most can send to several services, so they can keep sending to Last.fm too if you want that profile to stay current.

**Then switch the import off**: **Disable** on the same Last.FM card in ListenBrainz's Connect services settings. Each play should reach ListenBrainz by exactly one path: a play sent directly *and* copied by the import arrives twice, because the import's copy has Last.fm's corrected names and no duration, so ListenBrainz can't tell they are the same listen. A play or two made in between can show up twice; you can delete those on ListenBrainz.

The history scrobbler in scrobble-sync matters here too: it decides whether a play from your phone was already scrobbled by looking at your recent listens at the source. If your other scrobblers only reach ListenBrainz through the late import, it can't see their plays in time and would scrobble some of them a second time. With every scrobbler sending to ListenBrainz directly, it works as before.

ListenBrainz itself can run behind too: it shows a now playing at once, but stores a finished listen through a queue, which took about an hour in December 2026 when many people moved over from Last.fm. While it is behind, the history scrobbler holds a play that one of your real-time scrobblers may have sent until ListenBrainz has caught up, for up to 6 hours, and the Scrobbler tab says so on the play (see [waiting while the source is behind](scrobbler.md#waiting-while-the-source-is-behind)). That wait is not meant for the import: it ends after 6 hours, and the import is often later.

### 4. Switch scrobble-sync to ListenBrainz { #4-switch-scrobble-sync-to-listenbrainz }

1. Open **Settings &rarr; General &rarr; Credentials**, set **Listen source** to *ListenBrainz*, enter your **ListenBrainz username**, and save. The Last.fm notice disappears.
2. If you use the [history scrobbler](scrobbler.md) or the [local history database](local-history.md): paste your user token from [listenbrainz.org/settings](https://listenbrainz.org/settings/) into the token box below the username and choose **Connect**. The scrobbler sends with it, and a full rebuild of the local history database needs it.
3. Run a sync. The new source applies as soon as it is saved, with no restart.

What happens to your data:

- **The local history database** keeps everything it has and continues with ListenBrainz's listens after its newest one. If you'd rather rebuild it from ListenBrainz (for example after the import brought in plays your old database missed), use **Clear Local History** in Settings; the next sync downloads your full history through ListenBrainz's export.
- **Plays waiting in the history scrobbler**: plays skipped only because they were older than Last.fm accepts (14 days), and never sent, wait again and are decided like any other play, because ListenBrainz accepts plays of any age. Plays held while Last.fm refused access simply go out now. The Scrobbler tab says what happened to each.
- **Spellings**: listens now keep each player's spelling, since ListenBrainz doesn't autocorrect names the way Last.fm did. A few tracks may show up under two spellings for a while, with their plays split, and cost one new YouTube Music search each. Your overrides and blacklists match on artist and title as before.
- **Search cache, overrides, blacklists, the Not Found list, the history database, Teleporter** are unchanged.

### 5. Check your tag and discovery playlists { #5-check-your-tag-and-discovery-playlists }

Tags and recommendations now come from ListenBrainz and MusicBrainz for every source, so custom playlists built on them change:

- **Tags are MusicBrainz's community tags** for the recording, its release and its artist. The vocabulary differs from Last.fm's: more genre names, fewer personal or chart tags. A tag playlist's members can change noticeably, especially for niche music.
- **Votes are counted differently.** MusicBrainz tags have few votes each, so `TAG_MIN_COUNT` now means *at least this share of the top tag's votes, in percent* (default 10).
- **Tracks MusicBrainz doesn't know** get their artist's tags when MusicBrainz knows the artist, else they show *Not found on MusicBrainz* in the Track Tags tab; the **Not Found** chip lists them all. Give them tags with **Edit Tags** ([tag overrides](tag-playlists.md#tag-overrides)), or add the music or its tags on [musicbrainz.org](https://musicbrainz.org/) so everyone benefits.
- **Tags from 2.x** in the cache carry an *Old tags* badge until the track is looked up again; they are never mixed with the new ones in a playlist.
- **Discovery playlists** use ListenBrainz's similar recordings and artist radio, so their suggestions change too.

Before a tag sync changes anything on YouTube Music, look at each playlist's preview in **Custom Playlists**, or run the tag sync as a dry run from the Sync Console. Adjust the tag lists or `TAG_MIN_COUNT` until the playlists look right.

## Staying on Last.fm or trying Libre.fm

- If your Last.fm API key has **Pro**, you can stay on Last.fm as an [unsupported option](sources.md#lastfm-unsupported). Nothing else to do: the update put you there.
- [Libre.fm](sources.md#librefm-experimental) is an experimental, free alternative. It is slow, and it has no importer for an existing history.
