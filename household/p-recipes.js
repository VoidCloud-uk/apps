import { api, q, el, head, section, item, button, act, ask, note, empty } from "/kit/ui.js";
export default (view, every, go) => {
const lines = t => t.split("\n").map(l => l.trim()).filter(Boolean); let lock;
const awake = async on => { try { if (on) lock = await navigator.wakeLock?.request("screen"); else { await lock?.release(); lock = null; } } catch {} };
async function home() {
  awake(false); const find = el("input", { type: "search", placeholder: "Search, also by ingredient", ariaLabel: "Search" }), list = el("div"); view.replaceChildren(head("Recipes", find, button("New recipe", () => edit(), "main")), section("", list));
  const load = async () => { const { recipes } = await api("GET", "/recipes" + q({ q: find.value })); list.replaceChildren(...(recipes.length ? recipes.map(r => { const i = item(button(r.title, () => open(r.id), "link")); i.querySelector(".name").append(el("div", { className: "dim small", textContent: r.about })); return i; }) : [empty(find.value ? "Nothing found." : "No recipes yet. Press New recipe to write your first.")])); }; let t; find.oninput = () => { clearTimeout(t); t = setTimeout(act(null, load), 200); }; await load();
}
async function open(id) {
  const r = await api("GET", "/recipes/" + id); awake(true);
  const tick = t => { const c = el("input", { type: "checkbox" }), l = el("label", { className: "item tick" }, c, el("span", { className: "name", textContent: t })); c.onchange = () => l.classList.toggle("done", c.checked); return l; };
  view.replaceChildren(head(r.title, button("All recipes", home), button("Change", () => edit(r)), button("Delete", async () => { if (await ask(`Delete ${r.title}? This can't be undone.`, "Delete")) { await api("DELETE", "/recipes/" + id); await home(); } }, "danger")), el("p", { className: "dim", textContent: r.about }), section("What you need", ...lines(r.needs).map(tick)), section("What to do", ...lines(r.steps).map((s, i) => tick(`${i + 1}. ${s}`)))); scrollTo(0, 0);
}
function edit(r) {
  const title = el("input", { required: true, maxLength: 120, value: r?.title || "" }), about = el("input", { maxLength: 200, value: r?.about || "", placeholder: "Such as: 4 people, 30 minutes" }), needs = el("textarea", { className: "prose", value: r?.needs || "", placeholder: "One per line" }), steps = el("textarea", { className: "prose", value: r?.steps || "", placeholder: "One step per line" }), ok = el("button", { className: "main", textContent: "Save" }), f = el("form", { className: "gap" }, el("label", { className: "field" }, "Name", title), el("label", { className: "field" }, "In short", about), el("label", { className: "field" }, "What you need", needs), el("label", { className: "field" }, "What to do", steps), el("div", { className: "row" }, ok, button("Cancel", () => r ? open(r.id) : home())));
  f.onsubmit = act(ok, async () => { const x = await api(r ? "PUT" : "POST", "/recipes" + (r ? "/" + r.id : ""), JSON.stringify({ title: title.value, about: about.value, needs: needs.value, steps: steps.value })); await open(r ? r.id : x.id); }); view.replaceChildren(head(r ? "Change recipe" : "New recipe"), section("", f)); title.focus();
}
home().catch(e => note(e.message, true));
};
