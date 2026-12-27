"""The shared base of the ready-made apps: a small web server and saved data. People log in to VoidCloud, not to the app:
VoidCloud checks every visitor and says who it is. r.user is their name ("" for a stranger, if the app is open to all), and r.admin whether they manage the box."""
import base64, hashlib, hmac, http.client, ipaddress, json, mimetypes, os, re, shutil, socket, sys, threading, time, traceback, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

HERE, DATA = Path(__file__).resolve().parent, Path(os.environ["DATA_DIR"])
KINDS = {".js": "text/javascript", ".css": "text/css"}
PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>%s</title><link rel="icon" href="data:,"><script src="/kit/theme.js?v=VER"></script><link rel="stylesheet" href="/kit/style.css?v=VER">MAP
<body class="app"><main id="view"></main><div id="note" role="status" hidden></div>
<dialog id="ask"><form id="askform"><p id="asktext"></p><input id="askinput" aria-labelledby="asktext"><div class="row end"><button type="button" id="askno">Cancel</button><button id="askok" class="main"></button></div></form></dialog>
<script type="module" src="/kit/app.js?v=VER"></script></body></html>"""
# A browser keeps these files and never asks again, until an update gives them another name. MAP says so for what they import.
VER = hashlib.sha256(repr(sorted((f.name, f.stat().st_mtime_ns, f.stat().st_size) for f in HERE.iterdir() if f.suffix in KINDS)).encode()).hexdigest()[:12]
MAP = json.dumps({"imports": {f"/kit/{f.name}": f"/kit/{f.name}?v={VER}" for f in sorted(HERE.glob("*.js"))}})
PAGE = PAGE.replace("VER", VER).replace("MAP", '<script type="importmap">' + MAP + "</script>"); MAY = base64.b64encode(hashlib.sha256(MAP.encode()).digest()).decode()


class Stop(Exception):
    """raise Stop(404, "no such note")"""
    def __init__(self, code, msg): super().__init__(msg); self.code = code

class File:
    """Return this to send a file. download: the name to save it as."""
    def __init__(self, path, download=None, keep=False): self.path, self.download, self.keep = Path(path), download, keep  # keep: it never changes under this address

class Picture:
    """Return this to send a JPEG picture from memory."""
    def __init__(self, data): self.data = data

def push(message, title=""):
    """An alert on people's phones, if the app has a PUSH_URL setting: an address of the ntfy app."""
    url = os.environ.get("PUSH_URL", "").strip()
    if not re.fullmatch(r"https?://\S+", url): return False
    try: urllib.request.urlopen(urllib.request.Request(url, message.encode(), {"Title": re.sub(r"[^ -~]", "", title) or "VoidCloud", "User-Agent": "VoidCloud"}), timeout=15).close(); return True
    except (OSError, ValueError, http.client.HTTPException) as e: print("could not send the alert:", e, flush=True); return False

one_glance = threading.Lock()
def glance(items):
    """What the home page of VoidCloud shows of this app, even while it sleeps. Each is {"text"}, and if you like "day" (2026-12-31),
    "time" (18:30), "repeat" (week, month, year), "late": True to keep showing it after its day, "for": the one person who sees it, and "bad": True for trouble."""
    f = DATA / "glance.json"; new = json.dumps({"items": items[:500]})
    try:
        with one_glance:
            if not f.exists() or f.read_text() != new: tmp = DATA / "glance.new"; tmp.write_text(new); os.replace(tmp, f)
    except OSError as e: print("could not write the home page's lines:", e, flush=True)

class Stream:
    """Return this to pass on something from the internet, such as a radio station, while it arrives. r: from fetch()."""
    def __init__(self, r): self.r = r

