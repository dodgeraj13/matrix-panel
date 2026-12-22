import { el, redraw, set } from "../ui.js";

export default {
  id: "mlb", label: "MLB", screen: "mlb",

  create(root, app) {
    const teams = el("div", { class: "checks" });
    const toggle = (name, text) => {
      const box = el("input", { type: "checkbox", onchange: () => app.send("/mlb", { [name]: box.checked }) });
      return [box, el("label", {}, box, " " + text)];
    };
    const [auto, autoRow] = toggle("auto", "Switch to the game automatically while my team is playing");
    const [standings, standingsRow] = toggle("standings", "Show the division table between games");
    root.append(autoRow, standingsRow, el("h2", {}, "My teams (up to 5)"), teams);
    const boxes = new Map();

    return {
      update(data) {
        redraw(teams, data.choices.map((c) => c.id), () => {
          teams.replaceChildren(...data.choices.map((choice) => {
            const box = el("input", { type: "checkbox", onchange: () => app.send("/mlb",
              { teams: [...boxes].filter(([, b]) => b.checked).map(([id]) => id).slice(0, 5) }) });
            boxes.set(choice.id, box);
            return el("label", {}, box, " " + choice.name);
          }));
        });
        for (const [id, box] of boxes) set(box, data.teams.includes(id));
        set(auto, data.auto);
        set(standings, data.standings);
      },
    };
  },
};
