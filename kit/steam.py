"""Gets a game server from Steam, without an account. For kit/game.py, on ordinary PCs."""
import os, re, subprocess
from kit import DATA, Stop
def steam(g, number, to, proof):
    """number: what Steam calls the server. proof: a file that has to be there afterwards. An update is looked for at every start."""
    home, tool = DATA / "steam", DATA / "steam/cmd"; home.mkdir(exist_ok=True)
    if not (tool / "steamcmd.sh").exists(): g.unpack(g.load("https://steamcdn-a.akamaihd.net/client/installer/steamcmd_linux.tar.gz", DATA / "steam.pack", 2428561, "Getting Steam's downloader"), tool); (DATA / "steam.pack").unlink()
    last = ""
    for _ in range(4):  # the first time it only updates itself, and now and then Steam is busy
        g.now = {"what": f"Getting {g.title} from Steam", "done": 0, "size": 0}; p = subprocess.Popen([str(tool / "steamcmd.sh"), "+force_install_dir", str(to), "+login", "anonymous", "+app_update", str(number), "+quit"], env={**os.environ, "HOME": str(home), "VOIDCLOUD_KEY": ""}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        for l in p.stdout:
            if m := re.search(r"\((\d+) / (\d+)\)", l): g.now.update(done=int(m[1]), size=int(m[2]))
            if l.strip(): last = l.strip()
            if "Error!" in l: print(l.strip(), flush=True)
        if p.wait() == 0 and (to / proof).exists() and "Error" not in last: break
    if not (to / proof).exists(): raise Stop(502, f"Steam did not give it out: {last[-200:]}")
    lib = home / ".steam/sdk64"; lib.mkdir(parents=True, exist_ok=True); so = lib / "steamclient.so"
    if not so.exists() and (tool / "linux64/steamclient.so").exists(): so.symlink_to(tool / "linux64/steamclient.so")
    return {"HOME": str(home)}
