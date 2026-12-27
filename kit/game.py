"""A game server with a page to look after it: getting the program, turning it on and off, who plays, its settings, its messages,
copies of the world, and friends from outside. What is special about one game is in its main.py. See terraria/main.py for a short one."""
import collections, hashlib, json, os, pty, re, shutil, signal, subprocess, tarfile, threading, time, zipfile
from pathlib import Path
from kit import DATA, HERE, App, File, Stop, Store, fetch, fetch_all, glance, outside, text
AT, COPIES = DATA / "server", DATA / "copies"
COLOR, LETTERS = re.compile(r"\x1b(\[[\d;?]*[A-Za-z]|\][^\x07]*\x07|[=>])"), re.compile(r"[\x00-\x08\x0b-\x1f]")
PORTS = json.loads((HERE / "voidcloud.json").read_text())["ports"]
def memory():
    """The memory of this computer in MB."""
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") >> 20
def look_up(url): return json.loads(fetch_all(url, 8 << 20))
def choice(key, label, options, first, help="", again=True): return {"key": key, "label": label, "kind": "choice", "options": options, "first": first, "help": help, "again": again}
def switch(key, label, first, help="", again=True): return {"key": key, "label": label, "kind": "switch", "first": first, "help": help, "again": again}
def words(key, label, first="", help="", most=60, least=0, secret=False, again=True): return {"key": key, "label": label, "kind": "secret" if secret else "words", "first": first, "help": help, "most": most, "least": least, "again": again}

