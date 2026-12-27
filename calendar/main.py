"""Calendars, tasks and contacts. Radicale (radicale.org, GPL, from Debian) keeps them and speaks with phones and computers (CalDAV, CardDAV).
This adds the page. Both use the same files, so a change on one side shows on the other at once.

Everyone has their own, and one calendar called Family is shared: it is one folder that shows up in each person's space.
"""
import datetime as D, io, json, os, re, secrets, sys, threading, time
from email.utils import formatdate
from kit import DATA, App, Reply, Stop, glance, text
try:
    import vobject
    from dateutil.rrule import rrulestr
    from dateutil.tz import UTC, gettz
    from radicale import config
    from radicale.app import Application
except ImportError as e: sys.exit(f"Radicale is not installed on this box ({e})")

app, ROOT = App("Calendar & Contacts"), DATA / "collections"
def engine():
    c = config.load(); c.update({"auth": {"type": "remote_user"}, "rights": {"type": "owner_only"}, "storage": {"type": "multifilesystem", "filesystem_folder": str(ROOT), "max_sync_token_age": "2592000"}, "web": {"type": "none"}, "logging": {"level": "warning"}}, "app", privileged=True); return Application(c)
radicale = engine(); store = radicale._storage; KIND = {"VCALENDAR": "calendar", "VADDRESSBOOK": "book"}
COLORS = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]
FAMILY = "+family"  # no account can have this name
known, making = set(), threading.Lock()
def ensure(user):
    """What everybody has from the start."""
    if user in known: return
    with making, store.acquire_lock("w", user):
        cal = lambda name, color: {"tag": "VCALENDAR", "D:displayname": name, "C:supported-calendar-component-set": "VEVENT", "ICAL:calendar-color": color}
        have = lambda p: next(iter(store.discover(p)), None)
        if not have(f"/{FAMILY}/family/"): store.create_collection(f"/{FAMILY}/family/", [], cal("Family", COLORS[1]))
        if not have(f"/{user}/"):
            store.create_collection(f"/{user}/"); store.create_collection(f"/{user}/calendar/", [], cal("Calendar", COLORS[0])); store.create_collection(f"/{user}/contacts/", [], {"tag": "VADDRESSBOOK", "D:displayname": "Contacts"})
        todo = lambda name, color: {**cal(name, color), "C:supported-calendar-component-set": "VTODO"}
        if not have(f"/{FAMILY}/tasks/"): store.create_collection(f"/{FAMILY}/tasks/", [], todo("Family tasks", COLORS[1]))
        if not have(f"/{user}/tasks/"): store.create_collection(f"/{user}/tasks/", [], todo("Tasks", COLORS[2]))
        for name, to in (("family", "family"), ("family-tasks", "tasks")):
            link = ROOT / "collection-root" / user / name
            if not link.is_symlink() and not link.exists(): link.symlink_to(f"../{FAMILY}/{to}")
    known.add(user)

# --- phones and computers ---------------------------------------------------
def ask(method, path, user, body=b"", headers={}):
    """One request to Radicale, inside this program."""
    said = []; env = {"REQUEST_METHOD": method, "PATH_INFO": path, "SCRIPT_NAME": "/dav", "REMOTE_USER": user, "CONTENT_LENGTH": str(len(body)), "SERVER_NAME": "voidcloud", "SERVER_PORT": "80", "SERVER_PROTOCOL": "HTTP/1.1", "REMOTE_ADDR": "", "wsgi.url_scheme": "http", "wsgi.input": io.BytesIO(body), "wsgi.errors": sys.stderr, "wsgi.version": (1, 0), "wsgi.multithread": True, "wsgi.multiprocess": False, "wsgi.run_once": False, **headers}
    out = b"".join(radicale(env, lambda status, fields, exc=None: said.extend((int(status.split()[0]), dict(fields))))); return said[0], said[1], out
