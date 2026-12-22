// A pad that mirrors to the panel as you draw.
import { api, attempt } from "../api.js";
import { createPad } from "../pad.js";
import { button, el } from "../ui.js";

export default {
  id: "draw", label: "Draw", screen: "draw", path: null,

  create(root, app) {
    let dirty = false;
    let sending = false;
    let loaded = false;

    // One upload at a time; strokes made meanwhile go in the next one.
    async function send() {
      if (sending) return;
      sending = true;
      await attempt(async () => {
        while (dirty) {
          dirty = false;
          await api("/draw/image", { method: "PUT", bytes: pad.bytes() });
        }
      });
      sending = false;
    }
    const pad = createPad(root, () => { dirty = true; send(); });

    const save = (scope, label) => {
      const b = button(label, () => attempt(async () => {
        await api("/gallery", { method: "POST", json: { source: "draw", scope } });
        b.textContent = "Saved";
        setTimeout(() => { b.textContent = label; }, 2000);
      }));
      return b;
    };
    root.append(el("div", { class: "row" }, save("mine", "Save to my gallery"), save("public", "Share publicly")));

    return {
      async update() {
        if (loaded) return;
        loaded = true;
        pad.load(await api("/draw/image"));
      },
      receive(bytes) { loaded = true; pad.replace(bytes); },
    };
  },
};
