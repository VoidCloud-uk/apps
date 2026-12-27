"""For apps other people make: gets a program once, straight from its makers, checks that it is exactly the one we know, and then steps aside for it.
Its files live in the app's data folder. People see a page with the progress until then. See freshrss/main.py for an example."""
import hashlib, json, os, re, shutil, socket, struct, subprocess, sys, tarfile, threading, time
from pathlib import Path
from kit import DATA, HERE, App, Stop, fetch

def machine():
    """What programs for this computer are built for. A 32-bit system on a 64-bit processor counts as what the system is."""
    m = os.uname().machine; small = struct.calcsize("P") == 4
    return {"aarch64": "armv7" if small else "arm64", "armv7l": "armv7", "armv8l": "armv7", "x86_64": "i386" if small else "x86_64"}.get(m, m)
def pick(builds):
    """builds: {"armv7": (address, size, SHA-256), ...}. Gives the one for this computer."""
    if machine() not in builds: sys.exit(f"There is no version of this for the processor of this computer ({machine()}).")
    return builds[machine()]

def sum_of(files): return sum(f[2] for f in files)

class Official:
    """sum: SHA-256 of the file. inside: SHA-256 of what is in it (see mark), for source code that GitHub packs anew when asked.
    only: which files to keep. carry: folders where people add things, which move along to a new version. start(folder) must end in an exec.
    also: more files it needs, as [(folder, address, size, SHA-256)]. alone: the name of a program that comes as a single file, not packed.
    prepare(folder): work that is done once, after everything has arrived."""
    def __init__(self, title, version, url, size, start, sum="", inside="", only=".", carry=(), also=(), alone="", prepare=None):
        self.title, self.version, self.url, self.size, self.start, self.sum, self.inside, self.only, self.carry = title, version, url, size, start, sum, inside, re.compile(only), carry; self.also, self.alone, self.prepare = also, alone, prepare; self.whole = size + sum_of(also)
        self.app, self.at, self.now = App(title), DATA / f"program-{version}", {"done": 0, "size": self.whole, "error": "", "doing": "get"}
        self.app.on("GET", "/state")(self.state)
    def state(self, r):
        return self.now
    def get(self):
        part, new = DATA / "program.part", DATA / "program.new"; self.now.update(doing="get", done=0)
        try:
            shutil.rmtree(new, True); self.load(part, self.url, self.size, self.sum, 0); self.now["doing"] = "unpack"; new.mkdir()
            if self.alone: shutil.move(part, new / self.alone); (new / self.alone).chmod(0o755)
            elif self.unpack(part, new, self.only) != self.inside and self.inside: raise Stop(502, "what arrived is not the program it should be, so it was thrown away")
            for n, (folder, url, size, sum) in enumerate(self.also):
                self.now["doing"] = "get"; self.load(part, url, size, sum, self.size + sum_of(self.also[:n])); self.now["doing"] = "unpack"; (new / folder).mkdir(); self.unpack(part, new / folder, re.compile("."), True)
            if self.prepare: self.now["doing"] = "prepare"; self.prepare(new)
            olds = sorted((p for p in DATA.glob("program-*") if p != self.at), key=lambda p: p.stat().st_mtime)
            for d in self.carry:
                for p in (olds[-1] / d).iterdir() if olds and (olds[-1] / d).is_dir() else ():
                    if p.is_dir() and not p.is_symlink() and not (new / d / p.name).exists(): shutil.copytree(p, new / d / p.name)
            os.replace(new, self.at); shutil.rmtree(DATA / "compiled", True)
            for p in olds: shutil.rmtree(p, True)
        finally: part.unlink(missing_ok=True); shutil.rmtree(new, True)
    def load(self, part, url, size, sum, before):
        have, sign = 0, hashlib.sha256()
        with fetch(url, timeout=60) as r, open(part, "wb") as f:
            while c := r.read(1 << 17):
                have += len(c); sign.update(c); f.write(c); self.now["done"] = before + min(have, size)
                if have > size * 1.2: break
        if sum and sign.hexdigest() != sum: raise Stop(502, "what arrived is not the file it should be, so it was thrown away")
    def unpack(self, part, to, only, loose=False):
        """Only plain files, and only below the folder. Returns the mark of everything in it: each name, size and content in turn."""
        mark, links = hashlib.sha256(), []
        with tarfile.open(part) as t:
            for m in t:
                name = m.name.split("/", 1)[1] if "/" in m.name else m.name if loose else ""
                if m.issym() and self.also and only.search(name) and re.fullmatch(r"[\w.+-]+", m.linkname): links.append((name, m.linkname)); continue  # a second name for a file next to it, as libraries have
                if not m.isfile() or not name: continue
                if name.startswith("/") or ".." in name.split("/"): raise Stop(502, "that file holds something odd, so it was thrown away")
                keep = only.search(name); mark.update(f"{name}\0{m.size}\0".encode()); f = t.extractfile(m); out = None
                if keep: p = to / name; p.parent.mkdir(parents=True, exist_ok=True); out = open(p, "wb")
                try:
                    while c := f.read(1 << 17): mark.update(c); out and out.write(c)
                finally: out and out.close()
                if keep and m.mode & 0o100: p.chmod(0o755)
        for name, there in links:
            p = to / name
            if ".." not in name.split("/") and not p.exists() and (p.parent / there).is_file(): p.symlink_to(there)
        return mark.hexdigest()
    def work(self, wait=0):
        time.sleep(wait)
        while True:
            try:
                if not self.at.is_dir(): self.get()
                self.now.update(doing="start", error=""); time.sleep(1.6)  # so the page hears it
                sys.stdout.flush(); os.execv(sys.executable, [sys.executable, *getattr(sys, "orig_argv", ["", "-u", "main.py"])[1:]])  # begins again from nothing: this page lets go of the port, and go() gets it
            except (Stop, OSError, tarfile.TarError, EOFError, KeyError, subprocess.SubprocessError) as e: self.now["error"] = str(e); print(f"could not get {self.title} going:", e, flush=True); time.sleep(30)
    def go(self): print(f"{self.title} {self.version}", flush=True); self.start(self.at)
    def run(self):
        wait = 0
        if self.at.is_dir():
            try: self.go()
            except (OSError, Stop, subprocess.SubprocessError) as e: print("could not start it:", e, flush=True); self.now.update(doing="start", error=str(e)); wait = 30
        threading.Thread(target=self.work, args=(wait,), daemon=True).start(); self.app.run()

