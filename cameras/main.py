import collections, http.client, ipaddress, os, re, secrets, select, shutil, socket, struct, threading, time, urllib.request
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
import kit
from kit import DATA, App, File, Stop, Store, text
from rtsp import Camera, Trouble, codec, piece, start
app, db, REC = App("Cameras"), Store("cameras.json", []), DATA / "recordings"; REC.mkdir(exist_ok=True); MOST = 6
number = lambda k, d, lo, hi: max(lo, min(hi, int(v))) if (v := os.environ.get(k, "")).isdigit() else d
DAYS, SPACE = number("KEEP_DAYS", 14, 1, 365), number("KEEP_GB", 200, 1, 3000) * 10**9
MODES, SENSE = ("off", "movement", "always"), {"low": 2.6, "normal": 1.8, "high": 1.4}
PATHS = {  # the smaller of a camera's two pictures, which this box can carry easily
    "hikvision": "/Streaming/Channels/102", "dahua": "/cam/realmonitor?channel=1&subtype=1", "reolink": "/h264Preview_01_sub", "tapo": "/stream2", "foscam": "/videoSub", "axis": "/axis-media/media.amp?videocodec=h264", "ubiquiti": "/s1", "phone": "/h264_ulaw.sdp"}

def home(url):
    """Only cameras at home. Not this box itself, where other programs listen."""
    u = urlsplit(url)
    if u.scheme not in ("rtsp", "http") or not u.hostname: raise Stop(400, "the address begins with rtsp:// or http://")
    try: ips = {ipaddress.ip_address(a[4][0].split("%")[0]) for a in socket.getaddrinfo(u.hostname, u.port or 554, type=socket.SOCK_STREAM)}
    except (OSError, ValueError): raise Stop(400, "there is no such address")
    if not all(i.is_private and not i.is_loopback and not i.is_unspecified or os.environ.get("CAMERAS_TEST") for i in ips): raise Stop(400, "cameras have to be on your home network")

