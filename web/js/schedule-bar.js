// The always-visible answer to "is the schedule on, and what is it doing?"
// plus the line that says the panel is asleep.
import { moment } from "./times.js";

const $ = (id) => document.getElementById(id);
let busy = false;           // don't let a refresh undo a switch mid-flight

export function describe(status) {
  const plan = status.schedule, offset = status.settings.utc_offset;
  const name = (mode) => status.modes[mode] || mode;
  if (!plan.enabled) return ["off", "The panel stays on whatever you pick."];
  if (plan.empty) return ["on", "No times added yet, so nothing changes. Tap Edit times."];
  const until = plan.until ? moment(plan.until, offset) : null;
  if (plan.held) {
    return ["paused", until
      ? `Paused: showing your pick until ${until}, then ${name(plan.next)}.`
      : "Paused: showing your pick until you press Resume."];
  }
  let line = until ? `${name(plan.mode)} until ${until}, then ${name(plan.next)}.`
    : `${name(plan.mode)}, all week.`;
  if (status.sleep.asleep) line += " (Asleep right now.)";
  else if (status.showing !== plan.mode) line += " Something more urgent has the screen for now.";
  return ["on", line];
}

export function renderBars(status) {
  const [state, line] = describe(status);
  $("schedule-bar").dataset.state = state;
  if (!busy) $("schedule-on").checked = status.schedule.enabled;
  $("schedule-state").textContent = status.schedule.enabled ? "On" : "Off";
  $("schedule-line").textContent = line;
  $("schedule-resume").hidden = state !== "paused";
  $("schedule-hint").hidden = !(status.schedule.enabled && !status.schedule.empty);

  const { sleep } = status, offset = status.settings.utc_offset;
  $("sleep-bar").hidden = !sleep.asleep && !sleep.at;
  $("sleep-line").textContent = sleep.asleep
    ? (sleep.until ? `Asleep until ${moment(sleep.until, offset)}.` : "Asleep.")
    : sleep.at ? `Turning off at ${moment(sleep.at, offset)}.` : "";
  $("wake").textContent = sleep.asleep ? "Wake up" : "Cancel";
}

export function setUpBars(app) {
  $("schedule-on").addEventListener("change", async (e) => {
    busy = true;
    await app.send("/schedule/enabled", { enabled: e.target.checked });
    busy = false;
    app.refresh();            // shows the truth again if the request failed
  });
  $("schedule-resume").addEventListener("click", () => app.send("/schedule/resume"));
  $("schedule-edit").addEventListener("click", () => app.open("schedule"));
  $("wake").addEventListener("click", () => app.send("/sleep/cancel"));
}
