// Every panel and its state, adding Pis, outside service keys and the public
// gallery. Uses the admin key, which is separate from any panel's key.
import { api, key as panelKey, paint, showError } from "./api.js";
import { button, el, empty, redraw, thumbnail } from "./ui.js";

const $ = (id) => document.getElementById(id);
const FIELDS = [["spotify_id", "Spotify client ID"], ["spotify_secret", "Spotify client secret"],
                ["mapbox_token", "Mapbox token"], ["public_url", "Public address of this server"]];
const SHOWING = { off: "nothing (off)", message: "a message", spotify: "Spotify", custom: "custom music" };

let adminKey = "";
try { adminKey = localStorage.getItem("admin-key") || ""; } catch {}
let timer = null;
const cards = new Map();           // panel name -> its card and live parts
const pictures = new Map();        // public picture id -> bytes

const call = (path, options = {}) => api("/admin" + path, { ...options, auth: adminKey });

async function run(action) {
  try { showError(""); await action(); }
  catch (e) { if (e.status === 401 || e.status === 403) signOut(e.message); else showError(e.message); }
}

/** A read-only value with a button that copies it. */
function copyable(value) {
  const input = el("input", { readOnly: true, value, onfocus: () => input.select() });
  const copy = button("Copy", async () => {
    input.select();
    try { await navigator.clipboard.writeText(value); copy.textContent = "Copied"; }
    catch { copy.textContent = "Selected"; }      // plain http: copy it by hand
    setTimeout(() => { copy.textContent = "Copy"; }, 2000);
  });
  return el("div", { class: "copy" }, input, copy);
}

function ago(seconds) {
  if (seconds < 90) return Math.max(0, Math.round(seconds)) + " s";
  if (seconds < 5400) return Math.round(seconds / 60) + " min";
  if (seconds < 172800) return Math.round(seconds / 3600) + " h";
  return Math.round(seconds / 86400) + " days";
}

function panelCard(name, fixed) {
  const screen = thumbnail(null);
  const title = el("strong", {}, name);
  const state = el("small");
  const details = el("small");
  const extra = el("div", { class: "card-body", hidden: true });
  const showKey = button("Show key", () => run(async () => {
    if (!extra.hidden) { extra.hidden = true; showKey.textContent = "Show key"; return; }
    extra.replaceChildren(copyable((await call(`/panels/${name}/key`)).key));
    extra.hidden = false;
    showKey.textContent = "Hide key";
  }));
  const controls = button("Controls", () => run(async () => {
    panelKey.set((await call(`/panels/${name}/key`)).key);
    location.href = "./";
  }));
  const remove = fixed ? null : button("Remove", () => run(async () => {
    if (!confirm(`Remove "${name}"? Its key stops working and its saved settings, ` +
                 "gallery and Spotify link are deleted. This can't be undone.")) return;
    await call("/panels/" + name, { method: "DELETE" });
    await load();
  }));
  const root = el("div", { class: "panel" }, screen,
    el("div", { class: "grow" }, title, state, details,
       el("div", { class: "row" }, showKey, controls, remove), extra));
  return { root, screen, title, state, details };
}

async function updatePanels(overview) {
  const names = overview.panels.map((p) => p.name);
  for (const [name, card] of cards) if (!names.includes(name)) { card.root.remove(); cards.delete(name); }
  for (const panel of overview.panels) {
    if (!cards.has(panel.name)) {
      cards.set(panel.name, panelCard(panel.name, panel.fixed));
      $("panels").append(cards.get(panel.name).root);
    }
    const card = cards.get(panel.name), info = panel.info || {};
    card.root.dataset.online = panel.online;
    const seen = panel.last_seen ? `last seen ${ago(Date.now() / 1000 - panel.last_seen)} ago`
      : "not seen since the server started";
    card.state.textContent = panel.online
      ? `Online · showing ${SHOWING[panel.showing] || panel.showing} at ${panel.brightness}%`
      : "Offline · " + seen;
    card.details.textContent = [
      info.model, info.ip,
      info.temp !== undefined ? info.temp + "°C" : null,
      info.signal !== undefined ? `Wi-Fi ${info.signal} dBm` : null,
      info.uptime !== undefined ? "up " + ago(info.uptime) : null,
      info.version ? (info.version === overview.latest_version ? "up to date" : "update available") : null,
    ].filter(Boolean).join(" · ");
    const frame = panel.online ? await call(`/panels/${panel.name}/frame`) : null;
    paint(card.screen, frame || new Uint8Array(64 * 64 * 3));
  }
  if (!overview.panels.length && !$("panels").children.length) $("panels").append(empty("No panels yet."));
  else $("panels").querySelector(".empty")?.remove();
}

