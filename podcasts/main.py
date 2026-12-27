import json, re, secrets, threading, time
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import quote
from xml.etree import ElementTree
from kit import App, Stop, Store, Stream, fetch, fetch_all, text
app, db = App("Podcasts"), Store("podcasts.json", {"shows": [], "at": {}})
feeds, NS = {}, "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
plain = lambda t, most: " ".join(unescape(re.sub(r"<[^>]*>", " ", t or "")).split())[:most]
def seconds(t):
    try: n = 0; [n := n * 60 + int(float(p)) for p in (t or "0").strip().split(":")]; return n
    except ValueError: return 0
def when(t):
    try: return int(parsedate_to_datetime(t).timestamp())
    except (TypeError, ValueError, IndexError): return 0
def read(url):
    raw = fetch_all(url, 12 << 20)
    if b"<!ENTITY" in raw[:4096]: raise Stop(502, "that is not a podcast")
    try: c = ElementTree.fromstring(raw).find("channel")
    except ElementTree.ParseError: c = None
    if c is None: raise Stop(502, "that is not a podcast")
    out = []
    for x in c.iter("item"):
        e = x.find("enclosure")
        if e is None or not e.get("url"): continue
        out.append({"id": __import__("hashlib").sha256((x.findtext("guid") or e.get("url")).encode()).hexdigest()[:16], "title": plain(x.findtext("title"), 200) or "No title", "about": plain(x.findtext("description") or x.findtext(NS + "summary"), 400), "when": when(x.findtext("pubDate")), "length": seconds(x.findtext(NS + "duration")), "url": e.get("url")})
        if len(out) >= 300: break
    return {"title": plain(c.findtext("title"), 120) or "Podcast", "episodes": out}
def feed(s, fresh=False):
    old = feeds.get(s["id"])
    if old and not fresh and time.time() - old[0] < 1800: return old[1]
    try: f = read(s["url"])
    except Stop:
        if old: return old[1]
        raise
    if len(feeds) > 12: feeds.pop(next(iter(feeds)))
    feeds[s["id"]] = (time.time(), f); return f
def show(i):
    s = next((s for s in db.value["shows"] if s["id"] == i), None)
    if not s: raise Stop(404, "you no longer follow that one")
    return s
@app.on("GET", "/shows")
def shows(r): return {"shows": [{k: s[k] for k in ("id", "title", "by")} for s in db.value["shows"]]}
@app.on("GET", "/search")
def search(r):
    try: found = json.loads(fetch_all(f"https://itunes.apple.com/search?media=podcast&limit=25&term={quote(r.get('q').strip()[:80])}"))["results"]
    except (ValueError, KeyError): raise Stop(502, "the list of podcasts did not answer properly")
    return {"found": [{"title": str(p.get("collectionName", ""))[:120], "by": str(p.get("artistName", ""))[:120], "url": p["feedUrl"]} for p in found if p.get("feedUrl")]}
@app.on("POST", "/shows")
def follow(r):
    d = r.json(); url = text(d, "url", 2000)
    if any(s["url"] == url for s in db.value["shows"]): raise Stop(409, "you already follow this one")
    if len(db.value["shows"]) >= 200: raise Stop(409, "that is a lot of podcasts. Remove one first")
    s = {"id": secrets.token_hex(6), "url": url, "by": text(d, "by", 120, False)}; f = read(url); s["title"] = f["title"]; feeds[s["id"]] = (time.time(), f)
    with db: db.value["shows"].append(s); db.save(); return {"id": s["id"]}
@app.on("DELETE", "/shows/{id}")
def drop(r, i):
    with db: db.value["shows"].remove(show(i)); feeds.pop(i, None); db.value["at"] = {k: v for k, v in db.value["at"].items() if not k.startswith(i + "/")}; db.save(); return {"ok": True}
@app.on("GET", "/shows/{id}")
def one(r, i): s = show(i); f = feed(s, r.get("fresh") == "1"); return {"title": f["title"], "episodes": [{**{k: v for k, v in e.items() if k != "url"}, "at": db.value["at"].get(f"{i}/{e['id']}", [0, 0])} for e in f["episodes"]]}
@app.on("POST", "/shows/{id}/{episode}/at")
def at(r, i, e):
    d = r.json(); a, n = d.get("at"), d.get("length"); show(i)
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 1e6 for v in (a, n)): raise Stop(400, "at and length must be numbers")
    with db:
        db.value["at"][f"{i}/{e[:32]}"] = [int(a), int(n)]
        while len(db.value["at"]) > 3000: db.value["at"].pop(next(iter(db.value["at"])))
        db.save(); return {"ok": True}
@app.on("GET", "/play/{id}/{episode}")
def play(r, i, e):
    x = next((x for x in feed(show(i))["episodes"] if x["id"] == e), None)
    if not x: raise Stop(404, "that episode is gone")
    want = r.h.headers.get("Range", ""); return Stream(fetch(x["url"], {"Range": want} if re.fullmatch(r"bytes=\d*-\d*", want) else {}))
app.run()