def address():
    """Where people at home open this app: http://192.168.1.20:9005. Nothing is sent to find out."""
    f = DATA / "address"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s: s.connect(("192.0.2.1", 9)); f.write_text(f"http://{s.getsockname()[0]}:{int(os.environ['PORT']) - 10000}")
    except OSError: pass  # no network yet, so it is what it was
    return f.read_text() if f.exists() else ""

NODE = {"arm64": ("https://nodejs.org/dist/v24.24.0/node-v24.24.0-linux-arm64.tar.gz", 57000000, "b6f6681e3560e4d61ffbcd6686e25640624276f4b6b28015647bbeee0fb9a5a8"),
        "x86_64": ("https://nodejs.org/dist/v24.24.0/node-v24.24.0-linux-x64.tar.gz", 57000000, "dde10a3a9dc4b3a942ecd0aef322dd9ed3ad869eebe7988cfba8101efd6ea937")}
class NodeApp(Official):
    """A program written in JavaScript. It gets its own Node.js, and every package exactly as npm-lock.json next to main.py names it."""
    def __init__(self, title, version, start, extra=30000000):
        url, size, sum = pick(NODE); super().__init__(title, version, url, size, start, sum=sum, only=r"^(bin/node|LICENSE|lib/node_modules/npm/.*)$", prepare=self.packages)
    @staticmethod
    def packages(new):
        at = new / "app"; at.mkdir(); shutil.copyfile(HERE / "npm.json", at / "package.json"); shutil.copyfile(HERE / "npm-lock.json", at / "package-lock.json")
        npm = new / "bin/npm"; npm.write_text('#!/bin/sh\nh=$(dirname "$(readlink -f "$0")")\nexec "$h/node" "$h/../lib/node_modules/npm/bin/npm-cli.js" "$@"\n'); npm.chmod(0o755)
        r = subprocess.run([str(npm), "ci", "--omit=dev", "--no-audit", "--no-fund", "--cache", str(DATA / "npm-cache")], cwd=at, env=node_env(new), stdin=subprocess.DEVNULL, capture_output=True, text=True); shutil.rmtree(DATA / "npm-cache", True)
        if r.returncode: raise Stop(502, "its packages did not arrive: " + (r.stderr or r.stdout).strip()[-300:])
