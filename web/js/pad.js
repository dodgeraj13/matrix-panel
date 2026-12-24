// The 64x64 drawing pad, used by Draw and by the guest page.
import { paint } from "./api.js";
import { button, el } from "./ui.js";

/** `send` ({label, run}) is a button shown only in full screen; run() returns what to say. */
export function createPad(container, onChange, { send } = {}) {
  const pixels = new Uint8Array(64 * 64 * 3);
  const history = [];
  let tool = "brush";
  let last = null;
  let fence = null;           // the grid square this stroke started in; it can't leave it

  const canvas = el("canvas", { width: 64, height: 64, class: "pad", ariaLabel: "Drawing pad" });
  const color = el("input", { type: "color", value: "#5fd4ff", ariaLabel: "Colour" });
  const size = el("input", { type: "range", min: 1, max: 6, value: 2 });
  const tools = ["brush", "erase", "fill"].map((name) =>
    button(name[0].toUpperCase() + name.slice(1), () => pick(name), { class: name === tool ? "on" : "" }));

  function pick(name) {
    tool = name;
    tools.forEach((b) => b.classList.toggle("on", b.textContent.toLowerCase() === name));
  }
  const draw = () => { paint(canvas, pixels); drawGrid(); };
  const changed = () => { draw(); onChange(); };
  const remember = () => { history.push(pixels.slice()); if (history.length > 30) history.shift(); };
  const ink = () => tool === "erase" ? [0, 0, 0] : [1, 3, 5].map((i) => parseInt(color.value.slice(i, i + 2), 16));

  // With a grid on, its squares are borders. At 64×64 a square is a single pixel,
  // so there the grid is only a guide and the whole pad is open.
  function square(x, y) {
    const squares = Number(grid.value);
    const side = squares && squares < 64 ? 64 / squares : 64;
    const left = x - x % side, top = y - y % side;
    return { left, top, right: left + side, bottom: top + side };
  }
  const inside = (x, y) => x >= fence.left && x < fence.right && y >= fence.top && y < fence.bottom;

  function dot(x, y, rgb) {
    const width = Number(size.value);
    const start = -Math.floor((width - 1) / 2);
    for (let dx = start; dx < start + width; dx++) {
      for (let dy = start; dy < start + width; dy++) {
        const px = x + dx, py = y + dy;
        if (inside(px, py)) pixels.set(rgb, (py * 64 + px) * 3);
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
      if (!inside(cx, cy) || at((cy * 64 + cx) * 3) !== from) continue;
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
    fence = square(p[0], p[1]);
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

  // Grid lines, only on screen: a second canvas over the pad, at the screen's own
  // resolution. Remembered on this device.
  const overlay = el("canvas", { class: "pad-lines", ariaHidden: "true" });
  const frame = el("div", { class: "pad-frame" }, canvas, overlay);
  const grid = el("select", { ariaLabel: "Grid lines", onchange: () => {
    try { localStorage.setItem("pad-grid", grid.value); } catch {}
    drawGrid();
  } }, el("option", { value: "0" }, "No grid"),
       ...[4, 8, 16, 32, 64].map((n) => el("option", { value: String(n) }, `${n}×${n} grid`)));
  let saved = null;
  try { saved = localStorage.getItem("pad-grid"); } catch {}
  grid.value = saved === "1" ? "64" : saved || "0";      // "1" was the old on/off switch

  function drawGrid() {
    const scale = window.devicePixelRatio || 1;
    const width = Math.round(overlay.clientWidth * scale);
    if (!width) return;                                  // not on screen yet
    if (overlay.width !== width) overlay.width = overlay.height = width;
    const ctx = overlay.getContext("2d");
    ctx.clearRect(0, 0, width, width);
    const squares = Number(grid.value);
    if (!squares) return;
    const thick = Math.max(1, Math.round(scale * 0.75));
    const edge = (i) => Math.round(i * width / 64);      // where pixel i starts
    // Each stretch of line is dark over a light colour and light over a dark one,
    // so it shows whatever is drawn under it.
    const dark = new Path2D(), light = new Path2D();
    const brightness = (x, y) => {
      const i = (y * 64 + x) * 3;
      return 0.299 * pixels[i] + 0.587 * pixels[i + 1] + 0.114 * pixels[i + 2];
    };
    for (let at = 64 / squares; at < 64; at += 64 / squares) {
      const start = edge(at) - Math.floor(thick / 2);
      for (let i = 0; i < 64; i++) {
        const length = edge(i + 1) - edge(i);
        (brightness(at - 1, i) + brightness(at, i) > 180 ? dark : light).rect(start, edge(i), thick, length);
        (brightness(i, at - 1) + brightness(i, at) > 180 ? dark : light).rect(edge(i), start, length, thick);
      }
    }
    ctx.fillStyle = "rgba(0, 0, 0, .55)";
    ctx.fill(dark);
    ctx.fillStyle = "rgba(255, 255, 255, .3)";
    ctx.fill(light);
  }
  new ResizeObserver(drawGrid).observe(overlay);         // full screen, rotation, tab shown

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
  draw();

  return {
    bytes: () => pixels.slice(),
    /** Show a picture without reporting it as a change. */
    load(bytes) { pixels.set(bytes); draw(); },
    /** Replace the drawing, as if the user had drawn it. */
    replace(bytes) { remember(); pixels.set(bytes); changed(); },
  };
}
