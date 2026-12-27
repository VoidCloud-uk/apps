"""FreshRSS (freshrss.org, AGPL). VoidCloud says who is there, and everyone gets their own feeds. before.php sets it up when someone who manages the box first opens it."""
from kit import DATA
from official import Official, every, php, php_run, serve
import os
def start(at):
    env = {"DATA_PATH": str(DATA / "freshrss"), "THIRDPARTY_EXTENSIONS_PATH": str(DATA / "extensions"), "COPY_SYSLOG_TO_STDERR": "false"}; (DATA / "extensions").mkdir(exist_ok=True)
    if not (DATA / "freshrss/users/_").is_dir(): php_run(at / "cli/prepare.php", env=env)
    every(1800, *php(), at / "app/actualize_script.php", env={**os.environ, **env}); serve(at / "p", r"^/(index|i/index|f|ext|api/\w+)\.php$", env={**env, "FRESH": str(at)}, before="before.php")
Official("FreshRSS", "1.31.1", "https://codeload.github.com/FreshRSS/FreshRSS/tar.gz/refs/tags/1.31.1", 5049714, start, inside="1e4c0987d65c6a6dc6ed48a0124c34294389c01b04b990a3069cb369a4b5b31b", only=r"^(app|cli|lib|p|extensions)/|^[\w.-]+\.(php|xml|txt)$").run()
