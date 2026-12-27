import json, time
from urllib.parse import quote
from kit import App, Stop, Store, fetch_all
app, db, seen = App("Weather"), Store("places.json", []), {}
def get(url):
    try: return json.loads(fetch_all(url))
    except ValueError: raise Stop(502, "the weather service did not answer properly")
@app.on("GET", "/find")
def find(r): return {"places": [{"name": p["name"], "about": ", ".join(x for x in (p.get("admin1"), p.get("country")) if x), "lat": p["latitude"], "lon": p["longitude"]} for p in get(f"https://geocoding-api.open-meteo.com/v1/search?count=8&name={quote(r.get('q').strip()[:80])}").get("results", [])]}
@app.on("GET", "/places")
def places(r): return {"places": db.value}
@app.on("POST", "/places")
def add(r):
    d = r.json(); lat, lon = d.get("lat"), d.get("lon")
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) <= m for v, m in ((lat, 90), (lon, 180))): raise Stop(400, "that is not a place")
    p = {"name": str(d.get("name", ""))[:80] or "Place", "about": str(d.get("about", ""))[:120], "lat": round(lat, 3), "lon": round(lon, 3)}
    with db:
        if len(db.value) >= 12: raise Stop(409, "12 places is the most")
        if p not in db.value: db.value.append(p); db.save()
    return {"ok": True}
@app.on("DELETE", "/places/{n}")
def drop(r, n):
    with db:
        if not n.isdigit() or int(n) >= len(db.value): raise Stop(404, "that was removed")
        db.value.pop(int(n)); db.save(); return {"ok": True}
@app.on("GET", "/forecast/{n}")
def forecast(r, n):
    if not n.isdigit() or int(n) >= len(db.value): raise Stop(404, "that was removed")
    p = db.value[int(n)]; k = (p["lat"], p["lon"], r.get("f") == "1")
    if k not in seen or time.time() - seen[k][0] > 900: seen[k] = (time.time(), get(f"https://api.open-meteo.com/v1/forecast?latitude={k[0]}&longitude={k[1]}&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m&hourly=temperature_2m,precipitation_probability,weather_code&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset&timezone=auto&forecast_days=7" + ("&temperature_unit=fahrenheit&wind_speed_unit=mph" if k[2] else "")))
    return seen[k][1]
app.run()
