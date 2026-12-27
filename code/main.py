"""VS Code in the browser: code-server (coder.com, MIT). VoidCloud's gate decides who comes in, so it has no password of its own."""
import os
from kit import DATA
from official import Official, pick
def start(at):
    d, work = DATA / "code", DATA / "projects"; d.mkdir(exist_ok=True); work.mkdir(exist_ok=True)
    os.execve(at / "bin/code-server", ["code-server", "--bind-addr", f"127.0.0.1:{os.environ['PORT']}", "--auth", "none", "--disable-telemetry", "--disable-update-check", "--disable-getting-started-override", "--trusted-origins", "*", "--user-data-dir", str(d), "--extensions-dir", str(d / "extensions"), str(work)], {k: v for k, v in os.environ.items() if k not in ("PORT", "VOIDCLOUD_KEY")})
FROM = "https://github.com/coder/code-server/releases/download/v4.151.0/code-server-4.151.0-linux-"
url, size, sum_ = pick({"x86_64": (FROM + "amd64.tar.gz", 223948752, "91df6a8166151ff511b353a9e6b55eb07ac510c72f22d1ec2b6283e97a3bdd1a"), "arm64": (FROM + "arm64.tar.gz", 224300164, "c63a93feaf4f902ca3af7a0ce784777d0a0abbcfcf29376a722406696b75b4ef")})
Official("VS Code", "4.151.0", url, size, start, sum=sum_).run()
