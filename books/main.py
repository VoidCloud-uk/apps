"""E-books and comics from a folder of Shared: EPUB, PDF and CBZ. The page reads them, everyone keeps their own place, and
reading apps on a phone get the same shelf (OPDS). The books themselves are never changed."""
import hashlib, html, mimetypes, os, posixpath, re, threading, time, xml.etree.ElementTree as X, zipfile
from email.utils import formatdate
from pathlib import Path
from urllib.parse import quote, unquote
from kit import DATA, App, File, Reply, Stop, Store
app, SHARED = App("Books"), os.environ.get("SHARED_DIR", ""); shelf, places = Store("shelf.json", {}), Store("places.json", {})
KINDS = {".epub": "epub", ".pdf": "pdf", ".cbz": "comic"}; MIME = {"epub": "application/epub+zip", "pdf": "application/pdf", "comic": "application/vnd.comicbook+zip"}
PICTURES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif", ".webp": "image/webp", ".svg": "image/svg+xml"}
MOST_TEXT, MOST_PICTURE = 6 << 20, 40 << 20
local = lambda t: t.rsplit("}", 1)[-1]; looking = threading.Lock(); now = {"busy": False, "seen": 0}; order = lambda s: [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", s)]

def read(z, name, most=MOST_TEXT):
    """One file from inside a book. A tiny book can claim to hold a giant one, so there is a limit."""
    try: i = z.getinfo(name)
    except KeyError: raise Stop(404, "that part is missing in this book")
    if i.file_size > most: raise Stop(413, "that part is too big")
    try:
        with z.open(i) as f: b = f.read(most + 1)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError): raise Stop(422, "this book is damaged or locked")
    if len(b) > most: raise Stop(413, "that part is too big")
    return b
def tree(raw):
    if b"<!ENTITY" in raw[:4000]: raise ValueError("entities")  # a known way to fill the memory
    return X.fromstring(raw)
def unpack(z):
    """What an EPUB says about itself: title, writer, its chapters in order, the contents page and the cover."""
    root = next((e.get("full-path") for e in tree(read(z, "META-INF/container.xml")).iter() if local(e.tag) == "rootfile"), ""); at = posixpath.dirname(root); opf = tree(read(z, root))
    path = lambda h: posixpath.normpath(posixpath.join(at, unquote((h or "").split("#")[0]))); first = lambda n: next(((e.text or "").strip() for e in opf.iter() if local(e.tag) == n and (e.text or "").strip()), "")
    items = {e.get("id"): e for e in opf.iter() if local(e.tag) == "item"}; spine = [path(items[e.get("idref")].get("href")) for e in opf.iter() if local(e.tag) == "itemref" and e.get("idref") in items]; meta = {e.get("name"): e.get("content") for e in opf.iter() if local(e.tag) == "meta" and e.get("name")}
    cover = next((e for e in items.values() if "cover-image" in (e.get("properties") or "")), None); cover = cover if cover is not None else items.get(meta.get("cover")); cover = cover if cover is not None else next((e for e in items.values() if (e.get("media-type") or "").startswith("image/") and "cover" in ((e.get("href") or "") + (e.get("id") or "")).lower()), None)
    nav = next((e for e in items.values() if "nav" in (e.get("properties") or "").split()), None); ncx = next((e for e in items.values() if e.get("media-type") == "application/x-dtbncx+xml"), None)
    writers = [(e.text or "").strip() for e in opf.iter() if local(e.tag) == "creator" and (e.text or "").strip()]
    return {"title": first("title")[:300], "by": ", ".join(writers)[:300], "series": (meta.get("calibre:series") or "")[:200], "number": (meta.get("calibre:series_index") or "")[:8], "about": re.sub(r"<[^>]+>", " ", html.unescape(first("description")))[:1500].strip(), "spine": spine, "cover": path(cover.get("href")) if cover is not None else "", "nav": path(nav.get("href")) if nav is not None else "", "ncx": path(ncx.get("href")) if ncx is not None else ""}
