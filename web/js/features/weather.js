import { api, attempt } from "../api.js";
import { button, choose, el } from "../ui.js";

export default {
  id: "weather", label: "Weather", screen: "weather",

  create(root, app) {
    const forecast = el("p", { class: "muted" });
    const city = el("input", { placeholder: "City", required: true });
    const cities = el("div", { class: "list" });
    const units = [["imperial", "°F"], ["metric", "°C"]].map(([value, label]) => {
      const b = button(label, () => app.send("/weather", { units: value }));
      b.dataset.units = value;
      return b;
    });
    const search = el("form", { class: "row", onsubmit: (event) => {
      event.preventDefault();
      attempt(async () => {
        const found = (await api("/weather/cities?q=" + encodeURIComponent(city.value.trim()))).cities;
        cities.replaceChildren(...found.map((c) => button(c.label, () => {
          cities.replaceChildren();
          city.value = "";
          app.send("/weather", { location: { name: c.name, lat: c.lat, lon: c.lon } });
        })));
        if (!found.length) cities.textContent = "No city found.";
      });
    } }, city, el("button", {}, "Search"));
    root.append(forecast, search, cities, el("div", { class: "row" }, ...units));

    return {
      update(data) {
        const place = data.location ? data.location.name : "No city chosen yet";
        const now = data.now;
        forecast.textContent = now && now.temp !== undefined
          ? `${place}: ${now.temp}°, high ${now.high}°, low ${now.low}°` : place;
        choose(units, data.units, "units");
      },
    };
  },
};
