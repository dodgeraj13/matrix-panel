// The 64x64 drawing pad, used by Draw and by the guest page.
import { paint } from "./api.js";
import { button, el } from "./ui.js";

/** `send` ({label, run}) is a button shown only in full screen; run() returns what to say. */
export function createPad(container, onChange, { send } = {}) {
  const pixels = new Uint8Array(64 * 64 * 3);
  const history = [];
  let tool = "brush";
  let last = null;

  const canvas = el("canvas", { width: 64, height: 64, class: "pad", ariaLabel: "Drawing pad" });
  const color = el("input", { type: "color", value: "#5fd4ff", ariaLabel: "Colour" });
  const size = el("input", { type: "range", min: 1, max: 6, value: 2 });
  const tools = ["brush", "erase", "fill"].map((name) =>
    button(name[0].toUpperCase() + name.slice(1), () => pick(name), { class: name === tool ? "on" : "" }));

  function pick(name) {
    tool = name;
    tools.forEach((b) => b.classList.toggle("on", b.textContent.toLowerCase() === name));
  }
  const changed = () => { paint(canvas, pixels); onChange(); };
  const remember = () => { history.push(pixels.slice()); if (history.length > 30) history.shift(); };
  const ink = () => tool === "erase" ? [0, 0, 0] : [1, 3, 5].map((i) => parseInt(color.value.slice(i, i + 2), 16));

  function dot(x, y, rgb) {
    const width = Number(size.value);
    const start = -Math.floor((width - 1) / 2);
    for (let dx = start; dx < start + width; dx++) {
      for (let dy = start; dy < start + width; dy++) {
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
  function point(event) {
    const box = canvas.getBoundingClientRect();
    const clamp = (v) => Math.max(0, Math.min(63, Math.floor(v)));
    return [clamp((event.clientX - box.left) / box.width * 64),
            clamp((event.clientY - box.top) / box.height * 64)];
  }

  canvas.addEventListener("pointerdown", (event) => {
    canvas.setPointerCapture(event.pointerId);
    remember();
    const p = point(event);
    if (tool === "fill") { flood(p[0], p[1], ink()); changed(); return; }
    last = p;
    dot(p[0], p[1], ink());
    changed();
  });
  canvas.addEventListener("pointermove", (event) => {
    if (!last) return;
    const p = point(event);
    line(last, p, ink());
    last = p;
    changed();
  });
  for (const type of ["pointerup", "pointercancel"]) canvas.addEventListener(type, () => { last = null; });

  // Lines between the pixels, only on screen. Remembered on this device.
  const frame = el("div", { class: "pad-frame" }, canvas);
  const grid = button("Grid", () => showGrid(!frame.classList.contains("grid")));
  function showGrid(on) {
    frame.classList.toggle("grid", on);
    grid.classList.toggle("on", on);
    grid.setAttribute("aria-pressed", on);
    try { localStorage.setItem("pad-grid", on ? "1" : ""); } catch {}
  }
  let saved = "";
  try { saved = localStorage.getItem("pad-grid"); } catch {}
  showGrid(!!saved);

  const undo = button("Undo", () => { const p = history.pop(); if (p) { pixels.set(p); changed(); } });
  const clear = button("Clear", () => { remember(); pixels.fill(0); changed(); });
  // Full screen is a layer over the page, so it also works on iPhone, where Safari
  // gives web pages no full screen. Computers hide the browser's own bars too.
  const full = button("Full screen", () => setFull(!box.classList.contains("full")));
  function setFull(on) {
    box.classList.toggle("full", on);
    full.textContent = on ? "Exit full screen" : "Full screen";
    // Not on touch screens: iPad leaves real full screen on a downward swipe, mid-drawing.
    if (!matchMedia("(hover: hover) and (pointer: fine)").matches) return;
    if (on) document.documentElement.requestFullscreen?.().catch(() => {});
    else if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  }
  const leave = () => { if (box.classList.contains("full")) setFull(false); };
  document.addEventListener("keydown", (event) => { if (event.key === "Escape") leave(); });
  document.addEventListener("fullscreenchange", () => { if (!document.fullscreenElement) leave(); });

  let sending = null;
  if (send) {
    const note = el("p", { class: "muted small", role: "status" });
    const go = button(send.label, async () => {
      go.disabled = true;
      try { note.textContent = await send.run(); }
      catch (error) { note.textContent = error.message; }
      finally { go.disabled = false; }
    }, { class: "primary" });
    sending = el("div", { class: "pad-send" }, go, note);
  }

  const box = el("div", { class: "pad-box" },
    el("div", { class: "pad-stage" }, frame),
    el("div", { class: "pad-tools" },
      el("div", { class: "row" }, color, ...tools, undo, clear, grid, full),
      el("label", {}, "Brush size", size),
      sending));
  container.append(box);
  paint(canvas, pixels);

  return {
    bytes: () => pixels.slice(),
    /** Show a picture without reporting it as a change. */
    load(bytes) { pixels.set(bytes); paint(canvas, pixels); },
    /** Replace the drawing, as if the user had drawn it. */
    replace(bytes) { remember(); pixels.set(bytes); changed(); },
  };
}
