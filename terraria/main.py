"""A Terraria server: TShock (tshock.co, GPL), with the .NET it needs from Microsoft."""
import re, shutil
from kit import DATA
from game import AT, Game, choice, switch, words
from official import pick
V, NET = "6.2.1", "9.0.23"; FROM, MS = f"https://github.com/Pryaxis/TShock/releases/download/v{V}/TShock-{V}-for-Terraria-1.4.5.8-linux-", f"https://builds.dotnet.microsoft.com/dotnet/Runtime/{NET}/dotnet-runtime-{NET}-linux-"
url, size, sum_, net, net_sum = pick({
    "x86_64": (FROM + "x64-Release.zip", 34419595, "deb9189acbdbd2ee0f0a06fffe15358033859a4ba842b22f79a84bda68600105", MS + "x64.tar.gz", "6a80895a9f43d36ff95ee79103b6006d803d2aae9d82c6df14962e6ad2e7f8843bf31b9440baa9d44a3d931b805698d3944f8a5573dac2f33e339a55cf2cd370"),
    "arm64": (FROM + "arm64-Release.zip", 34203285, "bc97babbff40e4291757b000486a82f9bbc2a0bc1360ec2a4213a84b1b772b98", MS + "arm64.tar.gz", "0606e212e46a7fe4d2a4a11cdb52f2be4a18e68d2bd564a724abecc624a8b347b6d0ce976b94f60b7863277fee74b416d89e8c4a50b74e3addb324ee36489fc9")})
at, dot = DATA / f"tshock-{V}", DATA / f"dotnet-{NET}"
def get(g):
    pack = DATA / "program.pack"
    if not dot.is_dir(): g.unpack(g.load(net, pack, 0, "Getting .NET", sha512=net_sum), dot)
    if not at.is_dir(): g.unpack(g.load(url, pack, size, sha256=sum_), at)
    pack.unlink(missing_ok=True)
def start(g):
    c = g.conf; program = next((p for n in ("TShock.Server", "TShock.Server.dll") for p in at.rglob(n) if p.is_file()), None); (AT / "worlds").mkdir(exist_ok=True)
    if not program: raise OSError("its program is not in the package")
    program.chmod(0o755)
    line = [*([dot / "dotnet"] if program.suffix == ".dll" else []), program, "-ip", "0.0.0.0", "-port", "7777", "-maxplayers", c["players"], "-world", AT / "worlds/World.wld", "-worldname", c["name"], "-autocreate", c["size"], "-difficulty", c["hard"], "-lang", "1", "-configpath", AT / "tshock", "-logpath", AT / "logs", "-worldselectpath", AT / "worlds"]
    return line + (["-pass", c["password"]] if c["password"] else []) + (["-seed", c["seed"]] if c["seed"] else []), program.parent, {"DOTNET_ROOT": str(dot), "DOTNET_SYSTEM_GLOBALIZATION_INVARIANT": "1", "DOTNET_SYSTEM_GLOBALIZATION_PREDEFINED_CULTURES_ONLY": "0", "DOTNET_gcServer": "0", "DOTNET_CLI_TELEMETRY_OPTOUT": "1", "HOME": str(DATA)}
Game("Terraria", [words("name", "Name of the world", "VoidCloud", "Counts for the next new world", 27, 1), words("password", "Password to join", "", "Give it to your friends", 40, secret=True), choice("players", "Most players", [[n, str(n)] for n in (4, 8, 16, 32)], 8), choice("size", "Size of the world", [["1", "Small"], ["2", "Medium"], ["3", "Large"]], "2", "Counts for the next new world", False), choice("hard", "Difficulty", [["0", "Classic"], ["1", "Expert"], ["2", "Master"], ["3", "Journey"]], "0", "Counts for the next new world", False)],
     get, start, r"Listening on port|Server started", lambda g: ["worlds"], r"^(?:.*?: )?(.{1,20}) has joined\.", r"^(?:.*?: )?(.{1,20}) has left\.", stop="/off", steps=["Open Terraria 1.4.5 and choose Multiplayer.", "Choose Join via IP.", "Type this address, then port 7777:"], closed=lambda c: "" if c["password"] else "Set a password to join first.", say="/say {}", kick="/kick \"{}\"", buttons=[("Make it day", "/time day"), ("Make it night", "/time night"), ("Save now", "/save")], seed=True, hint="/help", calm=(r"^\s*(Saving|Settling|Validating|Resetting|Loading).*\d+%",)).run()
