import { api, el, button, act, note, empty, every } from "/kit/ui.js";
const view = document.getElementById("view"), PAGES = [["today", "Today"], ["events", "Calendar"], ["tasks", "Tasks"], ["lists", "Lists"], ["chores", "Chores"], ["money", "Money"], ["recipes", "Recipes"]], open = {}, tabs = el("nav", { className: "tabs hometabs", ariaLabel: "Parts of Household" });
const iso = d => new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10), noon = t => new Date(t + "T12:00"), days = t => Math.round((noon(t) - noon(iso(new Date()))) / 864e5), go = p => { location.hash = "/" + p; };
const soon = t => { const n = days(t); return n < -1 ? `${-n} days late` : n === -1 ? "1 day late" : n === 0 ? "today" : n === 1 ? "tomorrow" : noon(t).toLocaleDateString([], { weekday: "long" }); };
const falls = (e, d) => { const s = iso(d); if (s < e.day) return false; if (s === e.day) return true; const f = noon(e.day), last = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate(), day = Math.min(f.getDate(), last); return e.repeat === "week" ? d.getDay() === f.getDay() : e.repeat === "month" ? d.getDate() === day : e.repeat === "year" ? d.getMonth() === f.getMonth() && d.getDate() === day : false; };

// The first page: what matters today, from every part.
function today(view, every) {
  const hour = new Date().getHours(), body = el("div", { className: "homecards" }); let seen = "";
  view.append(el("div", { className: "head" }, el("div", { className: "grow" }, el("h1", { textContent: hour < 5 ? "Good night" : hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening" }), el("p", { className: "dim", textContent: new Date().toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" }) }))), body);
  const post = (p, d) => async () => { await api("POST", p, JSON.stringify(d)); await load(true); };
  const row = (name, about, end, late) => el("div", { className: "item" }, el("div", { className: "name" }, name, about && el("div", { className: "small " + (late ? "bad" : "dim"), textContent: about })), end);
  const card = (id, title, rows, none) => el("section", { className: "panel" }, el("div", { className: "row" }, el("h2", { className: "grow", textContent: title }), el("a", { href: "#/" + id, className: "small", textContent: "Open" })), ...(rows.length ? rows : [empty(none)]));
  async function load(force) {
    const d = await api("GET", "/today"), now = JSON.stringify(d) + iso(new Date()); if (now === seen && !force) return; seen = now; const next = [], n = new Date();
    for (let i = 0; i < 8 && next.length < 6; i++) { const day = new Date(n.getFullYear(), n.getMonth(), n.getDate() + i, 12); for (const e of d.events.filter(e => falls(e, day)).sort((a, b) => a.time.localeCompare(b.time))) next.push(row(e.text, [soon(iso(day)), e.time].filter(Boolean).join(", "))); }
    const last = d.board.columns.length - 1, due = d.board.cards.filter(c => c.column !== last && c.due && days(c.due) < 8).sort((a, b) => a.due.localeCompare(b.due)), more = d.board.cards.filter(c => c.column !== last).length - due.length;
    const chores = d.chores.filter(c => c.due && days(c.due) < 3).sort((a, b) => a.due.localeCompare(b.due)), owed = d.pots.flatMap(p => p.pay.map(x => row(`${x.from} pays ${x.to}`, p.name, el("span", { className: "num", textContent: p.sign + (x.cents / 100).toFixed(2) }))));
    body.replaceChildren(card("events", "Coming up", next.slice(0, 6), "Nothing this week."),
      card("tasks", "Tasks", [...due.slice(0, 6).map(c => row(c.title, [soon(c.due), c.who].filter(Boolean).join(", "), button("Done", post(`/cards/${c.id}/move`, { column: last })), days(c.due) < 0)), ...(due.length && more > 0 ? [el("p", { className: "dim small", textContent: `${more} more for later` })] : [])], more > 0 ? `${more} open, none due this week.` : "Nothing to do."),
      card("chores", "Chores", chores.slice(0, 6).map(c => row(c.text, [soon(c.due), c.who[c.turn % c.who.length]].filter(Boolean).join(", "), button("Done", post(`/chores/${c.id}/done`, { day: iso(new Date()) }), days(c.due) <= 0 ? "main" : ""), days(c.due) < 0)), "Everything is done."),
      card("lists", "Lists", d.lists.slice(0, 6).map(l => { const left = l.items.filter(i => !i.done).length, b = button(l.name, async () => { localStorage.list = l.id; go("lists"); }, "link"); return row(b, "", el("span", { className: "num dim", textContent: left ? `${left} to go` : "done" })); }), "No lists yet."),
      owed.length > 0 ? card("money", "Money", owed.slice(0, 5), "") : "");
  }
  load(true).catch(e => note(e.message, true)); every(5000, load);
}

// Every part stays as you left it. Only the one you look at asks for news.
async function show() {
  const id = PAGES.find(p => location.hash === "#/" + p[0])?.[0] || "today"; localStorage.part = id;
  for (const a of tabs.children) a.dataset.id === id ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  tabs.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest", inline: "center" });
  const known = open[id]; if (!known) {
    const box = el("div", { className: "part" }), again = []; open[id] = { box, again }; box.hidden = true; view.append(box); const own = (ms, fn) => { again.push(fn); every(ms, async () => { if (!box.hidden) await fn(); }); };
    try { (id === "today" ? today : (await import(`/kit/p-${id}.js`)).default)(box, own, go); } catch (e) { delete open[id]; box.remove(); throw e; }
  }
  for (const [k, p] of Object.entries(open)) p.box.hidden = k !== id; scrollTo(0, 0); if (known) for (const f of known.again) f().catch?.(() => {});
}
tabs.append(...PAGES.map(([id, textContent]) => { const a = el("a", { href: "#/" + id, textContent }); a.dataset.id = id; return a; })); view.append(tabs);
addEventListener("hashchange", act(null, show)); if (!location.hash && PAGES.some(p => p[0] === localStorage.part)) history.replaceState(null, "", "#/" + localStorage.part); act(null, show)();
