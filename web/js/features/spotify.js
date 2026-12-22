import { api, attempt } from "../api.js";
import { button, el, set } from "../ui.js";

export default {
  id: "spotify", label: "Live Music", screen: "spotify",

  create(root, app) {
    const save = (change) => app.send("/spotify", change);
    const track = el("p", { class: "muted" });
    const link = button("Connect Spotify", () => attempt(async () => {
      location.href = (await api("/spotify/login", { method: "POST" })).url;
    }), { class: "primary" });
    const unlink = button("Disconnect Spotify", () => app.send("/spotify/unlink"), { class: "link" });
    const delay = el("input", { type: "number", min: 0, max: 3600, inputMode: "numeric",
                                onchange: () => save({ idle_delay: Number(delay.value) }) });
    const show = el("select", { onchange: () => save({ idle_show: show.value }) },
      ...[["weather", "Weather"], ["clock", "Clock"], ["art", "The last album"],
          ["custom", "Custom music"], ["off", "Nothing"]].map(([value, name]) => el("option", { value }, name)));
    const dim = el("input", { type: "range", min: 0, max: 100,
                              onchange: () => save({ idle_brightness: Number(dim.value) }) });
    root.append(track, link, unlink,
                el("label", {}, "When paused, after ", delay, " seconds show ", show),
                el("label", {}, "Idle brightness", dim));

    return {
      update(data) {
        const music = data.music;
        link.hidden = data.linked;
        unlink.hidden = !data.linked;
        link.disabled = !data.ready;
        track.textContent = !data.linked
          ? (data.ready ? "Not connected." : "The server is missing its Spotify app keys.")
          : music.title ? (music.playing ? "Playing: " : "Paused: ") + music.title + " · " + music.artist
          : "Nothing playing.";
        set(delay, data.idle_delay);
        set(show, data.idle_show);
        set(dim, data.idle_brightness);
      },
    };
  },
};
