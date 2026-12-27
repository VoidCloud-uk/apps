import secrets, time
from datetime import date, timedelta
from kit import Stop, Store, text
from house import app, on_home
db = Store("chores.json", [])
def need(i):
    c = next((c for c in db.value if c["id"] == i), None)
    if not c: raise Stop(404, "that was deleted")
    return c
def read(d):
    every, who, due = d.get("every"), d.get("who", []), str(d.get("due", ""))
    if isinstance(every, bool) or not isinstance(every, int) or not 0 <= every <= 366: raise Stop(400, "choose how often")
    if not isinstance(who, list) or len(who) > 20 or not all(isinstance(w, str) and 0 < len(w.strip()) <= 40 for w in who): raise Stop(400, "those names can't be used")
    try: date.fromisoformat(due)
    except ValueError: raise Stop(400, "choose a day")
    return {"text": text(d, "text", 120), "every": every, "who": list(dict.fromkeys(w.strip() for w in who)), "due": due}
@app.on("GET", "/chores")
def everything(r): return {"chores": db.value}
@app.on("POST", "/chores")
def add(r):
    c = read(r.json())
    with db:
        if len(db.value) >= 500: raise Stop(409, "that is enough. Delete some first")
        db.value.append({"id": secrets.token_hex(6), "turn": 0, "log": [], **c}); db.save(); return {"ok": True}
@app.on("PUT", "/chores/{id}")
def change(r, i):
    new = read(r.json())
    with db:
        c = need(i); now = c["who"][c["turn"] % len(c["who"])] if c["who"] else ""; c.update(new); c["turn"] = c["who"].index(now) if now in c["who"] else 0; db.save(); return {"ok": True}
@app.on("POST", "/chores/{id}/done")
def done(r, i):
    """{"day": "2026-12-31"}: the day where you are"""
    try: day = date.fromisoformat(str(r.json().get("day", "")))
    except ValueError: raise Stop(400, "expected a day")
    with db:
        c = need(i); c["log"] = [{"at": int(time.time()), "by": r.user, "turn": c["who"][c["turn"] % len(c["who"])] if c["who"] else "", "due": c["due"], "was": c["turn"]}, *c["log"]][:30]
        c["due"] = str(day + timedelta(c["every"])) if c["every"] else ""; c["turn"] = (c["turn"] + 1) % len(c["who"]) if c["who"] else 0; db.save(); return {"ok": True}
@app.on("POST", "/chores/{id}/undo")
def undo(r, i):
    with db:
        c = need(i)
        if not c["log"]: raise Stop(409, "there is nothing to undo")
        l = c["log"].pop(0); c["due"], c["turn"] = l["due"], l["was"] if l["was"] < max(1, len(c["who"])) else 0; db.save(); return {"ok": True}
@app.on("DELETE", "/chores/{id}")
def drop(r, i):
    with db: db.value.remove(need(i)); db.save(); return {"ok": True}
def today(): return [{"text": c["text"] + (f" ({c['who'][c['turn'] % len(c['who'])]})" if c["who"] else ""), "day": c["due"], "late": True} for c in sorted(db.value, key=lambda c: c["due"]) if c["due"]]
on_home(db, today)
