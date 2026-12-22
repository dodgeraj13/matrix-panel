import { api, attempt } from "./api.js";

const $ = (id) => document.getElementById(id);

export function init(save) {
  $("city-form").addEventListener("submit", (event) => {
    event.preventDefault();
    attempt(async () => {
      const { cities } = await api("/cities?q=" + encodeURIComponent($("city").value.trim()));
      $("cities").replaceChildren(...cities.map((city) => {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = city.label;
        button.addEventListener("click", () => {
          $("cities").replaceChildren();
          $("city").value = "";
          save({ location: { name: city.name, lat: city.lat, lon: city.lon } });
        });
        return button;
      }));
      if (!cities.length) $("cities").textContent = "No city found.";
    });
  });
  for (const b of document.querySelectorAll("[data-units]")) {
    b.addEventListener("click", () => save({ units: b.dataset.units }));
  }
}

export function update({ settings, weather }) {
  const place = settings.location ? settings.location.name : "No city chosen yet";
  $("forecast").textContent = weather && weather.temp !== undefined
    ? `${place}: ${weather.temp}°, high ${weather.high}°, low ${weather.low}°`
    : place;
  for (const b of document.querySelectorAll("[data-units]")) {
    b.classList.toggle("on", b.dataset.units === settings.units);
  }
}
