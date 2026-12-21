# Listen Sources

The **listen source** is where scrobble-sync reads your listening history (for the playlists and the [local history database](local-history.md)) and the *Now Playing* track in the header, and where the [history scrobbler](scrobbler.md) sends the plays it finds. You pick it in the setup wizard, or later in **Settings &rarr; General &rarr; Credentials &rarr; Listen source** (`SCROBBLE_SOURCE` in `.env`).

Tags and discovery recommendations do **not** depend on the source: they always come from ListenBrainz and MusicBrainz (see [Custom Playlists](tag-playlists.md#where-tags-come-from)).

| | ListenBrainz | Libre.fm | The unsupported option |
|---|---|---|---|
| Status | **Supported, the default** | Experimental | [Unsupported](#lastfm-unsupported) |
| `SCROBBLE_SOURCE` | `listenbrainz` | `librefm` | `lastfm` |
| Reading your history | Username only (listens are public) | Username only | Username and an API key with a paid plan |
| First full read for the local history DB | Needs your user token | Username only, very slow | Same as reading |
| Scrobbling (history scrobbler) | Paste your user token | Approve on libre.fm | API secret, then approve |
| Oldest play it accepts | Any age | Any age | 14 days |
| Speed | Fast (one request per second) | Often 5 to 30 s per request | Fast |

## ListenBrainz

[ListenBrainz](https://listenbrainz.org/) is a free, open listening history service run by the non-profit [MetaBrainz Foundation](https://metabrainz.org/), the people behind MusicBrainz. It is the default and the only fully supported source.

**What you need**

- A ListenBrainz account. Your listens are public, so reading them needs only your **username** (`LISTENBRAINZ_USER`).
- Your **user token**, from [listenbrainz.org/settings](https://listenbrainz.org/settings/), for two things only: the history scrobbler's submissions, and the first full download of your history when the [local history database](local-history.md) is on. Paste it next to your username in **Settings &rarr; General &rarr; Credentials** and choose **Connect** (the same box is in **Automation &rarr; Scrobbling access** and in step 3 of the setup wizard). ListenBrainz checks it, and it must belong to the same username; it is stored as `LISTENBRAINZ_TOKEN` and never sent back to the browser.
- Your listens have to **reach ListenBrainz**: the players and scrobbler apps you use (desktop players, browser extensions such as Web Scrobbler, phone apps) should send to ListenBrainz. Most can send to several services at once. An existing history from another service can be brought over with ListenBrainz's own import ([Connect services](https://listenbrainz.org/settings/music-services/details/) in its settings); the [migration guide](migration.md#2-bring-your-history-over) explains how to do that without counting plays twice.

**How scrobble-sync talks to it**

- At most one request per second, as ListenBrainz asks of every client; when ListenBrainz says to slow down (HTTP 429 or a used up rate limit window), every call waits until the window resets.
- The first full read for the local history database uses ListenBrainz's **export**, a ZIP of all your listens that ListenBrainz prepares on its side. That can take a few minutes for a large history. A sync waits up to 20 minutes for it; if it is not ready by then, the next sync picks up the same export. Later syncs only read listens newer than the last one stored.
- *Now Playing* shows cover art only when the player that sent the listen included the release (most ListenBrainz-aware players do).
- `LISTENBRAINZ_API_URL` (`.env` only) points scrobble-sync at another server with the ListenBrainz API, for example a self-hosted ListenBrainz. Empty means `https://api.listenbrainz.org`.

## Libre.fm (experimental) { #librefm-experimental }

[Libre.fm](https://libre.fm/) is a free service built on GNU FM. It speaks the older Audioscrobbler protocol, and scrobble-sync reaches it through the same client as the unsupported option below, with Libre.fm's address.

- **Reading** needs only your username (`AUDIOSCROBBLER_USER`); Libre.fm checks no API key.
- **Scrobbling** needs an approval: **Settings &rarr; Automation &rarr; Scrobbling access &rarr; Connect** opens libre.fm, you approve there, then finish the connection in the dashboard.
- **It is slow.** Libre.fm often takes 5 to 30 seconds to answer one request, so a sync of your recent listens takes minutes instead of seconds, and a first full read for the local history database can take a very long time. Syncs still finish; they just take patience. A first read that stops midway is not lost: the next sync goes on from where it stopped.
- Libre.fm has no importer for a history kept elsewhere, and no tags or recommendations scrobble-sync could use (those come from ListenBrainz and MusicBrainz anyway).

*Experimental* means it isn't part of the everyday testing, and Libre.fm's speed and uptime vary. Reports and fixes are welcome.

## Last.fm (unsupported) { #lastfm-unsupported }

Up to version 2, this project read from Last.fm. Last.fm has since made reading a listening history through its API part of its paid Pro plan: without it, every read ends with *error 33, Pro required*. scrobble-sync is meant to be free software that works without a subscription, so Last.fm is **no longer supported**.

For anyone whose Last.fm API key belongs to an account **with Pro**, the old way still works as an option:

- `SCROBBLE_SOURCE=lastfm`, your Last.fm username as `AUDIOSCROBBLER_USER`, and the API key of an [API account](https://www.last.fm/api/account/create) as `AUDIOSCROBBLER_API_KEY`. For the history scrobbler also the API account's shared secret (`AUDIOSCROBBLER_API_SECRET`), then **Connect** in Settings to approve the session on last.fm.
- History, *Now Playing* and the history scrobbler work as they did in 2.x, including Last.fm's rules: plays older than 14 days are skipped, a daily scrobble limit, and plays Last.fm ignores or corrects.
- Tags and discovery recommendations come from ListenBrainz and MusicBrainz, as for every source.
- An install updated from 2.x with Last.fm credentials lands here, and the dashboard says so with a notice.

**Unsupported means:** it is never the default, it is marked as unsupported in Settings and on the dashboard, I don't fix problems that only happen with it, and I can't help with it. It may stop working whenever Last.fm changes something. Without Pro, it doesn't work at all; the [migration guide](migration.md) shows how to move to ListenBrainz and keep your history.

## Koito and other servers { #koito }

[Koito](https://github.com/gabehf/Koito) is a self-hosted listening history server that accepts listens over the ListenBrainz API. **It can't be a source in v3.0** yet: scrobble-sync reads your history, recent listens and *Now Playing* through the ListenBrainz API, and Koito doesn't serve those read endpoints (its pull request #382 would add them). Once Koito ships them, it should work as a ListenBrainz server by address: `SCROBBLE_SOURCE=listenbrainz` with `LISTENBRAINZ_API_URL` pointing at your Koito server. Until then it isn't supported.

Any other server that implements the ListenBrainz API's reads and submissions works the same way.

## Switching the source

- Change **Listen source** in Settings and fill in that source's fields; the history scrobbler needs to be connected again, because a token or session belongs to the server that issued it (switching forgets the old one).
- The [local history database](local-history.md) keeps what it holds and continues with the new source's listens after its newest one. To rebuild it entirely from the new source instead, use **Clear Local History** in Settings; the next sync reads the full history again.
- Plays the history scrobbler skipped only because they were too old for a source with a 14 day limit, and never sent anywhere, wait again once the new source accepts plays of any age; the Scrobbler tab says so on each of them.
