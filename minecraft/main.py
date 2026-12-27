"""A Minecraft server with a page to look after it. The server itself is Cuberite (cuberite.org, Apache licence), a light one written
in C++. The files in cuberite.tar.gz are its own build for this kind of box. Worlds and settings stay in the app's data folder."""
import collections, hashlib, json, os, pty, re, shutil, signal, subprocess, tarfile, threading, time, zipfile
from kit import DATA, HERE, App, File, Stop, Store, glance, outside, text
app, AT, COPIES, PACK, PORT = App("Minecraft"), DATA / "server", DATA / "copies", HERE / "cuberite.tar.gz", json.loads((HERE / "voidcloud.json").read_text())["ports"][0]["port"]
KEY = f"{PORT}/tcp"
FIRST = {"on": True, "name": "VoidCloud", "mode": 0, "hard": 1, "seed": "", "players": 6, "view": 5, "real": True, "invited": False, "pvp": True, "more": False, "daily": True, "outside": True}
conf = Store("minecraft.json", dict(FIRST)); conf.value = {**FIRST, **conf.value}
LINE, COLOR, NAME, WORLDS = re.compile(r"^(?:(?:Log|Info|Warning|Error): )?\[(\d\d:\d\d:\d\d)\] (.*)$"), re.compile(r"\x1b\[([\d;]*)m"), re.compile(r"[A-Za-z0-9_]{1,16}"), ("world", "world_nether", "world_the_end")

def write_ini(path, wanted):
    """Sets values in one of the server's own files, and leaves everything else in it alone. {section: {key: value}}, None takes the key out."""
    lines, out, now, left = path.read_text(errors="replace").splitlines() if path.exists() else [], [], None, {s: dict(v) for s, v in wanted.items()}
    def rest():
        for k, v in left.pop(now, {}).items():
            if v is not None: out.append(f"{k}={v}")
    for l in lines:
        if m := re.fullmatch(r"\s*\[(.+)\]\s*", l): 
            while out and not out[-1].strip(): out.pop()
            rest(); out.append("") if out else None; now = m[1]
        elif now in left and "=" in l and (k := l.split("=", 1)[0].strip()) in left[now]:
            v = left[now][k]
            if v is not None: out.append(f"{k}={v}"); left[now][k] = None
            continue
        out.append(l)
    rest()
    for now in list(left): out += ["", f"[{now}]"]; rest()
    path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(".new"); tmp.write_text("\n".join(out).strip() + "\n"); os.replace(tmp, path)

