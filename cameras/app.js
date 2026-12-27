import { api, q, el, head, section, button, ask, act, work, note, popup, empty, every, bytes, detail, item } from "/kit/ui.js";
const view = document.getElementById("view"), send = (m, p, d) => api(m, p, JSON.stringify(d)); let leave = () => {}, info = {};
const RECORD = [["movement", "Only when something moves"], ["always", "All the time"], ["off", "Don't record"]], SENSE = [["low", "Only big movement"], ["normal", "Normal"], ["high", "Small movement too"]];
const BRANDS = [["tapo", "TP-Link Tapo or Kasa"], ["reolink", "Reolink"], ["hikvision", "Hikvision or Annke"], ["dahua", "Dahua, Amcrest or Lorex"], ["foscam", "Foscam"], ["axis", "Axis"], ["phone", "Old Android phone with the IP Webcam app"], ["other", "Something else"]];
const pick = (options, value) => { const s = el("select", {}, ...options.map(([value, textContent]) => el("option", { value, textContent }))); s.value = value ?? options[0][0]; return s; }, field = (label, input, help) => el("label", { className: "field" }, label, input, help && el("span", { className: "dim small", textContent: help }));

// Shows a camera live inside box. Gives back a function that stops it.
function live(c, box) {
  let on = true, stop = new AbortController(); const say = el("p", { className: "camsay", textContent: "Connecting" }), nap = ms => new Promise(r => setTimeout(r, ms)), look = async path => { const r = await fetch(path, { headers: { "X-App": "1" }, signal: stop.signal, cache: "no-store" }); if (!r.ok) throw Error((await r.json()).error || "No picture"); return r; };
  async function stills() {
    const img = el("img", { alt: c.name }); box.replaceChildren(img, say);
    for (let n = 0; on; n++) await new Promise((ok, no) => { img.onload = () => { say.hidden = true; setTimeout(ok, 60); }; img.onerror = () => no(Error("No picture")); img.src = `/shot/${c.id}?after=0&n=${Date.now()}`; });
  }
  async function video() {
    const Source = window.ManagedMediaSource || window.MediaSource; if (!Source) throw Error("This browser is too old to show live video");
    const v = el("video", { muted: true, autoplay: true, playsInline: true, disableRemotePlayback: true }), ms = new Source(), url = URL.createObjectURL(ms); let sb, n = 0; v.src = url; box.replaceChildren(v, say);
    try {
      await new Promise(r => ms.addEventListener("sourceopen", r, { once: true })); const done = () => new Promise((ok, no) => { if (!sb.updating) return ok(); sb.addEventListener("updateend", ok, { once: true }); sb.addEventListener("error", () => no(Error("The picture broke off")), { once: true }); });
      while (on) {
        const b = await (await look(`/live/${c.id}?after=${n}`)).arrayBuffer(), d = new DataView(b); n = d.getUint32(0); let at = 5;
        if (d.getUint8(4)) { if (sb) return; const k = d.getUint8(5), type = `video/mp4; codecs="${new TextDecoder().decode(new Uint8Array(b, 6, k))}"`; if (!Source.isTypeSupported(type)) throw Error("Your browser can't play this camera's video"); sb = ms.addSourceBuffer(type); at = 6 + k; }
        sb.appendBuffer(new Uint8Array(b, at)); await done(); const r = v.buffered; if (!r.length) continue; const end = r.end(r.length - 1);
        if (v.currentTime < r.start(r.length - 1) || end - v.currentTime > 5) v.currentTime = Math.max(r.start(r.length - 1), end - 1.2); if (v.paused) v.play().catch(() => {}); say.hidden = true;
        if (r.start(0) < end - 40) { sb.remove(0, end - 20); await done(); }
      }
    } finally { URL.revokeObjectURL(url); }
  }
  (async () => { while (on) { if (document.hidden) { await nap(800); continue; } try { await (c.kind === "video" ? video : stills)(); } catch (e) { if (!on) return; say.hidden = false; say.textContent = e.message; await nap(4000); } } })();
  const hide = () => { if (document.hidden) { stop.abort(); stop = new AbortController(); } }; document.addEventListener("visibilitychange", hide);
  return () => { on = false; stop.abort(); document.removeEventListener("visibilitychange", hide); };
}

