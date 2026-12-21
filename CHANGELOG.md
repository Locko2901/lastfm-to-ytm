# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
## [3.0.0](https://github.com/Locko2901/scrobble-sync/compare/v2.8.3...v3.0.0) (2026-12-21)


### ⚠ BREAKING CHANGES

* run-docker.sh no longer takes --registry or YTMT_REGISTRY; --pull always pulls ghcr.io/locko2901/scrobble-sync.
* the .env keys, the local history DB file, its routes and the commands have new names. The next commit migrates an install on its first start.
* ListenBrainz is the default listen source. Tags and similar tracks come from MusicBrainz and ListenBrainz, so tag playlists change. Reading Last.fm needs an API key with Pro and is unsupported.

### Features

* read and scrobble through listen sources, ListenBrainz by default ([#71](https://github.com/Locko2901/scrobble-sync/issues/71)) ([fdde5d6](https://github.com/Locko2901/scrobble-sync/commit/fdde5d6030772177ca9f1e355e42c927afdef362))
* rename the project to scrobble-sync and migrate 2.x installs on their first start ([#72](https://github.com/Locko2901/scrobble-sync/issues/72)) ([d646ed6](https://github.com/Locko2901/scrobble-sync/commit/d646ed65066c849e188542a2a3536d0fa5be263b))
* **settings:** explanations behind a question mark, a restart only for the schedule ([#77](https://github.com/Locko2901/scrobble-sync/issues/77)) ([e8fd63c](https://github.com/Locko2901/scrobble-sync/commit/e8fd63c5721f1c3ba55951520ec217296ddd594a))
* **tags:** artist tags for every track, a second MusicBrainz search, and a link to tag on MusicBrainz ([#82](https://github.com/Locko2901/scrobble-sync/issues/82)) ([287e598](https://github.com/Locko2901/scrobble-sync/commit/287e59875959c6b7aab6e04d349d2bba5f4a0863))
* the schedule applies when saved, one tooltip component, question mark tips in the playlist dialog ([#79](https://github.com/Locko2901/scrobble-sync/issues/79)) ([393074e](https://github.com/Locko2901/scrobble-sync/commit/393074e1a8a2508ed690202711d220e934f9dcdf))


### Bug Fixes

* keep hyphens inside names when splitting an artist from a title ([#81](https://github.com/Locko2901/scrobble-sync/issues/81)) ([7c71f22](https://github.com/Locko2901/scrobble-sync/commit/7c71f227a0b25c98bdec74a59c6fe3af55efeb64))
* no en or em dashes in the app's text ([#74](https://github.com/Locko2901/scrobble-sync/issues/74)) ([1dd568d](https://github.com/Locko2901/scrobble-sync/commit/1dd568d179e2b21d6820f0d7ab500babad5f7047))
* no gunicorn worker recycling, so a running sync or scrobble is never cut ([#90](https://github.com/Locko2901/scrobble-sync/issues/90)) ([f895e31](https://github.com/Locko2901/scrobble-sync/commit/f895e31d0c8f3ef8da54e499f06edfa2cacc8f1f))
* pinned image dependencies, docs that match the code, a wider dash guard ([#92](https://github.com/Locko2901/scrobble-sync/issues/92)) ([c96e1b1](https://github.com/Locko2901/scrobble-sync/commit/c96e1b1b11a8b89fccab99071345a2356c446dbc))
* **scrobbler:** match uploads that a desktop scrobbler names after their channel ([#80](https://github.com/Locko2901/scrobble-sync/issues/80)) ([1ea9ac0](https://github.com/Locko2901/scrobble-sync/commit/1ea9ac0bff781a2ca8c1514432381b17b60c8b79))
* **scrobbler:** wait for ListenBrainz to catch up instead of doubling plays ([#78](https://github.com/Locko2901/scrobble-sync/issues/78)) ([ea9a51b](https://github.com/Locko2901/scrobble-sync/commit/ea9a51b15ac0495c645081baf51558be43ff632d))
* settings follow the form and stay open after Save, a restart button, a console that stays connected ([#76](https://github.com/Locko2901/scrobble-sync/issues/76)) ([e6abe69](https://github.com/Locko2901/scrobble-sync/commit/e6abe6915087a8a9f374bd82c46a0512d60be381))
* **sources:** every history read goes oldest first, so a stopped one skips nothing ([#107](https://github.com/Locko2901/scrobble-sync/issues/107)) ([7cec0f8](https://github.com/Locko2901/scrobble-sync/commit/7cec0f822f25730f07236f01986f53e5de612898))
* **tags:** match and show every MusicBrainz tag the cache holds ([#75](https://github.com/Locko2901/scrobble-sync/issues/75)) ([2c8040e](https://github.com/Locko2901/scrobble-sync/commit/2c8040ef73ed38ec886fa005eea5aaccb27b808a))
* **tags:** stop the MusicBrainz searches for the run when MusicBrainz sheds them ([#88](https://github.com/Locko2901/scrobble-sync/issues/88)) ([2771d5e](https://github.com/Locko2901/scrobble-sync/commit/2771d5e6a94276f833e28ed1891a50db7d543bdb))
* **tags:** the Track Tags description says unknown tracks get their artist's tags ([#87](https://github.com/Locko2901/scrobble-sync/issues/87)) ([b240b5a](https://github.com/Locko2901/scrobble-sync/commit/b240b5a9e675f36958cf1a48fd4904c7047efa05))
* the playlist dialog stacks on phones, the local history import works, and steadier frontend tests ([#85](https://github.com/Locko2901/scrobble-sync/issues/85)) ([ea1a0ce](https://github.com/Locko2901/scrobble-sync/commit/ea1a0ce30572e36920ac243cfd3507d22d13e1b2))
* **ui:** one helper per display rule, the Enter and History bugs, and the texts that never reached the catalog ([#96](https://github.com/Locko2901/scrobble-sync/issues/96)) ([44841ce](https://github.com/Locko2901/scrobble-sync/commit/44841ce24f9f999edd6bc85531bf68e0826835d8))


### Refactor

* CSS and template components once: tag pill, banners, stat cards, tooltip, track label; the CSS bugs ([#101](https://github.com/Locko2901/scrobble-sync/issues/101)) ([4941221](https://github.com/Locko2901/scrobble-sync/commit/4941221985d102f976e0caae95543d86be2946bc))
* fold duplicated UI code: escaping, the form grid, the docs tables and more ([#84](https://github.com/Locko2901/scrobble-sync/issues/84)) ([12dfb63](https://github.com/Locko2901/scrobble-sync/commit/12dfb63b8cf5485546e2217cd298fb686bbc4ae6))
* fold the Python internals v3 duplicated (caches, stores, history, tags, Teleporter, routes) ([#95](https://github.com/Locko2901/scrobble-sync/issues/95)) ([b8a782f](https://github.com/Locko2901/scrobble-sync/commit/b8a782f4ed764097148a2710b20ff1ca7b013a39))
* one .env reader and writer, one settings registry, one start; TAG_SLEEP_BETWEEN removed ([#94](https://github.com/Locko2901/scrobble-sync/issues/94)) ([56eec64](https://github.com/Locko2901/scrobble-sync/commit/56eec648aaa5259f3eda0832d5a3b8957cf9ca14))
* one rule for the artist in front of a title, and one video title cleaning ([#83](https://github.com/Locko2901/scrobble-sync/issues/83)) ([2ccb248](https://github.com/Locko2901/scrobble-sync/commit/2ccb248ced7ba889dbbb742f5552f190b05c653c))
* one track id, one tag pill macro, one HTTP call under the source transports ([#86](https://github.com/Locko2901/scrobble-sync/issues/86)) ([2a7f73f](https://github.com/Locko2901/scrobble-sync/commit/2a7f73fbb1807e43f90154f563dc24dcc16470d1))
* **scrobbler:** the connect checks and answers once, German poll errors, the image proxy's FORCE_IPV4 and a capped history read that skips nothing ([#100](https://github.com/Locko2901/scrobble-sync/issues/100)) ([a6800fe](https://github.com/Locko2901/scrobble-sync/commit/a6800fecd58a22fd9fba8c76f8bb032126108e45))
* **sources:** one retry loop, one way to build the clients, FORCE_IPV4 for now playing ([#93](https://github.com/Locko2901/scrobble-sync/issues/93)) ([0e9793e](https://github.com/Locko2901/scrobble-sync/commit/0e9793e1a5e38de44775c52ce252da8e55a52ed9))
* the forms once: form row and source macros, one way to show fields, one row grid class ([#91](https://github.com/Locko2901/scrobble-sync/issues/91)) ([02c17d9](https://github.com/Locko2901/scrobble-sync/commit/02c17d9671b73154895bf77eff7439609b7d0778))
* **ui:** the page's requests, waits, dialogs and actions each written once, and the texts its scripts build in the catalog ([#102](https://github.com/Locko2901/scrobble-sync/issues/102)) ([0d9a15b](https://github.com/Locko2901/scrobble-sync/commit/0d9a15bede9f7629bf071538bc5d0ab7b05ad75f))


### Documentation

* a notice on Last.fm's API change and the move to ListenBrainz ([#69](https://github.com/Locko2901/scrobble-sync/issues/69)) ([05fa56a](https://github.com/Locko2901/scrobble-sync/commit/05fa56a96a9c37052764173547f8aab00c3117fc))
* **architecture:** the failure log writer is save_failure_log ([#99](https://github.com/Locko2901/scrobble-sync/issues/99)) ([a628f1e](https://github.com/Locko2901/scrobble-sync/commit/a628f1e3c6d7249929a5db48f3f7459266982600))
* the v3 docs, the migration guide and a complete German translation ([#73](https://github.com/Locko2901/scrobble-sync/issues/73)) ([27dde61](https://github.com/Locko2901/scrobble-sync/commit/27dde6123b875aa8fbae3d77815aa7d9f3a8dcc2))
* v3 is usable in the v3 branch, before its move to main ([#97](https://github.com/Locko2901/scrobble-sync/issues/97)) ([ca1677c](https://github.com/Locko2901/scrobble-sync/commit/ca1677c0697546082af066733a360db017144069))


### CI/CD

* publish v3 to GHCR only, Docker Hub keeps 2.x ([#98](https://github.com/Locko2901/scrobble-sync/issues/98)) ([c1c8701](https://github.com/Locko2901/scrobble-sync/commit/c1c8701e4e208be734aa406a21a287a192850204))

## [2.8.3](https://github.com/Locko2901/lastfm-to-ytm/compare/v2.8.2...v2.8.3) (2026-11-23)


### Bug Fixes

* **web:** stop .env comments loading as values and blocking settings saves ([d89d116](https://github.com/Locko2901/lastfm-to-ytm/commit/d89d1162108668aebce004b7e0734ed7966d3f9e))


### Tests

* **frontend:** don't rely on focus in the invalid-settings-field test ([2eae44e](https://github.com/Locko2901/lastfm-to-ytm/commit/2eae44e2d40480c470577389ba5873149685dfad))

## [2.8.2](https://github.com/Locko2901/lastfm-to-ytm/compare/v2.8.1...v2.8.2) (2026-11-06)


### Build

* **deps-dev:** bump @biomejs/biome ([#48](https://github.com/Locko2901/lastfm-to-ytm/issues/48)) ([4df4845](https://github.com/Locko2901/lastfm-to-ytm/commit/4df4845971ea688a02a21bab9b96ed2a2fdd9ef8))
* **deps-dev:** bump the python-dev group across 1 directory with 9 updates ([#60](https://github.com/Locko2901/lastfm-to-ytm/issues/60)) ([bc5cb05](https://github.com/Locko2901/lastfm-to-ytm/commit/bc5cb051cb01bd3fd3dd1b605b94a2ff50205ade))
* **deps:** bump the python-prod group across 1 directory with 3 updates ([#51](https://github.com/Locko2901/lastfm-to-ytm/issues/51)) ([72af0ee](https://github.com/Locko2901/lastfm-to-ytm/commit/72af0ee96a0587de1ac53c643566286741c2e5c2))

## [2.8.1](https://github.com/Locko2901/lastfm-to-ytm/compare/v2.8.0...v2.8.1) (2026-10-13)


### Bug Fixes

* **docker:** Teleporter restore onto file mounts and the overwritten UTC zone ([fe53d13](https://github.com/Locko2901/lastfm-to-ytm/commit/fe53d139df6d9469c2f56e5686b0f8bb378ed6c7))


### Documentation

* add a compose template for Portainer and Unraid ([807aa43](https://github.com/Locko2901/lastfm-to-ytm/commit/807aa439d500d7794564e206ec820ee36e9fdd9a))
* describe runtime/ in the generated structure tree ([4acb6c2](https://github.com/Locko2901/lastfm-to-ytm/commit/4acb6c2485b9fe423d8c4b1a2976f75ace96b14a))
* regroup README highlights and sync them to the docs homepage ([35878c8](https://github.com/Locko2901/lastfm-to-ytm/commit/35878c845f50a88da13425c3bc3538a55f391c5a))


### Build

* **deps-dev:** bump brace-expansion from 5.0.7 to 5.0.12 ([#56](https://github.com/Locko2901/lastfm-to-ytm/issues/56)) ([daf4cac](https://github.com/Locko2901/lastfm-to-ytm/commit/daf4cac720e20e2485132b5daa13c78d18fa42d9))


### Miscellaneous

* let release-please bump package-lock.json ([0910371](https://github.com/Locko2901/lastfm-to-ytm/commit/091037170ad9a6a2d40a52e2d39e74b72007e96f))
* mark run-docker.sh and precommit.sh executable ([fb0b834](https://github.com/Locko2901/lastfm-to-ytm/commit/fb0b834cd2486578d5188ea9ff32db01eb1ec7ce))

## [2.8.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v2.7.0...v2.8.0) (2026-10-06)


### Features

* **lastfm:** signed client for web auth, track.scrobble and recent scrobbles ([062a4e0](https://github.com/Locko2901/lastfm-to-ytm/commit/062a4e0d72c7f5d5fe5a917d881a663ba6a67316))
* **scrobbler:** scrobble new plays from the YouTube Music history ([87bf5d0](https://github.com/Locko2901/lastfm-to-ytm/commit/87bf5d01d554c70e69fcb9265b6dbac9da149329))
* update checkbox inputs to use toggle-switch class for better styling ([f19fcd6](https://github.com/Locko2901/lastfm-to-ytm/commit/f19fcd6df1fc8ce964f7567306b77b51f593bfa9))
* user-defined playlist export formats with saved templates ([c7739af](https://github.com/Locko2901/lastfm-to-ytm/commit/c7739af8dcfa7b94338aeac1a70b47f80f891c0e))
* **web:** history scrobbler settings, Last.fm connect step and Scrobbler tab ([e578e4c](https://github.com/Locko2901/lastfm-to-ytm/commit/e578e4c650776aaf13c6c584d463f17ff27861b5))


### Bug Fixes

* **docker:** create lastfm home and bake .env.example into the image ([00a1966](https://github.com/Locko2901/lastfm-to-ytm/commit/00a196630ffeb7c87b821a90a33f48bae6f70e52))
* **search:** split artist credits on "x", "+" and "vs" only between names ([8b854c2](https://github.com/Locko2901/lastfm-to-ytm/commit/8b854c254f58b31f7c123741c122de39385521e1))
* **web:** colour the history badges and read missing switches as their defaults ([a0f278a](https://github.com/Locko2901/lastfm-to-ytm/commit/a0f278a771fd0b3720cc58db8a11985afca43d17))


### Refactor

* **db:** share the SQLite connection plumbing of the stores ([92c201f](https://github.com/Locko2901/lastfm-to-ytm/commit/92c201f3192b5a27901d02aa20c89ddebe79dc50))
* **web:** share fetchJson, pagination, tab visibility and the warning box ([d9e287e](https://github.com/Locko2901/lastfm-to-ytm/commit/d9e287eddd6d1ea15c10946317351771d398a907))
* **ytm:** share the sync's retry and the auth test's signed-out check ([0fd1874](https://github.com/Locko2901/lastfm-to-ytm/commit/0fd18745f84716024903f34c3e816994721d2e5a))


### Documentation

* document the history scrobbler ([7a4ab65](https://github.com/Locko2901/lastfm-to-ytm/commit/7a4ab65576c1f63e98cf6f944c313cbe84947a6b))
* update CONTRIBUTING.md ([27b10c2](https://github.com/Locko2901/lastfm-to-ytm/commit/27b10c2bfac5d39878593df45a0fe9e292c18af0))


### Tests

* let the network guard allow local Unix sockets ([c252e0f](https://github.com/Locko2901/lastfm-to-ytm/commit/c252e0f954a973a9bf84fb9aa6a65ea7be603954))


### Internationalization

* extract the history scrobbler strings ([f7e3eac](https://github.com/Locko2901/lastfm-to-ytm/commit/f7e3eac4cf00d239f2b6ebb43cf6ad5b40785ce6))

## [2.7.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v2.6.0...v2.7.0) (2026-08-13)


### Features

* add Apprise notifications with multi-target dashboard management ([23431a1](https://github.com/Locko2901/lastfm-to-ytm/commit/23431a1828ba41aa4b06c3a5ae3387c34c0b8d07))


### Build

* **deps-dev:** bump @biomejs/biome ([#40](https://github.com/Locko2901/lastfm-to-ytm/issues/40)) ([604bbf7](https://github.com/Locko2901/lastfm-to-ytm/commit/604bbf72e40b63cfb2acfc9d85ca2fa25a09ef92))
* **deps-dev:** bump the python-dev group across 1 directory with 6 updates ([#45](https://github.com/Locko2901/lastfm-to-ytm/issues/45)) ([f2fa6ac](https://github.com/Locko2901/lastfm-to-ytm/commit/f2fa6acc6ff3ade0032bce867af28d901529cb4e))


### CI/CD

* **deps:** bump the github-actions group across 1 directory with 2 updates ([#41](https://github.com/Locko2901/lastfm-to-ytm/issues/41)) ([dddc486](https://github.com/Locko2901/lastfm-to-ytm/commit/dddc48665a0f073dca779c687f70f34227151336))

## [2.6.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v2.5.1...v2.6.0) (2026-07-21)


### Features

* add /api/healthz and /api/readyz probes ([29cd7ac](https://github.com/Locko2901/lastfm-to-ytm/commit/29cd7ac5ad3ae94b2ef35dc884f392e3b8947f80))
* add template/filter custom playlists ([89c151b](https://github.com/Locko2901/lastfm-to-ytm/commit/89c151b7f4f8612f38537c80a9ec1120999daee3))


### Documentation

* add storage layers comparison to architecture ([b6c4d57](https://github.com/Locko2901/lastfm-to-ytm/commit/b6c4d578840a1c58330723547c77c1afeb132a75))

## [2.5.1](https://github.com/Locko2901/lastfm-to-ytm/compare/v2.5.0...v2.5.1) (2026-07-14)


### Bug Fixes

* track freshly-created playlists by canonical ID ([70d7d24](https://github.com/Locko2901/lastfm-to-ytm/commit/70d7d24bc2c527a499cade7325a30b4e92908faa))


### Build

* **deps-dev:** bump @biomejs/biome in the npm-dev group ([#37](https://github.com/Locko2901/lastfm-to-ytm/issues/37)) ([705a05a](https://github.com/Locko2901/lastfm-to-ytm/commit/705a05a4f038afd5b5274fd25399e4413d61e568))
* **deps-dev:** bump the python-dev group with 3 updates ([#38](https://github.com/Locko2901/lastfm-to-ytm/issues/38)) ([2ade4c6](https://github.com/Locko2901/lastfm-to-ytm/commit/2ade4c634941db26ffa4c1fa3d1e90370195cb18))

## [2.5.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v2.4.0...v2.5.0) (2026-07-09)


### Features

* add near-misses view to history dashboard ([9bb4f6a](https://github.com/Locko2901/lastfm-to-ytm/commit/9bb4f6a92023f6d48276445a3fba46d2d870ab09))
* add play-count normalization, velocity/session weighting and unified TIMEZONE ([72dde30](https://github.com/Locko2901/lastfm-to-ytm/commit/72dde300e18607757c2a4ccb6e0d84b1d962d416))
* discovery playlists and playlist export ([5cd88b6](https://github.com/Locko2901/lastfm-to-ytm/commit/5cd88b61fabec1f8e1f36c6b71e4f2a81fe1dac0))
* **web:** add dry-run sync preview ([19efb67](https://github.com/Locko2901/lastfm-to-ytm/commit/19efb67bfd3149aa89a60e12a28948405a8b4302))
* **web:** detect incomplete .env and import missing keys from example ([a3e64b8](https://github.com/Locko2901/lastfm-to-ytm/commit/a3e64b890c9a530d5170272cf82b8ff6e081153e))
* **web:** redesign settings & custom playlist modals with row layout and conditional fields ([73b7bff](https://github.com/Locko2901/lastfm-to-ytm/commit/73b7bff85404b48ed76e6dfe10c33a917eedc4d4))


### Bug Fixes

* rename playlists in place instead of creating duplicates ([b77e3bc](https://github.com/Locko2901/lastfm-to-ytm/commit/b77e3bcdfdc501bc6ce68b36e873f3aefd53cfca))


### Documentation

* add Spotify as an alternate playlist target in README roadmap ([1105354](https://github.com/Locko2901/lastfm-to-ytm/commit/110535415446362b51d2acf55923879f50d3646d))
* document play-count normalization strategies and role-based playlist rename ([73fd1da](https://github.com/Locko2901/lastfm-to-ytm/commit/73fd1da0e575480c33a35d8db6090dfbd2ab59cb))
* fix inaccuracies and improve clarity across docs ([49964b3](https://github.com/Locko2901/lastfm-to-ytm/commit/49964b325330e808668fd4cc5cd792439fda0a59))
* refresh dashboard screenshots for latest features ([dbcea62](https://github.com/Locko2901/lastfm-to-ytm/commit/dbcea6271a277a7c5933cc55d25ed32b1bb46760))


### Tests

* inline unnecessary lambda to satisfy ruff PLW0108 ([4a7ed6c](https://github.com/Locko2901/lastfm-to-ytm/commit/4a7ed6c10c17f44b49b01c7ef784ccabb2b9d1c9))


### Build

* **deps-dev:** bump the npm-dev group with 2 updates ([#35](https://github.com/Locko2901/lastfm-to-ytm/issues/35)) ([5685a3d](https://github.com/Locko2901/lastfm-to-ytm/commit/5685a3de4fa96a65256c74d5a7a8adb0091f9bf4))
* **deps-dev:** bump the python-dev group with 6 updates ([#36](https://github.com/Locko2901/lastfm-to-ytm/issues/36)) ([a90e39d](https://github.com/Locko2901/lastfm-to-ytm/commit/a90e39dca5768df6455ec7787f7ca2d6b0369ff5))

## [2.4.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v2.3.0...v2.4.0) (2026-07-01)


### Features

* add local Last.fm history database for lifetime-play playlists ([4c382c0](https://github.com/Locko2901/lastfm-to-ytm/commit/4c382c0c92151eadba5cd54fae97809a09fc58ca))
* add per-playlist visibility override for custom playlists ([b3a41af](https://github.com/Locko2901/lastfm-to-ytm/commit/b3a41af789fc701b06110f6ea4b653e536b1c459))
* add playlist score graph and surface track scores ([7f54f43](https://github.com/Locko2901/lastfm-to-ytm/commit/7f54f437059a82efae1bee08694ece9e9f60a520))
* rename cache/ to runtime/ with backwards-compatible auto-migration ([1975531](https://github.com/Locko2901/lastfm-to-ytm/commit/19755311652439e45a2f01aac7d9e32379bafe43))
* sync individual or a subset of custom playlists ([d10fbb3](https://github.com/Locko2901/lastfm-to-ytm/commit/d10fbb3e9b6168e915141ba5424cd584483ebdca))


### Bug Fixes

* **web:** stop exposing raw exception strings in playlist API responses ([69e1aba](https://github.com/Locko2901/lastfm-to-ytm/commit/69e1aba9ad90d446346e7a4f334f25bc3708531d))


### Documentation

* auto-sync Docker Hub README from README.md ([e306469](https://github.com/Locko2901/lastfm-to-ytm/commit/e3064697e0c03161a46708f0142d747ae3df3f32))
* clarify "Seen" vs "Played" metrics in history database documentation ([6a7dff8](https://github.com/Locko2901/lastfm-to-ytm/commit/6a7dff8e287931bf8f09ba9d517690cc270c0649))


### Tests

* replace unnecessary lambdas in web route tests to satisfy ruff PLW0108 ([a150a10](https://github.com/Locko2901/lastfm-to-ytm/commit/a150a10cfba62b6786564f13b92003b69331af4a))


### Build

* **deps:** bump flask to 3.1.3 and cryptography to 49.0.0 ([8869584](https://github.com/Locko2901/lastfm-to-ytm/commit/8869584d367a3f96dc42aba2bea538be4dda951a))
* **deps:** pin dev/web/docs extras to exact versions ([ec86638](https://github.com/Locko2901/lastfm-to-ytm/commit/ec866380f381bde3fbf3b2f3a074432449d2d1f9))

## [2.3.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v2.2.0...v2.3.0) (2026-06-29)


### Features

* add artist-based custom playlists ([e2df316](https://github.com/Locko2901/lastfm-to-ytm/commit/e2df31658922b39248859a5a184bc35f3a836ec0))
* add per-playlist artist blacklist to custom playlist previews ([4f094da](https://github.com/Locko2901/lastfm-to-ytm/commit/4f094dad44063cc4b36a3f92256d7999b6bc7e9b))
* add Playlists tab to discover, track, and delete autogenerated playlists ([996647b](https://github.com/Locko2901/lastfm-to-ytm/commit/996647b04f3218004ffe27f98128da03c0be6317))


### Bug Fixes

* add title to icon.svg for biome 2.5.0 a11y rule ([d167dfa](https://github.com/Locko2901/lastfm-to-ytm/commit/d167dfaed6390b38a3329f897ac52f8c07fd3248))
* keep weekly playlist IDs in cache, only store songs for current week ([35e833e](https://github.com/Locko2901/lastfm-to-ytm/commit/35e833e14e868bd9e119c54df94854af506598ca))


### Documentation

* refresh contributing intro and align custom playlist terminology ([b21c3f9](https://github.com/Locko2901/lastfm-to-ytm/commit/b21c3f9178f073952b1907e00e6d0684a133a843))


### Build

* **deps-dev:** bump @biomejs/biome ([#30](https://github.com/Locko2901/lastfm-to-ytm/issues/30)) ([a4fe377](https://github.com/Locko2901/lastfm-to-ytm/commit/a4fe377a28c1cf41d3f16c2d3007d522dd49f557))


### CI/CD

* **deps:** bump actions/checkout from 6 to 7 in the github-actions group ([#31](https://github.com/Locko2901/lastfm-to-ytm/issues/31)) ([7ded6d9](https://github.com/Locko2901/lastfm-to-ytm/commit/7ded6d97555b10ad910feb680ebe6087c1d942ef))
* update dependency installation to include web support ([13a0bdf](https://github.com/Locko2901/lastfm-to-ytm/commit/13a0bdfe19c3c97ad78c148e764aae0427fb9203))

## [2.2.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v2.1.0...v2.2.0) (2026-06-11)


### Features

* **web:** add status filter to sync history panel ([bf8d78a](https://github.com/Locko2901/lastfm-to-ytm/commit/bf8d78a89f1b9be7603d99780000c8a0a759fcf2))


### Bug Fixes

* resolve CodeQL security alerts (SSRF, XSS, SQLi, info exposure) ([24cda45](https://github.com/Locko2901/lastfm-to-ytm/commit/24cda4575ccb5b3d87fe950128081b838b70ea14))
* **web:** harden image proxy SSRF and document webhook/SSRF policy ([8ec0ccf](https://github.com/Locko2901/lastfm-to-ytm/commit/8ec0ccfe359e6cd0160879ac8809b9f8c7a0f659))


### Documentation

* reword Replay Mix intro across README and docs ([b2cf0e6](https://github.com/Locko2901/lastfm-to-ytm/commit/b2cf0e6607edb314662972f19525418302c02919))


### Tests

* add web backend tests, enable web type-checking + coverage ([f788aa1](https://github.com/Locko2901/lastfm-to-ytm/commit/f788aa177bc083e54ddf6ba34215763df159de63))
* cover webhook SSRF guard and allow_private setting ([faf77e4](https://github.com/Locko2901/lastfm-to-ytm/commit/faf77e443b26036bc090507a792fd60bd6b3b6f5))


### CI/CD

* sync Docker Hub description from dev publish job ([05953fc](https://github.com/Locko2901/lastfm-to-ytm/commit/05953fc2254bd0d04707b0c9e3773e1c209ad36b))


### Miscellaneous

* enable strict mypy type checking ([1ae406d](https://github.com/Locko2901/lastfm-to-ytm/commit/1ae406d614c6ceba6a48198baa1f9a066f2ff8f7))
* update dev dependencies installation to include web support ([ce7992e](https://github.com/Locko2901/lastfm-to-ytm/commit/ce7992e07b58864790e0778b8e645e00afcf0edc))

## [2.1.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v2.0.0...v2.1.0) (2026-06-09)


### Features

* add GitHub social preview card generator ([4f5bd7e](https://github.com/Locko2901/lastfm-to-ytm/commit/4f5bd7ea1f525d16fabb1f8b4352cc4165f0b631))


### Bug Fixes

* **web:** use optional chaining in notifications applyEvent ([2ef1ec5](https://github.com/Locko2901/lastfm-to-ytm/commit/2ef1ec5156dc0471c5d62fd7becc650627e40cbe))
* **web:** use optional chaining in tooltip event handlers ([dab4900](https://github.com/Locko2901/lastfm-to-ytm/commit/dab4900920f3822f9d1f8485826f4ba365718c54))


### Refactor

* extract sync helpers and add PLAYLIST_PRIVACY config ([c8f744a](https://github.com/Locko2901/lastfm-to-ytm/commit/c8f744af29d03abde1b3eb8b6eaeaa551da31506))
* **search:** extract magic numbers into named constants ([60e9b2d](https://github.com/Locko2901/lastfm-to-ytm/commit/60e9b2d2a1fc654aaf497d3e73939ada67645ff7))


### Documentation

* add security policy ([534f271](https://github.com/Locko2901/lastfm-to-ytm/commit/534f2713fcdd0d19d0dd9edeb6ce9148e8b9105b))
* update link to Data & Security Model in security policy ([6974903](https://github.com/Locko2901/lastfm-to-ytm/commit/697490376f9b4430dc6bb94d23a79441ef51765e))


### Tests

* add unit and frontend e2e test suite ([7def5f8](https://github.com/Locko2901/lastfm-to-ytm/commit/7def5f8873bb3e58b947be479aaab2b31b67aa69))


### Build

* **deps-dev:** bump @biomejs/biome ([#20](https://github.com/Locko2901/lastfm-to-ytm/issues/20)) ([cc3122f](https://github.com/Locko2901/lastfm-to-ytm/commit/cc3122fc6529ddfcc0addd555d31b23d46d1955a))
* **deps-dev:** bump js-cookie from 3.0.5 to 3.0.8 ([207cf8b](https://github.com/Locko2901/lastfm-to-ytm/commit/207cf8b797bb55c0d28b88c42afdf2120f9e5d39))
* **deps-dev:** bump js-cookie from 3.0.5 to 3.0.8 ([8c1661f](https://github.com/Locko2901/lastfm-to-ytm/commit/8c1661fcf923cc8038bb24bf3b57ccd745f1878a))
* **deps:** bump python from 3.11-slim to 3.14-slim in /devops ([#21](https://github.com/Locko2901/lastfm-to-ytm/issues/21)) ([989fa6d](https://github.com/Locko2901/lastfm-to-ytm/commit/989fa6d7feebcfd7bffe161d9cab89cb072cd852))
* **deps:** bump the python-prod group with 3 updates ([#22](https://github.com/Locko2901/lastfm-to-ytm/issues/22)) ([9b1ea18](https://github.com/Locko2901/lastfm-to-ytm/commit/9b1ea18f41651a0b70f79d92efa9d3b727c89cd6))


### CI/CD

* **deps:** bump the github-actions group with 13 updates ([b1f5fbc](https://github.com/Locko2901/lastfm-to-ytm/commit/b1f5fbce62b687b3618e094a82f611e6ac0f2482))
* **deps:** bump the github-actions group with 13 updates ([af73fa9](https://github.com/Locko2901/lastfm-to-ytm/commit/af73fa9f2d56dcbd297a7f137f2e6a8f2e562fe1))


### Miscellaneous

* add community health files and ignore-rule negations ([5e43991](https://github.com/Locko2901/lastfm-to-ytm/commit/5e43991e4c89a7a540c3cac9b8188f7472a46d6c))
* remove support documentation and security vulnerability reporting link ([0834a1c](https://github.com/Locko2901/lastfm-to-ytm/commit/0834a1ccaf6fb8c736fb1756ff8d2c4e176b5595))

## [2.0.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v1.7.0...v2.0.0) (2026-06-08)


### ⚠ BREAKING CHANGES

* drop private backward-compat aliases from src.main facade

### Features

* let users choose image registry (GHCR or Docker Hub) for --pull ([7f6167f](https://github.com/Locko2901/lastfm-to-ytm/commit/7f6167f2e1edb93677cd7d02fbe82e4dbbbc5f33))


### Bug Fixes

* **observability:** harden rate-limit / HTTP error detection ([2fad8a0](https://github.com/Locko2901/lastfm-to-ytm/commit/2fad8a0c3d9e9df897909d8933911923df6031d3))


### Refactor

* drop private backward-compat aliases from src.main facade ([e06157e](https://github.com/Locko2901/lastfm-to-ytm/commit/e06157ee2abd5b6fa768e64f098839ec826e3d79))
* hoist non-circular inline imports to module level ([265931d](https://github.com/Locko2901/lastfm-to-ytm/commit/265931dc577b2db7c89480a42cea59165946ac9f))
* replace magic numbers in recency weighting with named constants ([d99ae06](https://github.com/Locko2901/lastfm-to-ytm/commit/d99ae0661e792ad8a942bdf5129592b3d0ce94e5))
* **search:** make negative term sets disjoint ([70d72ee](https://github.com/Locko2901/lastfm-to-ytm/commit/70d72ee65e9ff67bf08ab7071496fbf0b0c09ab0))
* **web:** extract dashboard index data into DashboardContext builder ([d233637](https://github.com/Locko2901/lastfm-to-ytm/commit/d2336370b1ee37868ea2e3e9898c2ad0dc89297a))


### Documentation

* add uv install instructions to CLI manual install ([af69f57](https://github.com/Locko2901/lastfm-to-ytm/commit/af69f57bb1dc46653815dee12e69a7f598e46c31))
* auto-generate project structure tree from docstrings ([bd136ac](https://github.com/Locko2901/lastfm-to-ytm/commit/bd136ac3c84541209d259e71e9399b596c38ff33))
* document Docker Hub image mirror and required credentials ([b57cae3](https://github.com/Locko2901/lastfm-to-ytm/commit/b57cae3dabc54d35bedfca9d8cd4a146c1ce710f))
* document Docker Hub vs GHCR registry selection for --pull ([2b4bd30](https://github.com/Locko2901/lastfm-to-ytm/commit/2b4bd301d734c47ee3a1c982ad452dc8960efe05))
* rename security.md ([d4d1b06](https://github.com/Locko2901/lastfm-to-ytm/commit/d4d1b0602ee84ace8afa0b36b833e518a78a0f93))


### CI/CD

* mirror GHCR docker images to Docker Hub ([1942eb5](https://github.com/Locko2901/lastfm-to-ytm/commit/1942eb5f9f043cf817ab96fdd30df114d71003f0))
* mirror trimmed README to Docker Hub on release ([8f4f35f](https://github.com/Locko2901/lastfm-to-ytm/commit/8f4f35fcd7148daaeaaf341a7f0fa797bc6bafb6))


### Miscellaneous

* **i18n:** refresh DE/EN translation catalogs ([83d1398](https://github.com/Locko2901/lastfm-to-ytm/commit/83d13986e4eb6053c67ca331e3abee902eb5c0cc))

## [1.7.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v1.6.0...v1.7.0) (2026-06-01)


### Features

* **history:** add retention, vacuum, and JSON export/import ([f3e7a89](https://github.com/Locko2901/lastfm-to-ytm/commit/f3e7a899123f19e61c38b9ea2503847279c56c96))


### Bug Fixes

* deduplicate concurrent history rows, notifications, and run-log entries ([be603d3](https://github.com/Locko2901/lastfm-to-ytm/commit/be603d383ab6a054a9c67b12903b4bf300e4a7cd))
* **playlist:** preserve track order in weekly playlist sync ([62102d2](https://github.com/Locko2901/lastfm-to-ytm/commit/62102d2e33fa2d3bc72126f31247fedcf95f661a))


### Refactor

* extract workflows and observability from main.py ([8849bee](https://github.com/Locko2901/lastfm-to-ytm/commit/8849bee273b62a80ac00aef4ce17f3a2dd2f5216))


### Documentation

* add data & security model reference page ([50413b6](https://github.com/Locko2901/lastfm-to-ytm/commit/50413b67427642681323b89fcd89f8b8c4d8627e))
* fix stale notifications store path in docstring ([c787127](https://github.com/Locko2901/lastfm-to-ytm/commit/c7871273a36efdcf9a6596de0587bb3f3bab0d16))
* use absolute GitHub URLs for source-file links in security.md ([5c47302](https://github.com/Locko2901/lastfm-to-ytm/commit/5c47302a00e3c1fe3a5ede681f9118cae29bd209))


### Build

* track package.json version in release-please ([c5971db](https://github.com/Locko2901/lastfm-to-ytm/commit/c5971dbfedabe278b74fc3ffe92a6fdbda50cf64))


### Miscellaneous

* **i18n:** refresh DE/EN translation catalogs ([9b20c11](https://github.com/Locko2901/lastfm-to-ytm/commit/9b20c119b26f88c31a0add1aca319a933429bb96))
* **i18n:** refresh POT-Creation-Date timestamp ([8b20b87](https://github.com/Locko2901/lastfm-to-ytm/commit/8b20b878a98a686fb2aa2df4998400b02c54ef44))
* ignore .bak backup files ([1d9cf88](https://github.com/Locko2901/lastfm-to-ytm/commit/1d9cf88d878f5b51c52fac1d67bda944940a2120))
* ignore all config/*.json except .example files ([db26265](https://github.com/Locko2901/lastfm-to-ytm/commit/db26265c6e00880381ab042d2abb118bfc8c991c))

## [1.6.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v1.5.0...v1.6.0) (2026-05-29)


### Features

* **update:** detect local (unpushed) commits as build_type=local ([d9bbfad](https://github.com/Locko2901/lastfm-to-ytm/commit/d9bbfadc7ad6118342b2e2682249112065e3468e))
* **web:** live dashboard via SSE event bus and persistent notifications ([3c01a56](https://github.com/Locko2901/lastfm-to-ytm/commit/3c01a56eb04d37b33968ef645693ce70d74f02d2))


### Bug Fixes

* **update:** force build_type=local for unpushed SHAs regardless of declared channel ([60cdf3d](https://github.com/Locko2901/lastfm-to-ytm/commit/60cdf3d0ea42aa98ae7ce99b2cbb56b18b60b4f6))
* **web:** normalize checkbox and empty values when diffing settings ([45a0a03](https://github.com/Locko2901/lastfm-to-ytm/commit/45a0a0365c46f0592784d4d808de7f33eb69ea39))
* **web:** refresh .env on settings save and gate /api/restart_server on reloader ([b702d64](https://github.com/Locko2901/lastfm-to-ytm/commit/b702d64a1df45097e59682ca0b3b041a7d0287c3))


### Documentation

* **ci:** link release notes 'updating' section to docker-reference ([bf8a3ea](https://github.com/Locko2901/lastfm-to-ytm/commit/bf8a3ead4143b066172e9737a8c6c01fdf48ab56))
* update readme and index ([0c455cf](https://github.com/Locko2901/lastfm-to-ytm/commit/0c455cf8786c9437f52b7f7feec7fc2a5d85568c))


### Miscellaneous

* **i18n:** refresh DE/EN translation catalogs ([ed12d86](https://github.com/Locko2901/lastfm-to-ytm/commit/ed12d86abd8cffbb2c69f17a7a7b4f19aea5c518))

## [1.5.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v1.4.0...v1.5.0) (2026-05-28)


### Features

* add commits_url to update status; change recency half-life default to 48h ([9cb7045](https://github.com/Locko2901/lastfm-to-ytm/commit/9cb70458744c491575095990275f53ea69e3c551))
* add screenshot automation pipeline ([9abc396](https://github.com/Locko2901/lastfm-to-ytm/commit/9abc396bb012ec2891d3ff9a8e0fb6176b2a40b0))


### Bug Fixes

* **web:** invalidate update-check cache when build SHA changes ([5352527](https://github.com/Locko2901/lastfm-to-ytm/commit/535252725aeca5152b889e2b1926a7002693259b))
* **web:** show latest default branch commit instead of release tag in dev update pill ([ec2b371](https://github.com/Locko2901/lastfm-to-ytm/commit/ec2b37156ff5376f3f261c6bdf6ec09c5b9df11f))


### Documentation

* fix symlink ([d1d75e1](https://github.com/Locko2901/lastfm-to-ytm/commit/d1d75e1eb1e6b4f5b9c60b02953c288113cdb0da))
* full documentation overhaul ([00107d3](https://github.com/Locko2901/lastfm-to-ytm/commit/00107d38141edaf0079f4d6447672c060821e3f7))
* update screenshots ([fddd791](https://github.com/Locko2901/lastfm-to-ytm/commit/fddd7911984d98f991fe6f8d50666361937854f7))


### Styling

* make linters happy ([1b29fcb](https://github.com/Locko2901/lastfm-to-ytm/commit/1b29fcbe0a96ad70aef519f29c988b75724c74f6))
* make linters happy ([8c48edc](https://github.com/Locko2901/lastfm-to-ytm/commit/8c48edc2bc42d047f97c0e4aaf00b0d15476cbe0))

## [1.4.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v1.3.1...v1.4.0) (2026-05-27)


### Features

* **theme:** add per-base custom color scheme with server persistence ([f8d0291](https://github.com/Locko2901/lastfm-to-ytm/commit/f8d02914b9416bd3d3567ea393b479886bdd1d50))
* **update:** detect channel via .channel file and detached-HEAD git probe ([54f1b47](https://github.com/Locko2901/lastfm-to-ytm/commit/54f1b478a795da541fe1c2d4ad1aaca080e32224))


### Bug Fixes

* **install:** map YTMT_REF=main to --pull=dev so installer respects dev channel ([f4ddc24](https://github.com/Locko2901/lastfm-to-ytm/commit/f4ddc24c4008eb3bccde3e3311157a254ae75958))
* **web:** align settings checkbox label and restore muted hint color ([4ac7894](https://github.com/Locko2901/lastfm-to-ytm/commit/4ac78945cc17ef8efbeec07753f7ae772ec3ed55))


### Documentation

* fix punctuation in releases documentation ([4151b69](https://github.com/Locko2901/lastfm-to-ytm/commit/4151b69132d76038b15c89c41c34c734242cb1a6))
* rewrite channel detection and upgrade docs ([a732ffd](https://github.com/Locko2901/lastfm-to-ytm/commit/a732ffd7811af37ba2553e03669bd050f114c8ad))


### Styling

* make linters happy ([456abe4](https://github.com/Locko2901/lastfm-to-ytm/commit/456abe4d1c3d34cbf6366b59942b4ab0f819137e))

## [1.3.1](https://github.com/Locko2901/lastfm-to-ytm/compare/v1.3.0...v1.3.1) (2026-05-27)


### Bug Fixes

* **ci:** publish stable image tags after release-please ([99df709](https://github.com/Locko2901/lastfm-to-ytm/commit/99df709c0c678f0ce3193e47cde167f24fedbfa4))

## [1.3.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v1.2.0...v1.3.0) (2026-05-27)


### Features

* **ci:** publish multi-arch Docker images to GHCR ([b71430c](https://github.com/Locko2901/lastfm-to-ytm/commit/b71430cb0a29b1d948af987e2bf4594b79f54f2e))
* **docker:** add one-line install script for prebuilt image ([87b14e7](https://github.com/Locko2901/lastfm-to-ytm/commit/87b14e7ff643c1755ad86f90cf63e93a890e12f5))


### Bug Fixes

* **docker:** pre-create bind-mount targets and chown browser.json ([c2c38ce](https://github.com/Locko2901/lastfm-to-ytm/commit/c2c38cefff755d9576ac7bda9e35cdd109e03d47))


### Miscellaneous

* **i18n:** refresh extracted message references ([e2881c0](https://github.com/Locko2901/lastfm-to-ytm/commit/e2881c0fc8964306a273dcd678fb75b5750b6701))

## [1.2.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v1.1.3...v1.2.0) (2026-05-27)


### Features

* add RECENCY_MIN_PLAYS gate for recency-weighted playlists ([a239d68](https://github.com/Locko2901/lastfm-to-ytm/commit/a239d6863c0b8eb619d1074fafb16c84005028b3))


### Bug Fixes

* anchor trend chart success bars to baseline ([320a071](https://github.com/Locko2901/lastfm-to-ytm/commit/320a0710fc72ce2cc92a6319a241a3aa01d8ee0d))
* update last sync timestamp on no-op sync runs ([a0d6706](https://github.com/Locko2901/lastfm-to-ytm/commit/a0d67069ca9f581a9dd8eed99b35bb168ceece07))


### Styling

* format SVG elements for consistency in settings modal ([9b54eb1](https://github.com/Locko2901/lastfm-to-ytm/commit/9b54eb12f3087600c9e7932ae0c6e226b7851738))


### Internationalization

* add german ([a20f7cf](https://github.com/Locko2901/lastfm-to-ytm/commit/a20f7cff5929825a16472e61b2ad5edcbecd3ee2))

## [1.1.3](https://github.com/Locko2901/lastfm-to-ytm/compare/v1.1.2...v1.1.3) (2026-05-11)


### Refactor

* remove outdated update pill component ([c24931d](https://github.com/Locko2901/lastfm-to-ytm/commit/c24931ddfbd4d6155904b773efb7dbb00a6e332d))


### Documentation

* add roadmap ([32d949a](https://github.com/Locko2901/lastfm-to-ytm/commit/32d949a71a7198ead23430138f25bcb88e1a919f))
* update outdated ([5f150ac](https://github.com/Locko2901/lastfm-to-ytm/commit/5f150ac23e61de041e1f326a012fc31e4599b174))


### CI/CD

* merge lint and release-please into single ci workflow ([400353c](https://github.com/Locko2901/lastfm-to-ytm/commit/400353cad17455cdb176821729d53eef756aaec4))
* remove leftover release-please workflow file ([6bf75f5](https://github.com/Locko2901/lastfm-to-ytm/commit/6bf75f541d0f13cf91ec3b38829fe80395e08eb6))

## [1.1.2](https://github.com/Locko2901/lastfm-to-ytm/compare/v1.1.1...v1.1.2) (2026-04-30)


### CI/CD

* set GH_REPO so release notes patch step works without checkout ([b9865fb](https://github.com/Locko2901/lastfm-to-ytm/commit/b9865fbf747efa05a4ba2891e921632ab30f9f1e))

## [1.1.1](https://github.com/Locko2901/lastfm-to-ytm/compare/v1.1.0...v1.1.1) (2026-04-30)


### CI/CD

* **release-please:** append update guide link to GitHub release body ([e495624](https://github.com/Locko2901/lastfm-to-ytm/commit/e495624c681429a03902ee4668b5671d77c36ee7))

## [1.1.0](https://github.com/Locko2901/lastfm-to-ytm/compare/v1.0.1...v1.1.0) (2026-04-30)


### Features

* **web:** replace commits-behind pill with version pill tied to releases ([ad4a8b2](https://github.com/Locko2901/lastfm-to-ytm/commit/ad4a8b2b2baf446a43bd9f0297f18987916fc3b1))


### Documentation

* add CONTRIBUTING and release-please documentation ([adbb4fe](https://github.com/Locko2901/lastfm-to-ytm/commit/adbb4fe13fa8a0d4fff976579dd0308ab50a152b))
* clarify that all conventional commits trigger releases ([a35f093](https://github.com/Locko2901/lastfm-to-ytm/commit/a35f093d36cf67f6bd75abbf67137bb02c0fef34))


### Styling

* tweak CONTRIBUTING intro ([bddb2a5](https://github.com/Locko2901/lastfm-to-ytm/commit/bddb2a521c4748952d928d478fa42d2346a74651))


### Miscellaneous

* I hate em dashes ([9c1ea18](https://github.com/Locko2901/lastfm-to-ytm/commit/9c1ea18028265371b36293ee8b5591e35c48e4c6))

## [1.0.1](https://github.com/Locko2901/lastfm-to-ytm/compare/v1.0.0...v1.0.1) (2026-04-30)


### Bug Fixes

* verify release-please pipeline ([3b9df66](https://github.com/Locko2901/lastfm-to-ytm/commit/3b9df66ad5944cf73e400b860e8c8283525b2a60))


### Miscellaneous

* align pyproject version with v1.0.0 tag ([cd0ba93](https://github.com/Locko2901/lastfm-to-ytm/commit/cd0ba9379ec991ed53043018fe7fd299abcde0d0))

## [1.0.0] - 2026-04-30

### Bug Fixes

- **web**: Hide update pill when not behind & link to hosted docs
- Fix graphs and add more tips + a toggle to disable them
- Fix delegation, custompl panel, and translation updates
- Fix ignored cache dir
- Fix docs
- Fix tablist
- Fix search bar
- Fix linting
- Fixes; features; formatting;
- Improve auth process readiness check and handle completion state
- Reset browser.json instead of unlinking it on start
- Fix first time setup
- Fix scheduler
- Fix csp; fix scheduler; fix project scripts
- Fix _strip_inline_comment
- Fix handling of inline comments in .env
- Set USE_ANON_SEARCH=true by default
- Fix

### Documentation

- **dashboard**: Note pybabel compile step for non-Docker installs
- Migrate README to MkDocs Material documentation site
- Fix typographical errors in README for consistency
- Correct typographical error in project title
- Update README to include known issues and improve clarity in playlist logic

### Features

- **update-pill**: Enhance update pill styling and functionality
- **web**: Reattach to running sync stream on page load
- **web**: Show "N commits behind main" pill in dashboard
- **web**: Add configurable date format (DMY/MDY/auto)
- **web**: Add cache management modal
- Overhaul web dashboard with new panels and PWA support
- Add run history tracking and webhook notifications
- Enhance core sync with privacy levels and playlist descriptions
- Feature/qol fix formatting
- Feature/qol add teleporter and some qol; fix some styling
- Feature/tag-playlists make linters happy
- Feature/tag-playlists make linters happy
- Feature/tag-playlists differentiate between track and artist tags
- Feature/tag-playlists
- Add web dashboard, Docker setup, CI linting, and core fixes
- Log final playlist order after backfills in run function
- **search**: Enhance YouTube Music search with concurrency and logging

### Internationalization

- Refresh message catalog

### Miscellaneous

- Update translations and README
- Update project config and tooling
- Add ruff and enforce linting rules

### Other

- Update docs
- Add missing
- Remove backslash escapes from LaTeX math formula
- Add MathJax support for rendering mathematical expressions
- Add error handling for invalid video IDs during playlist sync
- Commit missing file
- Update docs for tag plylists
- Add docs for tag playlists
- Move i18n logic
- Improve docs
- Update docs
- Always check linting
- Formatting
- Make linters happy
- Add i18n
- Header
- Refactor track action buttons and search functionality across panels

- Introduced a new macro for track actions to reduce code duplication in _panel_cache.html, _panel_notfound.html, and _panel_playlist.html.
- Replaced inline search input implementations with a reusable search_bar macro.
- Updated the auth.js module to streamline authentication status checks and banner management.
- Enhanced modal functionality in modals.js to utilize new utility functions for button loading and form submissions.
- Consolidated banner management functions in utils.js for better reusability.
- Improved settings management in settings.js by removing redundant code and utilizing new utility functions.
- Updated sync.js to utilize new banner management functions for data update notifications.
- Enhance caching and logging: add pruning of old weekly playlists, improve search cache entry handling, and implement run/failure logging
- Improve error handling in cache operations and enhance data class representation
- Enhance .env.example documentation and fix a bug with the playlist song order
- Edit readme
- Remove unnecessary comments
- Add readme
- Add .env.example
- Cleanup
- Create LICENSE
- Improve search
- Unify plylist logic
- Remove comment spam + slightly improved logic
- Better search and qol
- Pre

### Refactor

- Complete project overhaul
- Enhance fetch_recent function to support timestamp filtering and improve scrobble retrieval logic

### Styling

- **playlist**: Update button for removing cached tracks with icon
- **update-pill**: Format HTML for better readability