class Server:
    def __init__(self):
        self.p, self.lock, self.lines, self.players, self.since, self.ready, self.why, self.falls, self.quiet, self.busy, self.played = None, threading.RLock(), collections.deque(maxlen=600), {}, 0, False, "", [], 0, "", False
    def alive(self): return bool(self.p) and self.p.poll() is None
    def unpack(self):
        """Only when this version isn't there yet. Worlds and settings are not in the pack, so they stay."""
        mark, sign = AT / ".voidcloud", hashlib.sha256(PACK.read_bytes()).hexdigest()
        if mark.exists() and mark.read_text() == sign: return
        AT.mkdir(exist_ok=True)
        with tarfile.open(PACK) as t: t.extractall(AT, filter="data") if hasattr(tarfile, "data_filter") else t.extractall(AT)
        mark.write_text(sign)
    def configure(self):
        c = conf.value; clean = re.sub(r"[\r\n]", " ", c["name"])
        write_ini(AT / "webadmin.ini", {"WebAdmin": {"Enabled": 0}})
        write_ini(AT / "settings.ini", {"Authentication": {"Authenticate": int(c["real"])}, "Server": {"Description": clean, "MaxPlayers": c["players"], "Ports": PORT, "DefaultViewDistance": c["view"], "CustomRedirectUrl": ""}, "Worlds": {"DefaultWorld": "world"}, "Plugins": {"Core": 1}, "RCON": {"Enabled": 0}})
        # The Nether and the End each cost as much memory as the world itself, so they are only there when someone wants them.
        s = AT / "settings.ini"; keep = [l for l in s.read_text().splitlines() if not re.match(r"World=world_", l)]
        if c["more"]: i = keep.index("DefaultWorld=world"); keep[i + 1:i + 1] = ["World=world_nether", "World=world_the_end"]
        s.write_text("\n".join(keep) + "\n")
        for w, kind in zip(WORLDS, ("Overworld", "Nether", "End")):
            write_ini(AT / w / "world.ini", {"General": {"Dimension": kind, "Gamemode": c["mode"], "UnusedChunkCap": 40}, "SpawnPosition": {"MaxViewDistance": c["view"], "PregenerateDistance": 3}, "Mechanics": {"PVPEnabled": int(c["pvp"])}, "Difficulty": {"WorldDifficulty": c["hard"]}, **({"Seed": {"Seed": seed(c["seed"])}} if c["seed"] and not (AT / w / "region").exists() else {}), **({} if kind != "Overworld" else {"LinkedWorlds": {"NetherWorldName": "world_nether" if c["more"] else "", "EndWorldName": "world_the_end" if c["more"] else ""}})})
    def start(self):
        with self.lock:
            if self.alive(): return
            try: self.unpack(); self.configure()
            except (OSError, tarfile.TarError) as e: self.why = f"The server's files could not be put in place: {e}"; return
            self.ready, self.why, self.players = False, "", {}
            mine, its = pty.openpty()  # to a pipe it would hold its messages back. To a screen it says them at once
            try: self.p = subprocess.Popen(["./Cuberite"], cwd=AT, stdin=subprocess.PIPE, stdout=its, stderr=its, text=True, bufsize=1, close_fds=True)
            except OSError as e: os.close(mine); self.why = f"The server can't run here: {e.strerror}"; return
            finally: os.close(its)
            self.since = time.time(); threading.Thread(target=self.listen, args=(self.p, open(mine, "rb", 0)), daemon=True).start()
    def said(self, screen):
        """Its messages, line by line, until it ends."""
        rest = b""
        with screen:
            while True:
                try: b = screen.read(4096)
                except OSError: b = b""  # Linux says this when the other side is gone
                if not b: break
                *lines, rest = (rest + b).split(b"\n")
                for l in lines: yield l.decode(errors="replace").rstrip()
                rest = rest[-4000:]
        if rest: yield rest.decode(errors="replace").rstrip()
    def listen(self, p, screen):
        for l in self.said(screen):
            colors = COLOR.findall(l); l = COLOR.sub("", l); m = LINE.match(l); body = m[2] if m else l; kind = "Error" if any("4" in c for c in colors) else "Warning" if "31;1" in colors else ""
            if not body: continue
            if body.startswith("Startup complete"): self.ready = True; self.say_whitelist()
            if (j := re.fullmatch(r"Player (\w{1,16}) has (joined|left) the game", body)):
                if j[2] == "joined": self.players[j[1]] = time.time(); self.played = True
                else: self.players.pop(j[1], None)
                news()
            if kind and "port" in body.lower() and str(PORT) in body: self.why = body
            self.lines.append([m[1] if m else "", kind, body])
        p.wait(); self.ended(p)
    def ended(self, p):
        with self.lock:
            if p is not self.p: return
            self.p, self.players, self.ready = None, {}, False; news()
            if not conf.value["on"] or self.busy: return
            now = time.time(); self.falls = [t for t in self.falls if now - t < 600] + [now]
            if len(self.falls) > 3: self.why = self.why or "The server stopped by itself several times. Its messages say more."; return
        print("the server stopped by itself, starting it again", flush=True); time.sleep(3)
        if conf.value["on"] and not self.busy: self.start()
    def stop(self):
        with self.lock: p = self.p
        if not p or p.poll() is not None: return
        try: self.send("stop")
        except Stop: pass
        try: p.wait(25)
        except subprocess.TimeoutExpired:
            p.terminate()
            try: p.wait(10)
            except subprocess.TimeoutExpired: p.kill(); p.wait(5)
        with self.lock:
            if self.p is p: self.p, self.players, self.ready = None, {}, False
    def send(self, line):
        with self.lock:
            if not self.alive(): raise Stop(409, "the server is off")
            try: self.p.stdin.write(line + "\n"); self.p.stdin.flush()
            except (OSError, ValueError): raise Stop(409, "the server is off")
    def say_whitelist(self):
        try: self.send("whitelist " + ("on" if conf.value["invited"] else "off"))
        except Stop: pass
    def memory(self):
        try:
            with open(f"/proc/{self.p.pid}/statm") as f: return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
        except (OSError, AttributeError, ValueError): return 0
server = Server()

