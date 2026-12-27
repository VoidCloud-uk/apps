"""Minecraft Java Edition with the server you choose: Paper, Purpur, Fabric or Mojang's own. Each comes from its makers, Java from Eclipse Temurin.
Phones and consoles can join through Geyser (geysermc.org)."""
import json, re, shutil, time
from kit import DATA
from game import AT, Game, choice, look_up, memory, switch, words
from official import machine
PAPER, PURPUR, FABRIC, MOJANG = "https://fill.papermc.io/v3/projects/paper", "https://api.purpurmc.org/v2/purpur", "https://meta.fabricmc.net/v2/versions", "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
FULL = re.compile(r"\d+\.\d+(\.\d+)?"); order = lambda v: tuple(map(int, v.split("."))); known = [0, []]
def versions():
    """What people can choose: the newest of each line, from the makers of Paper. Older ones than 1.21 need another Java."""
    if time.time() - known[0] > 21600:
        known[0] = time.time() - 21500  # if it fails, not again right away
        try: known[:] = [time.time(), [v for l in look_up(PAPER)["versions"].values() for v in l if FULL.fullmatch(v) and order(v) >= (1, 21)][:14]]
        except Exception as e: print("no list of versions:", e, flush=True)
    return [["", "Newest that is ready"], *([v, v] for v in known[1])]
def newest(kind):
    if kind == "vanilla": return look_up(MOJANG)["latest"]["release"]
    if kind == "fabric": return next(v["version"] for v in look_up(FABRIC + "/game") if v["stable"])
    all_ = sorted({v for l in look_up(PAPER)["versions"].values() for v in l if FULL.fullmatch(v)} & (set(look_up(PURPUR)["versions"]) if kind == "purpur" else {v for l in look_up(PAPER)["versions"].values() for v in l}), key=order, reverse=True)
    return next((v for v in all_[:6] if look_up(f"{PAPER}/versions/{v}/builds/latest")["channel"] in ("STABLE", "RECOMMENDED")), all_[0])
def java(g, v):
    n = 25 if order(v) >= (26,) else 21; at = DATA / f"java-{n}"
    if not (at / "bin/java").exists():
        p = look_up(f"https://api.adoptium.net/v3/assets/latest/{n}/hotspot?image_type=jre&os=linux&architecture={ {'x86_64': 'x64', 'arm64': 'aarch64'}[machine()]}")[0]["binary"]["package"]
        g.unpack(g.load(p["link"], DATA / "java.pack", p["size"], "Getting Java", sha256=p["checksum"]), at, 1); (DATA / "java.pack").unlink()
    return at / "bin/java"
def get(g):
    """Paper and Purpur also get their newest repairs, once a day at most. A world never goes back to an older version by itself."""
    c, f = g.conf, AT / "have.json"; have = json.loads(f.read_text()) if f.exists() else {}; same = have.get("kind") == c["kind"] and (not c["version"] or have.get("version") == c["version"])
    if same and (AT / "server.jar").exists() and time.time() - have["at"] < 86400: return
    try:
        v = c["version"] or newest(c["kind"])
        if c["kind"] == "paper": b = look_up(f"{PAPER}/versions/{v}/builds/latest"); d = b["downloads"]["server:default"]; mark, job = str(b["id"]), (d["url"], d["size"], {"sha256": d["checksums"]["sha256"]})
        elif c["kind"] == "purpur": mark = look_up(f"{PURPUR}/{v}/latest")["build"]; job = (f"{PURPUR}/{v}/{mark}/download", 0, {})
        elif c["kind"] == "fabric": mark = f"{next(x['version'] for x in look_up(FABRIC + '/loader') if x['stable'])}/{next(x['version'] for x in look_up(FABRIC + '/installer') if x['stable'])}"; job = (f"{FABRIC}/loader/{v}/{mark}/server/jar", 0, {})
        else: d = look_up(next(x["url"] for x in look_up(MOJANG)["versions"] if x["id"] == v))["downloads"]["server"]; mark, job = d["sha1"], (d["url"], d["size"], {"sha1": d["sha1"]})
        if (have.get("kind"), have.get("version"), have.get("mark")) != (c["kind"], v, mark): g.load(job[0], AT / "server.jar", job[1], f"Getting Minecraft {v}", **job[2])
        f.write_text(json.dumps({"kind": c["kind"], "version": v, "mark": mark, "at": time.time()}))
    except Exception:
        if not same or not (AT / "server.jar").exists(): raise
        print("no news from the makers, so it goes on with the version it has", flush=True)
def phones(g):
    """Geyser and Floodgate let Bedrock players in: phones, tablets and consoles."""
    at = AT / "plugins"; on = g.conf["phones"] and g.conf["kind"] in ("paper", "purpur")
    for n in ("geyser", "floodgate"):
        f = at / f"{n}.jar"
        if not on: f.unlink(missing_ok=True); continue
        if f.exists() and time.time() - f.stat().st_mtime < 7 * 86400: continue
        try: b = look_up(f"https://download.geysermc.org/v2/projects/{n}/versions/latest/builds/latest"); g.load(f"https://download.geysermc.org/v2/projects/{n}/versions/{b['version']}/builds/{b['build']}/downloads/spigot", f, 0, f"Getting {n.title()}", sha256=b["downloads"]["spigot"]["sha256"])
        except Exception as e:
            if not f.exists(): raise
            print("no newer", n, e, flush=True)