const load = async () => info = await api("GET", "/cameras");
async function home() {
  leave(); await load(); const stops = [], grid = el("div", { className: "cams" }), marks = {};
  view.replaceChildren(head("Cameras", button("Add a camera", add, info.cameras.length ? "" : "main")), info.cameras.length ? grid : el("div", { className: "card" }, el("h2", { textContent: "No cameras yet" }), el("p", { className: "dim", textContent: "Works with most network cameras (RTSP or ONVIF) and old Android phones. Not with Ring, Blink or Nest." }), button("Find my cameras", add, "main")));
  for (const c of info.cameras) { const box = el("div", { className: "cam" }), mark = marks[c.id] = el("span", { className: "small" }); grid.append(el("div", { className: "camcard" }, box, el("div", { className: "row" }, el("strong", { className: "grow", textContent: c.name }), mark, button("Open", () => one(c.id))))); stops.push(live(c, box)); box.onclick = () => one(c.id); }
  const draw = () => info.cameras.forEach(c => { const m = marks[c.id]; if (m) { m.textContent = c.state !== "on" ? "No picture" : c.moving ? "Movement" : c.record === "off" || c.kind === "stills" ? "Live" : "Live, recording"; m.className = "small " + (c.state !== "on" ? "bad" : c.moving ? "warm" : "dim"); } }); draw();
  const t = setInterval(() => { if (!document.hidden) load().then(draw).catch(() => {}); }, 4000); leave = () => { clearInterval(t); stops.forEach(s => s()); leave = () => {}; };
}

