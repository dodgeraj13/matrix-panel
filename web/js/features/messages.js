// Messages between paired panels.
import { api, attempt } from "../api.js";
import { button, el, empty, redraw, set, thumbnail } from "../ui.js";

const ago = (at) => {
  const s = Math.max(0, Date.now() / 1000 - at);
  return s < 60 ? "just now" : s < 3600 ? Math.floor(s / 60) + "m ago"
    : s < 86400 ? Math.floor(s / 3600) + "h ago" : new Date(at * 1000).toLocaleDateString();
};
const STATUS = { waiting: "On their panel", seen: "Seen", unsent: "Unsent" };

export default {
  id: "messages", label: "Messages", screen: null,

  create(root, app) {
    const inbox = el("div", { class: "list" });
    const sent = el("div", { class: "list" });
    const contacts = el("div", { class: "list" });
    const to = el("select");
    const text = el("textarea", { rows: 2, maxLength: 200, placeholder: "Message" });
    const picture = el("select", { onchange: () => attempt(choosePicture) },
      ...[["none", "No picture"], ["draw", "My current drawing"], ["picture", "My current picture"],
          ["mine", "From my gallery"], ["public", "From the public gallery"]]
        .map(([value, name]) => el("option", { value }, name)));
    const choices = el("div", { class: "gallery" });
    const code = el("p", { class: "code" });
    const entered = el("input", { placeholder: "Their code", maxLength: 6, autocapitalize: "characters" });
    const name = el("input", { maxLength: 16, placeholder: "Name of this panel" });
    let chosen = "";

    async function choosePicture() {
      chosen = "";
      choices.replaceChildren();
      const scope = picture.value;
      if (scope !== "mine" && scope !== "public") return;
      const { items } = await api("/gallery/" + scope);
      const cards = await Promise.all(items.map(async (item) => {
        const tile = thumbnail(await api("/gallery/" + scope + "/" + item.id), { onclick: () => {
          chosen = item.id;
          for (const other of choices.children) other.style.outline = other === tile ? "3px solid var(--accent)" : "";
        } });
        return tile;
      }));
      choices.replaceChildren(...cards);
      if (!cards.length) choices.replaceChildren(empty("That gallery is empty."));
    }

    const send = el("form", { onsubmit: (event) => {
      event.preventDefault();
      attempt(async () => {
        await api("/messages/send", { method: "POST",
          json: { to: to.value, text: text.value, picture: picture.value, gallery_id: chosen } });
        text.value = "";
        picture.value = "none";
        choices.replaceChildren();
        await app.refresh();
      });
    } }, el("label", {}, "Send to ", to), text, picture, choices, el("button", { class: "primary" }, "Send"));
    send.style.display = "contents";

    root.append(
      el("h2", {}, "On this panel"), inbox,
      el("h2", {}, "New message"), send,
      el("h2", {}, "Sent"), sent,
      button("Clear sent list", () => app.send("/messages/sent/clear"), { class: "link" }),
      el("h2", {}, "Paired panels"), contacts,
      el("div", { class: "row" }, button("Get a pairing code", () => attempt(async () => {
        code.textContent = (await api("/messages/code", { method: "POST" })).code;
      })), code),
      el("div", { class: "row" }, entered, button("Pair", () => attempt(async () => {
        await api("/messages/pair", { method: "POST", json: { code: entered.value.trim() } });
        entered.value = "";
        await app.refresh();
      }))),
      el("div", { class: "row" }, name, button("Save name", () => app.send("/messages/name", { name: name.value }))));

    return {
      update(data) {
        set(name, data.name);
        redraw(inbox, data.inbox, async () => {
          const rows = await Promise.all(data.inbox.map(async (m) => el("div", { class: "item" },
            m.has_picture ? thumbnail(await api("/messages/inbox/" + m.id + "/image")) : null,
            el("div", { class: "grow" }, m.text, el("small", {}, m.from + " · " + ago(m.at))),
            button("Dismiss", () => app.send("/messages/inbox/" + m.id + "/dismiss")))));
          inbox.replaceChildren(...rows);
          if (!rows.length) inbox.textContent = "Nothing waiting.";
        });
        redraw(sent, data.sent, () => {
          sent.replaceChildren(...data.sent.map((m) => el("div", { class: "item" },
            el("div", { class: "grow" }, m.text,
               el("small", {}, `to ${m.to_name} · ${ago(m.at)} · ${STATUS[m.status]}`)),
            m.status === "waiting" ? button("Unsend", () => app.send("/messages/sent/" + m.id + "/unsend")) : null)));
        });
        redraw(contacts, data.contacts, () => {
          const current = to.value;
          to.replaceChildren(...data.contacts.map((c) => el("option", { value: c.id }, c.nickname)));
          if (current) to.value = current;
          contacts.replaceChildren(...data.contacts.map((c) => el("div", { class: "item" },
            el("div", { class: "grow" }, c.nickname),
            button("Unpair", () => app.send("/messages/contacts/" + c.id, undefined, "DELETE")))));
          if (!data.contacts.length) contacts.textContent = "No panels paired yet.";
        });
      },
    };
  },
};
