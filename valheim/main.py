"""A Valheim server, straight from Steam (valheimgame.com)."""
import secrets, signal
from kit import DATA
from game import AT, Game, switch, words
from steam import steam
at, env = DATA / "valheim", {}
def get(g): env.update(steam(g, 896660, at, "valheim_server.x86_64"))
def start(g):
    c = g.conf; return [at / "valheim_server.x86_64", "-nographics", "-batchmode", "-name", c["name"], "-port", "2456", "-world", "World", "-password", c["password"], "-savedir", AT / "saves", "-public", "0", *(["-crossplay"] if c["cross"] else [])], at, {**env, "LD_LIBRARY_PATH": f"{at}/linux64:{at}", "SteamAppId": "892970"}
Game("Valheim", [words("name", "Name", "VoidCloud", "", 40, 1), words("password", "Password to join", secrets.token_hex(4), "At least 5 characters, and not part of the name", 40, 5, True), switch("cross", "Players from Xbox and the Microsoft Store", False, "They join with a code. It is in the messages")],
     get, start, r"Game server connected|Opened Steam server|registered with join code", lambda g: ["saves"], stop=signal.SIGINT, steps=["Open Valheim, choose your character, then Join Game.", "Choose Add server.", "Type this address:"], address=":2456", hint="", calm=(r"^\s*$|^Filename:|Shader |UnloadTime|Memory Statistics|^\[ALLOC|^\s+(Peak|Fallback|Current|Average|Used)",)).run()
