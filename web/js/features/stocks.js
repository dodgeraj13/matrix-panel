import { el, set } from "../ui.js";

export default {
  id: "stocks", label: "Stocks", screen: "stocks",

  create(root, app) {
    const symbols = el("input", { placeholder: "AAPL, MSFT, BTC-USD", autocapitalize: "characters" });
    const cycle = el("input", { type: "number", min: 2, max: 60 });
    const form = el("form", { class: "card-body", onsubmit: (event) => {
      event.preventDefault();
      app.send("/stocks", { symbols: symbols.value.split(/[\s,]+/).filter(Boolean), cycle: Number(cycle.value) });
    } }, el("label", {}, "Symbols", symbols), el("label", {}, "Seconds each ", cycle),
       el("button", { class: "primary" }, "Save"));
    form.style.display = "contents";
    root.append(form);
    let dirty = false;
    form.addEventListener("input", () => { dirty = true; });
    form.addEventListener("submit", () => { dirty = false; });

    return {
      update(data) {
        if (dirty) return;
        set(symbols, data.symbols.join(", "));
        set(cycle, data.cycle);
      },
    };
  },
};
