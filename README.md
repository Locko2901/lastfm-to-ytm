[![CI](https://github.com/Locko2901/lastfm-to-ytm/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Locko2901/lastfm-to-ytm/actions/workflows/ci.yml)
[![codecov](https://codecov.io/gh/Locko2901/lastfm-to-ytm/branch/main/graph/badge.svg)](https://codecov.io/gh/Locko2901/lastfm-to-ytm)
[![Latest Release](https://img.shields.io/github/v/release/Locko2901/lastfm-to-ytm?logo=github)](https://github.com/Locko2901/lastfm-to-ytm/releases/latest)
[![GHCR Image](https://img.shields.io/badge/ghcr.io-lastfm--to--ytm-2496ED?logo=docker&logoColor=white)](https://github.com/Locko2901/lastfm-to-ytm/pkgs/container/lastfm-to-ytm)
[![Docker Hub](https://img.shields.io/badge/docker.io-lastfm--to--ytm-2496ED?logo=docker&logoColor=white)](https://hub.docker.com/r/lockooo/lastfm-to-ytm)
[![Made with Python](https://img.shields.io/badge/Made%20with-Python-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Built with ytmusicapi](https://img.shields.io/badge/Built%20with-ytmusicapi-FF0000?logo=youtube&logoColor=white)](https://ytmusicapi.readthedocs.io/)
[![Uses Last.fm API](https://img.shields.io/badge/Uses-Last.fm%20API-D51007?logo=last.fm&logoColor=white)](https://www.last.fm/api)
[![MIT License](https://img.shields.io/github/license/Locko2901/lastfm-to-ytm)](LICENSE)

# Last.fm &rarr; YouTube Music

<!-- sync:start notice -->
> **Notice (December 2026): Last.fm now charges for its API, and this project is moving to ListenBrainz.**
>
> Since 1 December 2026, Last.fm answers every read of its API with error 33 ("Pro Required") unless the account that owns the API key has a Last.fm Pro subscription. This app reads your listening history from Last.fm, so the playlist sync, tags, discovery and the history scrobbler get no new data for now. With a key whose owner has Pro, everything keeps working.
>
> Sending scrobbles to Last.fm is still free, so any other app that scrobbles your plays (a YouTube Music client, a phone app) keeps working. Plays the built-in history scrobbler has found are kept and wait until they can be sent.
>
> **v3 is usable now in the [`v3` branch](https://github.com/Locko2901/lastfm-to-ytm/tree/v3)**, but I haven't had the time to move it to `main` and release it yet. It uses [ListenBrainz](https://listenbrainz.org), a free and open service, as its source, and the project will be renamed to scrobble-sync. My goal is free open source software, so Last.fm will no longer be officially supported.
>
> Until that move there's no prebuilt v3 image: clone the branch (`git clone -b v3 https://github.com/Locko2901/lastfm-to-ytm.git`) and run `./run-docker.sh` in it, which builds the image locally. The [migration guide](https://github.com/Locko2901/lastfm-to-ytm/blob/v3/docs/migration.md) covers moving from v2. Everything else here (the images, the docs site and its setup steps) is still v2, which won't work as it should without Last.fm Pro.
<!-- sync:end -->

<!-- sync:start intro -->
**A self-hosted music dashboard that turns your Last.fm scrobbles into intelligently curated YouTube Music playlists - and keeps them that way.**

YouTube Music's *Replay Mix* was my go-to for playing my current favorites - whatever I'd actually been listening to most lately. The problem is how little it really does: hit shuffle and you get one random track, then the rest drop straight back into their original order, there's no way to blacklist a song you're sick of, and there's no insight into how it picks anything. So I rebuilt it properly. This tool reads your Last.fm history, finds the right *official* upload on YouTube Music for each track (skipping live versions, remixes, nightcore, sped-up, 8D, etc.), weights the result by what you've *actually* been listening to lately, and keeps the playlist in sync on whatever schedule you set - with every step documented and fully configurable, a real blacklist to drop tracks for good, and a lot more than a single playlist.

On top of that you get **weekly snapshot playlists** that archive your listening habits, **custom playlists** built from your Last.fm tags, chosen artists, discovery recommendations, or listening-history filters, and a **full web dashboard** with a first-launch setup wizard, built-in scheduler, sync console, history database, notifications, encrypted backup/restore, and PWA install - so after the initial 5-minute install you never have to touch a terminal or config file again.
<!-- sync:end -->

![Dashboard Preview](docs/screenshots/dashboard.png)

<!-- sync:start get-started -->
## Get started in ~5 minutes

The Docker setup includes a web dashboard, a setup wizard, and a built-in scheduler. No terminal needed after install.

&rarr; **[Quick Start (Docker)](https://locko2901.github.io/lastfm-to-ytm/quickstart/)**

Using Portainer or Unraid? Paste the [compose template](https://locko2901.github.io/lastfm-to-ytm/compose/) into your stack editor instead.

Prefer not to use Docker? There's a [standalone CLI install](https://locko2901.github.io/lastfm-to-ytm/cli-install/) too. It runs the same sync engine; you handle scheduling yourself with cron/systemd. The Docker path is recommended for almost everyone.
<!-- sync:end -->

<!-- sync:start highlights -->
## Highlights

**Playlists**

- **A main playlist that follows what you're into right now**, weighted by recency and play count - or by lifetime plays plus recency in [full-history mode](https://locko2901.github.io/lastfm-to-ytm/local-history/).
- **Weekly snapshot playlists** so you build a long-term archive of how your taste evolves.
- **[Custom playlists](https://locko2901.github.io/lastfm-to-ytm/tag-playlists/)**, each kept in sync on its own:
    - *Tag-based* - e.g. *"Breakcore Mix"*, *"Chill Electronic"*, auto-filled from your Last.fm tags
    - *Artist-based* - every found song by the artists you choose
    - *Discovery* - songs you've never scrobbled, recommended from your top artists and tracks
    - *Template/filter* - top tracks in a window, forgotten favorites, seasonal, and more, built from composable history filters
- **Export any playlist** to M3U, CSV, JSON, or your own format.

**Matching you can see and control**

- **Smart matching** that prefers official Songs over user uploads and rejects nightcore, sped-up, slowed, 8D, etc.
- **[Overrides and blacklists](https://locko2901.github.io/lastfm-to-ytm/overrides/)** - pin the right upload for a track, drop a song or a whole artist for good, and fix misses from the Not Found tab in one click.
- **Dry-run preview** of exactly what a sync would add, remove, and reorder before anything changes on YouTube Music.
- **See why each track made the cut** - a score graph of the playlist, near misses that just missed the cutoff, and an optional [history database](https://locko2901.github.io/lastfm-to-ytm/history/) of every sync and match.

**Runs itself**

- **Web dashboard and setup wizard** to configure everything, YouTube Music auth included, and watch syncs run live - no terminal needed after install.
- **Built-in scheduler and notifications** through [Apprise](https://locko2901.github.io/lastfm-to-ytm/webhooks/#notifications-apprise) to Discord, ntfy, Telegram, and 100+ other services.
- **[Encrypted backup/restore](https://locko2901.github.io/lastfm-to-ytm/teleporter/)** to move your whole setup to a new server.

**The other direction (optional)**

- **[History scrobbler](https://locko2901.github.io/lastfm-to-ytm/scrobbler/)** that scrobbles what you play in the YouTube Music apps (e.g. on your phone) by reading your YouTube Music history. It skips plays a real-time scrobbler already sent, and the Scrobbler tab shows what it did with every play. Off by default, with a dry run to check its decisions first.
<!-- sync:end -->

<!-- sync:start documentation -->
## Documentation

Full documentation lives at **[locko2901.github.io/lastfm-to-ytm](https://locko2901.github.io/lastfm-to-ytm/)**.
<!-- sync:end -->

## Roadmap

Ideas on the table:

- **ListenBrainz as an alternate scrobble source** - a source abstraction behind the fetch layer so the same match/sync engine can run on [ListenBrainz](https://listenbrainz.org/) history, not just Last.fm. On hold until it can be properly tested (I only use Last.fm) - contributions welcome.
- **Spotify as an alternate playlist target** - a target abstraction behind the sync layer so the same resolved, recency-weighted track set can be pushed to Spotify playlists, not just YouTube Music. Turns the tool from Last.fm&rarr;YTM into a general playlist engine. Contributions welcome.

## Credits

- [ytmusicapi](https://ytmusicapi.readthedocs.io/) - YouTube Music API wrapper
- Thanks to the Last.fm and YouTube Music communities.

## License

MIT - see [LICENSE](LICENSE) for details.