class Eye(threading.Thread):
    """Watches one camera: keeps the last seconds for live viewers, notices movement and records."""
    def __init__(self, c): super().__init__(daemon=True); self.c, self.stopped, self.new, self.state, self.why = c, False, threading.Condition(), "connecting", ""; self.reset(); self.seen_moving, self.told, self.typical, self.file, self.shot = 0, 0, None, None, None; self.start()
    def reset(self): self.head, self.codec, self.n, self.live = None, "", 0, collections.deque()  # live: (number, begins with a whole picture?, data)
    def run(self):
        pause = 2
        while not self.stopped:
            began = time.time()
            try: (self.video if self.c["url"].startswith("rtsp") else self.stills)()
            except (Trouble, Stop) as e: self.why = str(e)
            except (OSError, ValueError, IndexError, KeyError, struct.error, http.client.HTTPException) as e: self.why = "the camera stopped answering"; print(self.c["name"], repr(e), flush=True)
            self.close_file(); self.state = "off"
            with self.new: self.reset(); self.new.notify_all()
            pause = 2 if time.time() - began > 60 else min(60, pause * 2); end = time.time() + pause
            while not self.stopped and time.time() < end: time.sleep(.5)
    def video(self):
        home(self.c["url"]); cam = Camera(self.c["url"])
        try:
            cam.open(); sps = next((s for s in cam.sets if s[0] & 31 == 7), None); pps = next((s for s in cam.sets if s[0] & 31 == 8), None); batch, first, clock, at, last = [], None, 0, 0, None
            for t, parts, whole in cam.pictures():
                if self.stopped: return
                for p in parts:
                    if p[0] & 31 == 7 and p != sps: sps, self.head = p, None
                    if p[0] & 31 == 8 and p != pps: pps, self.head = p, None
                if not sps or not pps: continue
                if not self.head:
                    if not whole: continue
                    self.close_file(); batch, last = [], None
                    with self.new: self.head, self.codec = start(sps, pps), codec(sps); self.live.clear()
                    self.state, self.why = "on", ""
                data = b"".join(struct.pack(">I", len(p)) + p for p in parts if p[0] & 31 in (1, 5, 6))
                if last is not None:
                    step = (t - last) & 0xFFFFFFFF; step = step if 0 < step < 900000 else 3000; batch[-1][0] = step; clock += step
                    if whole or clock - at >= 90000: self.put(at, batch); batch, at = [], clock  # a new bit every second
                batch.append([3000, data, whole]); last = t
        finally: cam.close()
    def put(self, at, batch):
        self.n += 1; b = piece(self.n, at, batch); whole = batch[0][2]
        with self.new:
            if whole:
                while self.live and not self.live[0][1]: self.live.popleft()
                while sum(1 for x in self.live if x[1]) >= 2: self.live.popleft(); [self.live.popleft() for _ in range(next((i for i, x in enumerate(self.live) if x[1]), 0))]
            self.live.append((self.n, whole, b)); self.new.notify_all()
            while len(self.live) > 1 and sum(len(x[2]) for x in self.live) > 12 << 20: self.live.popleft()
        self.movement(batch); self.record(b, whole, at)
    def movement(self, batch):
        """Pictures between whole ones only hold what changed. Much bigger than usual means something moved."""
        sizes = [len(d) for _, d, whole in batch if not whole]
        if len(sizes) < 2: return
        now = sum(sizes) / len(sizes); self.typical = now if self.typical is None else self.typical; high = now > self.typical * SENSE[self.c["sense"]] + 300; self.typical += (now - self.typical) * (.2 if now < self.typical else .004 if high else .03); self.high = self.high + 1 if high else 0
        if self.high >= 2 and time.time() - self.since > 20:
            fresh = time.time() - self.seen_moving > 60; self.seen_moving = time.time()
            if fresh and self.c["tell"] and time.time() - self.told > 300: self.told = time.time(); threading.Thread(target=kit.push, args=(f"Movement: {self.c['name']}",), daemon=True).start()
    high, since = 0, time.time()
    def record(self, b, whole, at):
        """One file a minute, each beginning with a whole picture. For "movement" the quiet ones are thrown away again."""
        now = time.time(); minute = int(now) // 60
        if self.c["record"] == "off": return self.close_file()
        if self.file and whole and minute != self.minute: self.close_file()
        if not self.file:
            if not whole or shutil.disk_usage(DATA).free < 20 << 30: return
            self.minute, d = minute, REC / self.c["id"] / time.strftime("%Y-%m-%d", time.localtime(now)); d.mkdir(parents=True, exist_ok=True); self.path = d / (time.strftime("%H%M%S", time.localtime(now)) + ".part"); self.began, self.zero, self.keep = now, at, self.c["record"] == "always"; self.file = open(self.path, "wb", 1 << 18); self.file.write(self.head)
        self.file.write(b[:60] + struct.pack(">Q", at - self.zero) + b[68:])  # every file starts at 0
    def close_file(self):
        if not self.file: return
        f, self.file = self.file, None; moved = self.seen_moving >= self.began - 2
        try:
            f.close()
            if moved or self.keep: self.path.rename(self.path.with_name(self.path.stem + ("m" if moved else "") + ".mp4"))
            else: self.path.unlink()
        except OSError as e: print("could not save a recording:", e, flush=True)
    def stills(self):
        """Simple cameras send one JPEG after another, or one for each question."""
        home(self.c["url"]); u = urlsplit(self.c["url"]); net = u.hostname + (f":{u.port}" if u.port else ""); url = u._replace(netloc=net).geturl(); keys = urllib.request.HTTPPasswordMgrWithDefaultRealm(); keys.add_password(None, url, unquote(u.username or ""), unquote(u.password or "")); go = urllib.request.build_opener(urllib.request.HTTPBasicAuthHandler(keys), urllib.request.HTTPDigestAuthHandler(keys), Same)
        while not self.stopped:
            with go.open(urllib.request.Request(url, headers={"User-Agent": "VoidCloud"}), timeout=15) as r:
                kind = r.headers.get_content_type()
                if kind.startswith("multipart/"):
                    b = b""
                    while not self.stopped:
                        c = r.read1(1 << 16)
                        if not c: raise Trouble("the camera hung up")
                        b += c
                        while (e := b.find(b"\xff\xd9")) >= 0:
                            if (s := b.find(b"\xff\xd8")) >= 0 and s < e: self.still(b[s:e + 2])
                            b = b[e + 2:]
                        if len(b) > 4 << 20: raise Trouble("the pictures are too big")
                elif kind == "image/jpeg": self.still(r.read(4 << 20))
                else: raise Trouble("there is a web page at that address, not a picture. Look for the address of its video or snapshot")
            time.sleep(1)
    def still(self, b):
        with self.new: self.n += 1; self.shot, self.state, self.why = b, "on", ""; self.new.notify_all()
