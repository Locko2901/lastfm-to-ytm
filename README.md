[![CI](https://github.com/Locko2901/scrobble-sync/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Locko2901/scrobble-sync/actions/workflows/ci.yml)
[![codecov](https://codecov.io/gh/Locko2901/scrobble-sync/branch/main/graph/badge.svg)](https://codecov.io/gh/Locko2901/scrobble-sync)
[![Latest Release](https://img.shields.io/github/v/release/Locko2901/scrobble-sync?logo=github)](https://github.com/Locko2901/scrobble-sync/releases/latest)
[![GHCR Image](https://img.shields.io/badge/ghcr.io-scrobble--sync-2496ED?logo=docker&logoColor=white)](https://github.com/Locko2901/scrobble-sync/pkgs/container/scrobble-sync)
[![Docker Hub](https://img.shields.io/badge/docker.io-scrobble--sync-2496ED?logo=docker&logoColor=white)](https://hub.docker.com/r/lockooo/scrobble-sync)
[![Made with Python](https://img.shields.io/badge/Made%20with-Python-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Built with ytmusicapi](https://img.shields.io/badge/Built%20with-ytmusicapi-FF0000?logo=youtube&logoColor=white)](https://ytmusicapi.readthedocs.io/)
[![Uses ListenBrainz](https://img.shields.io/badge/Uses-ListenBrainz-353070?logo=musicbrainz&logoColor=white)](https://listenbrainz.org/)
[![MIT License](https://img.shields.io/github/license/Locko2901/scrobble-sync)](LICENSE)

# scrobble-sync

> **scrobble-sync was called lastfm-to-ytm, and it no longer supports Last.fm.**
> Last.fm has made core functions of its API paid: reading your own listening history through it now needs Last.fm Pro. I want this project to be free open source software that anyone can run without a subscription, so from v3 on it reads your history from [ListenBrainz](https://listenbrainz.org/), which is free and open, and takes tags and recommendations from ListenBrainz and MusicBrainz.
> Your playlists, overrides and settings carry over. Updating migrates an existing install on its first start, and the [migration guide](https://locko2901.github.io/scrobble-sync/migration/) shows how to bring your Last.fm history to ListenBrainz in a few minutes. If your Last.fm API key has Pro, the old way still works as an [unsupported option](https://locko2901.github.io/scrobble-sync/sources/#lastfm-unsupported).

<!-- sync:start intro -->
**A self-hosted music dashboard that turns your listening history into carefully curated YouTube Music playlists, and keeps them that way.**

YouTube Music's *Replay Mix* was my go-to for playing my current favorites: whatever I'd actually been listening to most lately. The problem is how little it really does. Hit shuffle and you get one random track, then the rest drop straight back into their original order; there's no way to blacklist a song you're sick of, and no insight into how it picks anything. So I rebuilt it properly. This tool reads your listening history from [ListenBrainz](https://listenbrainz.org/), finds the right *official* upload on YouTube Music for each track (skipping live versions, remixes, nightcore, sped-up, 8D, etc.), weights the result by what you've *actually* been listening to lately, and keeps the playlist in sync on whatever schedule you set. Every step is documented and configurable, there's a real blacklist to drop tracks for good, and there's a lot more than a single playlist.

On top of that you get **weekly snapshot playlists** that archive your listening habits, **custom playlists** built from tags, chosen artists, discovery recommendations, or listening-history filters, and a **full web dashboard** with a first-launch setup wizard, built-in scheduler, sync console, history database, notifications, encrypted backup/restore, and PWA install. After the initial 5-minute install you never have to touch a terminal or config file again.
<!-- sync:end -->

![Dashboard Preview](docs/screenshots/dashboard.png)

<!-- sync:start get-started -->
## Get started in ~5 minutes

The Docker setup includes a web dashboard, a setup wizard, and a built-in scheduler. No terminal needed after install. All you need is a free [ListenBrainz](https://listenbrainz.org/) account that receives your listens, and a YouTube Music account.

&rarr; **[Quick Start (Docker)](https://locko2901.github.io/scrobble-sync/quickstart/)**

Using Portainer or Unraid? Paste the [compose template](https://locko2901.github.io/scrobble-sync/compose/) into your stack editor instead.

Prefer not to use Docker? There's a [standalone CLI install](https://locko2901.github.io/scrobble-sync/cli-install/) too. It runs the same sync engine; you handle scheduling yourself with cron/systemd. The Docker path is recommended for almost everyone.

Updating from 2.x? The first start migrates your install; the [migration guide](https://locko2901.github.io/scrobble-sync/migration/) covers the rest.
<!-- sync:end -->

<!-- sync:start highlights -->
## Highlights

**Playlists**

- **A main playlist that follows what you're into right now**, weighted by recency and play count, or by lifetime plays plus recency in [full-history mode](https://locko2901.github.io/scrobble-sync/local-history/).
- **Weekly snapshot playlists** so you build a long-term archive of how your taste evolves.
- **[Custom playlists](https://locko2901.github.io/scrobble-sync/tag-playlists/)**, each kept in sync on its own:
    - *Tag-based*: e.g. *"Breakcore Mix"*, *"Chill Electronic"*, filled from the MusicBrainz tags of the tracks you play
    - *Artist-based*: every found song by the artists you choose
    - *Discovery*: songs you've never played, recommended by ListenBrainz from your top artists and tracks
    - *Template/filter*: top tracks in a window, forgotten favorites, seasonal, and more, built from composable history filters
- **Export any playlist** to M3U, CSV, JSON, or your own format.

**Matching you can see and control**

- **Smart matching** that prefers official Songs over user uploads and rejects nightcore, sped-up, slowed, 8D, etc.
- **[Overrides and blacklists](https://locko2901.github.io/scrobble-sync/overrides/)**: pin the right upload for a track, drop a song or a whole artist for good, and fix misses from the Not Found tab in one click.
- **Dry-run preview** of exactly what a sync would add, remove, and reorder before anything changes on YouTube Music.
- **See why each track made the cut**: a score graph of the playlist, near misses that just missed the cutoff, and an optional [history database](https://locko2901.github.io/scrobble-sync/history/) of every sync and match.

**Runs itself**

- **Web dashboard and setup wizard** to configure everything, YouTube Music auth included, and watch syncs run live. No terminal needed after install.
- **Built-in scheduler and notifications** through [Apprise](https://locko2901.github.io/scrobble-sync/webhooks/#notifications-apprise) to Discord, ntfy, Telegram, and 100+ other services.
- **[Encrypted backup/restore](https://locko2901.github.io/scrobble-sync/teleporter/)** to move your whole setup to a new server.

**The other direction (optional)**

- **[History scrobbler](https://locko2901.github.io/scrobble-sync/scrobbler/)** that scrobbles what you play in the YouTube Music apps (e.g. on your phone) by reading your YouTube Music history. It skips plays a real-time scrobbler already sent, and the Scrobbler tab shows what it did with every play. Off by default, with a dry run to check its decisions first.
<!-- sync:end -->

<!-- sync:start documentation -->
## Documentation

Full documentation lives at **[locko2901.github.io/scrobble-sync](https://locko2901.github.io/scrobble-sync/)**.
<!-- sync:end -->

## Roadmap

Ideas on the table:

- **Spotify as an alternate playlist target**: a target abstraction behind the sync layer so the same resolved, recency-weighted track set can be pushed to Spotify playlists, not just YouTube Music. That would turn the tool into a general playlist engine. Contributions welcome.
- **More listen sources by address**: any server with the ListenBrainz API already works through `LISTENBRAINZ_API_URL`. [Koito](https://github.com/gabehf/Koito) can join that way once it serves the ListenBrainz read endpoints; see [listen sources](https://locko2901.github.io/scrobble-sync/sources/).

## Credits

- [ytmusicapi](https://ytmusicapi.readthedocs.io/): YouTube Music API wrapper
- [ListenBrainz](https://listenbrainz.org/) and [MusicBrainz](https://musicbrainz.org/), run by the [MetaBrainz Foundation](https://metabrainz.org/): listening history, tags and recommendations
- Thanks to the ListenBrainz, MusicBrainz and YouTube Music communities.

## License

MIT, see [LICENSE](LICENSE) for details.
