import secrets
from kit import Stop, Store, text
from house import app, on_home
db = Store("lists.json", [])
def at(items, i):
    x = next((x for x in items if x["id"] == i), None)
    if not x: raise Stop(404, "that was deleted")
    return x
@app.on("GET", "/lists")
def all(r): return {"lists": db.value}
@app.on("POST", "/lists")
def add(r):
    with db: x = {"id": secrets.token_hex(6), "name": text(r.json(), "name", 80), "items": []}; db.value.append(x); db.save(); return {"id": x["id"]}
@app.on("DELETE", "/lists/{id}")
def delete(r, i):
    with db: db.value.remove(at(db.value, i)); db.save(); return {"ok": True}
@app.on("POST", "/lists/{id}/items")
def put(r, i):
    with db:
        items = at(db.value, i)["items"]
        if len(items) >= 1000: raise Stop(409, "this list is full")
        items.append({"id": secrets.token_hex(6), "text": text(r.json(), "text", 300), "done": False, "by": r.user}); db.save(); return {"ok": True}
@app.on("PUT", "/lists/{id}/items/{item}")
def tick(r, i, k):
    with db: at(at(db.value, i)["items"], k)["done"] = r.json().get("done") is True; db.save(); return {"ok": True}
@app.on("POST", "/lists/{id}/clear")
def clear(r, i):
    with db: x = at(db.value, i); x["items"] = [k for k in x["items"] if not k["done"]]; db.save(); return {"ok": True}
def today(): return [{"text": f"{x['name']}: {n} to go"} for x in db.value if (n := sum(not k["done"] for k in x["items"]))]
on_home(db, today)