def node_env(at): return {**os.environ, "PATH": f"{at / 'bin'}:{os.environ.get('PATH', '/usr/bin:/bin')}", "npm_config_update_notifier": "false"}

def secret(name):
    """A random password that this app keeps for itself."""
    f = DATA / name
    if not f.exists():
        with os.fdopen(os.open(f, os.O_WRONLY | os.O_CREAT, 0o600), "w") as o: o.write(os.urandom(24).hex())
    return f.read_text()

def every(seconds, *cmd, env=None):
    """Does something again and again next to the program. A shell waits for it, because that takes almost no memory."""
    subprocess.Popen(["sh", "-c", 'n=$1; shift; sleep 60; while :; do "$@" >/dev/null; sleep "$n"; done', "sh", str(seconds), *map(str, cmd)], env=env, stdin=subprocess.DEVNULL)

SET = {"opcache.enable_cli": 0, "opcache.memory_consumption": 32, "opcache.interned_strings_buffer": 4, "opcache.max_accelerated_files": 4000, "opcache.validate_timestamps": 1, "opcache.revalidate_freq": 30, "opcache.jit": "disable", "memory_limit": "120M", "upload_max_filesize": "512M", "post_max_size": "520M", "max_execution_time": 300, "display_errors": 0, "log_errors": 1, "error_log": "/dev/stderr", "expose_php": 0, "session.gc_maxlifetime": 604800, "date.timezone": ""}
def php():
    """PHP with settings that fit this box. What it compiled stays on the disk, so an app that slept is back sooner."""
    s, c = DATA / "sessions", DATA / "compiled"; s.mkdir(exist_ok=True); c.mkdir(exist_ok=True); zone = os.path.realpath("/etc/localtime").split("zoneinfo/")[-1]
    return ["php", *(x for k, v in {**SET, "session.save_path": s, "opcache.file_cache": c, "date.timezone": zone if re.fullmatch(r"[\w/+-]{1,60}", zone) else "UTC"}.items() for x in ("-d", f"{k}={v}"))]
def serve(root, scripts, static="^/", env=None, before=""):
    """Becomes PHP's own web server. serve.php decides what it answers: scripts and static are patterns for the paths people may ask for."""
    e = {**os.environ, "PHP_CLI_SERVER_WORKERS": "2", "SERVE_ROOT": str(root), "SERVE_SCRIPTS": scripts, "SERVE_STATIC": static, "SERVE_BEFORE": before and str(HERE / before), **(env or {})}
    sys.stdout.flush(); os.execvpe("php", [*php(), "-q", "-S", f"127.0.0.1:{os.environ['PORT']}", "-t", str(root), str(HERE / "serve.php")], e)
def php_run(*args, env=None):
    r = subprocess.run([*php(), *map(str, args)], env={**os.environ, **(env or {})}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
    if r.returncode: raise Stop(502, (r.stderr or r.stdout).strip()[-300:] or "PHP stopped")
    return r.stdout
