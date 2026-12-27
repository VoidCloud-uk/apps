"""Jellyfin (jellyfin.org, GPL). People come in with their VoidCloud login: this makes them an account in Jellyfin, and hands its web
page the key to it. TVs and phone apps use Jellyfin's own Quick Connect, or the name and a password set in Jellyfin."""
import json, os, re, secrets, subprocess, threading, time, urllib.error, urllib.parse, urllib.request
from kit import DATA, Store
from official import Official, pick, secret
import front
INNER = int(os.environ["PORT"]) - 10000 + 20000; HOME = f"http://127.0.0.1:{INNER}"; MASTER = "voidcloud"
people, lock, ready = Store("people.json", {}), threading.RLock(), threading.Event()
def ask(method, path, body=None, token="", device="voidcloud"):
    who = f'MediaBrowser Client="VoidCloud", Device="Browser", DeviceId="{device}", Version="1.0"' + (f', Token="{token}"' if token else "")
    with urllib.request.urlopen(urllib.request.Request(HOME + path, None if body is None and method == "GET" else json.dumps({} if body is None else body).encode(), {"Authorization": who, "Content-Type": "application/json"}, method=method), timeout=30) as r: raw = r.read()
    return json.loads(raw) if raw else None
def login(name, password, device="voidcloud"): return ask("POST", "/Users/AuthenticateByName", {"Username": name, "Pw": password}, device=device)
def master(): return login(MASTER, secret("master"))["AccessToken"]
KINDS = (("movies", r"films?|movies?"), ("tvshows", r"series|tv|shows|tv.?shows"), ("music", r"music"), ("homevideos", r"photos|home.?videos"))
def settle():
    """The first start: answers Jellyfin's questions, so nobody else can, and adds the folders it may see."""
    while True:
        try: info = ask("GET", "/System/Info/Public"); break
        except (OSError, ValueError): time.sleep(1)
    for _ in range(60):
        try:
            if not info.get("StartupWizardCompleted"):
                ask("POST", "/Startup/Configuration", {"UICulture": "en-GB", "MetadataCountryCode": "GB", "PreferredMetadataLanguage": "en"}); ask("GET", "/Startup/User"); ask("POST", "/Startup/User", {"Name": MASTER, "Password": secret("master")}); ask("POST", "/Startup/RemoteAccess", {"EnableRemoteAccess": True, "EnableAutomaticPortMapping": False}); ask("POST", "/Startup/Complete")
            t = master(); break
        except (OSError, ValueError, KeyError) as e: print("Jellyfin is not ready yet:", e, flush=True); time.sleep(2)
    else: return
    ready.set(); print("Jellyfin is ready", flush=True); at = os.environ.get("SHARED_DIR", "")
    try:
        have = {p for f in ask("GET", "/Library/VirtualFolders", token=t) for p in f.get("Locations", [])}; subs = sorted(x.name for x in os.scandir(at) if x.is_dir()) if at else []; want = [(n, k, f"{at}/{n}") for n in subs for k, rx in KINDS if re.fullmatch(rx, n, re.I)] or ([("Media", "", at)] if at else [])
        for name, kind, path in want:
            if path not in have: ask("POST", "/Library/VirtualFolders?" + urllib.parse.urlencode({"name": name, "paths": path, "refreshLibrary": "true", **({"collectionType": kind} if kind else {})}), {"LibraryOptions": {"PathInfos": [{"Path": path}]}}, token=t)
    except (OSError, ValueError) as e: print("could not add the folders:", e, flush=True)
def enter(who, admin):
    """The key to this person's own account, which is made on the first visit."""
    with lock:
        t = master(); known = {u["Name"].lower(): u for u in ask("GET", "/Users", token=t)}; name = who if who.lower() != MASTER else who + "-home"; u = known.get(name.lower()); password = people.value.get(name)
        if not u: password = secrets.token_urlsafe(24); u = ask("POST", "/Users/New", {"Name": name, "Password": password}, token=t)
        elif not password: password = secrets.token_urlsafe(24); ask("POST", f"/Users/Password?userId={u['Id']}", {"ResetPassword": True}, token=t); ask("POST", f"/Users/Password?userId={u['Id']}", {"NewPw": password}, token=t)
        if people.value.get(name) != password: people.value[name] = password; people.save()
        if u["Policy"].get("IsAdministrator") != admin: ask("POST", f"/Users/{u['Id']}/Policy", {**u["Policy"], "IsAdministrator": admin}, token=t)
        try: return login(name, password, "voidcloud-" + name)
        except urllib.error.HTTPError as e:
            if e.code != 401: raise
            people.value.pop(name, None); people.save()  # someone set another password in Jellyfin
            ask("POST", f"/Users/Password?userId={u['Id']}", {"ResetPassword": True}, token=t); password = secrets.token_urlsafe(24); ask("POST", f"/Users/Password?userId={u['Id']}", {"NewPw": password}, token=t); people.value[name] = password; people.save(); return login(name, password, "voidcloud-" + name)
