"""Whole Linux systems, each in its own virtual machine (qemu.org, GPL). The system comes from its makers and is ready in a minute.
Its screen is a terminal in the browser. The first four can also be reached over the home network, for SSH and for a web page."""
import json, os, re, select, shutil, signal, socket, subprocess, sys, termios, threading, time, tty
from pathlib import Path
from kit import DATA, App, Stop, Store, fetch, fetch_all, text
from official import machine, pick
from game import memory
ALL, IMAGES, HERE = DATA / "systems", DATA / "images", Path(__file__).resolve(); X86 = machine() == "x86_64"
SYSTEMS = pick({m: {
    "debian": ("Debian 13", f"https://cloud.debian.org/images/cloud/trixie/20261217-2695/debian-13-genericcloud-{a}-20261217-2695.qcow2", "sha512", d),
    "ubuntu": ("Ubuntu 24.04", f"https://cloud-images.ubuntu.com/releases/24.04/release/ubuntu-24.04-server-cloudimg-{a}.img", "sha256", "https://cloud-images.ubuntu.com/releases/24.04/release/SHA256SUMS")} for m, a, d in (
    ("x86_64", "amd64", "95353a3ba8480eb3560ccbb6cff82738d9d0fb066cc30fff9ce8d6978468f8cb82d5b935b8f150d3f481f33dba62be6b2236e7a79111e33569762269867a2e42"), ("arm64", "arm64", "d9edec26f04bb196caa6d49e351be5b2b1e34db01cfb954b4a70da605b4c64e2128b7520c8ca25e226da2c504ca56c35df186c3ee62368aa62b5a615c283135c"))})
NAME, MOST = re.compile(r"[a-z][a-z0-9-]{0,19}"), 4
def fast():
    try: os.close(os.open("/dev/kvm", os.O_RDWR)); return True
    except OSError: return False
def console(name):
    """Between the browser's terminal and the system's serial line."""
    if not NAME.fullmatch(name): sys.exit("There is no such system.")
    s = socket.socket(socket.AF_UNIX)
    try: s.connect(str(ALL / name / "console.sock"))
    except OSError: print("This system is off. Turn it on first.\r", flush=True); time.sleep(5); return
    try: past = (ALL / name / "console.log").read_bytes()[-6000:]
    except OSError: past = b""
    was = termios.tcgetattr(0); tty.setraw(0); os.write(1, past)
    try:
        while True:
            for f in select.select([0, s], [], [])[0]:
                d = os.read(0, 4096) if f == 0 else s.recv(65536)
                if not d: return
                s.sendall(d) if f == 0 else os.write(1, d)
    finally: termios.tcsetattr(0, termios.TCSADRAIN, was)
class System:
    def __init__(self, name): self.name, self.at, self.p, self.why, self.lock = name, ALL / name, None, "", threading.RLock()
    def alive(self): return bool(self.p) and self.p.poll() is None
    def start(self):
        c = store.value["systems"][self.name]
        with self.lock:
            if self.alive(): return
            seed = self.at / "seed"; shutil.rmtree(seed, True); seed.mkdir(); (seed / "meta-data").write_text(f"instance-id: {c['id']}\nlocal-hostname: {self.name}\n"); keys = [k for k in [c.get("key", "")] if k]
            (seed / "user-data").write_text("#cloud-config\n" + json.dumps({"hostname": self.name, "disable_root": False, "ssh_authorized_keys": keys, "users": ["default", {"name": "root", "ssh_authorized_keys": keys}], "package_update": False, "write_files": [{"path": "/etc/systemd/system/serial-getty@.service.d/voidcloud.conf", "content": "[Service]\nExecStart=\nExecStart=-/sbin/agetty --autologin root --keep-baud 115200,57600,38400,9600 - xterm-256color\n"}], "runcmd": ["systemctl daemon-reload", f"systemctl restart serial-getty@{'ttyS0' if X86 else 'ttyAMA0'}", "echo VoidCloud: this system is ready > /dev/console"]}) + "\n")
            for f in ("console.sock", "control.sock"): (self.at / f).unlink(missing_ok=True)
            kvm = fast(); slot = c["slot"]; doors = f",hostfwd=tcp::{2201 + slot}-:22,hostfwd=tcp::{8201 + slot}-:80"
            line = [f"qemu-system-{'x86_64' if X86 else 'aarch64'}", "-name", self.name, "-machine", ("q35" if X86 else "virt") + (",accel=kvm" if kvm else ",accel=tcg"), "-cpu", "host" if kvm else "max", "-smp", str(c["cores"]), "-m", f"{c['memory']}M", "-nodefaults", "-display", "none", "-no-user-config",
                *(["-vga", "std"] if X86 else ["-bios", "/usr/share/qemu-efi-aarch64/QEMU_EFI.fd"]), "-drive", f"file={self.at}/disk.qcow2,if=virtio,format=qcow2,discard=unmap", "-drive", f"file=fat:{seed},if=virtio,format=vvfat,readonly=on,label=CIDATA", "-netdev", f"user,id=n{doors}", "-device", "virtio-net-pci,netdev=n,romfile=", "-device", "virtio-rng-pci", "-device", "virtio-balloon-pci",
                "-chardev", f"socket,id=c,path={self.at}/console.sock,server=on,wait=off,logfile={self.at}/console.log,logappend=off", "-serial", "chardev:c", "-qmp", f"unix:{self.at}/control.sock,server=on,wait=off"]
            self.why = ""; self.p = subprocess.Popen(line, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, start_new_session=True, env={k: v for k, v in os.environ.items() if k != "VOIDCLOUD_KEY"}); threading.Thread(target=self.watch, args=(self.p,), daemon=True).start()
    def watch(self, p):
        said = p.stderr.read()[-400:].strip()
        if p.wait() and p is self.p and p.returncode > 0: self.why = said or "it stopped by itself"; print(self.name, said, flush=True)
        c = store.value["systems"].get(self.name)
        if c and p is self.p and not leaving.is_set():
            with store: c["on"] = False; store.save()  # turned off from the inside
    def ask(self, what):
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(5); s.connect(str(self.at / "control.sock")); f = s.makefile("rw"); f.readline()
            for w in ("qmp_capabilities", what): f.write(json.dumps({"execute": w}) + "\n"); f.flush(); f.readline()
    def stop(self, wait=60):
        with self.lock:
            p = self.p
            if not self.alive(): return
            try: self.ask("system_powerdown"); p.wait(wait)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                p.terminate()
                try: p.wait(10)
                except subprocess.TimeoutExpired: p.kill(); p.wait()
