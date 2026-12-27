"""OctoPrint (octoprint.org, AGPL), which prints on a 3D printer in the USB port. VoidCloud says who is there."""
import json, os, secrets, sys
from pathlib import Path
D = Path(os.environ["DATA_DIR"]) / "octoprint"; D.mkdir(exist_ok=True); f = D / "config.yaml"
if not f.exists():
    f.write_text(json.dumps({"accessControl": {"salt": secrets.token_hex(16), "autologinLocal": False, "trustRemoteUser": True, "remoteUserHeader": "X-VoidCloud-User", "addRemoteUsers": True}, "server": {"firstRun": False, "onlineCheck": {"enabled": False}, "pluginBlacklist": {"enabled": False}, "secretKey": secrets.token_hex(16), "seenWizards": {}}, "serial": {"autoconnect": True, "additionalPorts": ["/dev/ttyUSB*", "/dev/ttyACM*"]}, "plugins": {"announcements": {"enabled": False}, "tracking": {"enabled": False}, "_disabled": ["announcements", "tracking"]}}))
print("OctoPrint is starting", flush=True)
os.execvp(sys.executable, [sys.executable, "-m", "octoprint", "serve", "--host", "127.0.0.1", "--port", os.environ["PORT"], "--basedir", str(D), "--config", str(f)])