class Same(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, new): home(new); return super().redirect_request(req, fp, code, msg, headers, new)

eyes = {}
def watch(c):
    if e := eyes.pop(c["id"], None): e.stopped = True
    if c: eyes[c["id"]] = Eye(c)
def need(i):
    c = next((c for c in db.value if c["id"] == i), None)
    if not c: raise Stop(404, "that camera was removed")
    return c
def shown(c): e = eyes.get(c["id"]); return {**{k: c[k] for k in ("id", "name", "record", "sense", "tell")}, "url": re.sub(r"(//[^:/@]*):[^@]*@", r"\1:***@", c["url"]), "state": e.state if e else "off", "why": e.why if e else "", "kind": "video" if c["url"].startswith("rtsp") else "stills", "moving": bool(e) and time.time() - e.seen_moving < 15}
@app.on("GET", "/cameras")
def all_(r): used = sum(f.stat().st_size for f in REC.rglob("*.mp4")) if r.get("space") else None; return {"cameras": [shown(c) for c in db.value], "days": DAYS, "space": SPACE, "used": used, "push": bool(os.environ.get("PUSH_URL"))}
def read(d, old={}):
    name = text(d, "name", 60) if "name" in d or not old else old["name"]; out = {**{"record": "movement", "sense": "normal", "tell": False}, **old, "name": name}
    if d.get("record", out["record"]) not in MODES or d.get("sense", out["sense"]) not in SENSE or not isinstance(d.get("tell", False), bool): raise Stop(400, "that setting doesn't exist")
    out.update({k: d[k] for k in ("record", "sense", "tell") if k in d}); return out
@app.on("POST", "/cameras")
def add(r):
    """{"name", "url"} or {"name", "ip", "brand", "user", "word"}. Tries the camera before it is saved."""
    d = r.json(); c = read(d)
    if len(db.value) >= MOST: raise Stop(409, f"{MOST} cameras are the most this box can carry")
    if d.get("url"): url = text(d, "url", 500)
    else:
        ip, user, word = text(d, "ip", 100), text(d, "user", 100, need=False), str(d.get("word", ""))[:100]
        if d.get("brand") not in PATHS: raise Stop(400, "choose a brand")
        if not re.fullmatch(r"[\w.-]+(:\d{1,5})?", ip): raise Stop(400, "that is not an address")
        url = f"rtsp://{quote(user, safe='') + ':' + quote(word, safe='') + '@' if user else ''}{ip}{':8080' if d['brand'] == 'phone' and ':' not in ip else ''}{PATHS[d['brand']]}"
    home(url)
    if url.startswith("rtsp"):
        cam = None
        try: cam = Camera(url, 6); cam.s.settimeout(8); cam.open()
        except Trouble as e: raise Stop(502, str(e))
        except (OSError, ValueError, KeyError, IndexError): raise Stop(502, "the camera answered in a way this app doesn't understand")
        finally:
            if cam: cam.close()
    c.update(id=secrets.token_hex(6), url=url)
    with db: db.value.append(c); db.save()
    watch(c); return {"id": c["id"]}
@app.on("PUT", "/cameras/{id}")
def change(r, i):
    d = r.json()
    with db: c = need(i); c.update(read(d, c)); db.save()
    return shown(c)
@app.on("DELETE", "/cameras/{id}")
def delete(r, i):
    with db: c = need(i); db.value.remove(c); db.save()
    if e := eyes.pop(i, None): e.stopped = True; e.join(3)
    shutil.rmtree(REC / i, ignore_errors=True); return {"ok": True}

