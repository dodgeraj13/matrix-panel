// Your side of drawing links: make one, share it, turn it off.
import { api, attempt } from "../api.js";
import { button, el, set } from "../ui.js";

export default {
  id: "visit", label: "Draw link", screen: null,

  create(root, app) {
    let url = "";
    const change = (path, method, json) => attempt(async () => {
      await api(path, { method, json });
      await app.refresh();
    });

    const address = el("input", { readOnly: true, ariaLabel: "Drawing link", onclick: () => address.select() });
    const copy = button("Copy link", () => attempt(async () => {
      address.select();
      // The clipboard needs https; on a home-network address, copy by hand.
      if (!navigator.clipboard) throw new Error("Press and hold the link to copy it");
      await navigator.clipboard.writeText(url);
      copy.textContent = "Copied";
      setTimeout(() => { copy.textContent = "Copy link"; }, 2000);
    }), { class: "primary" });
    const share = button("Share", () => navigator.share({ title: "Draw on my matrix", url }).catch(() => {}),
                         { hidden: !navigator.share });

    const minutes = el("select", { onchange: () => change("/visit", "POST", { minutes: Number(minutes.value) }) },
      ...[[1, "1 minute"], [5, "5 minutes"], [30, "30 minutes"], [0, "Until I change it"]]
        .map(([value, name]) => el("option", { value }, name)));

    const create = button("Create a drawing link", () => change("/visit/link", "POST"), { class: "primary" });
    const takeDown = button("Take their drawing down", () => change("/visit/dismiss", "POST"), { hidden: true });
    const controls = el("div", { class: "card-body" },
      address,
      el("div", { class: "row" }, copy, share),
      el("label", { class: "spread" }, "A drawing stays up for ", minutes),
      takeDown,
      el("div", { class: "row" },
        button("New link", () => { if (confirm("The old link will stop working. Make a new one?")) change("/visit/link", "POST"); }),
        button("Turn link off", () => change("/visit/link", "DELETE"))));

    root.append(
      el("h2", {}, "Let someone draw on this panel"),
      el("p", { class: "muted" }, "They only get a drawing pad. What they send pops up over whatever you have on."),
      create, controls);

    return {
      update(data) {
        const base = data.base.includes("127.0.0.1") ? new URL(".", location.href).href.replace(/\/$/, "") : data.base;
        url = data.token ? base + "/draw.html#" + data.token : "";
        create.hidden = !!data.token;
        controls.hidden = !data.token;
        takeDown.hidden = !data.showing;
        set(address, url);
        set(minutes, data.minutes);
      },
    };
  },
};
