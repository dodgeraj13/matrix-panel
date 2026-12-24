// Your side of guest links: make them, share them, turn them off.
import { api, attempt } from "../api.js";
import { button, el, redraw, set } from "../ui.js";

const KINDS = [["draw", "Drawing only"], ["messages", "Messages only"], ["both", "Drawing and messages"]];

export default {
  id: "visit", label: "Guest links", screen: null,

  create(root, app) {
    const change = (path, method, json) => attempt(async () => {
      await api(path, { method, json });
      await app.refresh();
    });

    function row(kind, name, url) {
      if (!url) {
        return el("div", { class: "part" }, el("b", {}, name),
          el("div", { class: "row" }, button("Create link", () => change("/visit/link", "POST", { kind }))));
      }
      const address = el("input", { readOnly: true, value: url, ariaLabel: name + " link",
                                    onclick: () => address.select() });
      const copy = button("Copy link", () => attempt(async () => {
        address.select();
        // The clipboard needs https; on a home-network address, copy by hand.
        if (!navigator.clipboard) throw new Error("Press and hold the link to copy it");
        await navigator.clipboard.writeText(url);
        copy.textContent = "Copied";
        setTimeout(() => { copy.textContent = "Copy link"; }, 2000);
      }), { class: "primary" });
      const share = button("Share", () => navigator.share({ title: "Send to my matrix", url }).catch(() => {}),
                           { hidden: !navigator.share });
      return el("div", { class: "part" }, el("b", {}, name), address,
        el("div", { class: "row" }, copy, share, button("Turn off", () => {
          if (confirm("Anyone who has this link will lose it. Turn it off?")) change("/visit/link/" + kind, "DELETE");
        })));
    }

    const links = el("div", { class: "card-body" });
    const minutes = el("select", { onchange: () => change("/visit", "POST", { minutes: Number(minutes.value) }) },
      ...[[1, "1 minute"], [5, "5 minutes"], [30, "30 minutes"], [0, "Until I change it"]]
        .map(([value, name]) => el("option", { value }, name)));
    const takeDown = button("Take their drawing down", () => change("/visit/dismiss", "POST"), { hidden: true });

    root.append(
      el("h2", {}, "Links for other people"),
      el("p", { class: "muted" }, "A link only does what it says. It can't control anything else on your panel."),
      links,
      el("label", { class: "spread" }, "A drawing stays up for ", minutes),
      takeDown);

    return {
      update(data) {
        const base = data.base.includes("127.0.0.1") ? new URL(".", location.href).href.replace(/\/$/, "") : data.base;
        redraw(links, [base, data.links], () => {
          links.replaceChildren(...KINDS.map(([kind, name]) =>
            row(kind, name, data.links[kind] ? base + "/draw.html#" + data.links[kind] : "")));
        });
        takeDown.hidden = !data.showing;
        set(minutes, data.minutes);
      },
    };
  },
};
