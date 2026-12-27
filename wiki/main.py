"""Wikipedia and other big works, kept on the box. The books come from Kiwix (kiwix.org), and kiwix-serve from Debian shows them."""
import json, os, re, shutil, subprocess, threading, time, urllib.parse, xml.etree.ElementTree as X
from kit import DATA, App, Stop, Store, Through, fetch, fetch_all
app, BOOKS, READER = App("Offline library"), DATA / "books", int(os.environ["PORT"]) + 10000; BOOKS.mkdir(exist_ok=True)
db = Store("books.json", {"have": {}, "queue": []}); FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{1,180}\.zim"); A = "{http://www.w3.org/2005/Atom}"
CATALOG = "https://opds.library.kiwix.org/catalog/v2/entries"
class Reader:
    p, lock = None, threading.Lock()
    def again(self):
        with self.lock:
            if self.p: self.p.terminate(); self.p.wait(10); self.p = None
            files = [str(BOOKS / f) for f in db.value["have"] if (BOOKS / f).is_file()]
            if not files: return
            try: self.p = subprocess.Popen([shutil.which("kiwix-serve") or "kiwix-serve", "--port", str(READER), "--address", "127.0.0.1", "--urlRootLocation", "/read", "--threads", "3", *files], stdin=subprocess.DEVNULL)
            except OSError: raise SystemExit("kiwix-serve is not installed on this box")
reader = Reader(); now = {"file": "", "done": 0, "size": 0, "speed": 0, "error": ""}; stop, wake = threading.Event(), threading.Event()

@app.on("GET", "/state")
def state(r):
    free = shutil.disk_usage(DATA).free
    return {"admin": r.admin, "free": free, "now": now if now["file"] else None, "error": now["error"], "queue": db.value["queue"], "books": [{"file": f, **b} for f, b in sorted(db.value["have"].items(), key=lambda x: x[1]["title"].lower())]}
def cut(e, k): return (e.findtext(A + k) or "").strip()
@app.on("GET", "/find")
def find(r):
    lang, kind, words = r.get("lang", "eng"), r.get("kind"), r.get("q").strip()
    if not re.fullmatch(r"[a-z]{3}|", lang) or not re.fullmatch(r"[a-z_]{0,30}", kind) or len(words) > 80: raise Stop(400, "that can't be searched")
    try: root = X.fromstring(fetch_all(CATALOG + "?" + urllib.parse.urlencode({k: v for k, v in (("count", "60"), ("lang", lang), ("category", kind), ("q", words)) if v})))
    except X.ParseError: raise Stop(502, "the catalogue can't be read right now")
    out = []
    for e in root.iter(A + "entry"):
        l = next((l for l in e.iter(A + "link") if l.get("type") == "application/x-zim"), None)
        if l is None: continue
        url = re.sub(r"\.meta4$", "", l.get("href", "")); u = urllib.parse.urlsplit(url); file = u.path.rsplit("/", 1)[-1]; size = l.get("length", "")
        if u.scheme != "https" or not (u.hostname or "").endswith("kiwix.org") or not FILE.fullmatch(file) or not size.isdigit(): continue
        out.append({"file": file, "url": url, "size": int(size), "title": cut(e, "title")[:120], "about": cut(e, "summary")[:200], "kind": cut(e, "flavour"), "articles": int(cut(e, "articleCount") or 0), "day": cut(e, "updated")[:10]})
    return {"books": out}
def admin(r):
    if not r.admin: raise Stop(403, "only an admin can do that")
@app.on("POST", "/books")
def add(r):
    admin(r); d = r.json(); f, url = d.get("file"), d.get("url"); u = urllib.parse.urlsplit(url) if isinstance(url, str) else None
    if not isinstance(f, str) or not FILE.fullmatch(f) or not u or u.scheme != "https" or not (u.hostname or "").endswith(".kiwix.org") or not u.path.endswith("/" + f) or type(d.get("size")) is not int or d["size"] < 1: raise Stop(400, "that is not a book from the catalogue")
    if d["size"] > shutil.disk_usage(DATA).free - (5 << 30): raise Stop(507, "there is not enough space for that one")
    with db:
        if f in db.value["have"] or any(b["file"] == f for b in db.value["queue"]): raise Stop(409, "you have that one already")
        db.value["queue"].append({"file": f, "url": url, "size": d["size"], "title": str(d.get("title", ""))[:120] or f, "about": str(d.get("about", ""))[:200], "kind": str(d.get("kind", ""))[:20]}); db.save()
    now["error"] = ""; wake.set(); return {"ok": True}
@app.on("DELETE", "/books/{file}")
def drop(r, f):
    admin(r)
    if not FILE.fullmatch(f): raise Stop(404, "that one is gone")
    with db: had = db.value["have"].pop(f, None); db.value["queue"] = [b for b in db.value["queue"] if b["file"] != f]; db.save()
    if now["file"] == f: stop.set()
    else: (BOOKS / (f + ".part")).unlink(missing_ok=True)
    if had: reader.again(); (BOOKS / f).unlink(missing_ok=True)
    return {"ok": True}
def get(b):
    """Goes on where it stopped, also after the box was off."""
    part = BOOKS / (b["file"] + ".part"); have = part.stat().st_size if part.exists() else 0; now.update(file=b["file"], done=have, size=b["size"], speed=0); t, n = time.time(), 0
    if have < b["size"]:
        with fetch(b["url"], {"Range": f"bytes={have}-"} if have else {}, 60) as r:
            if have and r.status != 206: have = 0
            with open(part, "ab" if have else "wb") as f:
                while c := r.read(1 << 18):
                    if stop.is_set(): return False
                    f.write(c); have += len(c); n += len(c); now["done"] = have
                    if have > b["size"]: raise Stop(502, "that file is bigger than it should be")
                    if (s := time.time() - t) > 3: now["speed"] = int(n / s); t, n = time.time(), 0
                f.flush(); os.fsync(f.fileno())
    if have != b["size"]: raise Stop(502, "the download stopped too early")
    os.replace(part, BOOKS / b["file"]); return True
def work():
    tries = 0
    while True:
        wake.clear(); q = db.value["queue"]
        if not q: wake.wait(); continue
        b = q[0]; stop.clear()
        try:
            if get(b):
                with db: db.value["queue"] = [x for x in db.value["queue"] if x["file"] != b["file"]]; db.value["have"][b["file"]] = {k: b[k] for k in ("title", "about", "kind", "size")}; db.save()
                reader.again()
            else: (BOOKS / (b["file"] + ".part")).unlink(missing_ok=True)
            tries = 0; now["error"] = ""
        except (Stop, OSError, ValueError) as e: tries += 1; now["error"] = f"{e}. It tries again by itself"; print("download:", e, flush=True); now["speed"] = 0; wake.wait(min(600, 15 * 2 ** min(tries, 6)))
        except Exception as e: tries += 1; now["error"] = "The connection was lost. It tries again by itself"; print("download:", repr(e), flush=True); now["speed"] = 0; wake.wait(min(600, 15 * 2 ** min(tries, 6)))
        now["file"] = ""
@app.through("/read")
def read(r): return Through(READER)
if __name__ == "__main__":
    if not shutil.which("kiwix-serve"): raise SystemExit("kiwix-serve is not installed on this box")
    reader.again(); threading.Thread(target=work, daemon=True).start(); app.run()
