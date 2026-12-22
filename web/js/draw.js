// A 64x64 pad that mirrors to the panel as you draw.
import { api, attempt, paint } from "./api.js";

const $ = (id) => document.getElementById(id);
const pixels = new Uint8Array(64 * 64 * 3);
const history = [];
let tool = "brush";
let last = null;
let loaded = false;
let dirty = false;
let sending = false;
let savedIds = "";

function color() {
  if (tool === "erase") return [0, 0, 0];
  const hex = $("color").value;
  return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
}

function dot(x, y, rgb) {
  const size = Number($("size").value);
  const start = -Math.floor((size - 1) / 2);
  for (let dx = start; dx < start + size; dx++) {
    for (let dy = start; dy < start + size; dy++) {
      const px = x + dx, py = y + dy;
      if (px >= 0 && px < 64 && py >= 0 && py < 64) pixels.set(rgb, (py * 64 + px) * 3);
    }
  }
}

function line([x0, y0], [x1, y1], rgb) {
  const steps = Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0), 1);
  for (let i = 0; i <= steps; i++) {
    dot(Math.round(x0 + (x1 - x0) * i / steps), Math.round(y0 + (y1 - y0) * i / steps), rgb);
  }
}

function flood(x, y, rgb) {
  const at = (i) => pixels[i] + "," + pixels[i + 1] + "," + pixels[i + 2];
  const from = at((y * 64 + x) * 3);
  if (from === rgb.join(",")) return;
  const todo = [[x, y]];
  while (todo.length) {
    const [cx, cy] = todo.pop();
    if (cx < 0 || cx > 63 || cy < 0 || cy > 63 || at((cy * 64 + cx) * 3) !== from) continue;
    pixels.set(rgb, (cy * 64 + cx) * 3);
    todo.push([cx + 1, cy], [cx - 1, cy], [cx, cy + 1], [cx, cy - 1]);
  }
}

// One upload at a time; strokes made meanwhile go in the next one.
async function send() {
  if (sending) return;
  sending = true;
  await attempt(async () => {
    while (dirty) {
      dirty = false;
      await api("/drawing", { method: "PUT", bytes: pixels.slice() });
    }
  });
  sending = false;
}

function changed() {
  paint($("pad"), pixels);
  dirty = true;
  send();
}

function remember() {
  history.push(pixels.slice());
  if (history.length > 30) history.shift();
}

function point(event) {
  const box = $("pad").getBoundingClientRect();
  const clamp = (v) => Math.max(0, Math.min(63, Math.floor(v)));
  return [clamp((event.clientX - box.left) / box.width * 64),
          clamp((event.clientY - box.top) / box.height * 64)];
}

function replaceWith(bytes) {
  remember();
  pixels.set(bytes);
  changed();
}

async function showSaved(ids) {
  const items = [];
  for (const id of ids) {
    const bytes = await api("/drawings/" + id);
    const figure = document.createElement("figure");
    const thumb = document.createElement("canvas");
    thumb.width = thumb.height = 64;
    paint(thumb, bytes);
    thumb.addEventListener("click", () => replaceWith(bytes));
    const remove = document.createElement("button");
    remove.textContent = "Delete";
    remove.addEventListener("click", () => attempt(async () => {
      await api("/drawings/" + id, { method: "DELETE" });
      figure.remove();
    }));
    figure.append(thumb, remove);
    items.push(figure);
  }
  $("gallery").replaceChildren(...items);
}

export function init() {
  const pad = $("pad");
  pad.addEventListener("pointerdown", (event) => {
    pad.setPointerCapture(event.pointerId);
    remember();
    const p = point(event);
    if (tool === "fill") { flood(p[0], p[1], color()); changed(); return; }
    last = p;
    dot(p[0], p[1], color());
    changed();
  });
  pad.addEventListener("pointermove", (event) => {
    if (!last) return;
    const p = point(event);
    line(last, p, color());
    last = p;
    changed();
  });
  for (const type of ["pointerup", "pointercancel"]) pad.addEventListener(type, () => { last = null; });
  for (const b of document.querySelectorAll("[data-tool]")) {
    b.addEventListener("click", () => {
      tool = b.dataset.tool;
      for (const other of document.querySelectorAll("[data-tool]")) other.classList.toggle("on", other === b);
    });
  }
  $("undo").addEventListener("click", () => {
    const previous = history.pop();
    if (previous) { pixels.set(previous); changed(); }
  });
  $("clear").addEventListener("click", () => replaceWith(new Uint8Array(pixels.length)));
  $("save-drawing").addEventListener("click", () => attempt(() => api("/drawings", { method: "POST" })));
}

export function update({ settings, saved }) {
  if (settings.mode !== "draw") return;
  if (!loaded) {
    loaded = true;
    attempt(async () => { pixels.set(await api("/drawing")); paint($("pad"), pixels); });
  }
  if (saved.join() !== savedIds) {
    savedIds = saved.join();
    attempt(() => showSaved(saved));
  }
}