def start(g):
    c = g.conf; v = json.loads((AT / "have.json").read_text())["version"]; j = java(g, v); phones(g); (AT / "eula.txt").write_text("eula=true\n"); p = AT / "server.properties"; have = dict(l.split("=", 1) for l in p.read_text().splitlines() if "=" in l and l[0] != "#") if p.exists() else {}
    have.update({"motd": c["name"], "gamemode": c["mode"], "difficulty": c["hard"], "max-players": c["players"], "view-distance": c["view"], "simulation-distance": min(int(c["view"]), 8), "online-mode": str(c["real"]).lower(), "white-list": str(c["invited"]).lower(), "enforce-whitelist": str(c["invited"]).lower(), "pvp": str(c["pvp"]).lower(), "level-seed": c["seed"], "server-port": 25565, "server-ip": "", "enable-rcon": "false", "enable-query": "false", "enforce-secure-profile": "false", "max-tick-time": 180000, "level-name": "world"})
    p.write_text("".join(f"{k}={x}\n" for k, x in have.items())); f = AT / "plugins/Geyser-Spigot/config.yml"
    if f.exists() and c["phones"]: f.write_text(re.sub(r"(?m)^(\s*auth-type:).*$", r"\1 floodgate", f.read_text()))
    return [j, f"-Xms{min(int(c['memory']), 1024)}M", f"-Xmx{c['memory']}M", "-XX:+UseG1GC", "-XX:+DisableExplicitGC", "-XX:+PerfDisableSharedMem", "-XX:MaxGCPauseMillis=200", "-Djava.io.tmpdir=/tmp", "-Dterminal.jline=false", "-Dterminal.ansi=false", "-jar", "server.jar", "nogui"], AT, {}
def steps(g):
    f = AT / "have.json"; v = json.loads(f.read_text())["version"] if f.exists() else ""
    return [f"Open Minecraft Java Edition{', version ' + v if v else ''}.", "Choose Multiplayer, then Add Server.", "Type this as the address:"] + (["On a phone, tablet or console: Servers, Add Server, the same address, port 19132."] if g.conf["phones"] and g.conf["kind"] in ("paper", "purpur") else [])
most = memory(); sizes = [m for m in (1024, 1536, 2048, 3072, 4096, 6144, 8192, 12288) if m <= most * .5] or [1024]; usual = max([m for m in sizes if m <= min(4096, most * .4)] or sizes[:1])
g = Game("Minecraft", [
    words("name", "Name", "VoidCloud", "Players see it in their list"),
    choice("kind", "Server", [["paper", "Paper, fast, with plugins"], ["purpur", "Purpur, Paper with more to set"], ["fabric", "Fabric, for mods"], ["vanilla", "Mojang's own"]], "paper"),
    choice("version", "Version", versions, "", "Everyone needs the same one. A world can't go back to an older version."),
    choice("mode", "Kind of game", [["survival", "Survival"], ["creative", "Creative"], ["adventure", "Adventure"]], "survival", "For players who are new here"),
    choice("hard", "Difficulty", [["peaceful", "Peaceful"], ["easy", "Easy"], ["normal", "Normal"], ["hard", "Hard"]], "easy"),
    switch("pvp", "Players can hurt each other", True), switch("real", "Only real Minecraft accounts", True, "Off: anyone at home can use any name, also yours"), switch("invited", "Only invited players", False, "Everyone else is turned away"),
    switch("phones", "Phones, tablets and consoles can join", False, "Bedrock Edition, through Geyser. With Paper or Purpur"),
    choice("players", "Most players", [[n, str(n)] for n in (5, 10, 20, 40, 80)], 10), choice("view", "How far players see", [[n, f"{n} chunks"] for n in (5, 6, 8, 10, 12, 16, 24)], 8, "More needs a faster processor"),
    choice("memory", "Memory for the game", [[m, f"{m / 1024:g} GB"] for m in sizes], usual)],
    get, start, r"\bDone \([\d.,]+s\)!", lambda g: sorted({p.name for p in AT.glob("world*") if p.is_dir()}), r"\]: ([.\w]{2,20}) joined the game$", r"\]: ([.\w]{2,20}) left the game$", steps=steps,
    agree=("Minecraft belongs to Mojang and Microsoft. To run a server you have to accept their terms.", "https://www.minecraft.net/en-us/eula"), closed=lambda c: "" if c["real"] else "Needs real Minecraft accounts, or anyone could say they are you.",
    say="say {}", kick="kick {}", buttons=[("Make it day", "time set day"), ("Make it night", "time set night"), ("Stop the rain", "weather clear"), ("Save now", "save-all")], name=r"[.\w]{2,20}", seed=True,
    lists=[("invited_names", "Invited players", "Nobody yet.", "whitelist add {}", "whitelist remove {}"), ("ops", "Who can use commands in the game", "Nobody yet.", "op {}", "deop {}")],
    addons=("plugins", ".jar", "Plugins", "For Paper and Purpur. Get them from hangar.papermc.io or modrinth.com, and only from makers you trust: a plugin can do anything the game can."))
if g.conf["kind"] == "fabric": g.addons = ("mods", ".jar", "Mods", "For Fabric. Get them from modrinth.com, and only from makers you trust. Many need Fabric API too.")
g.run()
