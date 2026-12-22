// Times are shown in the panel's time zone, which may not be this device's.

/** "21:05" -> "9:05 PM" */
export function clock12(hhmm) {
  const [h, m] = hhmm.split(":").map(Number);
  return `${h % 12 || 12}:${String(m).padStart(2, "0")} ${h % 24 < 12 ? "AM" : "PM"}`;
}

/** A moment (epoch seconds) as "9:05 PM", with the day if it isn't today. */
export function moment(epoch, offsetMinutes) {
  const local = (t) => new Date((t + (offsetMinutes ?? -new Date().getTimezoneOffset()) * 60) * 1000);
  const then = local(epoch), now = local(Date.now() / 1000);
  const time = clock12(`${then.getUTCHours()}:${then.getUTCMinutes()}`);
  if (then.getUTCDate() === now.getUTCDate() && then.getUTCMonth() === now.getUTCMonth()) return time;
  return ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][then.getUTCDay()] + " " + time;
}
