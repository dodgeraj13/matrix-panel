// Every request to the server goes through here.

export const key = {
  get: () => { try { return localStorage.getItem("panel-key") || ""; } catch { return ""; } },
  set: (v) => { try { localStorage.setItem("panel-key", v); } catch {} },
  clear: () => { try { localStorage.removeItem("panel-key"); } catch {} },
};

export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

export async function api(path, { method = "GET", json, bytes, auth } = {}) {
  const headers = { Authorization: "Bearer " + (auth ?? key.get()) };
  let body;
  if (json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(json); }
  if (bytes !== undefined) { headers["Content-Type"] = "application/octet-stream"; body = bytes; }
  const res = await fetch("api" + path, { method, headers, body, cache: "no-store" });
  if (!res.ok) {
    let detail = "Request failed (" + res.status + ")";
    try { const d = (await res.json()).detail; if (typeof d === "string") detail = d; } catch {}
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return null;
  const type = res.headers.get("content-type") || "";
  return type.includes("json") ? res.json() : new Uint8Array(await res.arrayBuffer());
}

/** Paint 64x64 RGB bytes onto a canvas. */
export function paint(canvas, rgb) {
  const ctx = canvas.getContext("2d");
  const image = ctx.createImageData(64, 64);
  for (let i = 0; i < 64 * 64; i++) {
    image.data[i * 4] = rgb[i * 3];
    image.data[i * 4 + 1] = rgb[i * 3 + 1];
    image.data[i * 4 + 2] = rgb[i * 3 + 2];
    image.data[i * 4 + 3] = 255;
  }
  ctx.putImageData(image, 0, 0);
}

export function showError(message) {
  document.getElementById("error").textContent = message || "";
}

/** Run an action and show any failure on the page. */
export async function attempt(action) {
  try { showError(""); return await action(); } catch (e) { showError(e.message); }
}
