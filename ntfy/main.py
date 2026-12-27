"""ntfy (ntfy.sh, Apache and GPL). VoidCloud's gate checks who may come in, the phone app logs in with a VoidCloud name and password."""
import os
from kit import DATA
from official import Official, address
def start(at):
    d = DATA / "ntfy"; d.mkdir(exist_ok=True); home = address()
    # An iPhone only wakes an app through Apple. ntfy.sh passes that on, and hears that something came, but not what.
    known = {"NTFY_BASE_URL": home, "NTFY_UPSTREAM_BASE_URL": "https://ntfy.sh", "NTFY_ATTACHMENT_CACHE_DIR": str(d / "files")} if home else {}
    os.execve(at / "ntfy", ["ntfy", "serve", "--config", "/dev/null"], {**os.environ, "NTFY_LISTEN_HTTP": f"127.0.0.1:{os.environ['PORT']}", "NTFY_CACHE_FILE": str(d / "messages.db"), "NTFY_CACHE_DURATION": "168h", "NTFY_BEHIND_PROXY": "true", "NTFY_LOG_LEVEL": "warn", "GOMEMLIMIT": "40MiB", "GOGC": "50", **known})
Official("ntfy", "2.39.0", "https://github.com/binwiederhier/ntfy/releases/download/v2.39.0/ntfy_2.39.0_linux_armv7.tar.gz", 32304253, start, sum="99b492ae48ce0f66e41b173e2557bbaa382a7bd50d7fd37480cd694d85729f1a", only=r"^(ntfy|LICENSE)$").run()