async function one(id) {
  leave(); await load(); const c = info.cameras.find(x => x.id === id); if (!c) return home(); const screen = el("div", { className: "cam big" }), line = el("div", { className: "row" }), log = el("section"); let stop = live(c, screen), days = [], day, clips = [], now = -1;
  const showLive = () => { stop(); now = -1; stop = live(c, screen); bar(); draw(); };
  const path = i => `/clip/${id}/${day}/${clips[i][0]}`, clock = t => `${t.slice(0, 2)}:${t.slice(2, 4)}`;
  function play(i) {
    if (!clips[i]) return showLive(); stop(); stop = () => {}; now = i; const v = el("video", { src: path(i), controls: true, autoplay: true, muted: true, playsInline: true }); v.onended = () => play(i + 1); v.onerror = () => note("This recording can't be played", true); screen.replaceChildren(v); bar(); draw();
  }
  const next = (from, by) => { for (let i = from + by; clips[i]; i += by) if (clips[i][1]) return i; return -1; };
  function bar() {
    if (now < 0) return line.replaceChildren(el("span", { className: "grow", textContent: "Live" }), button("Full screen", async () => { const v = screen.querySelector("video, img"); if (screen.requestFullscreen) await screen.requestFullscreen(); else v?.webkitEnterFullscreen?.(); }));
    const a = next(now, -1), b = next(now, 1); line.replaceChildren(el("span", { className: "grow", textContent: `${day}, ${clock(clips[now][0])}${clips[now][1] ? ", movement" : ""}` }), a >= 0 && button("Earlier movement", async () => play(a)), b >= 0 && button("Next movement", async () => play(b)), el("a", { className: "button", href: path(now) + "?save=1", textContent: "Save" }), button("Back to live", async () => showLive(), "main"));
    [...line.childNodes].forEach(n => n.nodeType === 3 && n.remove());
  }
  function draw() {
    const rows = {}; clips.forEach((x, i) => (rows[x[0].slice(0, 2)] ||= []).push([+x[0].slice(2, 4) + +x[0].slice(4) / 60, x[1], i])); const choose = el("select", { ariaLabel: "Day" }, ...days.map(d => el("option", { value: d, textContent: new Date(d + "T12:00").toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" }) }))); if (day) choose.value = day; choose.onchange = act(choose, () => open(choose.value));
    log.replaceChildren(el("div", { className: "head" }, el("h2", { textContent: "Recordings" }), days.length > 0 && choose), ...(days.length ? [clips.length ? el("div", { className: "dayrows" }, ...Object.keys(rows).sort().reverse().map(h => { const r = el("button", { type: "button", className: "hour", ariaLabel: `Hour ${h}, ${rows[h].length} recordings` }, ...rows[h].map(([m, moved, i]) => { const e = el("i", { className: (moved ? "moved" : "") + (i === now ? " now" : "") }); e.style.left = m / 60 * 100 + "%"; return e; })); r.onclick = e => { const b = r.getBoundingClientRect(), at = e.clientX ? (e.clientX - b.left) / b.width * 60 : 0; play(rows[h].reduce((x, y) => Math.abs(y[0] - at) < Math.abs(x[0] - at) ? y : x)[2]); }; return el("div", { className: "row" }, el("span", { className: "num", textContent: h + ":00" }), r); })) : empty("Nothing was recorded that day."), el("p", { className: "dim small", textContent: `Press a mark to play that minute. Bright ones have movement. Kept for ${info.days} days.` })] : [empty(c.kind === "stills" ? "Cameras that send single pictures can be watched, but not recorded." : c.record === "off" ? "Recording is off for this camera." : "Nothing yet. The first recording appears a minute after something happens.")]));
  }
  async function open(d) { day = d; clips = d ? (await api("GET", `/clips/${id}/${d}`)).clips : []; now = -1; draw(); }
  const options = () => {
    const name = el("input", { value: c.name, required: true, maxLength: 60 }), rec = pick(RECORD, c.record), sense = pick(SENSE, c.sense), tell = el("input", { type: "checkbox", checked: c.tell, disabled: !info.push }), ok = el("button", { className: "main", textContent: "Save" }), form = el("form", { className: "stack" }, field("Name", name), c.kind === "video" && field("Record", rec), c.kind === "video" && field("Movement", sense, "Rain, or a light switched on, counts too."), c.kind === "video" && el("label", { className: "check" }, tell, info.push ? "Alert my phone when something moves" : "Alert my phone (first add an ntfy address in this app's settings in VoidCloud)"), el("p", { className: "dim small", textContent: c.url }), ok, detail("Remove", button("Remove this camera", async () => { if (await ask(`Remove ${c.name} and all its recordings? This can't be undone.`, "Remove")) { await api("DELETE", "/cameras/" + id); close(); await home(); } }, "danger"))), close = popup(c.name, form); close.box.classList.add("small-popup");
    form.onsubmit = act(ok, async () => { await send("PUT", "/cameras/" + id, { name: name.value, record: rec.value, sense: sense.value, tell: tell.checked }); close(); note("Saved"); await one(id); });
  };
  view.replaceChildren(head(c.name, button("All cameras", home), button("Options", async () => options())), screen, line, log); bar(); draw();
  const fresh = async () => { const d = (await api("GET", "/days/" + id)).days; if (d[0] !== days[0] || day === d[0]) { days = d; if (!day || day === d[0]) { const old = clips.length, was = now; day = d[0]; clips = d[0] ? (await api("GET", `/clips/${id}/${d[0]}`)).clips : []; now = was; if (clips.length !== old || !old) draw(); } } };
  const t = setInterval(() => { if (!document.hidden) fresh().catch(() => {}); }, 20000); leave = () => { clearInterval(t); stop(); leave = () => {}; }; await fresh();
}

async function add() {
  const name = el("input", { required: true, maxLength: 60, placeholder: "Front door" }), brand = pick(BRANDS), ip = el("input", { placeholder: "192.168.1.50", autocapitalize: "none", required: true }), user = el("input", { autocomplete: "off", autocapitalize: "none" }), word = el("input", { type: "password", autocomplete: "new-password" }), url = el("input", { placeholder: "rtsp://name:password@192.168.1.50/stream", autocapitalize: "none" }), rec = pick(RECORD), ok = el("button", { className: "main", textContent: "Add it" }), found = el("div", { className: "row" }), hint = el("p", { className: "dim small" });
  const easy = el("div", { className: "stack" }, field("Address", ip), found, field("User name", user), field("Password", word)), hard = field("Video address", url, "Search the web for your camera's name and RTSP. JPEG and MJPEG addresses work too."), HINT = { tapo: "In the Tapo app: camera settings, Advanced, Camera Account. Make a name and password there and use them here.", reolink: "Turn on RTSP in the Reolink app: Settings, Network, Advanced, Server Settings.", hikvision: "Use the camera's own name and password.", dahua: "Use the camera's own name and password.", foscam: "Use the camera's own name and password.", axis: "Use the camera's own name and password.", phone: "Install IP Webcam on the phone, press Start server, and use the address it shows.", other: "" };
  const change = () => { const o = brand.value === "other"; easy.hidden = ip.disabled = o; hard.hidden = !o; url.required = o; hint.textContent = HINT[brand.value]; }; brand.onchange = change; change();
  const search = button("Search my network", async () => { const r = await work("Looking for cameras", () => api("GET", "/look")); found.replaceChildren(...(r.found.length ? r.found.map(f => button(f.ip + (f.used ? " (added)" : ""), () => { ip.value = f.ip; })) : [empty("Found none. Is video turned on in the camera's settings?")])); if (r.found.length === 1) ip.value = r.found[0].ip; }); found.append(search);
  const form = el("form", { className: "stack" }, field("Name", name), field("Brand", brand), hint, easy, hard, field("Record", rec), ok), close = popup("Add a camera", form); close.box.classList.add("small-popup"); name.focus();
  form.onsubmit = act(ok, async () => { const d = { name: name.value, record: rec.value, ...(brand.value === "other" ? { url: url.value.trim() } : { ip: ip.value.trim(), brand: brand.value, user: user.value, word: word.value }) }; const r = await work("Trying the camera", () => send("POST", "/cameras", d)); close(); note("Your camera works"); await one(r.id); });
}
home().catch(e => note(e.message, true));
