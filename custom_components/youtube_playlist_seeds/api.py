"""Track generation (unauthenticated YouTube Music search/radio) and
playlist writing through the official YouTube Data API v3."""
from __future__ import annotations
import json, random, re, unicodedata
from datetime import date
from pathlib import Path
from .const import API_BASE

def normalize(text):
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def artist_names(item):
    return [a.get("name", "") for a in item.get("artists") or []]


def match_score(seed, candidate):
    """Rank a YTM search result against a seed {title, artist}."""
    seed_title, cand_title = normalize(seed["title"]), normalize(candidate.get("title"))
    seed_artist = normalize(seed["artist"])
    cand_artists = [normalize(a) for a in artist_names(candidate)]
    score = 0
    if cand_title == seed_title:
        score += 50
    elif seed_title and (seed_title in cand_title or cand_title in seed_title):
        score += 30
    for cand_artist in cand_artists:
        if cand_artist and cand_artist == seed_artist:
            score += 40
        elif cand_artist and (cand_artist in seed_artist or seed_artist in cand_artist):
            score += 25
    # Avoid live/remix/karaoke variants unless the seed asks for them.
    for word in ("live", "remix", "karaoke", "cover", "tribute"):
        if word in cand_title.split() and word not in seed_title.split():
            score -= 15
    return score


def resolve_seed(yt, seed):
    results = yt.search(
        f"{seed['title']} {seed['artist']}", filter="songs", limit=10
    )
    candidates = [r for r in results if r.get("videoId")]
    if not candidates:
        raise ValueError(f"No YouTube Music match for {seed['title']} — {seed['artist']}")
    best = max(candidates, key=lambda r: match_score(seed, r))
    return {
        "title": best.get("title"),
        "artist": ", ".join(artist_names(best)),
        "video_id": best["videoId"],
        "seed_title": seed["title"],
        "seed_artist": seed["artist"],
    }


def similar_tracks(yt, seed_tracks, wanted=25):
    """Interleave YTM radio tracks round-robin across the seeds, deduped."""
    radios = []
    for seed in seed_tracks:
        watch = yt.get_watch_playlist(videoId=seed["video_id"], radio=True, limit=max(50, wanted + 10))
        radios.append(watch.get("tracks") or [])
    seen = {s["video_id"] for s in seed_tracks}
    picked = []
    index = 0
    while len(picked) < wanted:
        progressed = False
        for radio in radios:
            if index < len(radio):
                progressed = True
                track = radio[index]
                video_id = track.get("videoId")
                if video_id and video_id not in seen:
                    seen.add(video_id)
                    picked.append(
                        {
                            "title": track.get("title"),
                            "artist": ", ".join(artist_names(track)),
                            "video_id": video_id,
                        }
                    )
                    if len(picked) >= wanted:
                        break
        if not progressed:
            break
        index += 1
    if len(picked) < wanted:
        raise ValueError(
            f"YouTube Music radio returned only {len(picked)} similar tracks"
        )
    return picked




def pick_seeds(seeds_file: str, mood: str) -> list[dict]:
    data = json.loads(Path(seeds_file).read_text(encoding="utf-8"))
    for entry in data:
        if entry.get("mood") == mood:
            tracks = entry.get("tracks") or []
            if len(tracks) < 3:
                raise ValueError(f"Mood {mood!r} has fewer than 3 tracks")
            return random.sample(tracks, 3)
    raise ValueError(f"Mood {mood!r} not found in {seeds_file}")

def generate_tracks(seeds: list[dict], similar_count: int) -> tuple[list[dict], list[dict]]:
    """Blocking; run in executor."""
    from ytmusicapi import YTMusic
    yt = YTMusic()
    seed_tracks = [resolve_seed(yt, s) for s in seeds]
    return seed_tracks, similar_tracks(yt, seed_tracks, wanted=similar_count)

class YouTubeAPI:
    def __init__(self, session):
        self.session = session
        self.quota_units = 0
    async def call(self, method, path, params=None, body=None, quota=1):
        self.quota_units += quota
        resp = await self.session.async_request(
            method, f"{API_BASE}/{path}", params=params, json=body)
        if resp.status >= 400:
            text = await resp.text()
            raise RuntimeError(f"YouTube Data API {method} {path} HTTP {resp.status}: {text[:500]}")
        if resp.status == 204:
            return {}
        return await resp.json()
    async def find_playlist(self, name):
        page = None
        while True:
            params = {"part": "snippet", "mine": "true", "maxResults": 50}
            if page: params["pageToken"] = page
            resp = await self.call("GET", "playlists", params)
            for item in resp.get("items") or []:
                if (item.get("snippet", {}).get("title") or "").strip().lower() == name.strip().lower():
                    return item["id"]
            page = resp.get("nextPageToken")
            if not page: return None
    async def list_items(self, playlist_id):
        items, page = [], None
        while True:
            params = {"part": "snippet", "playlistId": playlist_id, "maxResults": 50}
            if page: params["pageToken"] = page
            resp = await self.call("GET", "playlistItems", params)
            items += resp.get("items") or []
            page = resp.get("nextPageToken")
            if not page: return items
    async def create_or_replace(self, name, description, tracks, privacy="private"):
        existing = await self.find_playlist(name)
        removed = 0
        if existing:
            playlist_id = existing
            old = await self.list_items(playlist_id)
            for item in old:
                await self.call("DELETE", "playlistItems", {"id": item["id"]}, quota=50)
            removed = len(old)
            await self.call("PUT", "playlists", {"part": "snippet,status"}, {
                "id": playlist_id,
                "snippet": {"title": name, "description": description},
                "status": {"privacyStatus": privacy}}, quota=50)
            action = "replaced"
        else:
            resp = await self.call("POST", "playlists", {"part": "snippet,status"}, {
                "snippet": {"title": name, "description": description},
                "status": {"privacyStatus": privacy}}, quota=50)
            playlist_id, action = resp["id"], "created"
        for i, t in enumerate(tracks):
            await self.call("POST", "playlistItems", {"part": "snippet"}, {
                "snippet": {"playlistId": playlist_id, "position": i,
                            "resourceId": {"kind": "youtube#video", "videoId": t["video_id"]}}}, quota=50)
        landed = await self.list_items(playlist_id)
        return {"playlist_id": playlist_id, "action": action,
                "removed_track_count": removed,
                "verified_track_count": len(landed),
                "quota_units": self.quota_units,
                "url": f"https://music.youtube.com/playlist?list={playlist_id}"}
