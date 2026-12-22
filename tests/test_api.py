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
const.DOMAIN = "youtube_playlist_seeds"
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

def test_seeds_store():
    import types as _t
    # stub homeassistant modules used by seeds.py
    ha = _t.ModuleType("homeassistant"); ha.__path__ = []
    core = _t.ModuleType("homeassistant.core"); core.HomeAssistant = object
    helpers = _t.ModuleType("homeassistant.helpers"); helpers.__path__ = []
    storage = _t.ModuleType("homeassistant.helpers.storage")
    class Store:
        def __init__(self, hass, version, key): self.saved = None
        async def async_load(self): return self.saved
        async def async_save(self, data): self.saved = data
    storage.Store = Store
    sys.modules.update({"homeassistant": ha, "homeassistant.core": core,
                        "homeassistant.helpers": helpers,
                        "homeassistant.helpers.storage": storage})
    spec2 = importlib.util.spec_from_file_location(
        "youtube_playlist_seeds.seeds",
        os.path.join(os.path.dirname(__file__), "..", "custom_components",
                     "youtube_playlist_seeds", "seeds.py"))
    seeds = importlib.util.module_from_spec(spec2)
    sys.modules[spec2.name] = seeds; spec2.loader.exec_module(seeds)
    async def run():
        store = await seeds.SeedsStore(None).async_load()
        r = await store.import_data([
            {"mood": "Dinner Time", "tracks": [
                {"title": "Misty", "artist": "Erroll Garner"},
                {"title": "misty", "artist": "erroll garner"}]},
            {"mood": "New Mood", "tracks": [{"title": "X", "artist": "Y"}]}])
        assert r["added_count"] == 2 and r["skipped_count"] == 1
        assert r["moods_created"] == ["Dinner Time", "New Mood"]
        assert await store.add_song("Dinner Time", "Misty", "Erroll Garner") == "skipped"
        assert await store.add_song("Dinner Time", "Blue in Green", "Miles Davis") == "added"
        assert await store.remove_song("Dinner Time", "Blue in Green", "Miles Davis")
        assert store.moods() == ["Dinner Time", "New Mood"]
    asyncio.run(run())
