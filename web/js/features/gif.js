import { api, attempt } from "../api.js";
import { button, el } from "../ui.js";

export default {
  id: "gif", label: "GIF", screen: "gif",

  create(root, app) {
    const info = el("p", { class: "muted" });
    const file = el("input", { type: "file", accept: "image/gif", onchange: () => attempt(async () => {
      if (!file.files[0]) return;
      info.textContent = "Uploading…";
      await api("/gif", { method: "PUT", bytes: file.files[0] });
      file.value = "";
      await app.refresh();
    }) });
    const save = (scope, label) => {
      const b = button(label, () => attempt(async () => {
        await api("/gallery", { method: "POST", json: { source: "gif", scope } });
        b.textContent = "Saved";
        setTimeout(() => { b.textContent = label; }, 2000);
      }));
      return b;
    };
    root.append(info, el("label", {}, "Choose a GIF (under 6 MB)", file),
                el("div", { class: "row" }, save("mine", "Save to my gallery"), save("public", "Share publicly")));
    return {
      update(data) { info.textContent = data.frames ? `A GIF with ${data.frames} frames is loaded.` : "No GIF yet."; },
    };
  },
};
