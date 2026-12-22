// Small helpers for building controls. Server text always goes in as text,
// never as HTML.
import { paint } from "./api.js";

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "class") node.className = value;
    else node[name] = value;
  }
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

export const empty = (text) => el("p", { class: "empty muted" }, text);

export const button = (label, onclick, props = {}) => el("button", { type: "button", onclick, ...props }, label);

/** A 64x64 canvas showing raw RGB bytes. */
export function thumbnail(bytes, props = {}) {
  const canvas = el("canvas", { width: 64, height: 64, ...props });
  if (bytes) paint(canvas, bytes);
  return canvas;
}

/** Fill a control unless the user is busy with it. */
export function set(input, value) {
  if (document.activeElement === input) return;
  if (input.type === "checkbox") input.checked = !!value;
  else input.value = value;
}

/** Mark one of a set of buttons as chosen. */
export function choose(buttons, value, attribute) {
  for (const b of buttons) b.classList.toggle("on", b.dataset[attribute] === String(value));
}

/** Rebuild a list only when what it shows has changed. */
export function redraw(container, signature, build) {
  const next = JSON.stringify(signature);
  if (container.dataset.signature === next) return;
  container.dataset.signature = next;
  build(container);
}