def contents(z, b):
    out = []
    try:
        if b["nav"]:
            top = tree(read(z, b["nav"])); nav = next((e for e in top.iter() if local(e.tag) == "nav" and "toc" in "".join(e.attrib.values())), None); base = posixpath.dirname(b["nav"])
            def walk(e, deep):
                for c in e:
                    if local(c.tag) == "a" and c.get("href"): out.append((" ".join("".join(c.itertext()).split()), c.get("href"), deep))
                    walk(c, deep + (local(c.tag) == "li"))
            if nav is not None: walk(nav, -1)
        if not out and b["ncx"]:
            base = posixpath.dirname(b["ncx"])
            def points(e, deep):
                for c in e:
                    if local(c.tag) == "navPoint":
                        t = next((x.text or "" for x in c.iter() if local(x.tag) == "text"), ""); s = next((x.get("src") for x in c.iter() if local(x.tag) == "content"), ""); out.append((" ".join(t.split()), s, deep)); points(c, deep + 1)
                    elif local(c.tag) == "navMap": points(c, deep)
            points(tree(read(z, b["ncx"])), 0)
    except (X.ParseError, ValueError, Stop) as e: print("no contents page:", e, flush=True)
    rows = []
    for t, h, deep in out[:2000]:
        f, _, mark = h.partition("#"); p = posixpath.normpath(posixpath.join(base, unquote(f)))
        if p in b["spine"]: rows.append({"text": t[:200] or "Untitled", "chapter": b["spine"].index(p), "mark": unquote(mark), "deep": max(0, min(deep, 4))})
    return rows

# --- the shelf -----------------------------------------------------------------
def look():
    """Goes through the folder. Only new and changed books are opened."""
    if not SHARED or not looking.acquire(blocking=False): return
    try:
        now.update(busy=True, seen=0); top, old, new = Path(SHARED), dict(shelf.value), {}
        for d, dirs, files in os.walk(top):
            dirs[:] = sorted(x for x in dirs if not x.startswith("."))
            for n in sorted(files):
                kind = KINDS.get(os.path.splitext(n)[1].lower())
                if not kind or n.startswith("."): continue
                p = Path(d, n)
                try: s = p.stat(); rel = str(p.relative_to(top)); rel.encode()
                except (OSError, UnicodeError): continue
                k = hashlib.sha1(rel.encode()).hexdigest()[:16]; mark = [s.st_mtime_ns, s.st_size]
                if k in old and old[k]["mark"] == mark: new[k] = old[k]; continue
                title = re.sub(r"[_\s]+", " ", os.path.splitext(n)[0]).strip(); b = {"path": rel, "kind": kind, "mark": mark, "size": s.st_size, "added": old[k]["added"] if k in old else int(s.st_mtime), "title": title, "by": "", "series": "", "number": "", "about": "", "cover": "", "bad": ""}
                try:
                    if kind == "epub":
                        with zipfile.ZipFile(p) as z:
                            m = unpack(z); b.update({x: m[x] for x in ("by", "series", "number", "about", "cover")}, title=m["title"] or title)
                            if not m["spine"]: b["bad"] = "There is no text in this book"
                            elif "META-INF/encryption.xml" in z.namelist() and any("xmlenc#aes" in (e.get("Algorithm") or "") for e in tree(read(z, "META-INF/encryption.xml")).iter()): b["bad"] = "Locked by the shop that sold it (DRM)"
                    elif kind == "comic":
                        with zipfile.ZipFile(p) as z: pages = pictures(z); b.update(cover=pages[0] if pages else "", pages=len(pages), bad="" if pages else "There are no pictures in this comic")
                except (Stop, OSError, zipfile.BadZipFile, X.ParseError, ValueError, KeyError, NotImplementedError, RuntimeError) as e: b["bad"] = "This file is damaged"; print(f"{rel}: {type(e).__name__}: {e}", flush=True)
                if not b["by"] and " - " in title and kind != "epub": b["by"], b["title"] = (x.strip() for x in title.split(" - ", 1))
                new[k] = b; now["seen"] += 1
                if now["seen"] % 50 == 0:
                    with shelf: shelf.value = {**old, **new}; shelf.save()  # a big shelf fills while you watch
        if new != shelf.value:
            with shelf: shelf.value = new; shelf.save()
    finally: now["busy"] = False; looking.release()
def pictures(z): return sorted((i.filename for i in z.infolist() if not i.is_dir() and os.path.splitext(i.filename)[1].lower() in PICTURES and not i.filename.startswith("__MACOSX") and not os.path.basename(i.filename).startswith(".")), key=order)
last = [0.0]
def fresh():
    if time.monotonic() - last[0] > 60 or not last[0]: last[0] = time.monotonic(); threading.Thread(target=look, daemon=True).start()
def need(k):
    b = shelf.value.get(k); p = Path(SHARED, b["path"]) if b and SHARED else None
    if not p or not p.is_file() or not p.resolve().is_relative_to(Path(SHARED).resolve()): raise Stop(404, "that book is gone")
    return b, p
