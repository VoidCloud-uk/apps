"""DokuWiki (dokuwiki.org, GPL). Pages are plain text files in data/. VoidCloud says who is there, see auth.php."""
import shutil
from kit import DATA, HERE
from official import Official, serve
OURS = """<?php
// Written by VoidCloud at every start. Everything else is under Admin, Configuration Settings.
$conf['savedir'] = %s;
$conf['useacl'] = 1;
$conf['authtype'] = 'authvoidcloud';
$conf['superuser'] = '@admin';
$conf['disableactions'] = 'login,logout,register,resendpwd,profile,profile_delete';
$conf['updatecheck'] = 0;
"""
START = """====== Welcome ======

This is your wiki. Press the pencil on the right to change this page.

  * To start a new page, put its name in double brackets here, save, and click it: [[recipes]]
  * How to make headings, lists and tables: [[wiki:syntax|Formatting]]
"""
def start(at):
    conf, data = DATA / "conf", DATA / "data"; first = not conf.is_dir(); conf.mkdir(exist_ok=True)
    for f in (at / "conf").iterdir():
        if f.is_file() and f.suffix not in (".dist", ".example"): shutil.copyfile(f, conf / f.name)  # its defaults. What people change is in files with "local" in the name
    if not data.is_dir():
        shutil.copytree(at / "data", DATA / "data.new", dirs_exist_ok=True); (DATA / "data.new/pages/start.txt").write_text(START); (DATA / "data.new").rename(data)
    if first or not (conf / "acl.auth.php").exists(): (conf / "acl.auth.php").write_text("# <?php exit()?>\n*\t@ALL\t0\n*\t@user\t16\n")
    if not (conf / "local.php").exists(): (conf / "local.php").write_text("<?php\n$conf['title'] = 'Wiki';\n$conf['license'] = '';\n$conf['useheading'] = '1';\n")
    if not (conf / "users.auth.php").exists(): (conf / "users.auth.php").write_text("# <?php exit()?>\n")
    (conf / "local.protected.php").write_text(OURS % ("'" + str(data) + "'"))
    p = at / "lib/plugins/authvoidcloud"; p.mkdir(exist_ok=True); shutil.copyfile(HERE / "auth.php", p / "auth.php")
    (p / "plugin.info.txt").write_text("base authvoidcloud\nauthor VoidCloud\nemail none@example.com\ndate 2026-12-27\nname VoidCloud login\ndesc Everyone uses their VoidCloud account\nurl https://www.dokuwiki.org/devel:auth_plugins\n")
    (at / "inc/preload.php").write_text(f"<?php\ndefine('DOKU_CONF', '{conf}/');\n")
    serve(at, r"^/(index|doku|feed|lib/exe/\w+)\.php$", r"^/lib/")
Official("DokuWiki", "2026-07-14d", "https://github.com/dokuwiki/dokuwiki/releases/download/release-2026-07-14d/dokuwiki-2026-07-14d.tgz", 4168460, start, sum="7fcbffd115f53155525f243e591b492198df47c7244fc67a47cbe767e4a608b1", only=r"^(?!install\.php$)", carry=("lib/plugins", "lib/tpl")).run()
