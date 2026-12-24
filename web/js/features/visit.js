// Your side of the guest link: make it, share it, turn it off.
import { api, attempt } from "../api.js";
import { button, el, set } from "../ui.js";

export default {
  id: "visit", label: "Guest link", screen: null,

  create(root, app) {
    let url = "";
    const change = (path, method, json) => attempt(async () => {
      await api(path, { method, json });
      await app.refresh();
    });

    const address = el("input", { readOnly: true, ariaLabel: "Guest link", onclick: () => address.select() });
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

    const create = button("Create the link", () => change("/visit/link", "POST"), { class: "primary" });
    const controls = el("div", { class: "card-body" }, address,
      el("div", { class: "row" }, copy, share,
        button("New link", () => {
          if (confirm("The old link will stop working. Make a new one?")) change("/visit/link", "POST");
        }),
        button("Turn off", () => {
          if (confirm("Anyone who has this link will lose it. Turn it off?")) change("/visit/link", "DELETE");
        })));

    const minutes = el("select", { onchange: () => change("/visit", "POST", { minutes: Number(minutes.value) }) },
      ...[[1, "1 minute"], [5, "5 minutes"], [30, "30 minutes"], [0, "Until I change it"]]
        .map(([value, name]) => el("option", { value }, name)));
    const takeDown = button("Take their picture down", () => change("/visit/dismiss", "POST"), { hidden: true });

    root.append(
      el("h2", {}, "A link for other people"),
      el("p", { class: "muted" }, "They can send drawings, pictures, GIFs and messages. "
        + "They can't control anything else on your panel."),
      create, controls,
      el("label", { class: "spread" }, "What they send stays up for ", minutes),
      takeDown);

    return {
      update(data) {
        const base = data.base.includes("127.0.0.1") ? new URL(".", location.href).href.replace(/\/$/, "") : data.base;
        url = data.link ? base + "/draw.html#" + data.link : "";
        create.hidden = !!data.link;
        controls.hidden = !data.link;
        takeDown.hidden = !data.showing;
        set(address, url);
        set(minutes, data.minutes);
      },
    };
  },
};