store, systems, leaving, work = Store("systems.json", {"systems": {}}), {}, threading.Event(), {}
def image(kind):
    title, url, how, sum_ = SYSTEMS[kind]; f = IMAGES / f"{kind}.qcow2"
    if f.exists(): return f
    import hashlib
    if sum_.startswith("https"): sum_ = next(l.split()[0] for l in fetch_all(sum_).decode().splitlines() if l.endswith(url.rsplit("/", 1)[1]))
    IMAGES.mkdir(exist_ok=True); part = f.with_suffix(".part"); sign = hashlib.new(how)
    try:
        with fetch(url, timeout=60) as r, open(part, "wb") as o:
            work.update(what=f"Getting {title}", done=0, size=int(r.headers.get("Content-Length") or 0))
            while b := r.read(1 << 18): o.write(b); sign.update(b); work["done"] += len(b)
        if sign.hexdigest() != sum_: raise Stop(502, "what arrived is not the system it should be, so it was thrown away")
        os.replace(part, f); return f
    finally: part.unlink(missing_ok=True)
def make(name):
    c = store.value["systems"][name]; at = ALL / name
    try:
        base = image(c["system"]); work.update(what=f"Making {name}", done=0, size=0); at.mkdir(parents=True, exist_ok=True)
        subprocess.run(["qemu-img", "convert", "-O", "qcow2", str(base), str(at / "disk.qcow2")], check=True, capture_output=True); subprocess.run(["qemu-img", "resize", "-q", str(at / "disk.qcow2"), f"{c['disk']}G"], check=True, capture_output=True)
        with store: c["made"] = True; store.save()
        systems[name].start()
    except Exception as e:
        print(repr(e), flush=True); work["error"] = f"{name} was not made: {e}"; shutil.rmtree(at, True)
        with store: store.value["systems"].pop(name, None); store.save()
        systems.pop(name, None)
    finally: work.pop("what", None)
app = App("Linux")
def admin(r):
    if not r.admin: raise Stop(403, "only an admin can do that")
def one(n):
    if n not in systems: raise Stop(404, "there is no such system")
    return systems[n]
ram, cores = memory(), os.cpu_count() or 1; SIZES = [m for m in (512, 1024, 2048, 4096, 8192, 16384) if m <= ram * .5] or [512]
@app.on("GET", "/state")
def state(r):
    admin(r); ports = (r.ports or {}).get("ports", {})
    return {"fast": fast(), "work": work, "sizes": SIZES, "cores": cores, "free": shutil.disk_usage(DATA).free, "most": MOST, "kinds": [[k, v[0]] for k, v in SYSTEMS.items()], "systems": [{"name": n, "title": SYSTEMS[c["system"]][0], "on": systems[n].alive(), "made": c.get("made", False), "why": systems[n].why, "ssh": 2201 + c["slot"], "web": 8201 + c["slot"], "key": bool(c.get("key")), **{k: c[k] for k in ("memory", "cores", "disk")}, "used": (ALL / n / "disk.qcow2").stat().st_blocks * 512 if (ALL / n / "disk.qcow2").exists() else 0} for n, c in sorted(store.value["systems"].items()) if n in systems]}
