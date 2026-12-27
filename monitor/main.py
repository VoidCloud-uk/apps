import errno, http.client, re, secrets, socket, ssl, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
import kit
from kit import App, Stop, Store, text
app, db, EVERY, ALIVE = App("Monitor"), Store("targets.json", []), 60, (80, 443, 22, 445, 8080, 62078)
def check(where):
    """(milliseconds or None if it is down, why). Certificates are not checked: many devices at home sign their own."""
    t = time.time(); ms = lambda: max(1, round((time.time() - t) * 1000))
    try:
        if where.startswith("http"):
            try: urllib.request.urlopen(urllib.request.Request(where, headers={"User-Agent": "VoidCloud-Monitor"}), timeout=10, context=ssl._create_unverified_context()).close()
            except urllib.error.HTTPError as e:
                if e.code >= 500 or e.code == 404: return None, f"it answers with error {e.code}"
            return ms(), ""
        host, _, port = where.rpartition(":") if re.search(r":\d+$", where) and not where.endswith("]") else (where, "", ""); host = host.strip("[]")
        if port: socket.create_connection((host, int(port)), 10).close(); return ms(), ""
        for p in ALIVE:  # any device: even "no" is a sign of life
            t = time.time()
            try: socket.create_connection((host, p), 2).close(); return ms(), ""
            except ConnectionRefusedError: return ms(), ""
            except socket.gaierror: return None, "there is no such name"
            except OSError as e:
                if e.errno in (errno.EHOSTUNREACH, errno.EHOSTDOWN): return None, "it is not on the network"
        return None, "it does not answer"
    except socket.timeout: return None, "it does not answer"
    except (OSError, ValueError, http.client.HTTPException) as e:
        r = getattr(e, "reason", e); return None, "there is no such name" if isinstance(r, socket.gaierror) else "it does not answer" if isinstance(r, (socket.timeout, TimeoutError)) else "it refuses the connection" if isinstance(r, ConnectionRefusedError) else "it can't be reached"
def look(x):
    """Down only counts after two failed checks in a row, so one lost packet wakes nobody."""
    ms, why = check(x["where"]); now = int(time.time())
    with db:
        x["log"] = (x["log"] + [[now, ms]])[-1440:]; day = x.setdefault("days", {}).setdefault(time.strftime("%Y-%m-%d"), [0, 0]); day[0] += ms is not None; day[1] += 1; x["why"] = why
        for d in sorted(x["days"])[:-30]: del x["days"][d]
        was = x.get("ok", True); ok = ms is not None or (was and len(x["log"]) > 1 and x["log"][-2][1] is not None); x["ok"] = ok; changed = ok != was
        if changed: x["events"] = (x["events"] + [[now, ok, why]])[-50:]
    if changed: today()
    if changed: threading.Thread(target=kit.push, args=(f"{x['name']} is back" if ok else f"{x['name']} is down: {why}", "Monitor"), daemon=True).start()
def today(): kit.glance([{"text": f"{x['name']} is down", "bad": True} for x in list(db.value) if not x.get("ok", True)])
db.after = today; today()
def loop():
    n = 0
    with ThreadPoolExecutor(4) as pool:
        while True:
            start = time.time(); list(pool.map(look, list(db.value))); n += 1
            if n % 10 == 0:  # not every minute, to spare the disk
                with db: db.save()
            time.sleep(max(5, EVERY - (time.time() - start)))
part = lambda ok, n: round(100 * ok / n, 2) if n else None
@app.on("GET", "/targets")
def all(r):
    with db:
        return {"push": bool(kit.os.environ.get("PUSH_URL")), "targets": [{"id": x["id"], "name": x["name"], "where": x["where"], "recent": x["log"][-60:], "events": x["events"][-10:][::-1], "up": part(sum(p[1] is not None for p in x["log"]), len(x["log"])), "month": part(*map(sum, zip(*x["days"].values()))) if x.get("days") else None, "days": [[d, part(*v)] for d, v in sorted(x.get("days", {}).items())], "ok": x.get("ok", True), "why": x.get("why", "")} for x in db.value]}
@app.on("GET", "/targets/{id}")
def day(r, i):
    """The last day, one value for each minute"""
    with db: x = next((x for x in db.value if x["id"] == i), None); return {"log": x["log"]} if x else {"log": []}
@app.on("POST", "/targets")
def add(r):
    d = r.json(); where = text(d, "address", 300)
    if not re.fullmatch(r"https?://[^\s/]+\S*|[^\s:/]+(:\d{1,5})?|\[[0-9a-fA-F:]+\](:\d{1,5})?", where): raise Stop(400, "use an address like https://example.com, 192.168.1.1 or 192.168.1.1:80")
    if len(db.value) >= 50: raise Stop(409, "50 is the most this box can watch")
    x = {"id": secrets.token_hex(6), "name": text(d, "name", 80), "where": where, "log": [], "events": []}; look(x)
    with db: db.value.append(x); db.save(); return {"ok": True}
@app.on("DELETE", "/targets/{id}")
def delete(r, i):
    with db: db.value[:] = [x for x in db.value if x["id"] != i]; db.save(); return {"ok": True}
@app.on("POST", "/try")
def test(r):
    if not kit.push("This is a test alert.", "Monitor"): raise Stop(502, "that did not work. Check the address in this app's settings")
    return {"ok": True}
threading.Thread(target=loop, daemon=True).start(); app.run()
