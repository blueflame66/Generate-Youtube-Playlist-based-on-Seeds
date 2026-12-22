// Playlist Seeds maintenance panel + Lovelace card.
// Panel: sidebar "Playlist Seeds". Card: type: custom:youtube-playlist-seeds-card
class YoutubePlaylistSeedsPanel extends HTMLElement {
  set hass(hass) { this._hass = hass; if (!this._loaded) { this._loaded = true; this._render(); this._load(); } }
  async _call(service, data) {
    const r = await this._hass.callService("youtube_playlist_seeds", service, data, undefined, true, true);
    return r.response;
  }
  async _load() {
    try { const r = await this._call("get_seeds", {}); this._moods = r.moods || []; }
    catch (e) { this._moods = []; this._msg("Could not load seeds: " + e.message); }
    this._draw();
  }
  _msg(text) { const el = this.querySelector("#msg"); if (el) el.textContent = text; }
  _render() {
    this.innerHTML = `
    <style>
      .wrap{max-width:900px;margin:0 auto;padding:16px;font-family:var(--paper-font-body1_-_font-family,Roboto,sans-serif);color:var(--primary-text-color)}
      h1{font-size:22px} .card{background:var(--card-background-color,#fff);border-radius:12px;padding:16px;margin:12px 0;box-shadow:var(--ha-card-box-shadow,0 2px 6px rgba(0,0,0,.15))}
      input{padding:8px;margin:4px;border:1px solid var(--divider-color,#ccc);border-radius:8px;background:var(--card-background-color,#fff);color:var(--primary-text-color)}
      button{padding:8px 14px;margin:4px;border:0;border-radius:8px;background:var(--primary-color,#03a9f4);color:#fff;cursor:pointer}
      button.danger{background:var(--error-color,#db4437)} button.small{padding:2px 8px;font-size:12px}
      .song{display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid var(--divider-color,#eee)}
      #msg{white-space:pre-wrap;margin:12px 0;font-weight:500}
    </style>
    <div class="wrap">
      <h1>Playlist Seeds</h1>
      <div class="card">
        <h3>New mood</h3>
        <input id="new-mood" placeholder="Mood name">
        <button id="create-mood">Create mood</button>
      </div>
      <div class="card">
        <h3>Import seeds file</h3>
        <p>Upload a Seeds.json file ([{"mood": "...", "tracks": [{"title": "...", "artist": "..."}]}]).
        New moods are created, songs are added, duplicates are skipped and reported.</p>
        <input type="file" id="import-file" accept=".json,application/json">
        <button id="import-btn">Import</button>
      </div>
      <div id="msg"></div>
      <div id="moods"></div>
    </div>`;
    this.querySelector("#create-mood").onclick = async () => {
      const mood = this.querySelector("#new-mood").value.trim(); if (!mood) return;
      const r = await this._call("create_mood", {mood});
      this._msg(r.created ? `Mood "${mood}" created.` : `Mood "${mood}" already exists.`);
      this._load();
    };
    this.querySelector("#import-btn").onclick = async () => {
      const f = this.querySelector("#import-file").files[0];
      if (!f) { this._msg("Choose a file first."); return; }
      let data; try { data = JSON.parse(await f.text()); }
      catch (e) { this._msg("That file is not valid JSON."); return; }
      const r = await this._call("import_seeds", {data});
      let text = `Import done: ${r.added_count} songs added` +
        (r.moods_created.length ? `, moods created: ${r.moods_created.join(", ")}` : "") +
        `, ${r.skipped_count} duplicates skipped.`;
      if (r.skipped.length) text += "\nSkipped:\n" + r.skipped.map(s => `• ${s.title} — ${s.artist} (${s.mood})`).join("\n");
      this._msg(text); this._load();
    };
  }
  _draw() {
    const box = this.querySelector("#moods"); if (!box) return;
    box.innerHTML = "";
    for (const entry of (this._moods || [])) {
      const card = document.createElement("div"); card.className = "card";
      card.innerHTML = `<h3></h3><div class="songs"></div>
        <input class="t" placeholder="Song title"><input class="a" placeholder="Artist">
        <button class="add">Add song</button>
        <button class="danger del">Delete mood</button>`;
      card.querySelector("h3").textContent = `${entry.mood} (${entry.tracks.length})`;
      const songs = card.querySelector(".songs");
      for (const s of entry.tracks) {
        const row = document.createElement("div"); row.className = "song";
        const label = document.createElement("span"); label.textContent = `${s.title} — ${s.artist}`;
        const btn = document.createElement("button"); btn.className = "small danger"; btn.textContent = "Remove";
        btn.onclick = async () => { await this._call("remove_song", {mood: entry.mood, title: s.title, artist: s.artist}); this._load(); };
        row.append(label, btn); songs.append(row);
      }
      card.querySelector(".add").onclick = async () => {
        const title = card.querySelector(".t").value.trim();
        const artist = card.querySelector(".a").value.trim();
        if (!title || !artist) { this._msg("Title and artist are both needed."); return; }
        const r = await this._call("add_song", {mood: entry.mood, title, artist});
        this._msg(r.result === "added" ? `Added "${title}" to ${entry.mood}.`
                                       : `"${title}" already exists in ${entry.mood} — skipped.`);
        this._load();
      };
      card.querySelector(".del").onclick = async () => {
        if (!confirm(`Delete mood "${entry.mood}" and its ${entry.tracks.length} songs?`)) return;
        await this._call("delete_mood", {mood: entry.mood}); this._load();
      };
      box.append(card);
    }
    if (!(this._moods || []).length)
      box.innerHTML = `<div class="card">No moods yet — create one above, or import your Seeds.json file.</div>`;
  }
}
customElements.define("youtube-playlist-seeds-panel", YoutubePlaylistSeedsPanel);
class YoutubePlaylistSeedsCard extends YoutubePlaylistSeedsPanel { setConfig() {} getCardSize() { return 6; } }
customElements.define("youtube-playlist-seeds-card", YoutubePlaylistSeedsCard);
window.customCards = window.customCards || [];
window.customCards.push({type: "youtube-playlist-seeds-card", name: "Playlist Seeds",
  description: "Maintain moods and seed songs for YouTube playlist generation."});
