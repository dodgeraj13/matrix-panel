// The no-sign-in page: draw and share. It can look and add, never delete.
import { api, attempt } from "./api.js";
import { createPad } from "./pad.js";
import { el, empty, thumbnail } from "./ui.js";

const $ = (id) => document.getElementById(id);
async function share() {
  await api("/guest/gallery", { method: "POST", bytes: pad.bytes() });
  await load();
  return "Shared";
}
const pad = createPad($("pad"), () => {}, { send: { label: "Share to the public gallery", run: share } });

async function load() {
  const { items } = await api("/guest/gallery");
  const cards = await Promise.all(items.slice(0, 40).map(async (item) =>
    el("figure", {}, thumbnail(await api("/guest/gallery/" + item.id)), el("small", {}, item.by || ""))));
  $("gallery").replaceChildren(...cards);
  if (!cards.length) $("gallery").replaceChildren(empty("Nothing yet. Be the first."));
}

$("share").addEventListener("click", () => attempt(async () => {
  $("share").textContent = await share();
  setTimeout(() => { $("share").textContent = "Share to the public gallery"; }, 2500);
}));
attempt(load);
