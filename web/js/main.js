// Sign-in, navigation, the live preview and display settings. Each feature
// lives in features/ and is listed below.
import { api, attempt, key, paint, showError } from "./api.js";
import { button, el } from "./ui.js";
import spotify from "./features/spotify.js";
import custom from "./features/custom.js";
import draw from "./features/draw.js";
import picture from "./features/picture.js";
import gallery from "./features/gallery.js";
import weather from "./features/weather.js";
import clock from "./features/clock.js";
import stocks from "./features/stocks.js";
import mlb from "./features/mlb.js";
import nfl from "./features/nfl.js";
import map from "./features/map.js";
import text from "./features/text.js";
import gif from "./features/gif.js";
import timer from "./features/timer.js";
import stopwatch from "./features/stopwatch.js";
import screensaver from "./features/screensaver.js";
import messages from "./features/messages.js";
import schedule from "./features/schedule.js";
import { renderBars, setUpBars } from "./schedule-bar.js";
import { renderDisplay, setUpDisplay } from "./display.js";

const GROUPS = [
  ["Music", [spotify, custom]],
  ["Art", [draw, picture, gallery]],
  ["Info", [weather, clock, stocks, mlb, nfl, map]],
  ["General", [text, gif, timer, stopwatch, screensaver]],
  ["Messages", [messages]],
];
const FEATURES = GROUPS.flatMap(([, items]) => items);
const PAGES = [...FEATURES, schedule];       // the editor isn't in any group
const $ = (id) => document.getElementById(id);

let status = null;
let open = null;            // the feature whose controls are on screen
let timers = [];
let tick = 0;
let asked = 0, applied = 0;  // a slow, older status reply must not overwrite a newer one
let offline = false;       // the refresh loop only clears errors it raised itself

const sections = new Map(); // feature id -> {root, view}

export const app = {
  get status() { return status; },
  /** POST (or another method) then refresh what's on screen. */
  async send(path, json, method = "POST") {
    return attempt(async () => {
      const reply = await api(path, { method, json });
      await refresh(true);
      return reply;
    });
  },
  refresh: () => refresh(true),
  /** Open another feature's controls and hand it something. */
  open(id, payload) {
    show(PAGES.find((f) => f.id === id));
    if (payload !== undefined) sections.get(id).view.receive(payload);
  },
  /** Back to the controls for whatever is on the panel. */
  close() { show(FEATURES.find((f) => f.screen === current()) || spotify); },
};

/** Is a schedule actually in charge? Then browsing mustn't change the panel. */
const scheduled = () => !!status && status.schedule.enabled && !status.schedule.empty;
/** The mode the controls should treat as "on the panel". */
const current = () => status && (scheduled() ? status.showing : status.settings.mode);

function groupOf(feature) {
  return GROUPS.find(([, items]) => items.includes(feature));
}

function build(feature) {
  if (!sections.has(feature.id)) {
    const root = el("section", { class: "card" });
    const bar = el("button", { type: "button", class: "primary", hidden: true,
                               onclick: () => switchTo(feature) }, "Show " + feature.label + " on the panel");
    const body = el("div", { class: "card-body" });
    root.append(bar, body);
    body.style.display = "contents";
    $("sections").append(root);
    sections.set(feature.id, { root, bar, view: feature.create(body, app) });
  }
  return sections.get(feature.id);
}

function show(feature) {
  open = feature;
  build(feature);
  for (const [id, s] of sections) s.root.hidden = id !== feature.id;
  const [group, items] = groupOf(feature) || [null, []];
  $("tabs").replaceChildren(...(items.length > 1 ? items.map((f) =>
    button(f.label, () => { show(f); if (f.screen && !scheduled()) switchTo(f); },
           { class: f === feature ? "on" : "" })) : []));
  for (const b of $("groups").children) b.classList.toggle("on", !!group && b.dataset.group === group);
  render();
  attempt(load);
}

async function switchTo(feature) {
  await app.send("/settings", { mode: feature.screen });
}

async function load() {
  const feature = open;
  if (!feature || !status) return;
  const data = feature.path === null ? null : await api(feature.path || "/" + feature.id);
  if (feature === open) await sections.get(feature.id).view.update(data, status);
}

function render() {
  if (!status) return;
  const s = status.settings;
  $("online").textContent = status.online ? "Panel online" : "Panel offline";
  const now = FEATURES.find((f) => f.screen === status.showing);
  $("showing").textContent = status.showing === "message" ? "Showing a message"
    : now ? "Showing " + now.label : "Screen off";
  renderBars(status);
  renderDisplay(status);
  if (open) sections.get(open.id).bar.hidden = !open.screen || current() === open.screen;
  const badge = $("groups").querySelector("[data-group=Messages] .badge");
  badge.hidden = !status.inbox;
  badge.textContent = status.inbox;
  $("off").classList.toggle("on", current() === "off");
}

async function refresh(withFeature) {
  const number = ++asked;
  const reply = await api("/status");
  if (number > applied) { applied = number; status = reply; }
  if (!open) show(FEATURES.find((f) => f.screen === current()) || spotify);
  render();
  const frame = await api("/frame");
  paint($("preview"), frame || new Uint8Array(64 * 64 * 3));
  if (withFeature) await load();
}

async function loop() {
  timers.forEach(clearTimeout);
  timers = [];
  if (!document.hidden) {
    try {
      await refresh(++tick % 2 === 0);
      if (offline) showError("");
      offline = false;
    } catch (e) {
      if (e.status === 401) return signOut(e.message);
      offline = true;
      showError(e.message);
    }
  }
  timers.push(setTimeout(loop, 2000));
}

function signOut(message) {
  timers.forEach(clearTimeout);
  key.clear();
  $("app").hidden = true;
  $("login").hidden = false;
  $("login-error").textContent = message || "";
}

function start() {
  $("login").hidden = true;
  $("app").hidden = false;
  loop();
}

for (const [name, items] of GROUPS) {
  const b = button(name, () => show(items.find((f) => f.screen === current()) || items[0]));
  b.dataset.group = name;
  if (name === "Messages") b.append(el("span", { class: "badge", hidden: true }));
  $("groups").append(b);
}
$("groups").append(button("Off", () => app.send("/settings", { mode: "off" }), { id: "off" }));

$("login").addEventListener("submit", (event) => {
  event.preventDefault();
  key.set($("key").value.trim());
  $("key").value = "";
  start();
});
$("sign-out").addEventListener("click", () => signOut());
setUpBars(app);
setUpDisplay(app);
$("notify").addEventListener("submit", (event) => {
  event.preventDefault();
  attempt(async () => {
    const sent = await api("/notify", { method: "POST",
      json: { title: $("note-title").value.trim(), text: $("note-text").value.trim() } });
    $("note-text").value = "";
    $("note-send").textContent = sent.panel_online ? "Sent" : "Panel is offline";
    setTimeout(() => { $("note-send").textContent = "Send"; }, 2500);
  });
});
document.addEventListener("visibilitychange", () => { if (!document.hidden && !$("app").hidden) loop(); });

if (key.get()) start(); else $("login").hidden = false;
