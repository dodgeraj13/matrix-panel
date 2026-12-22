import { button, el } from "../ui.js";

const two = (n) => String(n).padStart(2, "0");
export const clockText = (s) => {
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60;
  return (h ? h + ":" : "") + two(m) + ":" + two(Math.floor(s % 60));
};

export default {
  id: "timer", label: "Timer", screen: "timer",

  create(root, app) {
    const left = el("p", { class: "big" });
    const field = (value, max) => el("input", { type: "number", min: 0, max, value, inputMode: "numeric" });
    const hours = field(0, 99), minutes = field(5, 59), seconds = field(0, 59);
    const start = button("Start", () => {
      const total = hours.value * 3600 + minutes.value * 60 + Number(seconds.value);
      if (total > 0) app.send("/timer/start", { seconds: total });
    }, { class: "primary" });
    root.append(left, el("div", { class: "row" }, hours, "h", minutes, "m", seconds, "s"),
                el("div", { class: "row" }, start, button("Stop", () => app.send("/timer/stop"))));
    return {
      update(data) {
        left.textContent = !data.end ? "--:--" : data.now_remaining > 0 ? clockText(Math.ceil(data.now_remaining)) : "Done";
      },
    };
  },
};
