// What someone sees when they open the guest link: draw, send a picture or a
// GIF, or write a message.
import { api, attempt } from "./api.js";
import { createFramer } from "./framer.js";
import { createPad } from "./pad.js";
import { el } from "./ui.js";

const $ = (id) => document.getElementById(id);
const all = (selector) => document.querySelectorAll(selector);
// The secret is after the #, which browsers never send in the address.
const token = () => location.hash.slice(1);

let kind = "drawing";
let live = false;
let dirty = false;
let sending = false;
let gif = null;                     // the chosen file
const waiting = new Map();          // message id -> its "where is it" line

const say = (text) => { $("note").textContent = text; };

async function put(isLive, bytes) {
  const reply = await api("/visit/guest/image?live=" + isLive, { method: "PUT", bytes, auth: token() });
  say(reply.note);
  return reply.note;
}

// One upload at a time; strokes made meanwhile go in the next one.
async function stream() {
  if (sending) return;
  sending = true;
  await attempt(async () => {
    while (live && dirty) {
      dirty = false;
      await put(true, pad.bytes());
    }
  });
  sending = false;
}

const pad = createPad($("pad"), () => { dirty = true; if (live) stream(); },
                      { send: { label: "Send drawing", run: () => put(false, pad.bytes()) } });
const framer = createFramer();
$("framer").append(...framer.nodes);

function choose(isLive) {
  live = isLive;
  $("live").classList.toggle("on", live);
  $("later").classList.toggle("on", !live);
  say(live ? "Every stroke shows on their panel as you draw." : "Nothing shows until you press Send.");
  if (live && pad.bytes().some((value) => value)) { dirty = true; stream(); }
}
$("live").addEventListener("click", () => choose(true));
$("later").addEventListener("click", () => choose(false));

function pick(next) {
  kind = next;
  for (const b of all("#kinds button")) b.classList.toggle("on", b.dataset.kind === kind);
  for (const panel of all("[data-panel]")) panel.hidden = panel.dataset.panel !== kind;
  $("saving").hidden = kind === "message";
  say("");
}
for (const b of all("#kinds button")) b.addEventListener("click", () => pick(b.dataset.kind));

$("gif-file").addEventListener("change", () => {
  gif = $("gif-file").files[0] || null;
  URL.revokeObjectURL($("gif-preview").src);
  $("gif-preview").hidden = !gif;
  if (gif) $("gif-preview").src = URL.createObjectURL(gif);
});

/** What the open tab has ready, or a sentence saying what's missing. */
function ready() {
  if (kind === "gif") {
    if (!gif) throw new Error("Choose a GIF first");
    return gif;
  }
  if (kind === "picture" && !framer.chosen) throw new Error("Choose a picture first");
  return kind === "picture" ? framer.bytes() : pad.bytes();
}

/** Run a button's job with it disabled, so a double tap can't send twice. */
const once = (button, job) => button.addEventListener("click", () => attempt(async () => {
  button.disabled = true;
  try { await job(); } finally { button.disabled = false; }
}));

for (const button of all("[data-send]")) {
  once(button, async () => {
    const bytes = ready();
    if (kind !== "gif") return put(false, bytes);
    say("Sending…");
    say((await api("/visit/guest/gif?to=show", { method: "POST", bytes, auth: token() })).note);
  });
}

for (const button of all("[data-save]")) {
  once(button, async () => {
    const to = button.dataset.save, bytes = ready(), label = button.textContent;
    const path = kind === "gif" ? "/visit/guest/gif?to=" + to
      : "/visit/guest/save?to=" + to + "&kind=" + kind;
    await api(path, { method: "POST", bytes, auth: token() });
    button.textContent = to === "mine" ? "Saved" : "Shared";
    setTimeout(() => { button.textContent = label; }, 2000);
  });
}

try { $("sender").value = localStorage.getItem("guest-name") || ""; } catch {}

document.querySelector("[data-panel=message]").addEventListener("submit", (event) => {
  event.preventDefault();
  attempt(async () => {
    const sender = $("sender").value.trim(), text = $("text").value.trim();
    $("send-message").disabled = true;
    try {
      const reply = await api("/visit/guest/message", { method: "POST", json: { sender, text }, auth: token() });
      say(reply.note);
      try { localStorage.setItem("guest-name", sender); } catch {}
      $("text").value = "";
      const where = el("small", { class: "muted" }, "Waiting on their panel");
      $("sent").prepend(el("div", { class: "item" }, el("div", { class: "grow" }, text, el("br"), where)));
      waiting.set(reply.id, where);
    } finally { $("send-message").disabled = false; }
  });
});

// Say when they've cleared a message.
setInterval(async () => {
  if (document.hidden) return;
  for (const [id, where] of waiting) {
    try {
      if ((await api("/visit/guest/message/" + id, { auth: token() })).waiting) continue;
    } catch { return; }             // try again next time
    where.textContent = "They've cleared it";
    waiting.delete(id);
  }
}, 4000);

async function start() {
  $("studio").hidden = true;
  if (!token()) throw new Error("That link is incomplete. Ask for it again.");
  const { name, online, dnd } = await api("/visit/guest", { auth: token() });
  $("title").textContent = "Send to " + name;
  document.querySelector("[data-save=mine]").textContent = "Save to " + name + "'s gallery";
  $("studio").hidden = false;
  say(dnd ? "They have Do Not Disturb on right now, so nothing will get through."
    : online ? "" : "Their panel is offline right now.");
}

addEventListener("hashchange", () => attempt(start));
attempt(start);
