# Generate YouTube Playlist Based on Seeds

A Home Assistant custom integration (installable through HACS as a custom
repository) that creates or replaces a named **YouTube Music** playlist from
three seed songs plus similar tracks, so it can be played through a Sonos
Favorite.

Track generation uses unauthenticated YouTube Music search/radio
(`ytmusicapi`). Playlist writing uses the **official YouTube Data API v3**
with OAuth — YouTube Music playlists are YouTube playlists, so the result
appears in YouTube Music. No browser cookie, no daily re-auth.

## Install

1. HACS → ⋮ → Custom repositories → add this repository, type **Integration**.
2. Install "Generate YouTube Playlist Based on Seeds", restart Home Assistant.
3. Set up Google credentials (below), add them under
   **Settings → Devices & services → Application credentials**.
4. **Settings → Devices & services → Add integration** → this integration,
   and complete the Google consent.

## Google setup (one time)

1. [Google Cloud Console](https://console.cloud.google.com) → create a project.
2. **APIs & Services → Library** → enable **YouTube Data API v3**.
3. **Google Auth platform**: app name of your choice, Audience **External**,
   add scope `https://www.googleapis.com/auth/youtube`.
4. **Publish the app to Production** (Audience → Publish app). In Testing
   status Google expires refresh tokens after 7 days. Publishing may require
   a home page and privacy policy URL on a domain you own. The app stays
   unverified; you click through one warning during consent.
5. **Clients → Create client → Web application** (a Desktop client will not
   work — it has no redirect URI list), with both authorized redirect URIs:
   - `https://my.home-assistant.io/redirect/oauth`
   - `https://<your-external-ha-url>/auth/external/callback`

   Home Assistant sends the my.home-assistant.io URI by default. Adding both
   covers either path. Copy the client ID and secret immediately — Google
   does not show the secret again after the creation dialog closes.
6. Enter the client ID and secret in Home Assistant Application credentials.

## Usage

Service `youtube_playlist_seeds.create_playlist`, with response data.
Either pass three seeds directly:

```yaml
action: youtube_playlist_seeds.create_playlist
data:
  playlist_name: Laughing Goat
  songs_after_seeds: 20
  seeds:
    - {title: Blue in Green, artist: Miles Davis}
    - {title: Misty, artist: Erroll Garner}
    - {title: Body and Soul, artist: Coleman Hawkins}
response_variable: result
```

Or pick three random seeds from a mood in the internal seeds database
(just pass `mood`), or from a Seeds.json file with `seeds_file` + `mood`.

## Seeds database

Moods and seed songs live in Home Assistant storage. Maintain them in the
**Playlist Seeds** sidebar panel (admin only): create/delete moods, add or
remove songs, and upload a Seeds.json file to import — new moods are
created, songs are added, duplicates are skipped and reported on screen
and in a persistent notification. The same UI is available as a Lovelace
card (`type: custom:youtube-playlist-seeds-card`) after adding
`/youtube_playlist_seeds/seeds-panel.js` as a dashboard resource.

Services: `get_seeds`, `create_mood`, `delete_mood`, `add_song`,
`remove_song`, `import_seeds` (accepts `data` or a `file` path).

Then play it, e.g. through a Sonos Favorite:

```yaml
- action: media_player.select_source
  target: {entity_id: media_player.sonos_move}
  data: {source: Laughing Goat}
```

Fields: `playlist_name` (default Laughing Goat), `songs_after_seeds`
(default 25, 0–100), `dry_run` (default false), `privacy`
(private/unlisted/public, default private).

## Quota

YouTube Data API free tier: 10,000 units/day. Each track insert/delete is
50 units, so replacing a 28-track playlist costs roughly 2,850 units —
about three full runs a day. The service response reports `quota_units`.
A replace takes roughly a minute at 28 tracks (one API call per track).

## License

MIT

## Troubleshooting

- **`Error 400: redirect_uri_mismatch`** — Home Assistant is presenting a
  different OAuth client than the one whose redirect URIs you configured,
  most often an older Desktop client still stored in Application
  credentials. Delete that entry and add the Web application client's ID
  and secret. Visiting `https://my.home-assistant.io/redirect/oauth` bare
  in a browser always says "invalid parameters"; that is normal — it only
  works mid-flow with Google's code attached.
- **Refresh token expires after 7 days** — the OAuth app is still in
  Testing status. Publish it to Production (step 4 above).