def public(url):
    """Refuses addresses inside the home network, so nobody can use an app to look around there."""
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname: raise Stop(400, "that is not a web address")
    try: found = {a[4][0] for a in socket.getaddrinfo(u.hostname, u.port or 80, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError, ValueError): raise Stop(502, "could not find that address. Is the internet working?")
    if not found or not all(ipaddress.ip_address(a.split("%")[0]).is_global for a in found): raise Stop(400, "that address is not on the internet")
    return url
class Careful(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, new): public(new); return super().redirect_request(req, fp, code, msg, headers, new)
def fetch(url, headers={}, timeout=15):
    """Opens an address on the internet. Use it with "with", or give it to Stream."""
    try: return urllib.request.build_opener(Careful).open(urllib.request.Request(public(url), headers={"User-Agent": "VoidCloud", **headers}), timeout=timeout)
    except urllib.error.HTTPError as e: e.close(); raise Stop(502, f"the other side said no ({e.code})")
    except (OSError, ValueError, http.client.HTTPException) as e: raise Stop(502, f"could not reach {urlsplit(url).hostname}: {getattr(e, 'reason', e)}")
def fetch_all(url, most=4 << 20):
    with fetch(url) as r:
        try: b = r.read(most + 1)
        except (OSError, http.client.HTTPException): raise Stop(502, "the other side stopped answering")
    if len(b) > most: raise Stop(502, "that is too big")
    return b

class Reply:
    """Return this to answer with anything else: Reply(b"...", "image/png"), or Reply("", "", 301, {"Location": "/x"})"""
    def __init__(self, body=b"", kind="application/octet-stream", code=200, headers={}): self.body, self.kind, self.code, self.headers = body.encode() if isinstance(body, str) else body, kind, code, headers

class Store:
    """A value kept in a JSON file. Use "with store:" around changes, then store.save()."""
    after = None  # called after every save
    def __init__(self, name, empty): self.path, self.lock = DATA / name, threading.RLock(); self.spare = self.path.with_suffix(".spare"); self.value = self.load(empty)
    def load(self, empty):
        """A file damaged by a power cut is set aside, and the spare copy used instead."""
        if not self.path.exists(): return empty
        try: v = json.loads(self.path.read_text()); self.keep_spare(); return v
        except ValueError: os.replace(self.path, self.path.with_suffix(".damaged")); print(f"{self.path.name} was damaged, using the spare copy", flush=True)
        try: v = json.loads(self.spare.read_text())
        except (OSError, ValueError): return empty
        shutil.copyfile(self.spare, self.path); return v
    def keep_spare(self): tmp = self.path.with_suffix(".spare-new"); shutil.copyfile(self.path, tmp); os.replace(tmp, self.spare)
    def __enter__(self): self.lock.acquire(); return self
    def __exit__(self, *a): self.lock.release()
    def save(self):
        tmp = self.path.with_suffix(".new")
        with open(tmp, "w") as f: f.write(json.dumps(self.value)); f.flush(); os.fsync(f.fileno())
        if self.path.exists() and (not self.spare.exists() or time.time() - self.spare.stat().st_mtime > 3600): self.keep_spare()
        os.replace(tmp, self.path)
        if self.after: self.after()

class Through:
    """Return this from an app.through() function to show what another program of this app answers: Through(29001)"""
    def __init__(self, port): self.port = port

def outside(*ports):
    """Which of this app's ports the internet may use now: outside("25565/tcp"), or outside() for none. Only for ports with "outside": "ask" in voidcloud.json."""
    f = DATA / "ports.json"; tmp = f.with_suffix(".new"); tmp.write_text(json.dumps({"outside": ports})); os.replace(tmp, f)

class Request:
    def __init__(self, h, query, user="", admin=False): self.h, self.query, self.user, self.admin = h, query, user, admin
    def get(self, k, default=""): return self.query.get(k, [default])[0]
    @property
    def ports(self):
        """What VoidCloud did for the ports of this app: {"address", "shared", "ports": {"25565/tcp": {"home", "outside", "wanted", "allowed", "error"}}}, or None."""
        try: return json.loads(self.h.headers.get("X-VoidCloud-Ports", ""))
        except ValueError: return None
    @property
    def people(self):
        """The names of everyone who may open this app."""
        return sorted({x for x in self.h.headers.get("X-VoidCloud-People", "").split(",") if x} | ({self.user} if self.user else set()))
    @property
    def size(self): return self.h.unread
    def chunks(self):
        while self.h.unread:
            c = self.h.rfile.read(min(self.h.unread, 1 << 18))
            if not c: raise Stop(400, "upload was cut short")
            self.h.unread -= len(c); yield c
    def json(self):
        if self.size > 2 << 20: raise Stop(413, "too much text")
        try: d = json.loads(b"".join(self.chunks()))
        except ValueError: d = None
        if not isinstance(d, dict): raise Stop(400, "expected JSON")
        return d
    def save(self, path, keep_free=1 << 30):
        if self.size > shutil.disk_usage(DATA).free - keep_free: raise Stop(507, "not enough space on the disk")
        tmp = Path(str(path) + ".part")
        try:
            with open(tmp, "wb") as f:
                for c in self.chunks(): f.write(c)
            os.replace(tmp, path)
        finally: tmp.unlink(missing_ok=True)

def text(d, key, most=200, need=True):
    v = d.get(key, ""); v = v.strip() if isinstance(v, str) else ""
    if need and not v: raise Stop(400, f"{key} is needed")
    if len(v) > most: raise Stop(400, f"{key} is too long")
    return v


class App:
    def __init__(self, title, home="/"): self.title, self.key, self.routes, self.home, self.other = title, os.environ.get("VOIDCLOUD_KEY", ""), [], home, None; self.inner = None; self.wild = []
    def on(self, method, pattern):
        rx = re.compile("".join("([^/]+)" if x.startswith("{") else re.escape(x) for x in re.split(r"(\{\w+\})", pattern)))
        def add(fn): self.routes.append((method, rx, fn)); return fn
        return add
    def fallback(self, fn): self.other = fn; return fn
    def through(self, start):
        """Everything under this address is answered by another program: @app.through("/read")"""
        def add(fn): self.inner = (start, fn); return fn
        return add
    def programs(self, fits):
        """For programs that speak something else than the page, such as a phone's calendar: @app.programs(lambda method, path: ...) on
        a function(h, path, user, admin) that returns a Reply. "clients": true in voidcloud.json lets them log in with an app password."""
        def add(fn): self.wild.append((fits, fn)); return fn
        return add
    def run(self):
        app = self
        class Handler(BaseHTTPRequestHandler):
            protocol_version, disable_nagle_algorithm, timeout, server_version, sys_version = "HTTP/1.1", True, 60, "VoidCloud-app", ""
            def log_request(self, *a): pass
            def handle(self):
                try: super().handle()
                except (ConnectionError, socket.timeout): pass
            def go(self): app.answer(self)
            do_GET = do_PUT = do_POST = do_DELETE = go
            do_HEAD = do_OPTIONS = do_PROPFIND = do_PROPPATCH = do_REPORT = do_MKCOL = do_MKCALENDAR = do_MOVE = go  # see programs()
        s = ThreadingHTTPServer(("0.0.0.0", int(os.environ["PORT"])), Handler); s.daemon_threads = True; print(f"{self.title} is ready", flush=True); s.serve_forever()
    def answer(self, h):
        n = h.headers.get("Content-Length", ""); h.unread = int(n) if re.fullmatch(r"[0-9]{1,13}", n) else 0
        if "Transfer-Encoding" in h.headers: h.close_connection = True; return self.send(h, 411, {"error": "Content-Length is required"})
        u = urlsplit(h.path)
        try:
            try: out = self.find(h, u); self.send(h, 200, out)
            except Stop as e: self.drain(h); self.send(h, e.code, {"error": str(e)})
            except (ConnectionError, socket.timeout): raise
            except Exception as e: traceback.print_exc(); self.drain(h); self.send(h, 500, {"error": getattr(e, "strerror", None) or "something went wrong, see the app's output"})
        except (ConnectionError, socket.timeout): h.close_connection = True
        if h.unread: h.close_connection = True
    def drain(self, h):
        left = min(h.unread, 8 << 20)
        while left > 0 and (c := h.rfile.read(min(left, 1 << 16))): left -= len(c); h.unread -= len(c)
    def find(self, h, u):
        host = re.sub(r":\d+$", "", h.headers.get("Host", "")).lower()  # a web page on the internet must not reach this app through a made-up name
        if not re.fullmatch(r"[\d.]+|\[[0-9a-f:]+\]|[^.]+|.+\.(local|lan|home|internal|localhost|ts\.net|netbird\.(cloud|selfhosted))", host): raise Stop(403, "open this app by the box's address")
        path = u.path
        if self.inner and h.command == "GET" and (path + "/").startswith(self.inner[0] + "/"):
            if not self.key or not hmac.compare_digest(h.headers.get("X-VoidCloud-Key", "").encode(), self.key.encode()): raise Stop(403, "open this app from VoidCloud")
            return self.inner[1](None)
        for fits, fn in self.wild:
            if fits(h.command, path):
                if not self.key or not hmac.compare_digest(h.headers.get("X-VoidCloud-Key", "").encode(), self.key.encode()): raise Stop(403, "open this app from VoidCloud")
                return fn(h, path, h.headers.get("X-VoidCloud-User", ""), h.headers.get("X-VoidCloud-Admin") == "1")
        if h.command == "GET" and path.startswith("/kit/"):
            f = HERE / path[5:]
            if "/" in path[5:] or f.suffix not in KINDS or not f.is_file(): raise Stop(404, "not found")
            return File(f, keep=parse_qs(u.query).get("v") == [VER])
        hit = next(((fn, m) for method, rx, fn in self.routes if method == h.command and (m := rx.fullmatch(path))), None); page = h.command == "GET" and path == self.home
        if not hit and not page:
            if self.other and h.command == "GET": return self.other(unquote(path))
            raise Stop(404, "not found")
        if not self.key or not hmac.compare_digest(h.headers.get("X-VoidCloud-Key", "").encode(), self.key.encode()): raise Stop(403, "open this app from VoidCloud")
        user, admin = h.headers.get("X-VoidCloud-User", ""), h.headers.get("X-VoidCloud-Admin") == "1"
        if self.other and not admin: raise Stop(403, "only an admin can change this site")  # everyone may see the pages, see fallback
        if h.command != "GET" and h.headers.get("X-App") != "1": raise Stop(403, "this must come from the app's own page")
        return PAGE % self.title if page else hit[0](Request(h, parse_qs(u.query), user, admin), *[unquote(g) for g in hit[1].groups()])
    def relay(self, h, r):
        with r:
            kind = r.headers.get_content_type(); kind = kind if kind.startswith("audio/") else "audio/mpeg"; h.send_response(r.status if r.status == 206 else 200); h.send_header("Content-Type", kind); h.send_header("Cache-Control", "no-store"); h.send_header("X-Content-Type-Options", "nosniff"); h.send_header("Connection", "close"); h.close_connection = True
            for n in ("Content-Length", "Content-Range", "Accept-Ranges"):
                if r.headers.get(n) and "\n" not in r.headers[n]: h.send_header(n, r.headers[n])
            h.end_headers()
            try:
                while b := r.read1(1 << 15): h.wfile.write(b)
            except (OSError, http.client.HTTPException): pass  # one of the two sides has gone
    def pass_on(self, h, port):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
        try:
            try: c.request("GET", h.path, headers={k: h.headers[k] for k in ("Range", "If-None-Match", "Accept-Encoding", "Accept-Language", "Host") if h.headers.get(k)}); r = c.getresponse()
            except (OSError, http.client.HTTPException): return self.send(h, 502, {"error": "that part is not ready yet. Try again in a moment"})
            h.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in ("connection", "transfer-encoding", "keep-alive", "server", "date"): h.send_header(k, v)
            h.send_header("Connection", "close"); h.close_connection = True; h.end_headers()
            while b := r.read(1 << 16): h.wfile.write(b)
        except (http.client.HTTPException, OSError): h.close_connection = True
        finally: c.close()
    def send(self, h, code, out):
        if isinstance(out, Through): return self.pass_on(h, out.port)
        if isinstance(out, Stream): return self.relay(h, out.r)
        strict = True; f = None; part = ""
        if isinstance(out, File):
            f = open(out.path, "rb"); size = os.fstat(f.fileno()).st_size; kind = KINDS.get(out.path.suffix) or mimetypes.guess_type(out.path.name)[0] or "application/octet-stream"
            if out.download is not None: kind = "application/octet-stream"
            elif self.other and not str(out.path).startswith(str(HERE)): strict = False
            if code == 200 and (m := re.fullmatch(r"bytes=(\d*)-(\d*)", h.headers.get("Range", ""))) and (m[1] or m[2]) and size:  # Safari only plays videos it can ask for in parts
                a, b = (int(m[1]), min(int(m[2] or size), size - 1)) if m[1] else (max(0, size - int(m[2])), size - 1)
                if a <= b: code, part = 206, f"bytes {a}-{b}/{size}"; f.seek(a); size = b - a + 1
        elif isinstance(out, Reply): body, size, kind, code = out.body, len(out.body), out.kind, out.code
        elif isinstance(out, Picture): body, size, kind = out.data, len(out.data), "image/jpeg"
        else:
            body = out if isinstance(out, bytes) else out.encode() if isinstance(out, str) else (json.dumps(out) + "\n").encode(); size, kind = len(body), "text/html" if isinstance(out, str) else "application/octet-stream" if isinstance(out, bytes) else "application/json"
        try:
            h.send_response(code); h.send_header("Content-Type", kind + ("; charset=utf-8" if kind.startswith("text/") and "charset" not in kind else "")); h.send_header("Content-Length", str(size)); h.send_header("Cache-Control", (out.headers.get("Cache-Control") if isinstance(out, Reply) else "") or ("private, max-age=31536000, immutable" if f and out.keep else "no-cache" if f else "no-store")); h.send_header("X-Content-Type-Options", "nosniff"); h.send_header("Referrer-Policy", "no-referrer")
            if isinstance(out, Reply): [h.send_header(k, v) for k, v in out.headers.items() if k != "Cache-Control"]
            if f: h.send_header("Accept-Ranges", "bytes")
            if part: h.send_header("Content-Range", part)
            if f and out.download is not None: h.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(out.download, safe=""))
            if strict: h.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self' 'sha256-" + MAY + "'; style-src 'self'; connect-src 'self'; img-src 'self' data:; media-src 'self' blob:; form-action 'none'; base-uri 'none'")
            h.end_headers()
            if h.command == "HEAD": pass
            elif part: h.connection.sendfile(f, f.tell(), size)
            elif f: h.connection.sendfile(f)
            else: h.wfile.write(body)
        finally:
            if f: f.close()