function updateKeys(keys) {
  $("redirect").value = keys.spotify_redirect;
  redraw($("keys"), keys, (form) => {
    const inputs = FIELDS.map(([field, label]) => {
      const info = keys[field];
      const address = field === "public_url";
      const hint = address ? "" : !info.set ? "not set"
        : `set${info.ends ? ", ends …" + info.ends : ""}${info.from_admin ? "" : " (server settings)"}`;
      const input = el("input", { name: field, autocomplete: "off", value: address ? info : "",
                                  type: address || field === "spotify_id" ? "text" : "password",
                                  placeholder: address ? "https://…" : "leave blank to keep" });
      if (address) input.dataset.was = info;
      return el("label", { class: "card-body" }, el("span", {}, label, " ", el("small", { class: "muted" }, hint)), input);
    });
    form.replaceChildren(...inputs, el("button", { class: "primary" }, "Save keys"));
  });
}

async function updateGallery() {
  const { items } = await call("/gallery");
  $("gallery-count").textContent = items.length ? `(${items.length})` : "";
  for (const item of items) {
    if (!pictures.has(item.id)) pictures.set(item.id, await call("/gallery/" + item.id));
  }
  redraw($("gallery"), items.map((i) => i.id), (grid) => {
    grid.replaceChildren(...items.map((item) => el("figure", {},
      thumbnail(pictures.get(item.id)),
      el("small", {}, item.by || ""),
      el("small", {}, item.at ? new Date(item.at * 1000).toLocaleDateString() : ""),
      button("Delete", () => run(async () => {
        if (!confirm("Delete this picture from the public gallery? This can't be undone.")) return;
        await call("/gallery/" + item.id, { method: "DELETE" });
        await updateGallery();
      })))));
    if (!items.length) grid.replaceChildren(empty("Nothing has been shared yet."));
  });
}

async function load() {
  const overview = await call("/overview");
  $("login").hidden = true;
  $("app").hidden = false;
  updateKeys(overview.keys);
  await updatePanels(overview);
  await updateGallery();
}

async function loop() {
  clearTimeout(timer);
  if (!document.hidden) await run(load);
  if (adminKey) timer = setTimeout(loop, 5000);
}

function signOut(message) {
  clearTimeout(timer);
  adminKey = "";
  try { localStorage.removeItem("admin-key"); } catch {}
  $("app").hidden = true;
  $("login").hidden = false;
  $("login-error").textContent = message || "";
}

$("login").addEventListener("submit", (event) => {
  event.preventDefault();
  adminKey = $("key").value.trim();
  $("key").value = "";
  try { localStorage.setItem("admin-key", adminKey); } catch {}
  loop();
});
$("sign-out").addEventListener("click", () => signOut());

$("add").addEventListener("submit", (event) => {
  event.preventDefault();
  run(async () => {
    const added = await call("/panels", { method: "POST",
      json: { name: $("add-name").value.trim(), key: $("add-key").value.trim() || null } });
    $("add").reset();
    $("instructions").hidden = false;
    $("instructions").replaceChildren(
      el("p", {}, `Added "${added.name}". On the Pi, run:`),
      copyable(`curl -fsSL ${location.origin}/setup | bash`),
      el("p", {}, "When it asks for the panel key, paste:"),
      copyable(added.key));
    await load();
  });
});

$("keys").addEventListener("submit", (event) => {
  event.preventDefault();
  run(async () => {
    const changes = {};
    for (const input of $("keys").querySelectorAll("input")) {
      // Only send what was actually changed; blank secrets mean "keep".
      const value = input.value.trim();
      if ("was" in input.dataset ? value !== input.dataset.was : value) changes[input.name] = value;
    }
    await call("/keys", { method: "PUT", json: changes });
    delete $("keys").dataset.signature;
    await load();
  });
});

document.addEventListener("visibilitychange", () => { if (!document.hidden && adminKey) loop(); });

if (adminKey) loop(); else $("login").hidden = false;
