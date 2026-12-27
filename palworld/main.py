"""A Palworld server, straight from Steam (pocketpair.jp)."""
import secrets, signal
from kit import DATA
from game import AT, Game, choice, switch, words
from steam import steam
at, env = DATA / "palworld", {}
def get(g): env.update(steam(g, 2394010, at, "PalServer.sh"))
def start(g):
    c = g.conf; saved = at / "Pal/Saved"; mine = AT / "saved"; mine.mkdir(exist_ok=True)
    if not saved.is_symlink():  # worlds stay out of the program's folder
        if saved.is_dir(): saved.rename(at / "Pal/Saved.first")
        saved.symlink_to(mine)
    f = mine / "Config/LinuxServer/PalWorldSettings.ini"; f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(f'[/Script/Pal.PalGameWorldSettings]\nOptionSettings=(Difficulty=None,DeathPenalty={c["death"]},ServerPlayerMaxNum={c["players"]},ServerName="{c["name"]}",ServerPassword="{c["password"]}",AdminPassword="{c["admin"]}",PublicPort=8211,RCONEnabled=False,RESTAPIEnabled=False)\n')
    return [at / "Pal/Binaries/Linux/PalServer-Linux-Shipping", "Pal", "-port=8211", f"-players={c['players']}", "-useperfthreads", "-NoAsyncLoadingThread", "-UseMultithreadForDS"], at, {**env, "LD_LIBRARY_PATH": f"{at}/linux64"}
Game("Palworld", [words("name", "Name", "VoidCloud", "", 40, 1), words("password", "Password to join", secrets.token_hex(4), "Give it to your friends", 30, secret=True), words("admin", "Password for commands", secrets.token_hex(6), "In the game, type /AdminPassword and this", 30, 6, True), choice("players", "Most players", [[n, str(n)] for n in (4, 8, 16, 32)], 8), choice("death", "What you lose when you die", [["None", "Nothing"], ["Item", "Items"], ["ItemAndEquipment", "Items and equipment"], ["All", "Everything, also your Pals"]], "Item")],
     get, start, r"Running Palworld dedicated server|listening on port 8211", lambda g: ["saved/SaveGames"], stop=signal.SIGINT, steps=["Open Palworld and choose Join Multiplayer Game.", "Type this address at the bottom, then Connect:"], address=":8211", hint="", closed=lambda c: "" if c["password"] else "Set a password to join first.").run()
