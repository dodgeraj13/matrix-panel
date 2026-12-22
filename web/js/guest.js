// The no-sign-in page: draw and share. It can look and add, never delete.
import { api, attempt } from "./api.js";
import { createPad } from "./pad.js";
import { el, empty, thumbnail } from "./ui.js";

const $ = (id) => document.getElementById(id);
const pad = createPad($("pad"), () => {});

async function load() {
  const { items } = await api("/guest/gallery");
  const cards = await Promise.all(items.slice(0, 40).map(async (item) =>
    el("figure", {}, thumbnail(await api("/guest/gallery/" + item.id)), el("small", {}, item.by || ""))));
  $("gallery").replaceChildren(...cards);
  if (!cards.length) $("gallery").replaceChildren(empty("Nothing yet. Be the first."));
}

$("share").addEventListener("click", () => attempt(async () => {
  await api("/guest/gallery", { method: "POST", bytes: pad.bytes() });
  $("share").textContent = "Shared";
  setTimeout(() => { $("share").textContent = "Share to the public gallery"; }, 2500);
  await load();
}));
attempt(load);
