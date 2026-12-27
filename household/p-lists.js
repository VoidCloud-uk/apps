import { api, el, head, button, ask, act, note, empty } from "/kit/ui.js";
export default (view, every, go) => {
const tabs = el("nav", { className: "tabs", ariaLabel: "Lists" }), rows = el("div"), text = el("input", { className: "grow", placeholder: "Add something", ariaLabel: "Add something", maxLength: 300 }), add = el("button", { className: "main", textContent: "Add" }), form = el("form", { className: "row" }, text, add), tools = el("div", { className: "row end" });
let lists = [], at = localStorage.list, seen = "";
view.append(head("Lists", button("New list", async () => { const name = await ask("Name for the new list", "Create list", ""); if (name) { at = (await api("POST", "/lists", JSON.stringify({ name }))).id; await load(true); } })), el("section", {}, tabs, form, rows, tools));
form.onsubmit = act(add, async () => { if (!text.value.trim()) return; await api("POST", `/lists/${at}/items`, JSON.stringify({ text: text.value })); text.value = ""; await load(); text.focus(); });
async function load(force) { lists = (await api("GET", "/lists")).lists; const now = JSON.stringify(lists); if (now === seen && !force) return; seen = now; draw(); }
function draw() {
  const l = lists.find(x => x.id === at) || lists[0]; form.hidden = tabs.hidden = !l; tools.replaceChildren(); if (!l) return rows.replaceChildren(empty("No lists yet. Make one, such as Shopping.")); at = localStorage.list = l.id;
  tabs.replaceChildren(...lists.map(x => { const left = x.items.filter(i => !i.done).length, b = el("a", { href: "#", textContent: x.name + (left ? ` (${left})` : "") }); if (x === l) b.setAttribute("aria-current", "page"); b.onclick = e => { e.preventDefault(); at = x.id; draw(); }; return b; }));
  rows.replaceChildren(...(l.items.length ? [...l.items].sort((a, b) => a.done - b.done).map(i => { const c = el("input", { type: "checkbox", checked: i.done }); c.onchange = act(c, async () => { await api("PUT", `/lists/${l.id}/items/${i.id}`, JSON.stringify({ done: c.checked })); await load(true); }); return el("label", { className: "item tick" + (i.done ? " done" : "") }, c, el("span", { className: "name", textContent: i.text }), i.by && el("span", { className: "dim small", textContent: i.by })); }) : [empty("Nothing on this list.")]));
  tools.append(...[l.items.some(i => i.done) && button("Remove ticked", async () => { await api("POST", `/lists/${l.id}/clear`); await load(); }), button("Delete list", async () => { if (await ask(`Delete the list ${l.name}? This can't be undone.`, "Delete list")) { await api("DELETE", "/lists/" + l.id); await load(); } })].filter(Boolean));
}
load(true).catch(e => note(e.message, true)); every(4000, load);
};
