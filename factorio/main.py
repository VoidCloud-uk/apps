"""A Factorio server: the headless program that its makers give away for this (factorio.com)."""
import json, signal
from kit import DATA
from game import AT, Game, choice, switch, words
V = "2.1.28"; at = DATA / f"factorio-{V}"; save = AT / "saves/world.zip"
def get(g):
    pack = DATA / "program.pack"
    if not at.is_dir(): g.unpack(g.load(f"https://factorio.com/get-download/{V}/headless/linux64", pack, 62999124, sha256="5f207455970c4cfb9eee40c258c08122c7544a2b1f2bcf9d02bb94d901c33cbb"), at, 1)
    pack.unlink(missing_ok=True)
def start(g):
    import subprocess
    c = g.conf; save.parent.mkdir(exist_ok=True); ini, s = AT / "config.ini", AT / "settings.json"; ini.write_text(f"[path]\nread-data={at}/data\nwrite-data={AT}\n"); exe = at / "bin/x64/factorio"
    s.write_text(json.dumps({"name": c["name"], "description": "", "tags": [], "max_players": int(c["players"]), "visibility": {"public": False, "lan": True}, "username": "", "password": "", "token": "", "game_password": c["password"], "require_user_verification": c["real"], "allow_commands": "admins-only", "autosave_interval": 10, "autosave_slots": 3, "auto_pause": True, "only_admins_can_pause_the_game": True, "afk_autokick_interval": 0}))
    if not save.exists():
        g.now = {"what": "Making the world", "done": 0, "size": 0}; r = subprocess.run([str(exe), "--config", str(ini), "--create", str(save), *(["--map-gen-seed", str(int(c["seed"]) % 2 ** 32)] if c["seed"].isdigit() else [])], capture_output=True, text=True, timeout=600)
        if r.returncode: raise OSError((r.stdout + r.stderr).strip()[-300:])
    return [exe, "--config", ini, "--start-server", save, "--server-settings", s, "--port", "34197", "--server-adminlist", AT / "admins.json"], AT, {}
Game("Factorio", [words("name", "Name", "VoidCloud", "", 50, 1), words("password", "Password to join", "", "Give it to your friends", 40, secret=True), choice("players", "Most players", [[n, str(n)] for n in (4, 8, 16, 32)], 8), switch("real", "Only real Factorio accounts", True, "Checked with the makers' servers")],
     get, start, r"Hosting game at|changing state from\(CreatingGame\) to\(InGame\)", lambda g: ["saves"], r"\[JOIN\] (\S+) joined the game", r"\[LEAVE\] (\S+) left the game", stop=signal.SIGINT, steps=["Open Factorio 2.1 and choose Multiplayer.", "At home it shows under LAN. Otherwise choose Connect to address.", "Type this address:"], closed=lambda c: "" if c["password"] else "Set a password to join first.", say="{}", kick="/kick {}", name=r"[\w.-]{1,50}", lists=[("admins", "Who can use commands in the game", "Nobody yet.", "/promote {}", "/demote {}")], seed=True, hint="/help").run()
