// Upload a photo, frame it, and send it as 64x64 pixels.
import { api, attempt, paint } from "../api.js";
import { button, el } from "../ui.js";

export default {
  id: "picture", label: "Picture", screen: "picture", path: null,

  create(root, app) {
    const canvas = el("canvas", { width: 64, height: 64, class: "large", ariaLabel: "Framing" });
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    const zoom = el("input", { type: "range", min: 100, max: 500, value: 100, oninput: () => frame() });
    let photo = null;
    let offset = { x: 0, y: 0 };
    let drag = null;
    let edited = false;
    let loaded = false;

    function frame() {
      if (!photo) return;
      edited = true;
      // At 100% the photo just covers the square; drag to choose which part.
      const scale = Math.max(64 / photo.width, 64 / photo.height) * (zoom.value / 100);
      const w = photo.width * scale, h = photo.height * scale;
      offset.x = Math.max(64 - w, Math.min(0, offset.x));
      offset.y = Math.max(64 - h, Math.min(0, offset.y));
      ctx.fillStyle = "#000";
      ctx.fillRect(0, 0, 64, 64);
      ctx.drawImage(photo, offset.x, offset.y, w, h);
    }
    function bytes() {
      const data = ctx.getImageData(0, 0, 64, 64).data;
      const rgb = new Uint8Array(64 * 64 * 3);
      for (let i = 0; i < 4096; i++) rgb.set(data.subarray(i * 4, i * 4 + 3), i * 3);
      return rgb;
    }

    const file = el("input", { type: "file", accept: "image/*", onchange: () => attempt(async () => {
      if (!file.files[0]) return;
      photo = await createImageBitmap(file.files[0]);
      zoom.value = 100;
      offset = { x: -1e6, y: -1e6 };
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

    const upload = () => api("/picture/image", { method: "PUT", bytes: bytes() });
    const send = button("Put it on the panel", () => attempt(async () => {
      await upload();
      edited = false;
      await app.send("/settings", { mode: "picture" });   // in case something else took over
    }), { class: "primary" });
    const save = (scope, label) => button(label, () => attempt(async () => {
      if (edited) await upload();
      edited = false;
      await api("/gallery", { method: "POST", json: { source: "picture", scope } });
    }));
    root.append(file, canvas, el("label", {}, "Zoom", zoom), send,
                el("div", { class: "row" }, save("mine", "Save to my gallery"), save("public", "Share publicly")));

    return {
      async update() {
        if (loaded || photo) return;
        loaded = true;
        paint(canvas, await api("/picture/image"));
      },
      receive() {},
    };
  },
};