def wish():
    """VoidCloud opens the way in from the internet, or closes it. Never without real accounts: then anyone could say they are you."""
    c = conf.value; outside(*([KEY] if c["on"] and c["real"] and c["outside"] else []))
conf.after = wish
def around(r):
    p = r.ports; return p and KEY in p["ports"] and {"address": p["address"], "shared": p["shared"], **p["ports"][KEY]} or None
def seed(t):
    if re.fullmatch(r"-?\d{1,10}", t) and abs(int(t)) < 2 ** 31: return int(t)
    return int(hashlib.sha256(t.encode()).hexdigest()[:7], 16)
def news(): n = list(server.players); glance([{"text": f"Playing Minecraft: {', '.join(n[:5])}"}] if n else [])
def admin(r):
    if not r.admin: raise Stop(403, "only an admin can do that")
def player(d):
    n = d.get("name", "")
    if not isinstance(n, str) or not NAME.fullmatch(n): raise Stop(400, "that is not a Minecraft name. It has only letters, numbers and _")
    return n
class pause:
    """The server is off while its world is copied or changed, and comes back afterwards if it was on."""
    def __init__(self, what): self.what = what
    def __enter__(self):
        with server.lock:
            if server.busy: raise Stop(409, f"wait a moment: {server.busy.lower()}")
            server.busy = self.what
        try: server.stop()
        except BaseException: server.busy = ""; raise
    def __exit__(self, *a):
        server.busy = ""
        if conf.value["on"]: server.falls = []; server.start()

@app.on("GET", "/state")
def state(r):
    s = server; c = conf.value; up = s.alive()
    return {"admin": r.admin, "state": "busy" if s.busy else "on" if up and s.ready else "starting" if up else "bad" if c["on"] and s.why else "off", "busy": s.busy, "why": s.why, "since": s.since if up else 0, "players": [{"name": n, "since": t} for n, t in sorted(s.players.items())], "most": c["players"], "port": PORT, "name": c["name"], "real": c["real"], "invited": c["invited"], "outside": c["outside"] and c["real"], "around": around(r), **({"memory": s.memory(), "options": c, "allowed": allowed(), "ops": c.get("ops", []), "copies": copies(), "size": size()} if r.admin else {})}
def allowed(): return conf.value.get("allowed", [])
sized = [0, 0]
def size():
    if time.time() - sized[0] > 60: sized[:] = [time.time(), sum(f.stat().st_size for w in WORLDS for f in (AT / w).rglob("*") if f.is_file())]
    return sized[1]
@app.on("GET", "/messages")
def messages(r): admin(r); return {"lines": list(server.lines)}
@app.on("POST", "/power")
def power(r):
    admin(r); on = r.json().get("on") is True
    if server.busy: raise Stop(409, "wait until that is done")
    with conf: conf.value["on"] = on; conf.save()
    server.falls = []; server.start() if on else server.stop(); return {"ok": True}
@app.on("POST", "/command")
def command(r):
    admin(r); c = text(r.json(), "text", 300).lstrip("/")
    if any(ord(x) < 32 for x in c): raise Stop(400, "one command at a time")
    if c.split()[0].lower() in ("stop", "restart"): raise Stop(400, "use the button to turn the server off")
    server.send(c); return {"ok": True}
@app.on("POST", "/do/{what}")
def do(r, what):
    """Buttons: say, day, night, sun, rain, save, kick, ban, unban, op, deop, allow, forget"""
    admin(r); d = r.json(); simple = {"day": "time day", "night": "time night", "sun": "weather clear", "rain": "weather rain", "save": "save-all"}
    if what in simple: server.send(simple[what]); return {"ok": True}
    if what == "say":
        t = text(d, "text", 200)
        if any(ord(x) < 32 for x in t): raise Stop(400, "one line at a time")
        server.send("say " + t); return {"ok": True}
    n = player(d)
    if what in ("kick", "ban", "unban"): server.send(f"{what} {n}")
    elif what in ("op", "deop", "allow", "forget"):
        server.send({"op": f"op {n}", "deop": f"rank {n} Default", "allow": f"whitelist add {n}", "forget": f"whitelist remove {n}"}[what]); key = "ops" if "op" in what else "allowed"
        with conf: have = [x for x in conf.value.get(key, []) if x.lower() != n.lower()]; conf.value[key] = sorted(have + [n], key=str.lower) if what in ("op", "allow") else have; conf.save()
    else: raise Stop(404, "there is no such button")
    return {"ok": True}
