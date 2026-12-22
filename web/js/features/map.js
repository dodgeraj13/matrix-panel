import { el, set } from "../ui.js";

export default {
  id: "map", label: "Map", screen: "map",

  create(root, app) {
    const origin = el("input", { placeholder: "Start address" });
    const destination = el("input", { placeholder: "Destination address" });
    const label = el("input", { placeholder: "Work", maxLength: 14 });
    const view = el("select", {}, ...[["alternate", "Take turns"], ["basic", "Drive time"], ["map", "Route map"]]
      .map(([value, name]) => el("option", { value }, name)));
    const info = el("p", { class: "muted" });
    let dirty = false;
    const form = el("form", {
      oninput: () => { dirty = true; },
      onsubmit: (event) => {
        event.preventDefault();
        dirty = false;
        app.send("/map", { origin: origin.value, destination: destination.value, label: label.value, view: view.value });
      },
    }, el("label", {}, "From", origin), el("label", {}, "To", destination),
       el("label", {}, "Short name for the destination", label), el("label", {}, "Show ", view),
       el("button", { class: "primary" }, "Save"));
    form.style.display = "contents";
    root.append(info, form);

    return {
      update(data) {
        info.textContent = data.minutes !== null && data.minutes !== undefined
          ? `About ${data.minutes} minutes right now` : data.error || "";
        if (dirty) return;
        set(origin, data.origin);
        set(destination, data.destination);
        set(label, data.label);
        set(view, data.view);
      },
    };
  },
};