@app.programs(lambda method, path: path.startswith("/dav/") or path == "/dav" or path.startswith("/.well-known/") or (path == "/" and method in ("PROPFIND", "OPTIONS", "REPORT")))
def phone(h, path, user, admin):
    if not user: raise Stop(403, "log in first")
    if h.unread > 10 << 20: raise Stop(413, "that is too big")
    ensure(user); body = b""
    while h.unread:
        c = h.rfile.read(h.unread)
        if not c: raise Stop(400, "cut short")
        h.unread -= len(c); body += c
    if path.startswith("/.well-known/"): return Reply(code=301, headers={"Location": "/dav/"}) if path.rstrip("/") in ("/.well-known/caldav", "/.well-known/carddav") else Reply(code=404)
    pass_on = {"HTTP_" + k.upper().replace("-", "_"): h.headers[k] for k in ("Host", "Depth", "Destination", "Overwrite", "If-Match", "If-None-Match", "Accept", "Accept-Encoding", "User-Agent", "Prefer", "Brief", "Timeout") if h.headers.get(k)}
    # A name may have any letter in it. Radicale expects them the way Python's web servers hand them over.
    from urllib.parse import unquote_to_bytes
    code, fields, out = ask(h.command, unquote_to_bytes(path[4:] if path.startswith("/dav") else path).decode("latin-1") or "/", user, body, {**pass_on, "CONTENT_TYPE": h.headers.get("Content-Type", "")})
    if h.command in ("PUT", "DELETE", "MOVE", "MKCOL", "MKCALENDAR", "PROPPATCH") and code < 400: soon()
    kind = fields.pop("Content-Type", "text/plain"); fields.pop("Content-Length", None); return Reply(out, kind, code, fields)

# --- reading ------------------------------------------------------------------
def spaces(user, tag=None):
    """{id: collection}. The lock has to be held."""
    return {c.path.split("/")[1]: c for c in store.discover(f"/{user}/", "1") if hasattr(c, "tag") and "/" in c.path and c.tag in KIND and (not tag or c.tag == tag)}
def locked(mode, user): ensure(user); return store.acquire_lock(mode, user)  # in this order: ensure needs the lock itself
def one(user, k, tag=None):
    c = spaces(user, tag).get(k)
    if not c: raise Stop(404, "that one is gone")
    return c
def is_list(c): s = c.get_meta("C:supported-calendar-component-set") or ""; return c.tag == "VCALENDAR" and "VTODO" in s and "VEVENT" not in s
def about(k, c): return {"id": k, "kind": "tasks" if is_list(c) else KIND[c.tag], "name": c.get_meta("D:displayname") or k, "color": color(c.get_meta("ICAL:calendar-color")), "family": k in ("family", "family-tasks")}
def color(s): m = re.match(r"#[0-9a-fA-F]{6}", s or ""); return m[0].lower() if m else COLORS[0]
def val(e, name, most=2000):
    v = getattr(e, name, None); v = v.value if v is not None else ""; return (v if isinstance(v, str) else " ".join(map(str, v)) if isinstance(v, list) else str(v)).strip()[:most]
def aware(t): return t if t.tzinfo else t.replace(tzinfo=UTC)
def stamp(t): return int(aware(t).timestamp()) if isinstance(t, D.datetime) else t.isoformat()
def ends(e):
    a = e.dtstart.value
    if hasattr(e, "dtend"): return e.dtend.value
    if hasattr(e, "duration"): return a + e.duration.value
    return a if isinstance(a, D.datetime) else a + D.timedelta(1)
def rule(e):
    r = val(e, "rrule").upper()
    if not r: return "", ""
    p = dict(x.split("=", 1) for x in r.split(";") if "=" in x); until = p.pop("UNTIL", "")[:8]; p.pop("WKST", None); day = f"{until[:4]}-{until[4:6]}-{until[6:]}" if until else ""; every = p.pop("INTERVAL", "1"); f = p.pop("FREQ", "")
    simple = {("DAILY", "1"): "daily", ("WEEKLY", "1"): "weekly", ("WEEKLY", "2"): "biweekly", ("MONTHLY", "1"): "monthly", ("YEARLY", "1"): "yearly"}.get((f, every)); by = p.pop("BYDAY", "")
    if f == "WEEKLY" and every == "1" and by == "MO,TU,WE,TH,FR" and not p: return "weekdays", day
    start = e.dtstart.value
    if by and by != ("MO", "TU", "WE", "TH", "FR", "SA", "SU")[start.weekday()]: simple = None
    return (simple if simple and set(p) <= {"BYMONTHDAY", "BYMONTH"} else "custom"), day
