// The times editor. The on/off switch lives in the bar at the top of the page.
import { api } from "../api.js";
import { button, el, empty, redraw, set } from "../ui.js";
import { clock12 } from "../times.js";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const QUICK = [["Every day", [0, 1, 2, 3, 4, 5, 6]], ["Weekdays", [0, 1, 2, 3, 4]], ["Weekends", [5, 6]]];

function daysText(days) {
  const quick = QUICK.find(([, list]) => list.join() === days.join());
  return quick ? quick[0] : days.map((d) => DAYS[d]).join(", ");
}

function timesText({ start, end }) {
  if (start === "00:00" && end === "24:00") return "all day";
  const overnight = end !== "24:00" && end <= start;
  return `${clock12(start)} – ${clock12(end)}${overnight ? " (next day)" : ""}`;
}

export default {
  id: "schedule", label: "Schedule", screen: null,

  create(root, app) {
    let plan = { slots: [], outside: "off" };
    let editing = null;                 // id of the slot in the form, if any
    const chosen = new Set([0, 1, 2, 3, 4]);

    const off = el("p", { class: "muted", hidden: true },
                   "The schedule is off. These times are saved but not being used.");
    const list = el("div", { class: "list" });
    const title = el("h2", {}, "Add a time");
    const mode = el("select");
    const dayButtons = DAYS.map((label, day) => button(label, () => {
      chosen.has(day) ? chosen.delete(day) : chosen.add(day);
      paintDays();
    }));
    const quick = QUICK.map(([label, days]) => button(label, () => {
      chosen.clear();
      days.forEach((d) => chosen.add(d));
      paintDays();
    }));
    const start = el("input", { type: "time", value: "07:00" });
    const end = el("input", { type: "time", value: "09:00" });
    const allDay = el("input", { type: "checkbox", onchange: () => paintTimes() });
    const times = el("div", { class: "row" }, "From", start, "to", end);
    const error = el("p", { class: "error", role: "alert" });
    const submit = el("button", { class: "primary" }, "Add");
    const cancel = button("Cancel", () => reset(), { hidden: true });
    const outside = el("select", { onchange: () => save(plan.slots) },
      el("option", { value: "off" }, "Turn the panel off"),
      el("option", { value: "keep" }, "Show what I last picked"));

    const paintDays = () => dayButtons.forEach((b, i) => b.classList.toggle("on", chosen.has(i)));
    const paintTimes = () => { times.hidden = allDay.checked; };

    function reset() {
      editing = null;
      title.textContent = "Add a time";
      submit.textContent = "Add";
      cancel.hidden = true;
      error.textContent = "";
    }

    function edit(slot) {
      editing = slot.id;
      title.textContent = "Change this time";
      submit.textContent = "Save";
      cancel.hidden = false;
      error.textContent = "";
      mode.value = slot.mode;
      chosen.clear();
      slot.days.forEach((d) => chosen.add(d));
      allDay.checked = slot.start === "00:00" && slot.end === "24:00";
      if (!allDay.checked) { start.value = slot.start; end.value = slot.end; }
      paintDays();
      paintTimes();
      form.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    /** Returns true if the server took it; otherwise says why, right here. */
    async function save(slots) {
      error.textContent = "";
      try {
        await api("/schedule", { method: "PUT", json: { slots, outside: outside.value } });
      } catch (e) {
        error.textContent = e.message;
        return false;
      }
      await app.refresh();
      return true;
    }

    const form = el("form", { class: "card-body", onsubmit: async (event) => {
      event.preventDefault();
      if (!chosen.size) { error.textContent = "Pick at least one day."; return; }
      if (!allDay.checked && (!start.value || !end.value)) { error.textContent = "Fill in both times."; return; }
      const slot = { id: editing, mode: mode.value, days: [...chosen].sort(),
                     start: allDay.checked ? "00:00" : start.value, end: allDay.checked ? "24:00" : end.value };
      const others = plan.slots.filter((s) => s.id !== editing);
      if (await save([...others, slot])) reset();
    } },
      title, mode,
      el("div", { class: "row days" }, ...dayButtons),
      el("div", { class: "row" }, ...quick),
      times,
      el("label", { class: "row" }, allDay, "All day"),
      el("div", { class: "row" }, submit, cancel),
      error);

    root.append(off, list, form,
                el("label", { class: "row" }, "Between times:", outside),
                button("Done", () => app.close()));
    paintDays();

    return {
      update(data, status) {
        plan = data;
        off.hidden = data.enabled;
        set(outside, data.outside);
        if (!mode.options.length) {
          mode.append(...Object.entries(status.modes).map(([value, label]) => el("option", { value }, label)));
          mode.value = "clock";
        }
        redraw(list, [data.slots, status.modes], () => {
          list.replaceChildren(...data.slots.map((slot) => el("div", { class: "item" },
            el("div", { class: "grow" }, status.modes[slot.mode],
               el("small", {}, `${daysText(slot.days)} · ${timesText(slot)}`)),
            button("Edit", () => edit(slot)),
            button("Delete", async () => {
              if (await save(plan.slots.filter((s) => s.id !== slot.id)) && editing === slot.id) reset();
            }))));
          if (!data.slots.length) list.replaceChildren(empty("No times yet."));
        });
      },
    };
  },
};
