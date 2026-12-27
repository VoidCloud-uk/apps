import re, secrets
from datetime import date, datetime, timedelta
from kit import File, Stop, Store, text
from house import app, on_home
db = Store("events.json", [])
def check(d):
    day, at, rep = str(d.get("day", "")), str(d.get("time", "")), str(d.get("repeat", ""))
    try: date.fromisoformat(day)
    except ValueError: raise Stop(400, "choose a day")
    if at and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at): raise Stop(400, "the time must look like 18:30")
    if rep not in ("", "week", "month", "year"): raise Stop(400, "that can't repeat like this")
    return {"text": text(d, "text", 200), "day": day, "time": at, "repeat": rep}
def at(i):
    x = next((x for x in db.value if x["id"] == i), None)
    if not x: raise Stop(404, "that was deleted")
    return x
@app.on("GET", "/events")
def all(r): return {"events": db.value}
@app.on("POST", "/events")
def add(r):
    with db:
        if len(db.value) >= 5000: raise Stop(409, "the calendar is full")
        db.value.append({"id": secrets.token_hex(6), **check(r.json())}); db.save(); return {"ok": True}
@app.on("PUT", "/events/{id}")
def change(r, i):
    d = check(r.json())
    with db: at(i).update(d); db.save(); return {"ok": True}
@app.on("DELETE", "/events/{id}")
def drop(r, i):
    with db: db.value.remove(at(i)); db.save(); return {"ok": True}
def ics():
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//VoidCloud//Calendar//EN"]; clean = lambda t: re.sub(r"([\\,;])", r"\\\1", t).replace("\n", " ")
    for e in db.value:
        day = e["day"].replace("-", ""); out += ["BEGIN:VEVENT", f"UID:{e['id']}@voidcloud", "DTSTAMP:" + datetime.now().strftime("%Y%m%dT%H%M%S"), f"DTSTART:{day}T{e['time'].replace(':', '')}00" if e["time"] else f"DTSTART;VALUE=DATE:{day}", "SUMMARY:" + clean(e["text"])]
        if e["repeat"]: out.append("RRULE:FREQ=" + {"week": "WEEKLY", "month": "MONTHLY", "year": "YEARLY"}[e["repeat"]])
        out.append("END:VEVENT")
    return "\r\n".join(out + ["END:VCALENDAR", ""])
@app.on("GET", "/calendar.ics")
def export(r): p = db.path.with_name("calendar.ics"); p.write_bytes(ics().encode()); return File(p, "calendar.ics")
def today(): old = str(date.today() - timedelta(1)); return [{k: e[k] for k in ("text", "day", "time", "repeat")} for e in sorted(db.value, key=lambda e: (not e["repeat"], e["day"])) if e["repeat"] or e["day"] >= old]
on_home(db, today)
