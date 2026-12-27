"""Gitea (gitea.com, MIT). VoidCloud says who is there. Git on a computer logs in with the VoidCloud name and password."""
import os, sqlite3, subprocess
from contextlib import closing
from kit import DATA
from official import Official, address, pick, secret
import front
D = DATA / "gitea"; PLUG = DATA / "gitea.sock"; done = set()
TAKEN = {"admin", "api", "assets", "attachments", "avatar", "avatars", "captcha", "error", "explore", "favicon.ico", "ghost", "issues", "login", "metrics", "milestones", "new", "notifications", "org", "pulls", "raw", "repo", "search", "user", "gitea-actions", "swagger", "v2", "ssh_info", "robots.txt"}  # names Gitea keeps for itself
def look(method, path, have, who, admin):
    if not who: return None
    name = who + "-home" if who.lower() in TAKEN else who
    if admin and name not in done:
        with closing(sqlite3.connect(D / "gitea.db", timeout=10)) as c, c:
            if c.execute("UPDATE user SET is_admin=1 WHERE lower_name=?", (name.lower(),)).rowcount: done.add(name)
    return {"X-Home-User": name, "Authorization": ""}
def start(at):
    D.mkdir(exist_ok=True); home = address() or "http://127.0.0.1"; (D / "app.ini").touch(0o600); (D / "app.ini").write_text(f"""APP_NAME = Gitea
RUN_USER = voidapp
WORK_PATH = {D}
[server]
PROTOCOL = http+unix
HTTP_ADDR = {PLUG}
UNIX_SOCKET_PERMISSION = 600
LOCAL_ROOT_URL = http://unix/
ROOT_URL = {home}/
DISABLE_SSH = true
OFFLINE_MODE = true
[database]
DB_TYPE = sqlite3
PATH = {D}/gitea.db
[security]
INSTALL_LOCK = true
SECRET_KEY = {secret("key")}
REVERSE_PROXY_AUTHENTICATION_USER = X-Home-User
REVERSE_PROXY_LIMIT = 1
REVERSE_PROXY_TRUSTED_PROXIES = 127.0.0.1/32
[service]
DISABLE_REGISTRATION = true
ENABLE_REVERSE_PROXY_AUTHENTICATION = true
ENABLE_REVERSE_PROXY_AUTO_REGISTRATION = true
[openid]
ENABLE_OPENID_SIGNIN = false
ENABLE_OPENID_SIGNUP = false
[session]
PROVIDER = file
[actions]
ENABLED = false
[cron.update_checker]
ENABLED = false
[log]
LEVEL = Warn
""")
    front.run(subprocess.Popen([str(at / "gitea"), "web", "--config", str(D / "app.ini")], env={**os.environ, "GITEA_WORK_DIR": str(D), "USER": "voidapp"}), str(PLUG), look)
FROM = "https://github.com/go-gitea/gitea/releases/download/v28.5.0/gitea-28.5.0-linux-"
url, size, sum_ = pick({"x86_64": (FROM + "amd64", 120062112, "0f42727ad4b1ead8183b4dc73e6c5163a8c95ecb4317e766e6548cd81dc2c78b"), "arm64": (FROM + "arm64", 111476896, "1823472792c101c23fb2c3241a62a1b49d1f18774762e6a8f3da522fa8090afe"), "armv7": (FROM + "arm-6", 112591008, "e4b0184732fd4a422f5434f51ece4624254b5887b937b44ee7c503a38c1fdb9f")})
Official("Gitea", "28.5.0", url, size, start, sum=sum_, alone="gitea").run()
