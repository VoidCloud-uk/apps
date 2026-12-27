import json, re
from urllib.parse import quote
from kit import App, Stop, Store, Stream, fetch, fetch_all, text
app, db = App("Radio"), Store("stations.json", [])
API, seen = "https://all.api.radio-browser.info/json/stations/", {}
def tidy(s): return {"id": s["stationuuid"], "name": str(s["name"]).strip()[:120] or "No name", "url": s["url_resolved"], "about": ", ".join(x for x in (s.get("country", ""), s.get("codec", ""), f"{s['bitrate']} kbit/s" if s.get("bitrate") else "") if x)[:120]}
@app.on("GET", "/stations")
def mine(r): return {"stations": [{k: s[k] for k in ("id", "name", "about")} for s in db.value]}
@app.on("GET", "/search")
def search(r):
    by = r.get("by", "name"); words = r.get("q").strip()[:80]
    if by not in ("name", "tag", "country"): raise Stop(400, "search by name, tag or country")
    try: found = json.loads(fetch_all(f"{API}search?{by}={quote(words)}&hidebroken=true&order=votes&reverse=true&limit=60"))
    except ValueError: raise Stop(502, "the list of stations did not answer properly")
    out = [tidy(s) for s in found if not s.get("hls") and s.get("url_resolved")]
    if len(seen) > 2000: seen.clear()
    seen.update({s["id"]: s for s in out}); return {"stations": [{k: s[k] for k in ("id", "name", "about")} for s in out]}
def find(i):
    s = next((s for s in db.value if s["id"] == i), None) or seen.get(i)
    if not s: raise Stop(404, "search for that station again")
    return s
@app.on("POST", "/stations/{id}")
def keep(r, i):
    with db:
        if len(db.value) >= 300: raise Stop(409, "that is a lot of stations. Remove one first")
        if not any(s["id"] == i for s in db.value): db.value.append(find(i)); db.save()
    return {"ok": True}
@app.on("POST", "/own")
def own(r):
    d = r.json(); url = text(d, "url", 1000)
    if not re.fullmatch(r"https?://[^\s/]+(/\S*)?", url): raise Stop(400, "that is not a web address")
    import secrets
    with db: db.value.append({"id": "own-" + secrets.token_hex(6), "name": text(d, "name", 80), "url": url, "about": "Your own"}); db.save(); return {"ok": True}
@app.on("DELETE", "/stations/{id}")
def drop(r, i):
    with db: db.value[:] = [s for s in db.value if s["id"] != i]; db.save(); return {"ok": True}
@app.on("GET", "/play/{id}")
def play(r, i):
    url = find(i)["url"]
    for _ in range(3):  # many stations give a small playlist first
        a = fetch(url); kind = a.headers.get_content_type()
        if "mpegurl" not in kind and "scpls" not in kind: return Stream(a)
        with a: m = re.search(r"https?://\S+", a.read(65536).decode("utf-8", "replace"))
        if not m or "#EXT-X" in m.string: break
        url = m[0]
    raise Stop(502, "this station uses a kind of stream the box can't pass on")
app.run()
