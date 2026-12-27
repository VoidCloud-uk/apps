import { api, el, head, section, bytes, meter, empty } from "/kit/ui.js";
const view = document.getElementById("view"), box = el("div", { className: "gap" }); view.append(head("Navidrome"), section("", box));
async function look() {
  let s; try { s = await api("GET", "/state"); } catch { box.replaceChildren(empty("Starting")); setTimeout(() => location.reload(), 2500); return; }
  if (typeof s?.ready !== "boolean") { location.replace("/"); return; }  // Navidrome itself answers now
  box.replaceChildren(...(!s.ready ? [el("p", { textContent: "Getting Navidrome from its makers. This happens once." }), meter(s.done / s.size, "Download"), el("p", { className: "dim small", textContent: s.error ? `It didn't work: ${s.error}. It tries again by itself.` : `${bytes(s.done)} of ${bytes(s.size)}` })] : s.folder ? [el("p", { textContent: s.error ? `It didn't start: ${s.error}. It tries again by itself.` : s.admin ? "Starting for the first time. You become the one who manages it." : "Almost there. Whoever manages this box has to open it once first." }), !s.error && s.admin && el("span", { className: "meter moving" }, el("i"))].filter(Boolean) : [el("h2", { textContent: "Where is your music?" }), el("p", { textContent: s.admin ? "Press Settings at the top right and choose a folder, such as Music." : "Whoever manages this box still has to choose the music folder." })])); setTimeout(look, 1500);
}
look();