@app.on("PUT", "/options")
def options(r):
    admin(r); d = r.json(); new = dict(conf.value)
    if "name" in d: new["name"] = text(d, "name", 60)
    for k, lo, hi in (("mode", 0, 2), ("hard", 0, 3), ("players", 1, 20), ("view", 3, 8)):
        if k in d:
            if type(d[k]) is not int or not lo <= d[k] <= hi: raise Stop(400, "that choice isn't possible")
            new[k] = d[k]
    for k in ("real", "invited", "pvp", "more", "daily", "outside"):
        if k in d: new[k] = d[k] is True
    again = any(new[k] != conf.value[k] for k in FIRST if k not in ("on", "daily", "invited", "outside")); turned = new["invited"] != conf.value["invited"]
    if again and server.busy: raise Stop(409, "wait until that is done")
    with conf: conf.value.update(new); conf.save()
    if again and server.alive():
        with pause("Restarting"): pass
    elif turned and server.alive(): server.say_whitelist()
    return {"restarted": again}

# --- copies of the world ---
def copies(): return [{"name": f.name, "at": int(f.stat().st_mtime), "size": f.stat().st_size} for f in sorted(COPIES.glob("*.zip"), key=lambda f: -f.stat().st_mtime)]
def copy(why):
    COPIES.mkdir(exist_ok=True); name = COPIES / f"{time.strftime('%Y-%m-%d %H.%M.%S')} {why}.zip"; tmp = name.with_suffix(".part"); files = [f for w in WORLDS if (AT / w).is_dir() for f in (AT / w).rglob("*") if f.is_file()]
    if sum(f.stat().st_size for f in files) > shutil.disk_usage(DATA).free - (1 << 30): raise Stop(507, "not enough space on the disk")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:  # the world is packed already
            for f in files: z.write(f, f.relative_to(AT))
        os.replace(tmp, name)
    finally: tmp.unlink(missing_ok=True)
    for old in copies()[8:]: (COPIES / old["name"]).unlink(missing_ok=True)
def at(name):
    f = COPIES / name
    if "/" in name or f.suffix != ".zip" or not f.is_file(): raise Stop(404, "that copy is gone")
    return f
@app.on("POST", "/copies")
def make(r):
    admin(r)
    with pause("Copying the world"): copy("by hand")
    return {"ok": True}
@app.on("GET", "/copies/{name}")
def fetch_copy(r, n): admin(r); return File(at(n), n)
@app.on("DELETE", "/copies/{name}")
def drop(r, n): admin(r); at(n).unlink(); return {"ok": True}
def clear():
    for w in WORLDS: shutil.rmtree(AT / w, True)
    sized[0] = 0
@app.on("POST", "/copies/{name}/back")
def back(r, n):
    admin(r); f = at(n)
    with zipfile.ZipFile(f) as z:
        if not all(re.fullmatch(r"world(_nether|_the_end)?/[^\0]+", i.filename) and ".." not in i.filename.split("/") for i in z.infolist()): raise Stop(400, "that is not a copy of a world")
        with pause("Putting the world back"): copy("before going back"); clear(); z.extractall(AT)
    return {"ok": True}
@app.on("POST", "/new")
def new_world(r):
    admin(r); s = text(r.json(), "seed", 60, False)
    with pause("Making a new world"):
        copy("before the new world"); clear()
        with conf: conf.value["seed"] = s; conf.save()
    return {"ok": True}
def nightly():
    """A copy at night, on days that somebody played, when nobody is on."""
    while True:
        time.sleep(600)
        try:
            if conf.value["daily"] and server.played and not server.players and 3 <= time.localtime().tm_hour < 6:
                with pause("Copying the world"): copy("by itself")
                server.played = False
        except (Stop, OSError) as e: print("the copy was not made:", e, flush=True)

def leave(*a):
    threading.Thread(target=lambda: (server.__setattr__("busy", "Turning off"), server.stop(), os._exit(0)), daemon=True).start()
if __name__ == "__main__":
    signal.signal(signal.SIGTERM, leave); news(); wish()
    if conf.value["on"]: threading.Thread(target=server.start, daemon=True).start()
    threading.Thread(target=nightly, daemon=True).start(); app.run()