@app.on("GET", "/live/{id}")
def live(r, i):
    """?after=0 gives the beginning and everything since the last whole picture, ?after=N waits for what comes next. The first 4 bytes are the new N."""
    need(i); e = eyes[i]; after = int(r.get("after", "0")) if r.get("after", "0").isdigit() else 0; end = time.time() + 12
    with e.new:
        while not e.stopped and (not e.head or not e.live or e.live[-1][0] <= after < e.live[-1][0] + 5):
            if (left := end - time.time()) <= 0 or not e.new.wait(left): raise Stop(503, e.why or "the camera sends no picture yet")
        if e.stopped or not e.live: raise Stop(503, "the camera is off")
        have = list(e.live); n = have[-1][0]
        if after and have[0][0] <= after + 1 and after <= n: out = b"".join(x[2] for x in have if x[0] > after); return struct.pack(">IB", n, 0) + out
        k = max((j for j, x in enumerate(have) if x[1]), default=None)
        if k is None: raise Stop(503, "waiting for a picture")
        name = e.codec.encode(); return struct.pack(">IBB", n, 1, len(name)) + name + e.head + b"".join(x[2] for x in have[k:])
@app.on("GET", "/shot/{id}")
def shot(r, i):
    need(i); e = eyes[i]; after = int(r.get("after", "0")) if r.get("after", "0").isdigit() else 0
    with e.new:
        if not e.shot or e.n <= after: e.new.wait(10)
        if not e.shot: raise Stop(503, e.why or "the camera sends no picture yet")
        return kit.Picture(e.shot)

@app.on("GET", "/days/{id}")
def days(r, i): need(i); d = REC / i; return {"days": sorted((p.name for p in d.iterdir() if re.fullmatch(r"\d{4}-\d\d-\d\d", p.name)), reverse=True) if d.is_dir() else []}
@app.on("GET", "/clips/{id}/{day}")
def clips(r, i, day):
    """[["143205", moved, bytes], ...]"""
    need(i); d = REC / i / day
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", day) or not d.is_dir(): raise Stop(404, "nothing was recorded that day")
    return {"clips": [[f.name[:6], f.stem.endswith("m"), f.stat().st_size] for f in sorted(d.glob("*.mp4"))]}
@app.on("GET", "/clip/{id}/{day}/{time}")
def clip(r, i, day, t):
    c = need(i)
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", day) or not re.fullmatch(r"\d{6}", t): raise Stop(404, "no such recording")
    f = next((f for f in (REC / i / day / (t + e) for e in ("m.mp4", ".mp4")) if f.is_file()), None)
    if not f: raise Stop(404, "that recording is gone")
    return File(f, f"{c['name']} {day} {t[:2]}.{t[2:4]}.mp4" if r.get("save") else None)
def tidy():
    for p in REC.rglob("*.part"): p.unlink(missing_ok=True)  # cut off when the box lost power
    [watch(c) for c in db.value]
    while True:
        try:
            files = sorted((f.parent.name + f.name, f, f.stat().st_size) for f in REC.rglob("*.mp4")); total, old = sum(x[2] for x in files), time.strftime("%Y-%m-%d", time.localtime(time.time() - DAYS * 86400))
            for name, f, n in files:
                if name[:10] < old or total > SPACE or shutil.disk_usage(DATA).free < 20 << 30: f.unlink(missing_ok=True); total -= n
            for d in REC.glob("*/*"):
                if d.is_dir() and not any(d.iterdir()) and d.name != time.strftime("%Y-%m-%d"): d.rmdir()
        except OSError as e: print("tidying:", e, flush=True)
        time.sleep(600)
@app.on("GET", "/look")
def look(r):
    """Addresses at home where something offers camera video."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s: s.connect(("192.0.2.1", 9)); me = s.getsockname()[0]
    if not ipaddress.ip_address(me).is_private: raise Stop(409, "this box is not on a home network")
    found, have = [], {urlsplit(c["url"]).hostname for c in db.value}
    for port in (554, 8554):
        for block in range(1, 255, 64):
            waiting = {}
            for h in range(block, min(block + 64, 255)):
                ip = me.rsplit(".", 1)[0] + f".{h}"
                if ip == me: continue
                s = socket.socket(); s.setblocking(False); s.connect_ex((ip, port)); waiting[s] = ip
            end = time.time() + 1
            while waiting and (left := end - time.time()) > 0:
                for s in select.select([], list(waiting), [], left)[1]:
                    ip = waiting.pop(s)
                    if s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR) == 0: found.append({"ip": ip if port == 554 else f"{ip}:{port}", "used": ip in have})
                    s.close()
            for s in waiting: s.close()
    return {"found": found}
threading.Thread(target=tidy, daemon=True).start(); app.run()
