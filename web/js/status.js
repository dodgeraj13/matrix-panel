// A read-only wall of every panel: whether it's online and what it's showing.
// Signs in with the admin key, shared with the admin page, and shows no keys.
import { api, paint, showError } from "./api.js";
import { el, empty, thumbnail } from "./ui.js";

const $ = (id) => document.getElementById(id);
const LABELS = { off: "Off", spotify: "Live Music", custom: "Custom Music", mlb: "MLB", nfl: "NFL", gif: "GIF",
                 message: "A message", visit: "A drawing from a link" };
const FRAME_MS = 2000;            // a Pi sends a new picture at most this often
const OVERVIEW_MS = 5000;
const BLANK = new Uint8Array(64 * 64 * 3);

let adminKey = "";
try { adminKey = localStorage.getItem("admin-key") || ""; } catch {}
let overview = null;
let fetched = 0;
let timer = null;
let busy = false;
const tiles = new Map();          // panel name -> its live parts

const call = (path) => api("/admin" + path, { auth: adminKey });
const label = (mode) => LABELS[mode] || mode.charAt(0).toUpperCase() + mode.slice(1);
const signal = (dbm) => dbm > -60 ? "good" : dbm > -72 ? "fair" : "weak";

function ago(seconds) {
  if (seconds < 90) return Math.max(0, Math.round(seconds)) + " s";
  if (seconds < 5400) return Math.round(seconds / 60) + " min";
  if (seconds < 172800) return Math.round(seconds / 3600) + " h";
  return Math.round(seconds / 86400) + " days";
}

function tile(name) {
  const screen = thumbnail(null);
  screen.setAttribute("role", "img");
  screen.setAttribute("aria-label", "What " + name + " is showing");
  const state = el("span", { class: "state" });
  const showing = el("p");
  const details = el("small", { class: "muted" });
  const root = el("article", { class: "card tile" },
    el("div", { class: "spread" }, el("h2", {}, name), state), screen, showing, details);
  return { root, screen, state, showing, details };
}

function describe(panel, latest) {
  const parts = tiles.get(panel.name), info = panel.info || {};
  parts.root.dataset.online = panel.online;
  parts.state.textContent = panel.online ? "Online" : "Offline";
  parts.showing.textContent = panel.online
    ? `Set to ${label(panel.showing)} · brightness ${panel.brightness}%`
    : panel.last_seen ? `Last seen ${ago(Date.now() / 1000 - panel.last_seen)} ago`
                      : "Not seen since the server started";
  parts.details.textContent = !panel.online ? "" : [
    info.temp !== undefined ? info.temp + "°C" : null,
    info.signal !== undefined ? "Wi-Fi " + signal(info.signal) : null,
    info.uptime !== undefined ? "up " + ago(info.uptime) : null,
    info.version && info.version !== latest ? "update available" : null,
  ].filter(Boolean).join(" · ");
}

async function refresh() {
  if (!overview || Date.now() - fetched >= OVERVIEW_MS) {
    overview = await call("/overview");
    fetched = Date.now();
    const names = overview.panels.map((p) => p.name);
    for (const [name, parts] of tiles) if (!names.includes(name)) { parts.root.remove(); tiles.delete(name); }
    for (const panel of overview.panels) {
      if (!tiles.has(panel.name)) {
        tiles.set(panel.name, tile(panel.name));
        $("tiles").append(tiles.get(panel.name).root);
      }
      describe(panel, overview.latest_version);
    }
    const online = overview.panels.filter((p) => p.online).length;
    $("count").textContent = `${online} of ${overview.panels.length} online`;
    if (!overview.panels.length) $("tiles").replaceChildren(empty("No panels yet."));
  }
  $("login").hidden = true;
  $("app").hidden = false;
  await Promise.all(overview.panels.map(async (panel) => {
    const frame = panel.online ? await call(`/panels/${panel.name}/frame`) : null;
    paint(tiles.get(panel.name).screen, frame || BLANK);
  }));
}

async function loop() {
  clearTimeout(timer);
  if (busy || !adminKey || document.hidden) return;
  busy = true;
  try {
    await refresh();
    showError("");
    $("tiles").classList.remove("stale");
  } catch (e) {
    if (e.status === 401 || e.status === 403) signOut(e.message);
    else {
      // Keep the last picture up, but don't let it pass for current.
      overview = null;
      $("app").hidden = false;
      $("tiles").classList.add("stale");
      showError(e.status ? e.message : "Can't reach the server. This may be out of date.");
    }
  }
  busy = false;
  if (adminKey) timer = setTimeout(loop, FRAME_MS);
}

function signOut(message) {
  clearTimeout(timer);
  adminKey = "";
  overview = null;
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
document.addEventListener("visibilitychange", loop);

if (adminKey) loop(); else $("login").hidden = false;
