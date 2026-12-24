// Choose a photo and frame it as 64x64 pixels. Used by Picture and guest links.
import { attempt, paint } from "./api.js";
import { el } from "./ui.js";

export function createFramer(onChange = () => {}) {
  const canvas = el("canvas", { width: 64, height: 64, class: "large", ariaLabel: "Framing" });
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  const zoom = el("input", { type: "range", min: 100, max: 500, value: 100, oninput: () => frame() });
  let photo = null;
  let offset = { x: 0, y: 0 };
  let drag = null;

  function frame() {
    if (!photo) return;
    onChange();
    // At 100% the photo just covers the square; drag to choose which part.
    const scale = Math.max(64 / photo.width, 64 / photo.height) * (zoom.value / 100);
    const w = photo.width * scale, h = photo.height * scale;
    offset.x = Math.max(64 - w, Math.min(0, offset.x));
    offset.y = Math.max(64 - h, Math.min(0, offset.y));
    ctx.fillStyle = "#000";
    ctx.fillRect(0, 0, 64, 64);
    ctx.drawImage(photo, offset.x, offset.y, w, h);
  }

  const file = el("input", { type: "file", accept: "image/*", ariaLabel: "Choose a picture",
                             onchange: () => attempt(async () => {
    if (!file.files[0]) return;
    photo = await createImageBitmap(file.files[0]);
    zoom.value = 100;
    const scale = Math.max(64 / photo.width, 64 / photo.height);
    offset = { x: (64 - photo.width * scale) / 2, y: (64 - photo.height * scale) / 2 };
    frame();
  }) });

  canvas.addEventListener("pointerdown", (e) => { canvas.setPointerCapture(e.pointerId); drag = e; });
  canvas.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const perPixel = 64 / canvas.getBoundingClientRect().width;
    offset.x += (e.clientX - drag.clientX) * perPixel;
    offset.y += (e.clientY - drag.clientY) * perPixel;
    drag = e;
    frame();
  });
  for (const type of ["pointerup", "pointercancel"]) canvas.addEventListener(type, () => { drag = null; });

  return {
    nodes: [file, canvas, el("label", {}, "Zoom", zoom)],
    get chosen() { return !!photo; },
    bytes() {
      const data = ctx.getImageData(0, 0, 64, 64).data;
      const rgb = new Uint8Array(64 * 64 * 3);
      for (let i = 0; i < 4096; i++) rgb.set(data.subarray(i * 4, i * 4 + 3), i * 3);
      return rgb;
    },
    /** Show what's already saved. */
    show(rgb) { paint(canvas, rgb); },
  };
}
