import asyncio, json, sys, tempfile, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "custom_components"))
# api.py uses relative import; load it as package module
import importlib.util
spec = importlib.util.spec_from_file_location(
    "youtube_playlist_seeds.api",
    os.path.join(os.path.dirname(__file__), "..", "custom_components", "youtube_playlist_seeds", "api.py"),
    submodule_search_locations=[])
# simpler: create stub package
import types
pkg = types.ModuleType("youtube_playlist_seeds"); pkg.__path__ = []
const = types.ModuleType("youtube_playlist_seeds.const")
const.API_BASE = "https://www.googleapis.com/youtube/v3"
sys.modules["youtube_playlist_seeds"] = pkg
sys.modules["youtube_playlist_seeds.const"] = const
api = importlib.util.module_from_spec(spec); sys.modules[spec.name] = api; spec.loader.exec_module(api)

def test_pick_seeds():
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump([{"mood": "Dinner Time", "tracks": [
            {"title": f"T{i}", "artist": "A"} for i in range(10)]}], f); p = f.name
    seeds = api.pick_seeds(p, "Dinner Time")
    assert len(seeds) == 3 and len({s["title"] for s in seeds}) == 3
    try:
        api.pick_seeds(p, "Nope"); assert False
    except ValueError: pass

class FakeResp:
    def __init__(self, status, payload): self.status, self._p = status, payload
    async def json(self): return self._p
    async def text(self): return str(self._p)

class FakeSession:
    def __init__(self): self.calls = []; self.items = [{"id": "old1"}]
    async def async_request(self, method, url, params=None, json=None):
        self.calls.append((method, url, params))
        if url.endswith("/playlists") and method == "GET":
            return FakeResp(200, {"items": [{"id": "PLx", "snippet": {"title": "Laughing Goat"}}]})
        if url.endswith("/playlistItems") and method == "GET":
            return FakeResp(200, {"items": list(self.items)})
        if method == "DELETE": self.items = []; return FakeResp(204, {})
        if url.endswith("/playlistItems") and method == "POST":
            self.items.append({"id": f"new{len(self.items)}"}); return FakeResp(200, {})
        return FakeResp(200, {"id": "PLx"})

def test_create_or_replace():
    s = FakeSession(); yt = api.YouTubeAPI(s)
    tracks = [{"video_id": f"v{i}"} for i in range(13)]
    r = asyncio.run(yt.create_or_replace("Laughing Goat", "desc", tracks))
    assert r["action"] == "replaced" and r["removed_track_count"] == 1
    assert r["verified_track_count"] == 13 and r["quota_units"] > 0
