// Sign-in, the mode buttons, the live preview, and display settings.
import { api, attempt, key, paint, showError } from "./api.js";
import * as spotify from "./spotify.js";
import * as draw from "./draw.js";
import * as weather from "./weather.js";

const $ = (id) => document.getElementById(id);
const tabs = [spotify, draw, weather];
let status = null;
let timer = null;

async function save(change) {
  await attempt(async () => {
    await api("/settings", { method: "POST", json: change });
    await refresh();
  });
}

function render() {
  const s = status.settings;
  $("online").textContent = status.online ? "Panel online" : "Panel offline";
  for (const b of $("modes").children) b.classList.toggle("on", b.dataset.mode === s.mode);
  for (const el of document.querySelectorAll("[data-panel]")) el.hidden = el.dataset.panel !== s.mode;
  if (document.activeElement !== $("brightness")) $("brightness").value = s.brightness;
  $("rotate").textContent = "Rotate (now " + s.rotation + "°)";
  for (const tab of tabs) tab.update(status);
}

async function refresh() {
  status = await api("/status");
  render();
  const frame = await api("/frame");
  if (frame) paint($("preview"), frame);
  else paint($("preview"), new Uint8Array(64 * 64 * 3));
}

async function loop() {
  clearTimeout(timer);
  if (!document.hidden) {
    try { await refresh(); showError(""); }
    catch (e) { if (e.status === 401) return signOut(e.message); showError(e.message); }
  }
  timer = setTimeout(loop, 2000);
}

function signOut(message) {
  clearTimeout(timer);
  key.clear();
  $("app").hidden = true;
  $("login").hidden = false;
  $("login-error").textContent = message || "";
}

function open() {
  $("login").hidden = true;
  $("app").hidden = false;
  loop();
}

$("login").addEventListener("submit", (event) => {
  event.preventDefault();
  key.set($("key").value.trim());
  $("key").value = "";
  open();
});
$("sign-out").addEventListener("click", () => signOut());
for (const b of $("modes").children) b.addEventListener("click", () => save({ mode: b.dataset.mode }));
$("brightness").addEventListener("change", (e) => save({ brightness: Number(e.target.value) }));
$("rotate").addEventListener("click", () => save({ rotation: (status.settings.rotation + 90) % 360 }));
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

for (const tab of tabs) tab.init(save);
if (key.get()) open(); else $("login").hidden = false;
