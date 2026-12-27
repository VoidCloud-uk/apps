import re, secrets
from datetime import date
from kit import Stop, Store, text
from house import app, on_home
db = Store("money.json", [])  # pots: each with its own people, such as "Holiday"
def pot(i):
    p = next((p for p in db.value if p["id"] == i), None)
    if not p: raise Stop(404, "that was deleted")
    return p
def head(d):
    who = d.get("people")
    if not isinstance(who, list) or not 2 <= len(who) <= 30 or not all(isinstance(w, str) and 0 < len(w.strip()) <= 40 for w in who): raise Stop(400, "name at least two people")
    who = [w.strip() for w in who]
    if len(set(who)) < len(who): raise Stop(400, "two people have the same name")
    return {"name": text(d, "name", 60), "sign": text(d, "sign", 4), "people": who}
def entry(d, p):
    cents, by, for_ = d.get("cents"), d.get("by"), d.get("for")
    if isinstance(cents, bool) or not isinstance(cents, int) or not 0 < cents < 10 ** 10: raise Stop(400, "that is not an amount")
    if by not in p["people"] or not isinstance(for_, list) or not for_ or not all(isinstance(x, str) for x in for_) or set(for_) - set(p["people"]) or len(set(for_)) < len(for_): raise Stop(400, "choose who paid, and for whom")
    try: day = str(date.fromisoformat(str(d.get("day", ""))))
    except ValueError: raise Stop(400, "choose a day")
    return {"text": text(d, "text", 120), "cents": cents, "by": by, "for": for_, "day": day, "back": d.get("back") is True}
def sums(p):
    """What everyone is up or down, in cents. They always add up to zero: what can't be split evenly goes to the first ones."""
    out = dict.fromkeys(p["people"], 0)
    for e in p["entries"]:
        out[e["by"]] += e["cents"]; each, rest = divmod(e["cents"], len(e["for"])); first = sum(e["id"].encode()) % len(e["for"])
        for k, w in enumerate(e["for"]): out[w] -= each + ((k - first) % len(e["for"]) < rest)
    return out
def settle(have):
    """Payments that bring everybody to zero: at most one fewer than there are people."""
    have, out = dict(have), []
    while (lo := min(have, key=have.get)) and have[lo] < 0:
        hi = max(have, key=have.get); n = min(-have[lo], have[hi]); have[lo] += n; have[hi] -= n; out.append({"from": lo, "to": hi, "cents": n})
    return out
def show(p): s = sums(p); return {**p, "sums": s, "pay": settle(s)}
@app.on("GET", "/pots")
def everything(r): return {"pots": [show(p) for p in db.value]}
@app.on("POST", "/pots")
def add(r):
    p = head(r.json())
    with db:
        if len(db.value) >= 100: raise Stop(409, "that is enough. Delete some first")
        db.value.append({"id": secrets.token_hex(6), "entries": [], **p}); db.save(); return {"id": db.value[-1]["id"]}
@app.on("PUT", "/pots/{id}")
def change(r, i):
    new = head(r.json())
    with db:
        p = pot(i); gone = {w for e in p["entries"] for w in [e["by"], *e["for"]]} - set(new["people"])
        if gone: raise Stop(409, f"{sorted(gone)[0]} is still part of a payment, so that name has to stay")
        p.update(new); db.save(); return {"ok": True}
@app.on("DELETE", "/pots/{id}")
def drop(r, i):
    with db: db.value.remove(pot(i)); db.save(); return {"ok": True}
@app.on("POST", "/pots/{id}/entries")
def pay(r, i):
    with db:
        p = pot(i); e = entry(r.json(), p)
        if len(p["entries"]) >= 5000: raise Stop(409, "this one is full. Start a new one")
        p["entries"].append({"id": secrets.token_hex(6), **e}); db.save(); return {"ok": True}
def line(p, k):
    e = next((e for e in p["entries"] if e["id"] == k), None)
    if not e: raise Stop(404, "that was deleted")
    return e
@app.on("PUT", "/pots/{id}/entries/{entry}")
def fix(r, i, k):
    with db: p = pot(i); line(p, k).update(entry(r.json(), p)); db.save(); return {"ok": True}
@app.on("DELETE", "/pots/{id}/entries/{entry}")
def forget(r, i, k):
    with db: p = pot(i); p["entries"].remove(line(p, k)); db.save(); return {"ok": True}
