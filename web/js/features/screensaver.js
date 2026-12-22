import { el, set } from "../ui.js";

export default {
  id: "screensaver", label: "Screensaver", screen: "screensaver",

  create(root, app) {
    const boxes = [["rain", "Matrix rain"], ["fire", "Fire"], ["plasma", "Plasma"]].map(([value, name]) => {
      const box = el("input", { type: "checkbox", value, onchange: () => {
        const animations = boxes.map(([b]) => b).filter((b) => b.checked).map((b) => b.value);
        if (animations.length) app.send("/screensaver", { animations });
        else box.checked = true;
      } });
      return [box, el("label", {}, box, " " + name)];
    });
    const cycle = el("input", { type: "number", min: 5, max: 600,
      onchange: () => app.send("/screensaver", { cycle: Number(cycle.value) }) });
    const fade = el("input", { type: "number", min: 0, max: 5, step: 0.5,
      onchange: () => app.send("/screensaver", { fade: Number(fade.value) }) });
    root.append(...boxes.map(([, label]) => label),
                el("label", {}, "Seconds per animation ", cycle), el("label", {}, "Fade seconds ", fade));
    return {
      update(data) {
        for (const [box] of boxes) set(box, data.animations.includes(box.value));
        set(cycle, data.cycle);
        set(fade, data.fade);
      },
    };
  },
};
