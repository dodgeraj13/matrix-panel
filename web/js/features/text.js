import { el, set } from "../ui.js";

export default {
  id: "text", label: "Text", screen: "text",

  create(root, app) {
    const text = el("textarea", { rows: 3, maxLength: 300 });
    const color = el("input", { type: "color" });
    const size = el("select", {}, ...[[1, "Small"], [2, "Medium"], [3, "Large"]]
      .map(([value, name]) => el("option", { value }, name)));
    const scroll = el("select", {}, el("option", { value: "static" }, "Still"), el("option", { value: "scroll" }, "Scrolling"));
    const speed = el("input", { type: "range", min: 1, max: 10 });
    let dirty = false;
    const form = el("form", {
      oninput: () => { dirty = true; },
      onsubmit: (event) => {
        event.preventDefault();
        dirty = false;
        app.send("/text", { text: text.value, color: color.value, size: Number(size.value),
                            scroll: scroll.value === "scroll", speed: Number(speed.value) });
      },
    }, text, el("div", { class: "row" }, color, size, scroll), el("label", {}, "Scroll speed", speed),
       el("button", { class: "primary" }, "Show this text"));
    form.style.display = "contents";
    root.append(form);

    return {
      update(data) {
        if (dirty) return;
        set(text, data.text);
        set(color, data.color);
        set(size, data.size);
        set(scroll, data.scroll ? "scroll" : "static");
        set(speed, data.speed);
      },
    };
  },
};
