"""Stirling PDF (stirlingpdf.com), with the Java it needs from Eclipse Temurin. No file leaves the computer."""
import os
from kit import DATA
from official import Official, pick
def start(at):
    d = DATA / "stirling"; d.mkdir(exist_ok=True); (DATA / "tmp").mkdir(exist_ok=True); os.chdir(d)
    os.execve(at / "java/bin/java", ["java", "-Xmx900m", f"-Djava.io.tmpdir={DATA / 'tmp'}", "-jar", str(at / "stirling.jar")], {**os.environ, "SERVER_ADDRESS": "127.0.0.1", "SERVER_PORT": os.environ["PORT"], "SECURITY_ENABLELOGIN": "false", "SYSTEM_ENABLEANALYTICS": "false", "SYSTEM_SHOWUPDATE": "false", "SHOW_SURVEY": "false"})
FROM = "https://github.com/adoptium/temurin25-binaries/releases/download/jdk-25.0.5.1%2B2/OpenJDK25U-jre_"
java = pick({"x86_64": (FROM + "x64_linux_hotspot_25.0.5.1_2.tar.gz", 61751939, "2edef9e4f81ec5ee426d023336d4cfbd7b4644e99884e7a73a6a867b70b17acf"), "arm64": (FROM + "aarch64_linux_hotspot_25.0.5.1_2.tar.gz", 60526698, "c6161dcfb365024fbfbcda265343d562d6f821c78dd8e7aeaeaf294893f6ff8b")})
Official("Stirling PDF", "3.6.3", "https://github.com/Stirling-Tools/Stirling-PDF/releases/download/v3.6.3/Stirling-PDF-server.jar", 260590491, start, sum="090d5d8445f658d2c0daba66b60442535b8a7d2ff5d6b4c112192df466d73822", alone="stirling.jar", also=[("java", *java)]).run()