class Game:
    """fields: the settings, from choice, switch and words. get(game): makes sure the program is there. start(game): (command, folder, environment).
    ready, joined, left: what the program says then; the name is in group 1. stop: a command, or a signal. worlds(game): files and folders in AT that a copy holds.
    agree: (text, address) of terms that an admin has to accept first. closed(conf): why friends from outside can't be let in, if so.
    say, kick, buttons: commands. lists: [(key, title, help, command to add, command to take away)]. addons: (folder in AT, ending, title, help)."""
    def __init__(self, title, fields, get, start, ready, worlds, joined=None, left=None, stop="stop", steps=(), agree=None, closed=lambda c: "", say="", kick="", buttons=(), lists=(), addons=None, name=r"[\w .-]{1,32}", seed=False, hint="help", address="", needs_restart=True, calm=()):
        self.title, self.fields, self.get, self.start_line, self.worlds, self.stop_with, self.steps, self.agree, self.closed, self.say, self.kick, self.buttons, self.lists, self.addons, self.seed, self.hint, self.address = title, fields, get, start, worlds, stop, steps, agree, closed, say, kick, dict(buttons), lists, addons, seed, hint, address
        self.ready_rx, self.joined, self.left, self.name, self.calm = re.compile(ready), joined and re.compile(joined), left and re.compile(left), re.compile(name), [re.compile(x) for x in calm]
        first = {"on": not agree, "agreed": not agree, "daily": True, "outside": False, "seed": "", **{f["key"]: f["first"] for f in fields}, **{l[0]: [] for l in lists}}
        self.store = Store("game.json", dict(first)); self.store.value = {**first, **self.store.value}; self.store.after = self.wish
        self.p, self.lock, self.lines, self.players, self.since, self.ready, self.why, self.falls, self.busy, self.played, self.now, self.sized = None, threading.RLock(), collections.deque(maxlen=800), {}, 0, False, "", [], "", False, None, [0, 0]
        self.app = App(title); self.routes()
    @property
    def conf(self): return self.store.value
    # --- getting files ---
    def load(self, url, to, size=0, what="", **sums):
        """Fetches a file. sha256=, sha512= or sha1=: what it must add up to."""
        self.now = {"what": what or f"Getting {self.title}", "done": 0, "size": size}; part = Path(str(to) + ".part"); part.parent.mkdir(parents=True, exist_ok=True); signs = {k: hashlib.new(k) for k in sums}
        try:
            with fetch(url, timeout=60) as r, open(part, "wb") as f:
                self.now["size"] = int(r.headers.get("Content-Length") or size or 0)
                while c := r.read(1 << 17): f.write(c); [s.update(c) for s in signs.values()]; self.now["done"] += len(c)
            if self.now["size"] and self.now["done"] < self.now["size"] or any(s.hexdigest() != sums[k].lower() for k, s in signs.items()): raise Stop(502, "what arrived is not the file it should be, so it was thrown away")
            os.replace(part, to)
        finally: part.unlink(missing_ok=True)
        return to
    def unpack(self, pack, to, strip=0):
        """A tar or zip file into a new folder. strip: how many folders at its top to leave out."""
        self.now = {"what": "Unpacking", "done": 0, "size": 0}; new = Path(str(to) + ".new"); shutil.rmtree(new, True); new.mkdir(parents=True)
        if zipfile.is_zipfile(pack):
            with zipfile.ZipFile(pack) as z:
                z.extractall(new)
                for i in z.infolist():
                    if i.external_attr >> 16 & 0o100: (new / i.filename).chmod(0o755)
            for t in list(new.glob("*.tar")): self.untar(t, new); t.unlink()
        else: self.untar(pack, new)
        top = new
        for _ in range(strip): top = next(p for p in top.iterdir() if p.is_dir())
        shutil.rmtree(to, True); os.replace(top, to); shutil.rmtree(new, True); return to
    @staticmethod
    def untar(pack, to):
        with tarfile.open(pack) as t: t.extractall(to, filter="data") if hasattr(tarfile, "data_filter") else t.extractall(to)
    # --- the program ---
    def alive(self): return bool(self.p) and self.p.poll() is None
    def start(self):
        with self.lock:
            if self.alive() or self.now or not self.conf["agreed"]: return
            self.now = {"what": "Starting", "done": 0, "size": 0}; self.ready, self.why, self.players = False, "", {}
        try:
            AT.mkdir(exist_ok=True); self.get(self); line, at, env = self.start_line(self); mine, its = pty.openpty()  # to a pipe many programs hold their messages back
            with self.lock:
                if not self.conf["on"]: os.close(mine); os.close(its); return
                try: self.p = subprocess.Popen([str(x) for x in line], cwd=at, env={**{k: v for k, v in os.environ.items() if k not in ("VOIDCLOUD_KEY", "PORT")}, "TERM": "dumb", **env}, stdin=subprocess.PIPE, stdout=its, stderr=its, text=True, bufsize=1, start_new_session=True)
                except OSError: os.close(mine); raise
                finally: os.close(its)
                self.since = time.time(); threading.Thread(target=self.listen, args=(self.p, open(mine, "rb", 0)), daemon=True).start()
        except (Stop, OSError, ValueError, KeyError, StopIteration, subprocess.SubprocessError, tarfile.TarError, zipfile.BadZipFile) as e: self.why = f"It could not start: {str(e) or type(e).__name__}"; print(repr(e), flush=True)
        finally: self.now = None
    def listen(self, p, screen):
        rest = b""
        with screen:
            while True:
                try: b = screen.read(8192)
                except OSError: b = b""  # Linux says this when the other side is gone
                if not b: break
                *lines, rest = (rest + b).split(b"\n"); rest = rest[-4000:]
                for l in lines: self.hear(LETTERS.sub("", COLOR.sub("", l.decode(errors="replace"))).rstrip())
        p.wait(); self.ended(p)
    def hear(self, l):
        if not l or any(c.search(l) for c in self.calm): return
        self.lines.append(l[:600])
        if not self.ready and self.ready_rx.search(l): self.ready = True; self.falls = self.falls[-2:]; print(f"{self.title} is ready to play", flush=True)
        if self.joined and (m := self.joined.search(l)): self.players[m[1]] = time.time(); self.played = True; self.news()
        elif self.left and (m := self.left.search(l)): self.players.pop(m[1], None); self.news()
    def ended(self, p):
        with self.lock:
            if p is not self.p: return
            self.p, self.players, self.ready = None, {}, False; self.news()
            if not self.conf["on"] or self.busy: return
            now = time.time(); self.falls = [t for t in self.falls if now - t < 900] + [now]
            if len(self.falls) > 3: self.why = "It stopped by itself several times. Its messages say more."; return
        print("the game stopped by itself, starting it again", *list(self.lines)[-5:], sep="\n", flush=True); time.sleep(5)
        if self.conf["on"] and not self.busy: self.start()
    def stop(self):
        with self.lock: p = self.p
        if not p or p.poll() is not None: return
        try: self.send(self.stop_with) if isinstance(self.stop_with, str) else os.killpg(p.pid, self.stop_with)
        except (Stop, OSError): pass
        for wait, how in ((60, signal.SIGTERM), (10, signal.SIGKILL), (5, None)):
            try: p.wait(wait); break
            except subprocess.TimeoutExpired:
                if how: os.killpg(p.pid, how)
        with self.lock:
            if self.p is p: self.p, self.players, self.ready = None, {}, False; self.news()
    def send(self, line):
        with self.lock:
            if not self.alive(): raise Stop(409, "the server is off")
            try: self.p.stdin.write(line + "\n"); self.p.stdin.flush()
            except (OSError, ValueError): raise Stop(409, "the server is off")
    def used(self):
        try:
            with open(f"/proc/{self.p.pid}/statm") as f: return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
        except (OSError, AttributeError, ValueError): return 0
    def news(self): n = list(self.players); glance([{"text": f"Playing {self.title}: {', '.join(n[:5])}"}] if n else [])
    def keys(self): return [f"{p['port']}/{p.get('protocol', 'tcp')}" for p in PORTS]
    def wish(self): c = self.conf; outside(*(self.keys() if c["on"] and c["agreed"] and c["outside"] and not self.closed(c) else []))
    def pause(self, what): return Pause(self, what)
    # --- copies ---
    def held(self): return [f for w in self.worlds(self) for f in ((AT / w).rglob("*") if (AT / w).is_dir() else [AT / w]) if f.is_file() and not f.is_symlink()]
    def size(self):
        if time.time() - self.sized[0] > 60: self.sized = [time.time(), sum(f.stat().st_size for f in self.held() if f.exists())]
        return self.sized[1]
    def copies(self): return [{"name": f.name, "at": int(f.stat().st_mtime), "size": f.stat().st_size} for f in sorted(COPIES.glob("*.zip"), key=lambda f: -f.stat().st_mtime)]
    def copy(self, why):
        COPIES.mkdir(exist_ok=True); files = self.held()
        if not files: return False
        if sum(f.stat().st_size for f in files) > shutil.disk_usage(DATA).free - (1 << 30): raise Stop(507, "not enough space on the disk")
        name = COPIES / f"{time.strftime('%Y-%m-%d %H.%M.%S')} {why}.zip"; tmp = name.with_suffix(".part")
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1, strict_timestamps=False) as z:
                for f in files: z.write(f, f.relative_to(AT))
            os.replace(tmp, name)
        finally: tmp.unlink(missing_ok=True)
        for old in self.copies()[8:]: (COPIES / old["name"]).unlink(missing_ok=True)
        return True
    def clear(self):
        for w in self.worlds(self): shutil.rmtree(AT / w) if (AT / w).is_dir() else (AT / w).unlink(missing_ok=True)
        self.sized = [0, 0]
    # --- the page ---
    def routes(self):
        on = self.app.on
        def admin(r):
            if not r.admin: raise Stop(403, "only an admin can do that")
        def player(d):
            n = d.get("name", "")
            if not isinstance(n, str) or not self.name.fullmatch(n): raise Stop(400, "that is not a name in this game")
            return n
        def saved(name):
            f = COPIES / name
            if "/" in name or f.suffix != ".zip" or not f.is_file(): raise Stop(404, "that copy is gone")
            return f
        def options_of(f): return f["options"]() if callable(f["options"]) else f["options"]
        @on("GET", "/state")
        def state(r):
            c = self.conf; up = self.alive(); now = self.now; p = r.ports; key = self.keys()[0]
            mode = "agree" if not c["agreed"] else "busy" if self.busy else "getting" if now else "on" if up and self.ready else "starting" if up else "bad" if c["on"] and self.why else "off"
            return {"title": self.title, "admin": r.admin, "state": mode, "busy": self.busy, "now": now, "why": self.why, "since": self.since if up else 0, "memory": self.used(), "players": [{"name": n, "since": t} for n, t in sorted(self.players.items())], "counts": bool(self.joined), "port": PORTS[0]["port"], "address": self.address, "steps": self.steps(self) if callable(self.steps) else list(self.steps),
                    "agree": self.agree, "say": bool(self.say), "kick": bool(self.kick), "buttons": list(self.buttons), "closed": self.closed(c), "outside": c["outside"], "around": p and key in p["ports"] and {"address": p["address"], "shared": p["shared"], **p["ports"][key]} or None,
                    **({"fields": [{**f, "options": options_of(f) if f["kind"] == "choice" else None, "value": c[f["key"]]} for f in self.fields], "lists": [{"key": l[0], "title": l[1], "help": l[2], "names": c[l[0]]} for l in self.lists], "daily": c["daily"], "seed": self.seed, "hint": self.hint, "size": self.size(), "copies": self.copies(), "addons": self.addons and {"title": self.addons[2], "help": self.addons[3], "ending": self.addons[1], "files": sorted(f.name for f in (AT / self.addons[0]).glob("*" + self.addons[1]))}} if r.admin else {})}
        @on("GET", "/messages")
        def messages(r): admin(r); return {"lines": list(self.lines)}
        @on("POST", "/agree")
        def agree(r):
            admin(r)
            with self.store: self.conf.update(agreed=True, on=True); self.store.save()
            threading.Thread(target=self.start, daemon=True).start(); return {"ok": True}
        @on("POST", "/power")
        def power(r):
            admin(r); want = r.json().get("on") is True
            if self.busy: raise Stop(409, "wait until that is done")
            if not self.conf["agreed"]: raise Stop(409, "accept the terms first")
            with self.store: self.conf["on"] = want; self.store.save()
            self.falls = []; threading.Thread(target=self.start, daemon=True).start() if want else self.stop(); self.why = "" if not want else self.why; return {"ok": True}
        @on("POST", "/command")
        def command(r):
            admin(r); c = text(r.json(), "text", 300)
            if any(ord(x) < 32 for x in c): raise Stop(400, "one command at a time")
            self.send(c); return {"ok": True}
        @on("POST", "/do/{what}")
        def do(r, what):
            admin(r); d = r.json()
            if what in self.buttons: self.send(self.buttons[what]); return {"ok": True}
            if what == "say" and self.say:
                t = text(d, "text", 200)
                if any(ord(x) < 32 for x in t): raise Stop(400, "one line at a time")
                self.send(self.say.format(t)); return {"ok": True}
            if what == "kick" and self.kick: self.send(self.kick.format(player(d))); return {"ok": True}
            raise Stop(404, "there is no such button")
        @on("POST", "/lists/{key}")
        def lists(r, key):
            admin(r); d = r.json(); l = next((l for l in self.lists if l[0] == key), None)
            if not l: raise Stop(404, "there is no such list")
            n, add = player(d), d.get("on") is True
            with self.store: have = [x for x in self.conf[key] if x.lower() != n.lower()]; self.conf[key] = sorted(have + [n] if add else have, key=str.lower); self.store.save()
            if self.alive() and self.ready: self.send(l[3 if add else 4].format(n))
            return {"ok": True}
        @on("PUT", "/options")
        def options(r):
            admin(r); d = r.json(); new, again = dict(self.conf), False
            for f in self.fields:
                k = f["key"]
                if k not in d: continue
                v = d[k]
                if f["kind"] == "switch": v = v is True
                elif f["kind"] == "choice":
                    if v not in [o[0] for o in options_of(f)]: raise Stop(400, "that choice isn't possible")
                else:
                    v = text(d, k, f["most"], False)
                    if any(ord(x) < 32 or x in '"\\' for x in v): raise Stop(400, "no quotation marks, please")
                    if len(v) < f["least"]: raise Stop(400, f"at least {f['least']} characters")
                again |= f["again"] and v != new[k]; new[k] = v
            for k in ("daily", "outside"):
                if k in d: new[k] = d[k] is True
            if again and self.busy: raise Stop(409, "wait until that is done")
            if again and self.now: raise Stop(409, "wait until it has started")
            with self.store: self.conf.update(new); self.store.save()
            if again and self.alive():
                with self.pause("Starting again"): pass
            elif again and new["on"]: threading.Thread(target=self.start, daemon=True).start()
            return {"restarted": again and new["on"]}
        @on("POST", "/copies")
        def make(r):
            admin(r)
            with self.pause("Copying the world"):
                if not self.copy("by hand"): raise Stop(409, "there is no world yet. This game makes it when the first person joins")
            return {"ok": True}
        @on("GET", "/copies/{name}")
        def fetch_copy(r, n): admin(r); return File(saved(n), n)
        @on("DELETE", "/copies/{name}")
        def drop(r, n): admin(r); saved(n).unlink(); return {"ok": True}
        @on("POST", "/copies/{name}/back")
        def back(r, n):
            admin(r); f = saved(n)
            with zipfile.ZipFile(f) as z:
                if any(i.filename.startswith("/") or ".." in i.filename.split("/") for i in z.infolist()): raise Stop(400, "that is not a copy of a world")
                with self.pause("Putting the world back"): self.copy("before going back"); self.clear(); z.extractall(AT)
            return {"ok": True}
        @on("POST", "/new")
        def new_world(r):
            admin(r); s = text(r.json(), "seed", 60, False)
            if not re.fullmatch(r"[\w -]*", s): raise Stop(400, "a seed has only letters and numbers")
            with self.pause("Making a new world"):
                self.copy("before the new world"); self.clear()
                with self.store: self.conf["seed"] = s; self.store.save()
            return {"ok": True}
        if not self.addons: return
        folder, ending = self.addons[:2]
        def plain(n):
            if not re.fullmatch(r"[\w+()\[\] .-]{1,120}", n) or n.startswith(".") or not n.endswith(ending): raise Stop(400, f"that is not a file ending in {ending}")
            return AT / folder / n
        @on("PUT", "/addons/{name}")
        def add(r, n): admin(r); p = plain(n); p.parent.mkdir(parents=True, exist_ok=True); r.save(p); return {"ok": True}
        @on("DELETE", "/addons/{name}")
        def take(r, n): admin(r); plain(n).unlink(missing_ok=True); return {"ok": True}
    def nightly(self):
        """A copy at night, on days that somebody played, when nobody is on. Games that don't say who plays get one every night."""
        while True:
            time.sleep(600)
            try:
                if self.conf["daily"] and self.alive() and (self.played or not self.joined) and not self.players and time.localtime().tm_hour == 4 and not any(time.time() - c["at"] < 40000 for c in self.copies() if "by itself" in c["name"]):
                    with self.pause("Copying the world"): self.copy("by itself")
                    self.played = False
            except (Stop, OSError) as e: print("the copy was not made:", e, flush=True)
    def run(self):
        def leave(*a): self.busy = "Turning off"; threading.Thread(target=lambda: (self.stop(), os._exit(0)), daemon=True).start()
        signal.signal(signal.SIGTERM, leave); self.news(); self.wish()
        if self.conf["on"]: threading.Thread(target=self.start, daemon=True).start()
        threading.Thread(target=self.nightly, daemon=True).start(); self.app.run()

class Pause:
    """The game is off while its world is copied or changed, and comes back afterwards if it was on."""
    def __init__(self, game, what): self.game, self.what = game, what
    def __enter__(self):
        g = self.game
        with g.lock:
            if g.busy: raise Stop(409, f"wait a moment: {g.busy.lower()}")
            if g.now: raise Stop(409, "wait until it has started")
            g.busy = self.what
        try: g.stop()
        except BaseException: g.busy = ""; raise
    def __exit__(self, *a):
        g = self.game; g.busy = ""
        if g.conf["on"]: g.falls = []; threading.Thread(target=g.start, daemon=True).start()