def times(e, a, b):
    """Every start of a repeating event between a and b, like its first start: dates for whole days."""
    first = e.dtstart.value; whole = not isinstance(first, D.datetime)
    if not hasattr(e, "rrule") and not hasattr(e, "rdate"): return [first]
    rs = e.getrruleset(True)
    if rs is None: return [first]
    if whole or first.tzinfo is None: lo, hi = a.replace(tzinfo=None), b.replace(tzinfo=None)
    else: lo, hi = a, b
    out = []
    for t in rs.xafter(lo, inc=True):
        if t > hi or len(out) >= 750: break
        out.append(t.date() if whole else t)
    return out
def shown(item, a, b):
    """The events of one entry between two moments. Changed single days replace the ones they came from."""
    found = [e for e in item.vobject_item.contents.get("vevent", []) if hasattr(e, "dtstart")]; main = next((e for e in found if not hasattr(e, "recurrence_id")), None); moved = {stamp(e.recurrence_id.value): e for e in found if hasattr(e, "recurrence_id")}; out = []
    def put(e, start, again):
        long = ends(e) - e.dtstart.value; end = start + long; s, t = (aware(x) if isinstance(x, D.datetime) else D.datetime(x.year, x.month, x.day, tzinfo=UTC) for x in (start, end))
        if s >= b or (t < a or t == a and s < a): return
        kind, until = rule(main) if main else ("", ""); alarm = next((x.trigger.value for x in e.contents.get("valarm", []) if hasattr(x, "trigger") and isinstance(x.trigger.value, D.timedelta)), None)
        out.append({"href": item.href, "etag": item.etag, "title": val(e, "summary", 200) or "No title", "all": not isinstance(start, D.datetime), "start": stamp(start), "end": stamp(end), "place": val(e, "location", 300), "text": val(e, "description"), "repeat": kind, "until": until, "alarm": int(-alarm.total_seconds() // 60) if alarm is not None else None, "first": stamp(main.dtstart.value) if main else stamp(start), "last": stamp(ends(main)) if main else stamp(end), "again": again, "one": again and e is not main})
    if main:
        long = ends(main) - main.dtstart.value; many = hasattr(main, "rrule") or hasattr(main, "rdate")
        for t in times(main, a - long, b):
            if stamp(t) not in moved: put(main, t, many)
    for e in moved.values(): put(e, e.dtstart.value, True)
    return out
def birthday(card):
    m = re.match(r"(\d{4}|--)-?(\d{2})-?(\d{2})", val(card, "bday")); return (int(m[1]) if m[1] != "--" and int(m[1]) > 1604 else 0, int(m[2]), int(m[3])) if m else None
def between(user, a, b):
    out = []
    with locked("r", user):
        for k, c in spaces(user).items():
            for i in c.get_all():
                try:
                    if c.tag == "VADDRESSBOOK":
                        if not (d := birthday(i.vobject_item)): continue
                        for y in range(a.year, b.year + 1):
                            try: day = D.date(y, d[1], d[2])
                            except ValueError: day = D.date(y, 3, 1)  # the 29th of February
                            if a.date() <= day <= b.date(): out.append({"cal": k, "birthday": True, "title": f"{val(i.vobject_item, 'fn', 100)}'s birthday" + (f" ({y - d[0]})" if d[0] else ""), "all": True, "start": day.isoformat(), "end": (day + D.timedelta(1)).isoformat()})
                        continue
                    if i.component_name != "VEVENT" or i.time_range[0] > b.timestamp() or i.time_range[1] < a.timestamp(): continue  # remembered by Radicale, so nothing has to be read
                    out += [{"cal": k, **e} for e in shown(i, a, b)]
                except Exception as e: print(f"could not read {i.href}: {type(e).__name__}: {e}", flush=True)  # one odd entry must not hide the others
    return out

@app.on("GET", "/state")
def state(r):
    with locked("r", r.user): all = sorted((about(k, c) for k, c in spaces(r.user).items()), key=lambda c: (c["family"], c["name"].lower()))
    return {"user": r.user, "home": r.h.headers.get("X-VoidCloud-Home", ""), "calendars": [c for c in all if c["kind"] == "calendar"], "books": [c for c in all if c["kind"] == "book"], "lists": [c for c in all if c["kind"] == "tasks"], "colors": COLORS}
@app.on("GET", "/events")
def events(r):
    try: a, b = (D.datetime.fromtimestamp(int(r.get(k)), UTC) for k in ("from", "to"))
    except (ValueError, OverflowError, OSError): raise Stop(400, "from and to are needed")
    if not 0 <= (b - a).days <= 400: raise Stop(400, "that is too long")
    return {"events": between(r.user, a, b)}

# --- changing -------------------------------------------------------------------
def put(user, k, href, thing, etag=None):
    code, _, out = ask("PUT", f"/{user}/{k}/{href}", user, thing.serialize().encode(), {"CONTENT_TYPE": "text/vcard" if thing.name == "VCARD" else "text/calendar", **({"HTTP_IF_MATCH": etag} if etag else {"HTTP_IF_NONE_MATCH": "*"})})
    if code == 412: raise Stop(409, "it was changed somewhere else meanwhile. Open it again")
    if code >= 400: raise Stop(400, "that could not be saved")
    soon(); return {"ok": True}
def find(user, k, href, tag):
    with locked("r", user):
        i = next((i for _, i in one(user, k, tag).get_multi([href]) if i), None) if re.fullmatch(r"[^/\0]{1,250}", href or "") and not href.startswith(".") else None
        if not i: raise Stop(404, "that one is gone")
        return i, vobject.readOne(i.serialize())
def set_(e, name, value):
    for x in list(e.contents.get(name, [])): e.remove(x)
    if value not in ("", None): e.add(name).value = value
def moment(d, key, whole, zone):
    v = d.get(key)
    try: return D.date.fromisoformat(v) if whole else D.datetime.fromisoformat(v).replace(tzinfo=zone)
    except (TypeError, ValueError): raise Stop(400, f"{key} is not a time")
RULES = {"daily": "FREQ=DAILY", "weekdays": "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR", "weekly": "FREQ=WEEKLY", "biweekly": "FREQ=WEEKLY;INTERVAL=2", "monthly": "FREQ=MONTHLY", "yearly": "FREQ=YEARLY"}
def fill(e, d):
    """The fields of the page into an event. What the page doesn't know, such as guests, stays."""
    whole, name = d.get("all") is True, d.get("zone", ""); zone = gettz(name) if isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_+/-]{1,60}", name) and ".." not in name else None
    if zone: zone.tzid = name
    zone = zone or UTC; a, b = moment(d, "start", whole, zone), moment(d, "end", whole, zone)
    if b < a or whole and b == a: raise Stop(400, "it ends before it starts")
    set_(e, "summary", text(d, "title")); set_(e, "location", text(d, "place", 300, False)); set_(e, "description", text(d, "text", 5000, False)); set_(e, "duration", None); set_(e, "dtstart", a); set_(e, "dtend", b); repeat = d.get("repeat", "")
    if repeat != "custom":
        set_(e, "rrule", None)
        if repeat:
            if repeat not in RULES: raise Stop(400, "it can't repeat like that")
            until = d.get("until") and moment(d, "until", True, None); set_(e, "rrule", RULES[repeat] + (f";UNTIL={until:%Y%m%d}" + ("" if whole else "T235959Z") if until else ""))
        else: set_(e, "exdate", None)
    alarm = d.get("alarm")
    if alarm is not None and (type(alarm) is not int or not 0 <= alarm <= 40320): raise Stop(400, "that reminder can't be set")
    old = next((x.trigger.value for x in e.contents.get("valarm", []) if hasattr(x, "trigger") and isinstance(x.trigger.value, D.timedelta)), None)
    if alarm != (int(-old.total_seconds() // 60) if old is not None else None):
        for x in list(e.contents.get("valarm", [])): e.remove(x)
        if alarm is not None: v = e.add("valarm"); v.add("action").value = "DISPLAY"; v.add("description").value = "Reminder"; v.add("trigger").value = -D.timedelta(minutes=alarm)
    now = D.datetime.now(UTC).replace(microsecond=0); set_(e, "last_modified".replace("_", "-"), now); set_(e, "dtstamp", now)
@app.on("POST", "/events")
def add(r):
    d = r.json(); k = d.get("cal")
    with locked("r", r.user): one(r.user, k, "VCALENDAR")
    c = vobject.iCalendar(); e = c.add("vevent"); uid = secrets.token_hex(16); e.add("uid").value = uid; fill(e, d); return put(r.user, k, uid + ".ics", c)
@app.on("PUT", "/events")
def change(r):
    d = r.json(); i, c = find(r.user, d.get("cal"), d.get("href"), "VCALENDAR"); main = next((e for e in c.contents.get("vevent", []) if not hasattr(e, "recurrence_id")), None)
    if not main: raise Stop(409, "only the app that made this one can change it")
    before = main.dtstart.value; fill(main, d)
    if main.dtstart.value != before:  # the days changed one by one belong to the old times
        for e in [e for e in c.contents["vevent"] if hasattr(e, "recurrence_id")]: c.remove(e)
    out = put(r.user, d["cal"], i.href, c, d.get("etag") or i.etag); to = d.get("to")
    if to and to != d["cal"]:
        with locked("w", r.user): target = one(r.user, to, "VCALENDAR"); item = next(x for _, x in one(r.user, d["cal"]).get_multi([i.href])); store.move(item, target, i.href)
    return out
@app.on("DELETE", "/events")
def drop(r):
    """With day: only that day of an event that repeats."""
    k, href, day = r.get("cal"), r.get("href"), r.get("day"); i, c = find(r.user, k, href, "VCALENDAR"); main = next((e for e in c.contents.get("vevent", []) if not hasattr(e, "recurrence_id")), None)
    if day and main:
        whole = not isinstance(main.dtstart.value, D.datetime)
        try: t = D.date.fromisoformat(day) if whole else D.datetime.fromtimestamp(int(day), UTC)
        except (ValueError, OverflowError, OSError): raise Stop(400, "which day?")
        for e in [e for e in c.contents["vevent"] if hasattr(e, "recurrence_id") and stamp(e.dtstart.value) == stamp(t)]: t = e.recurrence_id.value; c.remove(e)
        if not whole and main.dtstart.value.tzinfo: t = aware(t).astimezone(main.dtstart.value.tzinfo)
        main.add("exdate").value = [t]; return put(r.user, k, i.href, c, r.get("etag") or i.etag)
    code, _, _ = ask("DELETE", f"/{r.user}/{k}/{i.href}", r.user); soon()
    if code >= 400: raise Stop(400, "that could not be deleted")
    return {"ok": True}
@app.on("POST", "/calendars")
def new_calendar(r):
    d = r.json(); name, c = text(d, "name", 60), d.get("color")
    if c not in COLORS: raise Stop(400, "choose a colour")
    with locked("w", r.user):
        if len(spaces(r.user)) >= 40: raise Stop(409, "that is a lot of calendars. Delete one first")
        store.create_collection(f"/{r.user}/{secrets.token_hex(8)}/", [], {"tag": "VCALENDAR", "D:displayname": name, "C:supported-calendar-component-set": "VTODO" if d.get("tasks") is True else "VEVENT", "ICAL:calendar-color": c})
    return {"ok": True}
@app.on("PUT", "/calendars/{id}")
def edit_calendar(r, k):
    d = r.json(); name, c = text(d, "name", 60), d.get("color")
    if c not in COLORS: raise Stop(400, "choose a colour")
    with locked("w", r.user): x = one(r.user, k, "VCALENDAR"); x.set_meta({**x.get_meta(), "D:displayname": name, "ICAL:calendar-color": c})
    return {"ok": True}
@app.on("DELETE", "/calendars/{id}")
def drop_calendar(r, k):
    if k in ("family", "calendar", "contacts", "tasks", "family-tasks"): raise Stop(409, "this one always stays")
    with locked("w", r.user): one(r.user, k, "VCALENDAR").delete()
    return {"ok": True}

# --- tasks: the same entries as Reminders on an iPhone, or Tasks.org on Android ----------
def zoned(d):
    name = d.get("zone", ""); z = gettz(name) if isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_+/-]{1,60}", name) and ".." not in name else None
    if z: z.tzid = name
    return z or UTC
def is_done(t): return val(t, "status").upper() == "COMPLETED" or hasattr(t, "completed")
def due_of(t): v = next((getattr(t, n).value for n in ("due", "dtstart") if hasattr(t, n)), None); return v if isinstance(v, D.date) else None
@app.on("GET", "/tasks")
def tasks(r):
    out, done = [], []
    with locked("r", r.user):
        lists = {k: c for k, c in spaces(r.user, "VCALENDAR").items() if is_list(c)}
        for k, c in lists.items():
            for i in c.get_all():
                try:
                    t = next(iter(i.vobject_item.contents.get("vtodo", [])), None)
                    if t is None: continue
                    due = due_of(t); again = val(t, "rrule").upper(); ended = is_done(t); row = {"list": k, "href": i.href, "etag": i.etag, "title": val(t, "summary", 200) or "No title", "text": val(t, "description"), "due": stamp(due) if due else None, "all": not isinstance(due, D.datetime), "done": ended, "important": val(t, "priority") in ("1", "2", "3", "4"), "repeat": next((n for n, x in RULES.items() if x == again), "custom") if again else ""}
                    if ended: row["at"] = stamp(t.completed.value) if hasattr(t, "completed") and isinstance(t.completed.value, D.datetime) else 0
                    (done if ended else out).append(row)
                except Exception as e: print(f"could not read {i.href}: {type(e).__name__}: {e}", flush=True)
    done.sort(key=lambda x: -x["at"]); return {"lists": sorted((about(k, c) for k, c in lists.items()), key=lambda c: (c["family"], c["id"] != "tasks", c["name"].lower())), "tasks": out, "done": done[:100], "more": max(0, len(done) - 100)}
def fill_task(t, d):
    set_(t, "summary", text(d, "title")); set_(t, "description", text(d, "text", 5000, False)); due, repeat = d.get("due") or None, d.get("repeat", "")
    if d.get("important") is not None and (d["important"] is True) != (val(t, "priority") in ("1", "2", "3", "4")): set_(t, "priority", "1" if d["important"] is True else None)
    was = due_of(t)
    if due: due = moment(d, "due", len(str(due)) == 10, zoned(d))
    if (stamp(due) if due else None) != (stamp(was) if was else None):
        set_(t, "due", due); set_(t, "dtstart", None)
        for x in list(t.contents.get("valarm", [])): t.remove(x)
        if isinstance(due, D.datetime): v = t.add("valarm"); v.add("action").value = "DISPLAY"; v.add("description").value = "Reminder"; x = v.add("trigger"); x.value_param = "DATE-TIME"; x.value = due.astimezone(UTC)
    if repeat != "custom":
        if repeat and (repeat not in RULES or not due): raise Stop(400, "a task that repeats needs a day" if not due else "it can't repeat like that")
        set_(t, "rrule", RULES.get(repeat)); set_(t, "dtstart", due if repeat else None)
def touch(t): now = D.datetime.now(UTC).replace(microsecond=0); set_(t, "last-modified", now); set_(t, "dtstamp", now); return now
def task(r, d):
    with locked("r", r.user):
        if not is_list(one(r.user, d.get("list"), "VCALENDAR")): raise Stop(404, "that list is gone")
    if not d.get("href"): return None, None, None
    i, c = find(r.user, d["list"], d["href"], "VCALENDAR"); t = next(iter(c.contents.get("vtodo", [])), None)
    if t is None: raise Stop(404, "that one is gone")
    return i, c, t
@app.on("POST", "/tasks")
def add_task(r):
    d = r.json(); task(r, {"list": d.get("list")}); c = vobject.iCalendar(); t = c.add("vtodo"); uid = secrets.token_hex(16); t.add("uid").value = uid; fill_task(t, d); set_(t, "status", "NEEDS-ACTION"); t.add("created").value = touch(t); return put(r.user, d["list"], uid + ".ics", c)
@app.on("PUT", "/tasks")
def change_task(r):
    d = r.json(); i, c, t = task(r, d)
    if t is None: raise Stop(404, "that one is gone")
    fill_task(t, d); touch(t); out = put(r.user, d["list"], i.href, c, d.get("etag") or i.etag); to = d.get("to")
    if to and to != d["list"]:
        with locked("w", r.user):
            target = one(r.user, to, "VCALENDAR")
            if not is_list(target): raise Stop(404, "that list is gone")
            store.move(next(x for _, x in one(r.user, d["list"]).get_multi([i.href])), target, i.href)
        soon()
    return out
@app.on("POST", "/tasks/done")
def tick(r):
    """{"list", "href", "done"}. One that repeats moves on to its next day."""
    d = r.json(); i, c, t = task(r, d); on = d.get("done") is True
    if t is None: raise Stop(404, "that one is gone")
    due, again, now = due_of(t), val(t, "rrule"), touch(t); set_(t, "completed", None); set_(t, "percent-complete", None); set_(t, "status", "NEEDS-ACTION"); after = None
    if on and again and due:
        whole = not isinstance(due, D.datetime)
        try:
            first = D.datetime(due.year, due.month, due.day) if whole else due; rule_ = rrulestr(again, dtstart=first); after = rule_.after(first)
            while after and (after.date() if whole else aware(after)) < (D.date.today() if whole else now): after = rule_.after(after)  # days that went by are not owed
        except (ValueError, TypeError): after = None
        if after:
            new = after.date() if whole else after; gone = new - due; set_(t, "due", new); set_(t, "dtstart", new)
            for a in t.contents.get("valarm", []):
                if hasattr(a, "trigger") and isinstance(a.trigger.value, D.datetime): a.trigger.value += gone
    if on and not after: set_(t, "status", "COMPLETED"); set_(t, "completed", now); set_(t, "percent-complete", "100")
    put(r.user, d["list"], i.href, c, i.etag); return {"ok": True, "next": stamp(new) if after else None}
@app.on("DELETE", "/tasks")
def drop_task(r):
    """One task, or without href everything in the list that is done."""
    k = r.get("list"); i, _, _ = task(r, {"list": k, "href": r.get("href")})
    if i: ask("DELETE", f"/{r.user}/{k}/{i.href}", r.user); soon(); return {"ok": True}
    with locked("w", r.user):
        c = one(r.user, k, "VCALENDAR"); old = [x.href for x in c.get_all() if any(is_done(t) for t in x.vobject_item.contents.get("vtodo", []))]
        for h in old: c.delete(h)
    soon(); return {"ok": True, "deleted": len(old)}

# --- contacts -----------------------------------------------------------------------
def many(card, name): return [{"kind": next((t.lower() for t in x.params.get("TYPE", []) if t.lower() in ("home", "work", "cell")), ""), "value": str(x.value)[:200]} for x in card.contents.get(name, []) if str(x.value).strip()]
@app.on("GET", "/contacts")
def contacts(r):
    out = []
    with locked("r", r.user):
        for k, c in spaces(r.user, "VADDRESSBOOK").items():
            for i in c.get_all():
                try: v = i.vobject_item; b = birthday(v); out.append({"book": k, "href": i.href, "etag": i.etag, "name": val(v, "fn", 200) or "No name", "org": val(v, "org", 200), "tel": many(v, "tel"), "email": many(v, "email"), "note": val(v, "note"), "bday": f"{b[0] or 1604:04}-{b[1]:02}-{b[2]:02}" if b else ""})
                except Exception as e: print(f"could not read {i.href}: {type(e).__name__}: {e}", flush=True)
    return {"contacts": sorted(out, key=lambda c: c["name"].lower())}
def fill_card(v, d):
    name = text(d, "name"); given, _, family = name.rpartition(" ")
    if val(v, "fn") != name or not hasattr(v, "n"): set_(v, "fn", name); set_(v, "n", vobject.vcard.Name(family=family if given else "", given=given or family))
    org = text(d, "org", 200, False)
    if val(v, "org") != org: set_(v, "org", [org] if org else None)
    set_(v, "note", text(d, "note", 5000, False)); bday = d.get("bday") or None
    if bday: moment(d, "bday", True, None)
    set_(v, "bday", bday)
    for n in ("tel", "email"):
        rows = d.get(n)
        if not isinstance(rows, list) or len(rows) > 20 or not all(isinstance(x, dict) and isinstance(x.get("value"), str) for x in rows): raise Stop(400, f"{n} must be a list")
        if [x["value"] for x in many(v, n)] == [x["value"].strip() for x in rows if x["value"].strip()]: continue
        for x in list(v.contents.get(n, [])): v.remove(x)
        for x in rows:
            if x["value"].strip():
                y = v.add(n); y.value = x["value"].strip()[:200]
                if x.get("kind") in ("home", "work", "cell"): y.type_param = x["kind"].upper()
@app.on("POST", "/contacts")
def add_contact(r):
    d = r.json(); v = vobject.vCard(); uid = secrets.token_hex(16); v.add("uid").value = uid; fill_card(v, d); k = d.get("book", "contacts")
    with locked("r", r.user): one(r.user, k, "VADDRESSBOOK")
    return put(r.user, k, uid + ".vcf", v)
@app.on("PUT", "/contacts")
def change_contact(r): d = r.json(); i, v = find(r.user, d.get("book"), d.get("href"), "VADDRESSBOOK"); fill_card(v, d); return put(r.user, d["book"], i.href, v, d.get("etag") or i.etag)
@app.on("DELETE", "/contacts")
def drop_contact(r): i, _ = find(r.user, r.get("book"), r.get("href"), "VADDRESSBOOK"); ask("DELETE", f"/{r.user}/{r.get('book')}/{i.href}", r.user); return {"ok": True}

# --- files from other programs, and back -------------------------------------------------
@app.on("POST", "/import/{id}")
def bring(r, k):
    """An .ics or .vcf file. What is there already is replaced by what is in the file, and nothing else is touched."""
    if r.size > 8 << 20: raise Stop(413, "that file is too big")
    raw = b"".join(r.chunks()).decode("utf-8-sig", "replace"); good = bad = 0
    with locked("r", r.user): c = one(r.user, k); tag = c.tag; have = {i.uid: i.href for i in c.get_all()}
    if ("BEGIN:VCARD" in raw.upper()) != (tag == "VADDRESSBOOK"): raise Stop(400, "contacts need a .vcf file, and calendars an .ics file")
    try: tops = list(vobject.readComponents(raw, ignoreUnreadable=True))
    except Exception: raise Stop(400, "that file can't be read")
    things = {}
    for top in tops:
        if top.name == "VCARD": u = val(top, "uid") or secrets.token_hex(16); set_(top, "uid", u); top.contents.get("fn") or set_(top, "fn", val(top, "org") or val(top, "email") or "No name"); top.contents.get("n") or set_(top, "n", vobject.vcard.Name(given=val(top, "fn"))); things[u] = top
        for e in top.contents.get("vevent", []) if top.name == "VCALENDAR" else []:
            u = val(e, "uid") or secrets.token_hex(16); set_(e, "uid", u); w = things.get(u) or things.setdefault(u, vobject.iCalendar()); w.add(e)
    if not things: raise Stop(400, "there is nothing in that file that fits here")
    if len(things) > 5000: raise Stop(413, "that is too much at once")
    for u, t in things.items():
        href = have.get(u) or re.sub(r"[^A-Za-z0-9_-]", "", u)[:80] + "-" + secrets.token_hex(3) + (".vcf" if t.name == "VCARD" else ".ics")
        try: code = ask("PUT", f"/{r.user}/{k}/{href}", r.user, t.serialize().encode(), {"CONTENT_TYPE": "text/vcard" if t.name == "VCARD" else "text/calendar"})[0]
        except Exception as e: print("could not import one:", type(e).__name__, e, flush=True); code = 500
        good += code < 400; bad += code >= 400
    soon(); return {"added": good, "failed": bad}
@app.on("GET", "/export/{id}")
def take(r, k):
    with locked("r", r.user): c = one(r.user, k); return Reply(c.serialize(), "text/calendar; charset=utf-8" if c.tag == "VCALENDAR" else "text/vcard; charset=utf-8", 200, {"Content-Disposition": f"attachment; filename=\"{KIND[c.tag]}{'.ics' if c.tag == 'VCALENDAR' else '.vcf'}\""})

# --- the home page of VoidCloud shows what the family has on ---
bell = threading.Event()
def soon(): bell.set()
def tell():
    while True:
        try:
            now = D.datetime.now(UTC); rows = []
            with store.acquire_lock("r"):
                c = next(iter(store.discover(f"/{FAMILY}/family/")), None)
                for i in c.get_all() if c else ():
                    if i.component_name == "VEVENT" and i.time_range[0] < now.timestamp() + 60 * 86400 and i.time_range[1] > now.timestamp() - 86400:
                        for e in i.vobject_item.contents.get("vevent", [])[:1]:
                            for t in times(e, now - D.timedelta(1), now + D.timedelta(60)): rows.append({"text": val(e, "summary", 100) or "No title", "day": f"{t:%Y-%m-%d}", **({"time": f"{t:%H:%M}"} if isinstance(t, D.datetime) else {})})
                c = next(iter(store.discover(f"/{FAMILY}/tasks/")), None)
                for i in c.get_all() if c else ():
                    for t in i.vobject_item.contents.get("vtodo", [])[:1]:
                        if (due := due_of(t)) and not is_done(t): rows.append({"text": val(t, "summary", 100) or "No title", "day": f"{due:%Y-%m-%d}", "late": True, **({"time": f"{due:%H:%M}"} if isinstance(due, D.datetime) else {})})
            glance(sorted(rows, key=lambda x: (x["day"], x.get("time", "")))[:100])
        except Exception as e: print("could not write the home page's lines:", type(e).__name__, e, flush=True)
        bell.wait(6 * 3600); time.sleep(2); bell.clear()
if __name__ == "__main__": threading.Thread(target=tell, daemon=True).start(); app.run()