def card(k, b, mine): return {"id": k, **{x: b[x] for x in ("title", "by", "series", "number", "kind", "added", "size", "bad")}, "cover": bool(b["cover"]), "v": b["mark"][0] % 10 ** 9, "part": mine.get(k, {}).get("part", 0), "read": mine.get(k, {}).get("at", 0), "folder": posixpath.dirname(b["path"])}
@app.on("GET", "/shelf")
def list_(r):
    fresh(); mine = places.value.get(r.user, {})
    return {"folder": bool(SHARED), "busy": now["busy"], "admin": r.admin, "home": r.h.headers.get("X-VoidCloud-Home", ""), "user": r.user, "books": [card(k, b, mine) for k, b in shelf.value.items()]}
@app.on("POST", "/look")
def again(r): last[0] = time.monotonic(); look(); return {"books": len(shelf.value)}
def picture(p, name):
    kind = PICTURES.get(os.path.splitext(name)[1].lower())
    if not kind: raise Stop(404, "that is not a picture")
    with zipfile.ZipFile(p) as z: return Reply(read(z, name, MOST_PICTURE), kind, 200, {"Cache-Control": "private, max-age=2592000"})
@app.on("GET", "/cover/{id}")
def cover(r, k):
    b, p = need(k)
    if not b["cover"]: raise Stop(404, "it has no cover")
    return picture(p, b["cover"])
@app.on("GET", "/book/{id}")
def book(r, k):
    b, p = need(k); out = {**card(k, b, places.value.get(r.user, {})), "about": b["about"], "place": places.value.get(r.user, {}).get(k)}
    if b["bad"]: return out
    with zipfile.ZipFile(p) if b["kind"] != "pdf" else open(os.devnull, "rb") as z:
        if b["kind"] == "epub": m = unpack(z); size = {i.filename: i.file_size for i in z.infolist()}; out.update(chapters=[{"path": s, "size": size.get(s, 0)} for s in m["spine"]], contents=contents(z, m))
        if b["kind"] == "comic": out["pages"] = pictures(z)
    return out
@app.on("GET", "/chapter/{id}/{n}")
def chapter(r, k, n):
    """The text as it is in the book. The page takes only what it knows from it, see app.js."""
    b, p = need(k)
    if b["kind"] != "epub": raise Stop(404, "it has no chapters")
    with zipfile.ZipFile(p) as z:
        s = unpack(z)["spine"]
        if not n.isdigit() or int(n) >= len(s): raise Stop(404, "no such chapter")
        raw = read(z, s[int(n)]); m = re.search(rb"encoding=[\"']([A-Za-z0-9_-]+)", raw[:200])
        try: t = raw.decode(m[1].decode() if m else "utf-8-sig")
        except (LookupError, UnicodeError): t = raw.decode("utf-8", "replace")
        return {"path": s[int(n)], "text": t}
@app.on("GET", "/picture/{id}/{path}")
def inside(r, k, path): return picture(need(k)[1], path)
@app.on("GET", "/file/{id}")
def whole(r, k): b, p = need(k); return File(p) if b["kind"] == "pdf" and r.get("read") else File(p, p.name)
@app.on("PUT", "/place/{id}")
def place(r, k):
    """{"chapter", "at": 0-1 in it, "part": 0-1 of the whole book}"""
    need(k); d = r.json(); ok = lambda v: type(v) in (int, float) and 0 <= v <= 1
    if d.get("forget") is True:
        with places: places.value.get(r.user, {}).pop(k, None); places.save()
        return {"ok": True}
    if type(d.get("chapter")) is not int or not 0 <= d["chapter"] < 100000 or not ok(d.get("at")) or not ok(d.get("part")): raise Stop(400, "that is not a place")
    with places: mine = places.value.setdefault(r.user, {}); mine[k] = {"chapter": d["chapter"], "in": round(d["at"], 4), "part": round(d["part"], 4), "at": int(time.time())}; places.save()
    return {"ok": True}

# --- reading apps on phones (OPDS) ------------------------------------------------
E = lambda s: html.escape(re.sub(r"[^\t\n\r -\ud7ff\ue000-\ufffd]", "", str(s)), True)
def feed(title, me, entries, more=""):
    return Reply(f'<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom" xmlns:opds="http://opds-spec.org/2010/catalog"><id>urn:voidcloud:books:{E(me)}</id><title>{E(title)}</title><updated>{time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}</updated><link rel="self" href="{E(me)}" type="application/atom+xml;profile=opds-catalog"/><link rel="start" href="/opds" type="application/atom+xml;profile=opds-catalog;kind=navigation"/><link rel="search" href="/opds/search.xml" type="application/opensearchdescription+xml"/>{more}{"".join(entries)}</feed>', "application/atom+xml;profile=opds-catalog; charset=utf-8")
