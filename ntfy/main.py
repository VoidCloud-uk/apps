"""ntfy (ntfy.sh, Apache and GPL). VoidCloud's gate checks who may come in, the phone app logs in with a VoidCloud name and password."""
import os
from kit import DATA
from official import Official, address, pick
def start(at):
    d = DATA / "ntfy"; d.mkdir(exist_ok=True); home = address()
    # An iPhone only wakes an app through Apple. ntfy.sh passes that on, and hears that something came, but not what.
    known = {"NTFY_BASE_URL": home, "NTFY_UPSTREAM_BASE_URL": "https://ntfy.sh", "NTFY_ATTACHMENT_CACHE_DIR": str(d / "files")} if home else {}
    os.execve(at / "ntfy", ["ntfy", "serve", "--config", "/dev/null"], {**os.environ, "NTFY_LISTEN_HTTP": f"127.0.0.1:{os.environ['PORT']}", "NTFY_CACHE_FILE": str(d / "messages.db"), "NTFY_CACHE_DURATION": "168h", "NTFY_BEHIND_PROXY": "true", "NTFY_LOG_LEVEL": "warn", "GOMEMLIMIT": "40MiB", "GOGC": "50", **known})
FROM = "https://github.com/binwiederhier/ntfy/releases/download/v2.39.0/ntfy_2.39.0_linux_"
url, size, sum_ = pick({"armv7": (FROM + "armv7.tar.gz", 32304253, "99b492ae48ce0f66e41b173e2557bbaa382a7bd50d7fd37480cd694d85729f1a"),
    "arm64": (FROM + "arm64.tar.gz", 31894389, "bbc4d6db1d16c6eef630fb217698c867c5bbe7260c0036e090cb1e62c7da1bbf"),
    "x86_64": (FROM + "amd64.tar.gz", 33371512, "42fa440d6a6fa141eb1a7e4ae410be9d47e42589401b861f68cfbb5d93b9c7bb")})
Official("ntfy", "2.39.0", url, size, start, sum=sum_, only=r"^(ntfy|LICENSE)$").run()
