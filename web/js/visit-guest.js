// What someone sees when they open a guest link: a drawing pad, a message box,
// or both, depending on the link.
import { api, attempt } from "./api.js";
import { createPad } from "./pad.js";
import { el } from "./ui.js";

const $ = (id) => document.getElementById(id);
// The secret is after the #, which browsers never send in the address.
const token = () => location.hash.slice(1);

let live = false;
let dirty = false;
let sending = false;
const waiting = new Map();          // message id -> its "where is it" line

const say = (text) => { $("note").textContent = text; };

async function put(isLive) {
  const reply = await api("/visit/guest/image?live=" + isLive,
    { method: "PUT", bytes: pad.bytes(), auth: token() });
  say(reply.note);
}

// One upload at a time; strokes made meanwhile go in the next one.
async function stream() {
  if (sending) return;
  sending = true;
  await attempt(async () => {
    while (live && dirty) {
      dirty = false;
      await put(true);
    }
  });
  sending = false;
}

const pad = createPad($("pad"), () => { dirty = true; if (live) stream(); });

function choose(isLive) {
  live = isLive;
  $("live").classList.toggle("on", live);
  $("later").classList.toggle("on", !live);
  say(live ? "Every stroke shows on their panel as you draw." : "Nothing shows until you press Send.");
  if (live && pad.bytes().some((value) => value)) { dirty = true; stream(); }
}

$("live").addEventListener("click", () => choose(true));
$("later").addEventListener("click", () => choose(false));
$("send").addEventListener("click", () => attempt(async () => {
  $("send").disabled = true;
  try { await put(false); } finally { $("send").disabled = false; }
}));

for (const [id, to, done] of [["save-mine", "mine", "Saved"], ["save-public", "public", "Shared"]]) {
  const button = $(id);
  button.addEventListener("click", () => attempt(async () => {
    const label = button.textContent;
    button.disabled = true;
    try {
      await api("/visit/guest/save?to=" + to, { method: "POST", bytes: pad.bytes(), auth: token() });
      button.textContent = done;
      await new Promise((resolve) => setTimeout(resolve, 2000));
    } finally {
      button.textContent = label;
      button.disabled = false;
    }
  }));
}

try { $("sender").value = localStorage.getItem("guest-name") || ""; } catch {}

$("messaging").addEventListener("submit", (event) => {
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
  $("drawing").hidden = $("messaging").hidden = true;
  if (!token()) throw new Error("That link is incomplete. Ask for it again.");
  const { name, online, dnd, can } = await api("/visit/guest", { auth: token() });
  $("title").textContent = "Send to " + name;
  $("save-mine").textContent = "Save to " + name + "'s gallery";
  $("drawing").hidden = !can.includes("draw");
  $("messaging").hidden = !can.includes("messages");
  say(dnd ? "They have Do Not Disturb on right now, so nothing will get through."
    : online ? "" : "Their panel is offline right now.");
}

addEventListener("hashchange", () => attempt(start));
attempt(start);
