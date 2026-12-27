// The page people see while an app from other makers is on its way. Once it runs, it answers here itself.
import { api, el, head, section, bytes, meter, empty } from "/kit/ui.js";
export function getting(title) {
  const box = el("div", { className: "gap" }); document.getElementById("view").append(head(title), section("", box));
  (async function look() {
    let s; try { s = await api("GET", "/state"); } catch { box.replaceChildren(empty("Starting")); setTimeout(() => location.replace("/"), 2500); return; }
    if (typeof s?.doing !== "string") { location.replace("/"); return; }
    const moving = el("span", { className: "meter moving" }, el("i"));
    box.replaceChildren(...(s.error ? [el("p", { textContent: `It didn't work: ${s.error}` }), el("p", { className: "dim small", textContent: "It tries again by itself." })] : s.doing === "get" ? [el("p", { textContent: `Getting ${title} from its makers. This happens once.` }), meter(s.done / s.size, "Download"), el("p", { className: "dim small", textContent: `${bytes(s.done)} of ${bytes(s.size)}` })] : [el("p", { textContent: s.doing === "unpack" ? "Unpacking" : "Starting for the first time" }), moving])); setTimeout(look, 1000);
  })();
}
