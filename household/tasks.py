import re, secrets, time
from kit import Stop, Store, text
from house import app, on_home
db = Store("tasks.json", {"columns": ["To do", "Doing", "Done"], "cards": []}); COLORS = ("", "yellow", "blue", "green", "pink")
def need(i):
    c = next((c for c in db.value["cards"] if c["id"] == i), None)
    if not c: raise Stop(404, "that task was deleted")
    return c
def read(d, old):
    out = dict(old)
    if "title" in d or not old: out["title"] = text(d, "title", 200)
    for k, most in (("notes", 5000), ("who", 40)):
        if k in d or not old: out[k] = text(d, k, most, need=False)
    if "due" in d or not old:
        out["due"] = text(d, "due", 10, need=False)
        if out["due"]:
            try: time.strptime(out["due"], "%Y-%m-%d")
            except ValueError: raise Stop(400, "that is not a date")
    if "color" in d or not old:
        out["color"] = d.get("color", "")
        if out["color"] not in COLORS: raise Stop(400, "there is no such colour")
    if "steps" in d or not old:
        s = d.get("steps", [])
        if not isinstance(s, list) or len(s) > 50 or not all(isinstance(x, list) and len(x) == 2 and isinstance(x[0], str) and 0 < len(x[0]) <= 200 and isinstance(x[1], bool) for x in s): raise Stop(400, "those steps can't be saved")
        out["steps"] = s
    return out
@app.on("GET", "/board")
def board(r): return db.value
@app.on("POST", "/cards")
def add(r):
    d = r.json(); c = read(d, {}); col = d.get("column", 0)
    if isinstance(col, bool) or not isinstance(col, int) or not 0 <= col < len(db.value["columns"]): raise Stop(400, "there is no such column")
    if len(db.value["cards"]) >= 3000: raise Stop(409, "that is enough tasks. Delete some first")
    with db: db.value["cards"].append({"id": secrets.token_hex(6), "column": col, "made": int(time.time()), **c}); db.save(); return {"ok": True}
@app.on("PUT", "/cards/{id}")
def change(r, i):
    d = r.json()
    with db: c = need(i); c.update(read(d, c)); db.save(); return c
@app.on("POST", "/cards/{id}/move")
def move(r, i):
    """{"column": 1, "before": "id of the card that comes after it" or ""}"""
    d = r.json(); col = d.get("column")
    if isinstance(col, bool) or not isinstance(col, int) or not 0 <= col < len(db.value["columns"]): raise Stop(400, "there is no such column")
    with db:
        c = need(i); cards = db.value["cards"]; cards.remove(c); c["column"] = col; at = next((n for n, x in enumerate(cards) if x["id"] == d.get("before")), len(cards)); cards.insert(at, c); db.save(); return {"ok": True}
@app.on("DELETE", "/cards/{id}")
def delete(r, i):
    with db: db.value["cards"].remove(need(i)); db.save(); return {"ok": True}
@app.on("PUT", "/columns")
def columns(r):
    """{"columns": [["Name", old number or null], ...]}. Tasks move along with their column."""
    new = r.json().get("columns")
    if not isinstance(new, list) or not 1 <= len(new) <= 8 or not all(isinstance(x, list) and len(x) == 2 and isinstance(x[0], str) and 0 < len(x[0].strip()) <= 40 and (x[1] is None or isinstance(x[1], int)) for x in new): raise Stop(400, "use 1 to 8 columns with a name each")
    with db:
        to = {x[1]: n for n, x in enumerate(new) if x[1] is not None}
        if any(c["column"] not in to for c in db.value["cards"]): raise Stop(409, "a column with tasks in it can't be removed. Move them first")
        for c in db.value["cards"]: c["column"] = to[c["column"]]
        db.value["columns"] = [x[0].strip() for x in new]; db.save(); return db.value
def today(): last = len(db.value["columns"]) - 1; return [{"text": c["title"], "day": c["due"], "late": True} for c in sorted(db.value["cards"], key=lambda c: c["due"]) if c["due"] and (c["column"] != last or not last)]
on_home(db, today)
