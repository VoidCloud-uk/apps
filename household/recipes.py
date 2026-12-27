import secrets
from kit import Stop, Store, text
from house import app, on_home
db = Store("recipes.json", [])
def check(d): return {"title": text(d, "title", 120), "about": text(d, "about", 200, False), "needs": text(d, "needs", 8000, False), "steps": text(d, "steps", 30000, False)}
def at(i):
    x = next((x for x in db.value if x["id"] == i), None)
    if not x: raise Stop(404, "that was deleted")
    return x
@app.on("GET", "/recipes")
def all(r):
    words = r.get("q").lower().split(); return {"recipes": sorted(({k: x[k] for k in ("id", "title", "about")} for x in db.value if all_in(words, x)), key=lambda x: x["title"].lower())}
def all_in(words, x): t = " ".join((x["title"], x["about"], x["needs"])).lower(); return not [w for w in words if w not in t]
@app.on("GET", "/recipes/{id}")
def one(r, i): return at(i)
@app.on("POST", "/recipes")
def add(r):
    with db:
        if len(db.value) >= 5000: raise Stop(409, "the cookbook is full")
        x = {"id": secrets.token_hex(6), **check(r.json())}; db.value.append(x); db.save(); return {"id": x["id"]}
@app.on("PUT", "/recipes/{id}")
def change(r, i):
    d = check(r.json())
    with db: at(i).update(d); db.save(); return {"ok": True}
@app.on("DELETE", "/recipes/{id}")
def drop(r, i):
    with db: db.value.remove(at(i)); db.save(); return {"ok": True}
