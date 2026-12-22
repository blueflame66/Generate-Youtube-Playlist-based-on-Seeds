"""Internal seeds database: moods -> songs, persisted with HA storage."""
from __future__ import annotations
import re, unicodedata
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from .const import DOMAIN

STORAGE_VERSION = 1

def _key(title: str, artist: str) -> tuple[str, str]:
    def norm(s):
        s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
        return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    return norm(title), norm(artist)

class SeedsStore:
    """{"moods": {"Dinner Time": [{"title": ..., "artist": ...}]}}"""
    def __init__(self, hass: HomeAssistant):
        self._store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.seeds")
        self.data: dict = {"moods": {}}
    async def async_load(self):
        loaded = await self._store.async_load()
        if loaded and isinstance(loaded.get("moods"), dict):
            self.data = loaded
        return self
    async def _save(self):
        await self._store.async_save(self.data)
    def moods(self) -> list[str]:
        return sorted(self.data["moods"])
    def songs(self, mood: str) -> list[dict]:
        return list(self.data["moods"].get(mood, []))
    def as_list(self) -> list[dict]:
        return [{"mood": m, "tracks": self.songs(m)} for m in self.moods()]
    async def create_mood(self, mood: str) -> bool:
        if mood in self.data["moods"]:
            return False
        self.data["moods"][mood] = []
        await self._save(); return True
    async def delete_mood(self, mood: str) -> bool:
        if mood not in self.data["moods"]:
            return False
        del self.data["moods"][mood]
        await self._save(); return True
    async def add_song(self, mood: str, title: str, artist: str) -> str:
        """Returns 'added' or 'skipped' (duplicate). Creates mood if needed."""
        songs = self.data["moods"].setdefault(mood, [])
        if any(_key(s["title"], s["artist"]) == _key(title, artist) for s in songs):
            return "skipped"
        songs.append({"title": title, "artist": artist})
        await self._save(); return "added"
    async def remove_song(self, mood: str, title: str, artist: str) -> bool:
        songs = self.data["moods"].get(mood, [])
        kept = [s for s in songs if _key(s["title"], s["artist"]) != _key(title, artist)]
        if len(kept) == len(songs):
            return False
        self.data["moods"][mood] = kept
        await self._save(); return True
    async def import_data(self, entries: list[dict]) -> dict:
        """Merge [{mood, tracks:[{title,artist}]}]; skip duplicates."""
        added, skipped, moods_created = [], [], []
        for entry in entries or []:
            mood = (entry.get("mood") or "").strip()
            if not mood:
                continue
            if mood not in self.data["moods"]:
                self.data["moods"][mood] = []
                moods_created.append(mood)
            songs = self.data["moods"][mood]
            seen = {_key(s["title"], s["artist"]) for s in songs}
            for t in entry.get("tracks") or []:
                title, artist = (t.get("title") or "").strip(), (t.get("artist") or "").strip()
                if not title or not artist:
                    continue
                if _key(title, artist) in seen:
                    skipped.append({"mood": mood, "title": title, "artist": artist})
                else:
                    songs.append({"title": title, "artist": artist})
                    seen.add(_key(title, artist))
                    added.append({"mood": mood, "title": title, "artist": artist})
        await self._save()
        return {"added_count": len(added), "skipped_count": len(skipped),
                "moods_created": moods_created, "added": added, "skipped": skipped}
