"""Generate YouTube Playlist Based on Seeds.

Service: youtube_playlist_seeds.create_playlist
Seeds are picked at random from the internal seeds database for the
given mood.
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
from .api import YouTubeAPI, generate_tracks
from .const import DOMAIN
from .seeds import SeedsStore
import json as _json
from pathlib import Path as _Path

_LOGGER = logging.getLogger(__name__)
SERVICE_CREATE = "create_playlist"
SERVICE_SCHEMA = vol.Schema({
    vol.Required("mood"): cv.string,
    vol.Required("playlist_name"): cv.string,
    vol.Required("number_of_seeds"): vol.All(vol.Coerce(int), vol.Range(min=1, max=20)),
    vol.Required("songs_after_seeds"): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
    vol.Required("privacy"): vol.In(["private", "unlisted", "public"]),
    vol.Optional("dry_run", default=False): cv.boolean,
})

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    implementation = await config_entry_oauth2_flow.async_get_config_entry_implementation(hass, entry)
    session = config_entry_oauth2_flow.OAuth2Session(hass, entry, implementation)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = session

    async def handle_create(call: ServiceCall) -> ServiceResponse:
        mood = call.data["mood"]
        store = hass.data[DOMAIN].get("store")
        if store is None or mood not in store.moods():
            available = ", ".join(store.moods()) if store and store.moods() else "none yet"
            raise HomeAssistantError(
                f"Mood {mood!r} is not in the seeds database. Available moods: {available}")
        songs = store.songs(mood)
        wanted = call.data["number_of_seeds"]
        if len(songs) < wanted:
            raise HomeAssistantError(
                f"Mood {mood!r} has {len(songs)} songs, fewer than the "
                f"{wanted} seeds requested. Add more songs or lower number_of_seeds.")
        import random as _random
        seeds = _random.sample(songs, wanted)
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

    store = hass.data[DOMAIN].get("store")
    if store is None:
        store = await SeedsStore(hass).async_load()
        hass.data[DOMAIN]["store"] = store
        _register_seed_services(hass, store)
    if entry.options.get("show_sidebar", True):
        await _register_panel(hass)
    entry.async_on_unload(entry.add_update_listener(_options_updated))
    return True

def _register_seed_services(hass, store):
    async def get_seeds(call):
        return {"moods": store.as_list()}
    async def create_mood(call):
        created = await store.create_mood(call.data["mood"])
        return {"mood": call.data["mood"], "created": created}
    async def delete_mood(call):
        deleted = await store.delete_mood(call.data["mood"])
        return {"mood": call.data["mood"], "deleted": deleted}
    async def add_song(call):
        result = await store.add_song(call.data["mood"], call.data["title"], call.data["artist"])
        return {"result": result, "mood": call.data["mood"],
                "title": call.data["title"], "artist": call.data["artist"]}
    async def remove_song(call):
        removed = await store.remove_song(call.data["mood"], call.data["title"], call.data["artist"])
        return {"removed": removed}
    async def import_seeds(call):
        entries = call.data.get("data")
        if entries is None:
            path = call.data.get("file")
            if not path:
                raise HomeAssistantError("Provide data or file")
            try:
                entries = await hass.async_add_executor_job(
                    lambda: _json.loads(_Path(path).read_text(encoding="utf-8")))
            except (OSError, ValueError) as err:
                raise HomeAssistantError(f"Cannot read seeds file: {err}") from err
        result = await store.import_data(entries)
        if result["skipped_count"]:
            await hass.services.async_call("persistent_notification", "create", {
                "title": "Seeds import",
                "message": (f"Added {result['added_count']} songs; skipped "
                            f"{result['skipped_count']} duplicates: " +
                            ", ".join(f"{s['title']} — {s['artist']} ({s['mood']})"
                                      for s in result["skipped"][:20]))})
        return result
    mood_schema = vol.Schema({vol.Required("mood"): cv.string})
    song_schema = vol.Schema({vol.Required("mood"): cv.string,
                              vol.Required("title"): cv.string,
                              vol.Required("artist"): cv.string})
    hass.services.async_register(DOMAIN, "get_seeds", get_seeds,
        supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "create_mood", create_mood,
        schema=mood_schema, supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "delete_mood", delete_mood,
        schema=mood_schema, supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "add_song", add_song,
        schema=song_schema, supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "remove_song", remove_song,
        schema=song_schema, supports_response=SupportsResponse.ONLY)
    async def update_mood_entity_selection(call):
        entity_id = call.data["entity_id"]
        if not entity_id.startswith("input_select."):
            raise HomeAssistantError(f"{entity_id} is not an input_select entity")
        moods = store.moods()
        await hass.services.async_call("input_select", "set_options",
                                       {"entity_id": entity_id, "options": moods},
                                       blocking=True)
        return {"entity_id": entity_id, "moods": moods, "count": len(moods)}
    hass.services.async_register(DOMAIN, "update_mood_entity_selection",
        update_mood_entity_selection,
        schema=vol.Schema({vol.Required("entity_id"): cv.entity_id}),
        supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "import_seeds", import_seeds,
        schema=vol.Schema({vol.Optional("data"): list, vol.Optional("file"): cv.string}),
        supports_response=SupportsResponse.ONLY)

async def _register_panel(hass):
    from homeassistant.components import frontend, panel_custom
    from homeassistant.components.http import StaticPathConfig
    import os
    if not hass.data[DOMAIN].get("static_registered"):
        panel_js = os.path.join(os.path.dirname(__file__), "seeds-panel.js")
        await hass.http.async_register_static_paths([
            StaticPathConfig("/youtube_playlist_seeds/seeds-panel.js", panel_js, False)])
        hass.data[DOMAIN]["static_registered"] = True
    await panel_custom.async_register_panel(
        hass, frontend_url_path="youtube-playlist-seeds",
        webcomponent_name="youtube-playlist-seeds-panel",
        sidebar_title="Playlist Seeds", sidebar_icon="mdi:music-box-multiple",
        module_url="/youtube_playlist_seeds/seeds-panel.js",
        embed_iframe=False, require_admin=True)

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    from homeassistant.components import frontend
    frontend.async_remove_panel(hass, "youtube-playlist-seeds")
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    if not hass.data.get(DOMAIN):
        hass.services.async_remove(DOMAIN, SERVICE_CREATE)
    return True


async def _options_updated(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)
