import { button, choose, el } from "../ui.js";

export default {
  id: "clock", label: "Clock", screen: "clock",

  create(root, app) {
    const faces = [["analog", "Analog"], ["digital", "Digital"]].map(([value, label]) => {
      const b = button(label, () => app.send("/clock", { face: value }));
      b.dataset.face = value;
      return b;
    });
    root.append(el("div", { class: "row" }, ...faces));
    return { update(data) { choose(faces, data.face, "face"); } };
  },
};
