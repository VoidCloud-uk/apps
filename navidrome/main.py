"""Gets Navidrome (navidrome.org, GPL) once, straight from its makers, checks that it is exactly the file we know, and then steps aside for it."""
import hashlib, os, shutil, socket, struct, subprocess, sys, tarfile, threading, time, urllib.request
from kit import DATA, App, Stop, fetch
VERSION, small = "0.66.0", struct.calcsize("P") == 4  # a 32-bit system on a 64-bit processor needs the 32-bit version
BUILD = {"aarch64": "armv7" if small else "arm64", "arm64": "arm64", "armv7l": "armv7", "armv8l": "armv7", "x86_64": "386" if small else "amd64"}.get(os.uname().machine, "")
SIZE, SUM = {"armv7": (25367004, "77e89e7fd71f4c0f834b79856418b836bceae17e928dec7ac0b62b5cb944c37e"), "arm64": (25373921, "d22225d6ecc7d2783cb00c827d8d4a302b71602beb8df1209b2339ad3f18905e"),
    "amd64": (27063706, "97e01f314a3539e3a9d6d5872180a41a51aa1de027aa9ba336fb7bedd0a9d916"), "386": (25755860, "36068be6c8e6bddcc50390cf68e9a7415687093d158cf14b9451b2b1b14f466c")}.get(BUILD, (0, ""))
if not SIZE: sys.exit(f"There is no version of Navidrome for the processor of this computer ({os.uname().machine}).")
URL = f"https://github.com/navidrome/navidrome/releases/download/v{VERSION}/navidrome_{VERSION}_linux_{BUILD}.tar.gz"
app, AT, OWNER = App("Navidrome"), DATA / f"navidrome-{VERSION}", DATA / "owner"; now = {"done": 0, "size": SIZE, "error": ""}
def get():
    part = DATA / "navidrome.part"; have, sign = 0, hashlib.sha256()
    try:
        with fetch(URL, timeout=60) as r, open(part, "wb") as f:
            while c := r.read(1 << 17):
                have += len(c); sign.update(c); f.write(c); now["done"] = have
                if have > SIZE: break
        if sign.hexdigest() != SUM: raise Stop(502, "what arrived is not the file it should be, so it was thrown away")
        with tarfile.open(part) as t, open(DATA / "navidrome.new", "wb") as f: shutil.copyfileobj(t.extractfile("navidrome"), f)
        os.chmod(DATA / "navidrome.new", 0o755); os.replace(DATA / "navidrome.new", AT)
        for old in DATA.glob("navidrome-*"): old != AT and old.unlink()
    finally: part.unlink(missing_ok=True)
def env(port):
    # VoidCloud says who is there, so nobody logs in twice. Navidrome only believes it from inside this box.
    return {**os.environ, "ND_PORT": str(port), "ND_ADDRESS": "127.0.0.1", "ND_DATAFOLDER": str(DATA / "library"), "ND_MUSICFOLDER": os.environ["SHARED_DIR"], "ND_EXTAUTH_TRUSTEDSOURCES": "127.0.0.1/32", "ND_EXTAUTH_USERHEADER": "X-VoidCloud-User",
        "ND_ENABLEINSIGHTSCOLLECTOR": "false", "ND_ENABLEEXTERNALSERVICES": "false", "ND_ENABLEUPDATECHECK": "false", "ND_LOGLEVEL": "warn", "ND_UILOGINBACKGROUNDURL": "", "ND_SCANNER_WATCHERWAIT": "10s", "GOMEMLIMIT": "80MiB", "GOGC": "50"}
def go(): print("Navidrome is ready", flush=True); os.execve(AT, [str(AT)], env(os.environ["PORT"]))
claim = threading.Lock()
def first(name):
    """The first person Navidrome sees runs it. So that has to be someone who manages this box, before anyone else gets in."""
    (DATA / "library").mkdir(exist_ok=True)
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    p = subprocess.Popen([str(AT)], env=env(port), stdin=subprocess.DEVNULL)
    try:
        for _ in range(240):
            if p.poll() is not None: raise Stop(502, "it stopped while starting. Its messages say why")
            try: urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/app/", headers={"X-VoidCloud-User": name}), timeout=20).close(); break
            except OSError: time.sleep(.5)
        else: raise Stop(502, "it takes too long to start")
        OWNER.write_text(name)
    finally:
        p.terminate()
        try: p.wait(20)
        except subprocess.TimeoutExpired: p.kill(); p.wait()
def ready(): return AT.exists() and bool(os.environ.get("SHARED_DIR"))
def work():
    while not AT.exists():
        try: get(); now["error"] = ""
        except (Stop, OSError, tarfile.TarError, KeyError) as e: now["error"] = str(e); print("could not get it:", e, flush=True); time.sleep(30)
@app.on("GET", "/state")
def state(r):
    if r.admin and ready() and claim.acquire(blocking=False): threading.Thread(target=take_over, args=(r.user,), daemon=True).start()
    return {**now, "ready": AT.exists(), "folder": bool(os.environ.get("SHARED_DIR")), "admin": r.admin}
def take_over(name):
    try: first(name); now["error"] = ""
    except (Stop, OSError) as e: now["error"] = str(e); print("could not start it:", e, flush=True); time.sleep(10); claim.release(); return
    time.sleep(.5); go()
if __name__ == "__main__":
    if ready() and OWNER.exists(): go()
    threading.Thread(target=work, daemon=True).start(); app.run()
