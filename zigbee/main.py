"""Zigbee2MQTT (zigbee2mqtt.io, GPL) with its own Mosquitto. It needs a Zigbee stick in the USB port."""
import json, os, subprocess, sys, threading, time
from kit import DATA
from official import NodeApp, node_env, secret
D = DATA / "zigbee"
def broker():
    """Passes the messages. Only for this app, or also for your home when a password is set for that."""
    own = os.environ.get("MQTT_PASSWORD", ""); names = {"zigbee2mqtt": secret("broker"), **({"home": own} if own else {})}; f = DATA / "broker.names"; f.touch(0o600); f.write_text("")
    for n, p in names.items(): subprocess.run(["mosquitto_passwd", "-b", str(f), n, p], check=True, capture_output=True) if os.path.exists("/usr/bin/mosquitto_passwd") else None
    (DATA / "broker.conf").write_text(f"listener 1883 {'0.0.0.0' if own else '127.0.0.1'}\nallow_anonymous false\npassword_file {f}\npersistence true\npersistence_location {DATA}/\nlog_type error\nlog_type warning\n"); return subprocess.Popen(["/usr/sbin/mosquitto", "-c", str(DATA / "broker.conf")])
def start(at):
    D.mkdir(exist_ok=True); f = D / "configuration.yaml"; stick = os.environ.get("USB_DEVICE", "")
    if not stick:
        app.now.update(doing="usb"); print("Waiting for a Zigbee stick. Plug it in, then choose it under Settings, USB", flush=True)
        while True: time.sleep(3600)  # choosing the stick starts this app again
    if not f.exists(): f.write_text(json.dumps({"version": 5, "homeassistant": {"enabled": False}, "mqtt": {"server": "mqtt://127.0.0.1:1883", "base_topic": "zigbee2mqtt"}, "serial": {}, "advanced": {"network_key": "GENERATE", "pan_id": "GENERATE", "ext_pan_id": "GENERATE", "log_output": ["console"]}, "frontend": {"enabled": True}}))
    b = broker(); env = {**node_env(at), "ZIGBEE2MQTT_DATA": str(D), "ZIGBEE2MQTT_CONFIG_MQTT_USER": "zigbee2mqtt", "ZIGBEE2MQTT_CONFIG_MQTT_PASSWORD": secret("broker"), "ZIGBEE2MQTT_CONFIG_SERIAL_PORT": stick, "ZIGBEE2MQTT_CONFIG_FRONTEND_HOST": "127.0.0.1", "ZIGBEE2MQTT_CONFIG_FRONTEND_PORT": os.environ["PORT"], "Z2M_WATCHDOG": "default"}
    if a := os.environ.get("ADAPTER", ""): env["ZIGBEE2MQTT_CONFIG_SERIAL_ADAPTER"] = a
    time.sleep(1); b.poll() is None or sys.exit("the message broker did not start"); os.chdir(at / "app/node_modules/zigbee2mqtt"); os.execve(at / "bin/node", ["node", "index.js"], env)
app = NodeApp("Zigbee2MQTT", "2.14.4", start); app.run()
