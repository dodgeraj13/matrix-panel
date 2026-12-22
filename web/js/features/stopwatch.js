import { button, el } from "../ui.js";
import { clockText } from "./timer.js";

export default {
  id: "stopwatch", label: "Stopwatch", screen: "stopwatch",

  create(root, app) {
    const time = el("p", { class: "big" });
    const act = (name, label) => button(label, () => app.send("/stopwatch/" + name));
    const start = act("start", "Start"), pause = act("pause", "Pause"), reset = act("reset", "Reset");
    start.className = "primary";
    root.append(time, el("div", { class: "row" }, start, pause, reset));
    return {
      update(data) {
        time.textContent = clockText(data.now_elapsed);
        start.disabled = data.running;
        pause.disabled = !data.running;
      },
    };
  },
};
