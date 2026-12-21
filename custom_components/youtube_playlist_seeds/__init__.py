"""Generate YouTube Playlist Based on Seeds.

Service: youtube_playlist_seeds.create_playlist
Provide either `seeds` (exactly 3 {title, artist}) or `seeds_file` + `mood`
(3 tracks are picked at random from that mood in the JSON file).
Creates or replaces the named playlist in YouTube Music (YouTube playlists
are the same thing) via the official YouTube Data API v3, and returns the
result as service response data. It does not play anything; send the
playlist to your speakers in the next step (e.g. a Sonos Favorite via
media_player.select_source).
"""
from __future__ import annotations
import logging
from datetime import date
import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_entry_oauth2_flow
import homeassistant.helpers.config_validation as cv
from .api import YouTubeAPI, generate_tracks, pick_seeds
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
SERVICE_CREATE = "create_playlist"
SEED_SCHEMA = vol.Schema({vol.Required("title"): cv.string, vol.Required("artist"): cv.string})
SERVICE_SCHEMA = vol.Schema({
    vol.Optional("seeds"): vol.All(cv.ensure_list, [SEED_SCHEMA]),
    vol.Optional("seeds_file"): cv.string,
    vol.Optional("mood"): cv.string,
    vol.Optional("playlist_name", default="Laughing Goat"): cv.string,
    vol.Optional("songs_after_seeds", default=25): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
    vol.Optional("dry_run", default=False): cv.boolean,
    vol.Optional("privacy", default="private"): vol.In(["private", "unlisted", "public"]),
})

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    implementation = await config_entry_oauth2_flow.async_get_config_entry_implementation(hass, entry)
    session = config_entry_oauth2_flow.OAuth2Session(hass, entry, implementation)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = session

    async def handle_create(call: ServiceCall) -> ServiceResponse:
        seeds = call.data.get("seeds")
        mood = call.data.get("mood", "")
        if not seeds:
            seeds_file = call.data.get("seeds_file")
            if not seeds_file or not mood:
                raise HomeAssistantError("Provide either seeds, or seeds_file and mood")
            try:
                seeds = await hass.async_add_executor_job(pick_seeds, seeds_file, mood)
            except (OSError, ValueError) as err:
                raise HomeAssistantError(str(err)) from err
        if len(seeds) != 3:
            raise HomeAssistantError("Exactly 3 seed tracks are required")
        similar_count = call.data["songs_after_seeds"]
        try:
            seed_tracks, similar = await hass.async_add_executor_job(
                generate_tracks, seeds, similar_count)
        except Exception as err:
            raise HomeAssistantError(f"Track generation failed: {err}") from err
        tracks = seed_tracks + similar
        result = {
            "playlist_name": call.data["playlist_name"], "mood": mood,
            "seeds": seed_tracks, "similar": similar,
            "track_count": len(tracks), "similar_count": len(similar),
            "dry_run": call.data["dry_run"], "action": "dry_run",
            "playlist_id": None, "url": None, "quota_units": 0,
        }
        if call.data["dry_run"]:
            return result
        description = (
            (f"{mood} mood, seeded with " if mood else "Seeded with ")
            + "; ".join(f"{s['title']} — {s['artist']}" for s in seed_tracks)
            + f". Created {date.today().isoformat()} by Home Assistant.")
        api = YouTubeAPI(session)
        try:
            written = await api.create_or_replace(
                call.data["playlist_name"], description, tracks, call.data["privacy"])
        except Exception as err:
            raise HomeAssistantError(str(err)) from err
        result.update(written)
        result["dry_run"] = False
        return result

    if not hass.services.has_service(DOMAIN, SERVICE_CREATE):
        hass.services.async_register(
            DOMAIN, SERVICE_CREATE, handle_create,
            schema=SERVICE_SCHEMA, supports_response=SupportsResponse.ONLY)
    return True

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    if not hass.data.get(DOMAIN):
        hass.services.async_remove(DOMAIN, SERVICE_CREATE)
    return True