@app.programs(lambda method, path: method in ("GET", "HEAD") and (path == "/opds" or path.startswith("/opds/")))
def opds(h, path, user, admin):
    from urllib.parse import parse_qs, urlsplit
    if not user: raise Stop(403, "log in first")
    fresh(); q = parse_qs(urlsplit(h.path).query); parts = path.strip("/").split("/")[1:]; good = {k: b for k, b in shelf.value.items() if not b["bad"]}; iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
    if parts[:1] == ["cover"] and len(parts) == 2: return cover(None, parts[1])
    if parts[:1] == ["get"] and len(parts) >= 2: b, p = need(parts[1]); return File(p, p.name)
    if parts == ["search.xml"]: return Reply('<?xml version="1.0" encoding="utf-8"?><OpenSearchDescription xmlns="http://a9.com/-/spec/opensearch/1.1/"><ShortName>Books</ShortName><Description>Search your books</Description><Url type="application/atom+xml" template="/opds/search?q={searchTerms}"/></OpenSearchDescription>', "application/opensearchdescription+xml")
    if not parts:
        rooms = [("new", "Newest first"), ("all", "By title"), ("writers", "By writer"), ("reading", "You are reading")]
        return feed("Books", "/opds", [f'<entry><id>urn:voidcloud:{a}</id><title>{t}</title><updated>{iso(time.time())}</updated><link rel="subsection" href="/opds/{a}" type="application/atom+xml;profile=opds-catalog"/></entry>' for a, t in rooms])
    if parts == ["writers"]: return feed("By writer", "/opds/writers", [f'<entry><id>urn:voidcloud:by:{E(quote(w))}</id><title>{E(w)}</title><updated>{iso(time.time())}</updated><link rel="subsection" href="/opds/by?q={E(quote(w))}" type="application/atom+xml;profile=opds-catalog"/></entry>' for w in sorted({b["by"] for b in good.values() if b["by"]}, key=str.lower)])
    words = (q.get("q") or [""])[0]; mine = places.value.get(user, {}); name = parts[0]
    if name == "new": some = sorted(good.items(), key=lambda x: -x[1]["added"])
    elif name == "all": some = sorted(good.items(), key=lambda x: order(x[1]["title"]))
    elif name == "by": some = sorted(((k, b) for k, b in good.items() if b["by"] == words), key=lambda x: order(x[1]["series"] + " " + x[1]["number"] + x[1]["title"]))
    elif name == "reading": some = sorted(((k, b) for k, b in good.items() if 0 < mine.get(k, {}).get("part", 0) < .99), key=lambda x: -mine[x[0]]["at"])
    elif name == "search": some = [(k, b) for k, b in good.items() if all(w in f"{b['title']} {b['by']} {b['series']}".lower() for w in words.lower().split())]
    else: raise Stop(404, "not found")
    try: page = max(0, int((q.get("page") or ["0"])[0]))
    except ValueError: page = 0
    here = lambda n: f"/opds/{name}?page={n}" + (f"&q={quote(words)}" if words else ""); more = f'<link rel="next" href="{E(here(page + 1))}" type="application/atom+xml;profile=opds-catalog"/>' if len(some) > page * 50 + 50 else ""
    return feed("Books", here(page), [f'<entry><id>urn:voidcloud:book:{k}</id><title>{E(b["title"])}</title><updated>{iso(b["added"])}</updated>' + (f'<author><name>{E(b["by"])}</name></author>' if b["by"] else "") + (f'<summary>{E(b["about"][:500])}</summary>' if b["about"] else "") + (f'<link rel="http://opds-spec.org/image" href="/opds/cover/{k}" type="{PICTURES.get(os.path.splitext(b["cover"])[1].lower(), "image/jpeg")}"/>' if b["cover"] else "") + f'<link rel="http://opds-spec.org/acquisition" href="/opds/get/{k}/{E(quote(posixpath.basename(b["path"])))}" type="{MIME[b["kind"]]}"/></entry>' for k, b in some[page * 50:page * 50 + 50]], more)
if __name__ == "__main__": app.run()
