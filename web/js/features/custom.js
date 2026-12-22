import { api, attempt } from "../api.js";
import { button, el, redraw, set, thumbnail } from "../ui.js";

export default {
  id: "custom", label: "Custom Music", screen: "custom",

  create(root, app) {
    const query = el("input", { placeholder: "Album, song or artist", required: true });
    const results = el("div", { class: "list" });
    const rotation = el("div", { class: "list" });
    const interval = el("input", { type: "number", min: 5, max: 3600,
      onchange: () => app.send("/custom", { interval: Number(interval.value) }) });

    const add = (item, replace) => app.send("/custom/add",
      { image_url: item.image_url, title: item.title, artist: item.artist, replace });

    function list(items) {
      results.replaceChildren(...items.map((item) => el("div", { class: "item" },
        el("img", { src: item.thumb_url, alt: "" }),
        el("div", { class: "grow" }, item.title,
           el("small", {}, [item.kind, item.artist].filter(Boolean).join(" · "))),
        item.kind === "artist"
          ? button("Albums", () => attempt(async () => list((await api("/custom/artist/" + item.id)).results)))
          : el("div", { class: "row" }, button("Show", () => add(item, true)), button("Add", () => add(item, false))))));
      if (!items.length) results.textContent = "Nothing found.";
    }

    const search = el("form", { class: "row", onsubmit: (event) => {
      event.preventDefault();
      attempt(async () => list((await api("/custom/search?q=" + encodeURIComponent(query.value))).results));
    } }, query, el("button", {}, "Search"));

    root.append(search, results, el("h2", {}, "In rotation"), rotation,
                el("label", {}, "Seconds per picture ", interval));

    return {
      update(data) {
        set(interval, data.interval);
        redraw(rotation, data.items, async () => {
          const rows = await Promise.all(data.items.map(async (item) => el("div", { class: "item" },
            thumbnail(await api("/custom/art/" + item.id)),
            el("div", { class: "grow" }, item.title, el("small", {}, item.artist)),
            button("Remove", () => app.send("/custom/" + item.id, undefined, "DELETE")))));
          rotation.replaceChildren(...rows);
          if (!rows.length) rotation.textContent = "Nothing picked yet.";
        });
      },
    };
  },
};
