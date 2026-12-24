// The 64x64 drawing pad, used by Draw and by the guest page.
import { paint } from "./api.js";
import { button, el } from "./ui.js";

export function createPad(container, onChange) {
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
  container.append(frame, el("div", { class: "row" }, color, ...tools, undo, clear, grid),
                   el("label", {}, "Brush size", size));
  paint(canvas, pixels);

  return {
    bytes: () => pixels.slice(),
    /** Show a picture without reporting it as a change. */
    load(bytes) { pixels.set(bytes); paint(canvas, pixels); },
    /** Replace the drawing, as if the user had drawn it. */
    replace(bytes) { remember(); pixels.set(bytes); changed(); },
  };
}