@app.on("POST", "/systems")
def new(r):
    admin(r); d = r.json(); n = text(d, "name", 20).lower(); have = store.value["systems"]; key = text(d, "key", 1000, False)
    if not NAME.fullmatch(n): raise Stop(400, "a name has small letters, numbers and dashes, and starts with a letter")
    if n in have: raise Stop(409, "there is one with that name already")
    if len(have) >= MOST: raise Stop(409, f"{MOST} systems are the most")
    if work.get("what"): raise Stop(409, "wait until the other one is made")
    if d.get("system") not in SYSTEMS or d.get("memory") not in SIZES or type(d.get("cores")) is not int or not 1 <= d["cores"] <= cores or d.get("disk") not in (10, 20, 50, 100, 200): raise Stop(400, "that choice isn't possible")
    if key and not re.fullmatch(r"(ssh-|ecdsa-|sk-)[\w@.-]+ [A-Za-z0-9+/=]+( [^\r\n\"']*)?", key): raise Stop(400, "that is not a public SSH key")
    if shutil.disk_usage(DATA).free < 6 << 30: raise Stop(507, "not enough space on the disk")
    with store: have[n] = {"system": d["system"], "memory": d["memory"], "cores": d["cores"], "disk": d["disk"], "key": key, "on": True, "id": f"{n}-{int(time.time())}", "slot": next(i for i in range(MOST) if i not in [c["slot"] for c in have.values()])}; store.save()
    systems[n] = System(n); work.clear(); work["what"] = f"Making {n}"; threading.Thread(target=make, args=(n,), daemon=True).start(); return {"ok": True}
@app.on("POST", "/systems/{name}/power")
def power(r, n):
    admin(r); s = one(n); on = r.json().get("on") is True; c = store.value["systems"][n]
    if not c.get("made"): raise Stop(409, "it is not ready yet")
    if on and sum(x["memory"] for k, x in store.value["systems"].items() if systems[k].alive() and k != n) + c["memory"] > ram * .55: raise Stop(409, "there is too little memory for one more. Turn another one off first")
    with store: c["on"] = on; store.save()
    s.start() if on else s.stop(); return {"ok": True}
@app.on("DELETE", "/systems/{name}")
def drop(r, n):
    admin(r); s = one(n)
    if not store.value["systems"][n].get("made"): raise Stop(409, "it is not ready yet")
    with store: store.value["systems"].pop(n); store.save()
    s.stop(5); systems.pop(n); shutil.rmtree(s.at, True); return {"ok": True}
if __name__ == "__main__":
    if sys.argv[1:2] == ["console"]: console(sys.argv[2] if len(sys.argv) > 2 else ""); sys.exit()
    import front
    from official import Official
    class Ttyd(Official):
        """Only its way of getting a file is used."""
        def __init__(self): self.now = {"done": 0}; self.url, self.size, self.sum = pick({"x86_64": ("https://github.com/tsl0922/ttyd/releases/download/1.7.7/ttyd.x86_64", 1362040, "8a217c968aba172e0dbf3f34447218dc015bc4d5e59bf51db2f2cd12b7be4f55"), "arm64": ("https://github.com/tsl0922/ttyd/releases/download/1.7.7/ttyd.aarch64", 1370112, "b38acadd89d1d396a0f5649aa52c539edbad07f4bc7348b27b4f4b7219dd4165")})
    exe, plug = DATA / "ttyd-1.7.7", DATA / "terminal.sock"; plug.unlink(missing_ok=True); ALL.mkdir(exist_ok=True)
    while not exe.exists():
        try: t = Ttyd(); t.load(exe.with_suffix(".part"), t.url, t.size, t.sum, 0); exe.with_suffix(".part").chmod(0o755); os.replace(exe.with_suffix(".part"), exe)
        except (Stop, OSError) as e: print("the terminal did not arrive, trying again:", e, flush=True); time.sleep(20)
    env = {k: v for k, v in os.environ.items() if k not in ("VOIDCLOUD_KEY", "PORT")}
    p = subprocess.Popen([str(exe), "-i", str(plug), "-b", "/screen", "-W", "-a", "-t", "titleFixed=Linux", "-t", "fontSize=15", "-t", 'theme={"background":"#0b0d10"}', "-t", "disableLeaveAlert=true", sys.executable, str(HERE), "console"], env=env)
    port = os.environ["PORT"]; inner = str(int(port) + 10000); os.environ["PORT"] = inner; threading.Thread(target=app.run, daemon=True).start(); os.environ["PORT"] = port
    def look(method, path, have, who, admin):
        if (path.split("?")[0] + "/").startswith("/screen/"): return (str(plug), {}) if admin else (403, "text/plain", b"Only an admin can open this", {})
        return int(inner), None  # the page itself, which checks the visitor again
    def leave(*a):
        leaving.set(); ts = [threading.Thread(target=s.stop, args=(50,)) for s in systems.values()]; [t.start() for t in ts]; [t.join(75) for t in ts]; os._exit(0)
    signal.signal(signal.SIGTERM, lambda *a: threading.Thread(target=leave, daemon=True).start())
    for n, c in list(store.value["systems"].items()):
        if not c.get("made"): store.value["systems"].pop(n); shutil.rmtree(ALL / n, True); continue
        systems[n] = System(n); c["on"] and systems[n].start()
    front.run(p, str(plug), look)
