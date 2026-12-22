import { api, attempt } from "./api.js";

const $ = (id) => document.getElementById(id);

export function init(save) {
  $("link").addEventListener("click", () => attempt(async () => {
    const { url } = await api("/spotify/login", { method: "POST" });
    location.href = url;
  }));
  $("unlink").addEventListener("click", () => attempt(() => api("/spotify/unlink", { method: "POST" })));
  $("idle-delay").addEventListener("change", (e) => save({ idle_delay: Number(e.target.value) }));
  $("idle-show").addEventListener("change", (e) => save({ idle_show: e.target.value }));
  $("idle-brightness").addEventListener("change", (e) => save({ idle_brightness: Number(e.target.value) }));
}

export function update({ settings, music, spotify_ready }) {
  $("link").hidden = music.linked;
  $("unlink").hidden = !music.linked;
  $("link").disabled = !spotify_ready;
  if (!music.linked) {
    $("track").textContent = spotify_ready ? "Not connected." : "The server is missing its Spotify app keys.";
  } else if (music.title) {
    $("track").textContent = (music.playing ? "Playing: " : "Paused: ") + music.title + " · " + music.artist;
  } else {
    $("track").textContent = "Nothing playing.";
  }
  for (const [id, value] of [["idle-delay", settings.idle_delay], ["idle-show", settings.idle_show],
                             ["idle-brightness", settings.idle_brightness]]) {
    if (document.activeElement !== $(id)) $(id).value = value;
  }
}
