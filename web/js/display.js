// Brightness, rotation, night dimming and sleep.
import { api } from "./api.js";
import { set } from "./ui.js";
import { moment } from "./times.js";

const $ = (id) => document.getElementById(id);
let busy = false;

export function renderDisplay(status) {
  const s = status.settings, { dim, sleep } = status;
  set($("brightness"), s.brightness);
  $("rotate").textContent = "Rotate (now " + s.rotation + "°)";
  set($("transition"), s.transition || "fade");
  $("dim-note").hidden = !dim.active;
  if (dim.active) {
    $("dim-note").textContent = `Night dimming: showing at ${Math.min(s.brightness, dim.brightness)}% ` +
      `until ${moment(dim.until, s.utc_offset)}. Move the slider to override it for tonight.`;
  }
  if (busy) return;
  for (const [group, values] of [["dim", dim], ["sleep", sleep]]) {
    $(group + "-on").checked = values.enabled;
    set($(group + "-start"), values.start);
    set($(group + "-end"), values.end);
  }
  set($("dim-level"), dim.brightness);
}

export function setUpDisplay(app) {
  async function save(path, json) {
    busy = true;
    $("power-error").textContent = "";
    try { await api(path, { method: "POST", json }); }
    catch (e) { $("power-error").textContent = e.message; }
    busy = false;
    await app.refresh();
  }
  $("brightness").addEventListener("change", (e) => app.send("/settings", { brightness: Number(e.target.value) }));
  $("rotate").addEventListener("click", () =>
    app.send("/settings", { rotation: (app.status.settings.rotation + 90) % 360 }));
  $("transition").addEventListener("change", (e) => app.send("/settings", { transition: e.target.value }));
  for (const group of ["dim", "sleep"]) {
    $(group + "-on").addEventListener("change", (e) => save("/" + group, { enabled: e.target.checked }));
    for (const edge of ["start", "end"]) {
      $(`${group}-${edge}`).addEventListener("change", (e) => {
        if (e.target.value) save("/" + group, { [edge]: e.target.value });
      });
    }
  }
  $("dim-level").addEventListener("change", (e) => save("/dim", { brightness: Number(e.target.value) }));
  for (const b of document.querySelectorAll("[data-sleep-in]")) {
    b.addEventListener("click", () => save("/sleep/in", { minutes: Number(b.dataset.sleepIn) }));
  }
}
