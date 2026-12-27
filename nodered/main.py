"""Node-RED (nodered.org, Apache). VoidCloud's gate decides who comes in. Only admins at first, because a flow can run programs."""
import json, os
from kit import DATA
from official import NodeApp, node_env, secret
def start(at):
    d = DATA / "nodered"; d.mkdir(exist_ok=True); (d / "package.json").exists() or (d / "package.json").write_text('{"name":"flows","private":true}')
    (DATA / "settings.js").write_text("module.exports = " + json.dumps({"flowFile": "flows.json", "credentialSecret": secret("key"), "uiHost": "127.0.0.1", "uiPort": int(os.environ["PORT"]), "telemetry": {"enabled": False, "updateNotification": False}, "functionExternalModules": True, "editorTheme": {"tours": False}, "logging": {"console": {"level": "info", "metrics": False, "audit": False}}}, indent=1) + ";\n")
    os.execve(at / "bin/node", ["node", str(at / "app/node_modules/node-red/red.js"), "--userDir", str(d), "--settings", str(DATA / "settings.js")], node_env(at))
NodeApp("Node-RED", "5.0.12", start).run()