WAIT = b'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="2"><title>Jellyfin</title><body style="background:#101010;color:#ccc;font:16px system-ui;display:grid;place-items:center;height:90vh">Jellyfin is starting'
def look(method, path, have, who, admin):
    at, _, _ = path.partition("?")
    if method != "GET" or at not in ("/", "/web", "/web/", "/web/index.html") or not who or "vc=1" in have.get("cookie", ""): return None
    if not ready.is_set(): return 200, "text/html; charset=utf-8", WAIT, {}
    try: d = enter(who, admin)
    except (OSError, ValueError, KeyError) as e: print("could not log in", who, repr(e), flush=True); return None
    keys = json.dumps({"id": d["ServerId"], "token": d["AccessToken"], "user": d["User"]["Id"], "device": "voidcloud-" + who}).replace("<", "\\u003c"); page = """<!doctype html><meta charset="utf-8"><title>Jellyfin</title><body style="background:#101010"><script>
const k = KEYS, s = { Id: k.id, Name: "Jellyfin", ManualAddress: location.origin, manualAddressOnly: true, LastConnectionMode: 2, DateLastAccessed: Date.now(), AccessToken: k.token, UserId: k.user };
localStorage.setItem("_deviceId2", k.device); localStorage.setItem("enableAutoLogin", "true"); localStorage.setItem("jellyfin_credentials", JSON.stringify({ Servers: [s] })); location.replace("/web/");
</script>""".replace("KEYS", keys)
    return 200, "text/html; charset=utf-8", page.encode(), {"Set-Cookie": "vc=1; Path=/; Max-Age=43200; SameSite=Lax"}
def start(at):
    d = DATA / "jellyfin"; [(d / x).mkdir(parents=True, exist_ok=True) for x in ("config", "cache", "log", "data")]
    (d / "config/network.xml").exists() or (d / "config/network.xml").write_text(f'<?xml version="1.0" encoding="utf-8"?>\n<NetworkConfiguration><InternalHttpPort>{INNER}</InternalHttpPort><PublicHttpPort>{INNER}</PublicHttpPort><AutoDiscovery>false</AutoDiscovery><LocalNetworkAddresses><string>127.0.0.1</string></LocalNetworkAddresses><KnownProxies><string>127.0.0.1</string></KnownProxies></NetworkConfiguration>\n')
    p = subprocess.Popen([str(at / "jellyfin"), "--datadir", str(d / "data"), "--configdir", str(d / "config"), "--cachedir", str(d / "cache"), "--logdir", str(d / "log"), "--webdir", str(at / "jellyfin-web"), "--ffmpeg", str(at / "ffmpeg/ffmpeg")], env={**os.environ, "DOTNET_gcServer": "0", "DOTNET_CLI_TELEMETRY_OPTOUT": "1"})
    threading.Thread(target=settle, daemon=True).start(); front.run(p, INNER, look)
FROM, TOOLS = "https://repo.jellyfin.org/files/server/linux/stable/v12.4/", "https://github.com/jellyfin/jellyfin-ffmpeg/releases/download/v8.1.3-2/jellyfin-ffmpeg_8.1.3-2_portable_"
url, size, sum_, *more = pick({
    "x86_64": (FROM + "amd64/jellyfin_12.4-amd64.tar.gz", 113075397, "e835e224571ac9186eed1d2239eeb0e972ab31eb61ade44594289afc94c15875", TOOLS + "linux64-gpl.tar.xz", 60657368, "1df84d04c4322902dba81c290508cdf3d89524d210b9fe03154bea6c4e3bfbb6"),
    "arm64": (FROM + "arm64/jellyfin_12.4-arm64.tar.gz", 110182285, "88c81e58fabba2c58762b3cb626e0648a4127695e95d34b66ef57d4e96671de4", TOOLS + "linuxarm64-gpl.tar.xz", 54093080, "6522585818059cc886363fb1dee86ac9b8579fec3b914337fb92974ef9eb9884")})
def unpacked(new):
    """The two video programs lie loose in their package."""
    if not (new / "ffmpeg/ffmpeg").is_file(): raise OSError("the video tools did not arrive")
Official("Jellyfin", "12.4", url, size, start, sum=sum_, also=[("ffmpeg", *more)], prepare=unpacked).run()
