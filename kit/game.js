// The page of a game server, see game.py. import { game } from "/kit/game.js"; game();
import { api, el, section, button, act, ask, note, empty, every, ago, bytes, copyText, toggle, output, meter, upload } from "/kit/ui.js";
export function game() {
  const view = document.getElementById("view"), top = el("div"), tabs = el("nav", { className: "tabs", ariaLabel: "Parts of this page" }), body = el("div", { className: "tabbody" }), enc = encodeURIComponent; let s = {}, tab = "", seen = "", live = null;
  const post = (p, d = {}) => api("POST", p, JSON.stringify(d)), option = async d => { const r = await api("PUT", "/options", JSON.stringify(d)); await load(true); note(r.restarted ? "Saved. The server starts again with it" : "Saved"); };
  const WORDS = { on: "Ready to play", starting: "Starting", getting: "Getting ready", bad: "It has a problem", off: "Turned off", agree: "Not set up yet" }, line = (t, d, b) => el("div", { className: "item" }, el("div", { className: "name" }, t, d && el("div", { className: "dim small", textContent: d })), b);
  view.append(top, tabs, body);
  function drawTop() {
    const lamp = el("i", { className: "lamp " + (s.state === "on" ? "on" : s.state === "bad" ? "off" : s.state === "off" || s.state === "agree" ? "" : "zzz") }), off = s.state === "off" || s.state === "bad";
    top.replaceChildren(el("div", { className: "gamehead" }, el("div", { className: "grow" }, el("h1", { textContent: s.title }), el("p", {}, lamp, s.busy || WORDS[s.state], s.state === "on" && el("span", { className: "dim", textContent: [s.counts && `${s.players.length} playing`, s.memory && `uses ${bytes(s.memory)}`].filter(Boolean).join(", ") }))),
      s.admin && s.state !== "agree" && button(off ? "Turn on" : "Turn off", async () => { if (!off && s.players.length && !await ask(`${s.players.map(p => p.name).join(", ")} ${s.players.length > 1 ? "are" : "is"} playing now. Turn it off anyway?`, "Turn off")) return; await post("/power", { on: off }); await load(true); }, off ? "main" : "")),
      s.state === "bad" ? el("div", { className: "alert serious", textContent: s.why }) : "", s.now ? el("div", { className: "gap" }, el("p", { textContent: s.now.what }), s.now.size ? meter(s.now.done / s.now.size, "Download") : el("span", { className: "meter moving" }, el("i")), s.now.size ? el("p", { className: "dim small", textContent: `${bytes(s.now.done)} of ${bytes(s.now.size)}` }) : "") : "");
    tabs.hidden = !s.admin || s.state === "agree"; tabs.replaceChildren(...[["", "Play"], ["settings", "Settings"], s.addons && ["addons", s.addons.title], ["world", "World"], ["messages", "Messages"]].filter(Boolean).map(([id, textContent]) => { const a = el("a", { href: "#", textContent }); if (id === tab) a.setAttribute("aria-current", "page"); a.onclick = e => { e.preventDefault(); tab = id; draw(); }; return a; }));
  }
  const outside = () => { const o = s.around; if (!s.outside || s.closed || s.state !== "on" || !o) return []; const text = o.outside ? "For friends somewhere else:" : !o.allowed ? "Friends can't join from outside: an admin closed this port in VoidCloud." : o.error ? `Friends somewhere else can't join yet: ${o.error}.` : o.shared ? "Friends can't join from outside: your provider shares one address between several homes." : "Asking your router to let friends in.";
    return [el("div", { className: "gap friends" }, el("p", { textContent: text }), o.outside ? el("div", { className: "panel row address" }, el("code", { className: "grow", textContent: o.address }), button("Copy", () => copyText(o.address))) : "")]; };
  const change = f => {
    const save = async (v, back) => { try { await option({ [f.key]: v }); } catch (e) { back && back(); throw e; } };
    if (f.kind === "switch") return toggle(f.label, f.value, save, f.help);
    if (f.kind === "choice") { const have = f.options.some(o => o[0] === f.value), i = el("select", { className: "fit", ariaLabel: f.label }, ...f.options.map(([, textContent], n) => el("option", { value: n, textContent })), have ? "" : el("option", { value: "", textContent: f.value })), was = i.value = have ? f.options.findIndex(o => o[0] === f.value) : ""; i.onchange = act(null, () => save(f.options[+i.value][0], () => { i.value = was; })); return line(f.label, f.help, i); }
    return line(f.label, [f.kind === "secret" ? (f.value ? `Now: ${f.value}` : "None") : f.value, f.help].filter(Boolean).join(". "), button("Change", async () => { const v = await ask(f.label, "Save", f.value, "text", !f.least); if (v !== false && v != null) await save(v.trim()); }));
  };
  const parts = {
    "": () => {
      const on = s.state === "on", say = el("input", { placeholder: "Say something to everyone in the game", ariaLabel: "Say something to everyone in the game", maxLength: 200, className: "grow" }), ok = el("button", { textContent: "Send" }), f = el("form", { className: "row" }, say, ok), at = location.hostname + s.address;
      f.onsubmit = act(ok, async () => { if (!say.value.trim()) return; await post("/do/say", { text: say.value }); say.value = ""; note("Sent"); });
      body.replaceChildren(el("div", { className: "cols" }, el("div", {}, section("How to join", el("ol", { className: "steps" }, ...s.steps.map(textContent => el("li", { textContent }))), el("div", { className: "panel row address" }, el("code", { className: "big grow", textContent: at }), button("Copy", () => copyText(at))), el("p", { className: "dim small", textContent: "The address at home." }), ...outside())),
        section("Playing now", ...(s.players.length ? s.players.map(p => line(p.name, "since " + ago(p.since), s.admin && s.kick && button("Remove", async () => { if (await ask(`Send ${p.name} out of the game? They can come back.`, "Remove")) await post("/do/kick", { name: p.name }); }))) : [empty(!on ? "The server is not on." : s.counts ? "Nobody yet." : "This game doesn't say who is playing.")]))),
        s.admin && on && (s.buttons.length || s.say) ? section("Quick buttons", el("div", { className: "row wrap" }, ...s.buttons.map(b => button(b, async () => { await post("/do/" + enc(b)); note("Done"); }))), s.say ? f : "") : "");
    },
    settings: () => {
      const list = l => section(l.title, ...(l.names.length ? l.names.map(n => line(n, "", button("Remove", async () => { await post("/lists/" + l.key, { name: n, on: false }); await load(true); }))) : [empty(l.help)]), button("Add a player", async () => { const name = await ask("Their name in the game", "Add", ""); if (name) { await post("/lists/" + l.key, { name: name.trim(), on: true }); await load(true); } }));
      body.replaceChildren(section("The game", ...s.fields.map(change)), section("Friends", s.closed ? line("Friends can join from outside", s.closed) : toggle("Friends can join from outside", s.outside, v => option({ outside: v }), "Your router is set up by itself")), ...s.lists.map(list));
    },
    addons: () => {
      const pick = el("input", { type: "file", accept: s.addons.ending, multiple: true, hidden: true }); pick.onchange = act(null, async () => { for (const f of pick.files) await upload("/addons/" + enc(f.name), f, () => {}); await load(true); note("Added. Turn the server off and on to use it"); });
      body.replaceChildren(section(s.addons.title, el("p", { className: "dim small", textContent: s.addons.help }), ...(s.addons.files.length ? s.addons.files.map(n => line(n, "", button("Remove", async () => { if (await ask(`Remove ${n}?`, "Remove")) { await api("DELETE", "/addons/" + enc(n)); await load(true); } }))) : [empty("None yet.")]), pick, button("Add files", () => pick.click(), "main")));
    },
    world: () => {
      body.replaceChildren(section("This world", line("Size", bytes(s.size), button("Make a copy", async () => { note("Copying the world"); await post("/copies"); await load(true); note("The copy is ready"); }, "main")), toggle("A copy every night", s.daily, v => option({ daily: v }), "The last 8 copies are kept"), line("Start over", "A new world. A copy of this one is made first.", button("New world", async () => { const seed = s.seed ? await ask("A seed, if you have one", "Make a new world", "", "text", true) : await ask("Make a new world? A copy of this one is made first.", "Make a new world") ? "" : false; if (seed !== false && seed != null) { await post("/new", { seed }); await load(true); note("The new world is on its way"); } }, "danger"))),
        section("Copies", ...(s.copies.length ? s.copies.map(c => { const n = c.name.replace(/\.zip$/, ""), at = "/copies/" + enc(c.name); return line(n, bytes(c.size), el("div", { className: "row" }, button("Put back", async () => { if (await ask(`Go back to ${n}? A copy of the world as it is now is made first.`, "Put back")) { await post(at + "/back"); await load(true); note("The world is back"); } }), button("Download", () => { el("a", { href: at, download: "" }).click(); }), button("Delete", async () => { if (await ask("Delete this copy? This can't be undone.", "Delete")) { await api("DELETE", at); await load(true); } }))); }) : [empty("No copies yet.")])));
    },
    messages: () => {
      const pre = output(), text = el("input", { placeholder: "Type a command", ariaLabel: "Command", maxLength: 300, className: "grow", autocomplete: "off", spellcheck: false }), ok = el("button", { className: "main", textContent: "Send" }), f = el("form", { className: "row" }, text, ok), past = []; let n = 0; pre.className = "tall";
      f.onsubmit = act(ok, async () => { if (!text.value.trim()) return; await post("/command", { text: text.value }); past.unshift(text.value); n = 0; text.value = ""; setTimeout(live, 300); }); text.onkeydown = e => { if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return; e.preventDefault(); n = Math.max(0, Math.min(past.length, n + (e.key === "ArrowUp" ? 1 : -1))); text.value = past[n - 1] || ""; };
      live = async () => { if (tab === "messages") pre.show((await api("GET", "/messages")).lines.join("\n") || "Nothing yet."); };
      body.replaceChildren(pre, ...(s.hint ? [f, el("p", { className: "dim small", textContent: `Type ${s.hint} for all commands.` })] : [])); live();
    },
  };
  const first = () => { const [text, link] = s.agree; body.replaceChildren(section("Before you start", el("p", { textContent: text }), el("p", {}, el("a", { href: link, target: "_blank", rel: "noreferrer", textContent: link })), s.admin ? button("I agree, set it up", async () => { await post("/agree"); await load(true); }, "main") : empty("An admin has to set it up first."))); };
  function draw() { drawTop(); if (s.state === "agree") return first(); if (!s.admin || !parts[tab]) tab = ""; parts[tab](); }
  async function load(force) {
    s = await api("GET", "/state"); const { memory, now, size, ...rest } = s, mark = tab + JSON.stringify(rest), was = seen; seen = mark; if (mark === was && !force) return drawTop();
    if (!force && was && (tab === "messages" || body.contains(document.activeElement) && /INPUT|SELECT/.test(document.activeElement.tagName))) return drawTop(); draw();
  }
  load(true).catch(e => note(e.message, true)); every(3000, load); every(2000, async () => { if (tab === "messages" && live) await live(); });
}
