# Changelog

## 0.1.0 — 2026-12-21

- First release. OAuth2 config flow via Home Assistant Application
  Credentials (Web application Google client).
- Service `youtube_playlist_seeds.create_playlist`: three seeds directly,
  or `seeds_file` + `mood` to pick three at random; creates or replaces
  the named YouTube Music playlist via the official YouTube Data API v3
  and returns the result as service response data.
- Verified end to end in Home Assistant 2026.12.2 (dry runs with explicit
  seeds and with seeds_file + mood).
