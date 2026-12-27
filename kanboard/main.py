"""Kanboard (kanboard.org, MIT). VoidCloud says who is there. Whoever manages the box manages Kanboard, see before.php."""
import os, secrets, sqlite3
from contextlib import closing
from kit import DATA
from official import Official, every, php, php_run, serve
def start(at):
    d = DATA / "kanboard"; d.mkdir(exist_ok=True)
    env = {"DATA_DIR": str(d), "REVERSE_PROXY_AUTH": "true", "REVERSE_PROXY_USER_HEADER": "REMOTE_USER", "TRUSTED_PROXY_NETWORKS": "127.0.0.1/32", "HIDE_LOGIN_FORM": "true", "LOG_DRIVER": "stderr", "PLUGIN_INSTALLER": "false", "PLUGINS_DIR": str(DATA / "plugins")}; (DATA / "plugins").mkdir(exist_ok=True)
    if not (d / "ready").exists():
        php_run(at / "cli", "db:migrate", env=env)
        with closing(sqlite3.connect(d / "db.sqlite")) as c, c:
            # It comes with an account called admin with a password everybody knows. Nobody needs that one here.
            c.execute("UPDATE users SET username=?, password='', is_active=0, role='app-user' WHERE username='admin' AND is_ldap_user=0", ("unused-" + secrets.token_hex(6),))
            c.execute("CREATE TRIGGER IF NOT EXISTS voidcloud_theme AFTER INSERT ON users BEGIN UPDATE users SET theme='auto' WHERE id=NEW.id; END")  # light or dark, like the rest
        (d / "ready").touch()
    every(86400, *php(), at / "cli", "cronjob", env={**os.environ, **env}); serve(at, r"^/index\.php$", r"^/(assets/|favicon\.ico$)", env, "before.php")
Official("Kanboard", "1.2.60", "https://codeload.github.com/kanboard/kanboard/tar.gz/refs/tags/v1.2.60", 3459401, start, inside="7a89b307c4ca48b568f57045ea33ef496eca8f7cc549c91a139718b18f904b86", only=r"^(app|assets|libs|plugins|vendor)/|^(cli|index\.php|LICENSE|favicon\.ico)$").run()
