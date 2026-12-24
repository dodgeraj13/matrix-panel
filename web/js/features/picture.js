// Upload a photo, frame it, and send it as 64x64 pixels.
import { api, attempt } from "../api.js";
import { createFramer } from "../framer.js";
import { button, el } from "../ui.js";

export default {
  id: "picture", label: "Picture", screen: "picture", path: null,

  create(root, app) {
    let edited = false;
    let loaded = false;
    const framer = createFramer(() => { edited = true; });

    const upload = () => api("/picture/image", { method: "PUT", bytes: framer.bytes() });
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
    root.append(...framer.nodes, send,
                el("div", { class: "row" }, save("mine", "Save to my gallery"), save("public", "Share publicly")));

    return {
      async update() {
        if (loaded || framer.chosen) return;
        loaded = true;
        framer.show(await api("/picture/image"));
      },
      receive() {},
    };
  },
};
