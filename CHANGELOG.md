# Changelog

## 0.4.0 — 2026-12-22

- New service `update_mood_entity_selection`: updates an input_select
  entity's options to all moods in the seeds database.

## 0.3.1 — 2026-12-21

- Fix setup failure on reload/restart: register the panel static path
  only once (aiohttp rejects duplicate GET routes).

## 0.3.0 — 2026-12-21

- `create_playlist` now takes seeds only from the internal database:
  `seeds` and `seeds_file` options removed. `mood`, `playlist_name`,
  `number_of_seeds`, `songs_after_seeds` and `privacy` are mandatory;
  `dry_run` optional. Unknown mood or too few songs for the requested
  seeds returns a clear error.
- Integration option to show/hide Playlist Seeds in the sidebar
  (Settings → Devices & services → integration → Configure).

## 0.2.0 — 2026-12-21

- Internal seeds database in HA storage with Playlist Seeds sidebar panel
  and Lovelace card: create/delete moods, add/remove songs, upload a
  Seeds.json file to import (duplicates skipped and reported).
- `create_playlist` with only `mood` now picks seeds from the database.

## 0.1.0 — 2026-12-21

- First release. OAuth2 config flow via Home Assistant Application
  Credentials (Web application Google client).
- Service `youtube_playlist_seeds.create_playlist`: three seeds directly,
  or `seeds_file` + `mood` to pick three at random; creates or replaces
  the named YouTube Music playlist via the official YouTube Data API v3
  and returns the result as service response data.
- Verified end to end in Home Assistant 2026.12.2 (dry runs with explicit
  seeds and with seeds_file + mood).
