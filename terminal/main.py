"""A terminal in the browser: ttyd (github.com/tsl0922/ttyd, MIT). It is a shell in this app's own closed room, not of the whole computer.
For the computer itself, type ssh and its address there, and log in as you would anywhere."""
import os, subprocess
from kit import DATA
from official import Official, pick
import front
def look(method, path, have, who, admin): return None if admin else (403, "text/plain", b"Only an admin can open this", {})
def start(at):
    home, plug = DATA / "home", DATA / "terminal.sock"; home.mkdir(exist_ok=True); plug.unlink(missing_ok=True); rc = home / ".bashrc"
    if not rc.exists(): rc.write_text("PS1='\\[\\e[1;34m\\]\\w\\[\\e[0m\\] $ '\nalias ls='ls --color=auto' ll='ls -lah'\nexport PATH=\"$HOME/bin:$HOME/.local/bin:$PATH\"\necho 'Your files here stay. This is a closed room: it sees nothing else of the computer.'\necho \"For the whole computer:  ssh YOUR-NAME@$(hostname)\"\n")
    env = {k: v for k, v in os.environ.items() if k not in ("VOIDCLOUD_KEY", "PORT", "DATA_DIR")}
    # nothing with a dash after the command: this build of ttyd falls over it
    front.run(subprocess.Popen([str(at / "ttyd"), "-i", str(plug), "-W", "-w", str(home), "-t", "titleFixed=Terminal", "-t", "fontSize=15", "-t", 'theme={"background":"#0b0d10"}', "-t", "disableLeaveAlert=true", "bash"], env={**env, "HOME": str(home), "SHELL": "/bin/bash", "LANG": "C.UTF-8"}), str(plug), look)
FROM = "https://github.com/tsl0922/ttyd/releases/download/1.7.7/ttyd."
url, size, sum_ = pick({"x86_64": (FROM + "x86_64", 1362040, "8a217c968aba172e0dbf3f34447218dc015bc4d5e59bf51db2f2cd12b7be4f55"), "arm64": (FROM + "aarch64", 1370112, "b38acadd89d1d396a0f5649aa52c539edbad07f4bc7348b27b4f4b7219dd4165"), "armv7": (FROM + "armhf", 1271096, "8240c8438b68d3b10b0e1a4e7c914d70fca6a7606b516f40bf40adfa1044d801")})
Official("Terminal", "1.7.7", url, size, start, sum=sum_, alone="ttyd").run()
