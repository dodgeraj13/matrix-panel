// My gallery and the public one.
import { api, attempt } from "../api.js";
import { button, el, empty, redraw, thumbnail } from "../ui.js";

export default {
  id: "gallery", label: "Gallery", screen: null, path: null,

  create(root, app) {
    let scope = "mine";
    const grid = el("div", { class: "gallery" });
    const pictures = new Map();      // id -> bytes, so each is fetched once
    const tabs = [["mine", "My gallery"], ["public", "Public"]].map(([value, label]) =>
      button(label, () => { scope = value; app.refresh(); }));

    async function bytes(id) {
      if (!pictures.has(id)) pictures.set(id, await api("/gallery/" + scope + "/" + id));
      return pictures.get(id);
    }

    async function card(item) {
      const picture = await bytes(item.id);
      const base = "/gallery/" + scope + "/" + item.id;
      return el("figure", {},
        thumbnail(picture),
        el("small", {}, (item.kind === "gif" ? "GIF " : "") + (item.by || "")),
        button("Show", () => app.send(base + "/show")),
        item.kind === "gif" ? null : button("Edit", () => app.open("draw", picture)),
        button("Delete", () => {
          if (scope === "public" && !confirm("Delete this for everyone?")) return;
          app.send(base, undefined, "DELETE");
        }));
    }

    root.append(el("div", { class: "row" }, ...tabs), grid);

    return {
      async update() {
        tabs[0].classList.toggle("on", scope === "mine");
        tabs[1].classList.toggle("on", scope === "public");
        const shown = scope;
        const { items } = await api("/gallery/" + shown);
        redraw(grid, [shown, items.map((i) => i.id)], () => attempt(async () => {
          const cards = await Promise.all(items.map(card));
          if (shown !== scope) return;
          grid.replaceChildren(...cards);
          if (!cards.length) grid.replaceChildren(empty("Empty. Save a drawing, picture or GIF to it."));
        }));
      },
    };
  },
};
