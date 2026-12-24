// What someone sees when they open a drawing link: a pad, and two ways to send.
import { api, attempt } from "./api.js";
import { createPad } from "./pad.js";

const $ = (id) => document.getElementById(id);
// The secret is after the #, which browsers never send in the address.
const token = () => location.hash.slice(1);

let live = false;
let dirty = false;
let sending = false;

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

async function start() {
  $("studio").hidden = true;
  if (!token()) throw new Error("That link is incomplete. Ask for it again.");
  const { name, online, dnd } = await api("/visit/guest", { auth: token() });
  $("title").textContent = "Draw on " + name;
  $("studio").hidden = false;
  say(dnd ? "They have Do Not Disturb on right now, so nothing will get through."
    : online ? "Nothing shows until you press Send." : "Their panel is offline right now.");
}

addEventListener("hashchange", () => attempt(start));
attempt(start);
