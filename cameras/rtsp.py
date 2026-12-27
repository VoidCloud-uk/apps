"""Reads H.264 video from a network camera (RTSP) and packs it as MP4, which every browser plays. Nothing is decoded, so it is light."""
import base64, hashlib, re, socket, struct, time
from urllib.parse import unquote, urlsplit

class Trouble(Exception): """What is wrong, in plain words."""

# --- the camera's side ---
class Camera:
    def __init__(self, url, timeout=10):
        u = urlsplit(url); self.user, self.word = unquote(u.username or ""), unquote(u.password or ""); port = f":{u.port}" if u.port else ""; self.url = f"rtsp://{u.hostname}{port}{u.path}" + (f"?{u.query}" if u.query else "")
        self.n, self.login, self.session, self.tried = 0, None, "", False
        try: self.s = socket.create_connection((u.hostname, u.port or 554), timeout)
        except OSError: raise Trouble("nothing answers at that address")
        self.f = self.s.makefile("rb", 1 << 16)
    def close(self):
        for x in (self.f, self.s):
            try: x.close()
            except OSError: pass
    def proof(self, method, url):
        if not self.login: return ""
        kind, d = self.login
        if kind == "basic": return "Authorization: Basic " + base64.b64encode(f"{self.user}:{self.word}".encode()).decode() + "\r\n"
        h = lambda t: (hashlib.sha256 if "256" in d.get("algorithm", "") else hashlib.md5)(t.encode()).hexdigest(); a, b = h(f"{self.user}:{d['realm']}:{self.word}"), h(f"{method}:{url}"); more = ""
        if "auth" in re.split(r"[ ,]+", d.get("qop", "")): c = f"{self.n:08x}"; more = f', qop=auth, nc={c}, cnonce="{c}"'; r = h(f"{a}:{d['nonce']}:{c}:{c}:auth:{b}")
        else: r = h(f"{a}:{d['nonce']}:{b}")
        return f'Authorization: Digest username="{self.user}", realm="{d["realm"]}", nonce="{d["nonce"]}", uri="{url}", response="{r}"{more}' + (f', opaque="{d["opaque"]}"' if "opaque" in d else "") + (f', algorithm={d["algorithm"]}' if "algorithm" in d else "") + "\r\n"
    def send(self, method, url=None, more=""):
        self.n += 1; url = url or self.url; self.s.sendall((f"{method} {url} RTSP/1.0\r\nCSeq: {self.n}\r\nUser-Agent: VoidCloud\r\n" + (f"Session: {self.session}\r\n" if self.session else "") + self.proof(method, url) + more + "\r\n").encode())
    def answer(self, first=b""):
        head = [first or self.f.readline(2000)]
        while (l := self.f.readline(2000)).strip(): head.append(l)
        if not head[0].startswith(b"RTSP/"): raise Trouble("that is not a camera's video address")
        d = {}
        for l in head[1:]: k, _, v = l.decode("latin-1").partition(":"); d.setdefault(k.strip().lower(), []).append(v.strip())
        body = self.f.read(min(int(d.get("content-length", ["0"])[0] or 0), 100_000)); return int(head[0].split()[1]), d, body
    def ask(self, method, url=None, more=""):
        self.send(method, url, more); code, d, body = self.answer()
        if code == 401 and not self.tried:
            self.tried = True; kinds = {w.split(" ", 1)[0].lower(): dict((k.lower(), a or b) for k, a, b in re.findall(r'(\w+)=(?:"([^"]*)"|([^\s,]+))', w)) for w in d.get("www-authenticate", [])}
            if not self.user: raise Trouble("the camera wants a user name and password")
            self.login = ("digest", kinds["digest"]) if "realm" in kinds.get("digest", {}) and "nonce" in kinds["digest"] else ("basic", {}); return self.ask(method, url, more)
        if code == 401: raise Trouble("the camera did not accept the user name or password")
        if code in (400, 404, 454): raise Trouble("the camera has no video at that address. Try another brand or path")
        if code == 453: raise Trouble("the camera has no room for another viewer")
        if code != 200: raise Trouble(f"the camera said no ({code})")
        return d, body
    def open(self):
        d, body = self.ask("DESCRIBE", more="Accept: application/sdp\r\n"); base = (d.get("content-base") or d.get("content-location") or [self.url])[0]; parts = re.split(r"(?m)^(?=m=)", body.decode("latin-1")); video = next((p for p in parts if p.startswith("m=video")), None)
        if not video: raise Trouble("the camera sends no video there")
        if not re.search(r"(?mi)^a=rtpmap:\d+ H264/", video): raise Trouble("the camera sends " + (m[1] if (m := re.search(r"(?mi)^a=rtpmap:\d+ ([\w-]+)/", video)) else "an unknown format") + ". Set it to H.264 in the camera's own app")
        m = re.search(r"sprop-parameter-sets=([A-Za-z0-9+/=,]+)", video); self.sets = [base64.b64decode(x + "=" * (-len(x) % 4)) for x in (m[1] if m else "").split(",") if x]
        c = m[1].strip() if (m := re.search(r"(?m)^a=control:(.*)$", video)) else ""; track = c if c.startswith("rtsp://") else base.rstrip("/") + "/" + c if c and c != "*" else self.url
        d, _ = self.ask("SETUP", track, "Transport: RTP/AVP/TCP;unicast;interleaved=0-1\r\n"); s = d.get("session", [""])[0]; self.session = s.split(";")[0]; self.alive = max(5, min(30, int(m[1]) // 2 if (m := re.search(r"timeout=(\d+)", s)) else 25))
        self.ask("PLAY", more="Range: npt=0.000-\r\n")
    def packets(self):
        """The payload of each RTP packet: (time, marker, sequence number, data)"""
        last = time.monotonic(); self.s.settimeout(15)
        while True:
            b = self.f.read(1)
            if not b: raise Trouble("the camera hung up")
            if b == b"$":
                ch, n = struct.unpack(">BH", self.f.read(3)); p = self.f.read(n)
                if len(p) < n: raise Trouble("the camera hung up")
                if ch == 0 and n > 12 and p[0] >> 6 == 2:
                    at = 12 + 4 * (p[0] & 15)
                    if p[0] & 16: at += 4 + 4 * struct.unpack(">H", p[at + 2:at + 4])[0]
                    end = n - p[-1] if p[0] & 32 else n; yield struct.unpack(">I", p[4:8])[0], p[1] >> 7, struct.unpack(">H", p[2:4])[0], p[at:end]
            elif b == b"R": self.answer(b"R" + self.f.readline(2000))  # the answer to our sign of life
            if time.monotonic() - last > self.alive: last = time.monotonic(); self.send("GET_PARAMETER")
    def pictures(self):
        """(time in 1/90000 s, [parts of one picture], is it a whole picture?). Damaged ones are left out up to the next whole one."""
        parts, piece, now, seq, broken = [], None, None, None, True
        def done():
            nonlocal parts, broken
            out, parts = parts, []; kinds = {p[0] & 31 for p in out if p}
            if 5 in kinds: broken = False
            return (now, out, 5 in kinds) if out and not broken and kinds & {1, 5} else None
        for t, mark, n, d in self.packets():
            if seq is not None and n != (seq + 1) & 0xFFFF: broken, piece, parts = True, None, []
            seq = n
            if now is not None and t != now and parts and (x := done()): yield x
            now = t
            if not d: continue
            kind = d[0] & 31
            if 1 <= kind <= 23: parts.append(d)
            elif kind == 24:
                at = 1
                while at + 2 < len(d): k = struct.unpack(">H", d[at:at + 2])[0]; parts.append(d[at + 2:at + 2 + k]); at += 2 + k
            elif kind == 28 and len(d) > 2:
                if d[1] & 128: piece = bytearray((d[0] & 0xE0 | d[1] & 31,))
                if piece is not None:
                    piece += d[2:]
                    if d[1] & 64: parts.append(bytes(piece)); piece = None
            if mark and parts and (x := done()): yield x

# --- the browser's side ---
box = lambda kind, *parts: struct.pack(">I", 8 + sum(map(len, parts))) + kind + b"".join(parts)
full = lambda kind, version, flags, *parts: box(kind, struct.pack(">I", version << 24 | flags), *parts)
def size(sps):
    """Width and height, from the camera's description of its pictures."""
    b = bytearray(); raw = sps[1:]
    for i, x in enumerate(raw):
        if not (x == 3 and i >= 2 and raw[i - 1] == raw[i - 2] == 0): b.append(x)
    bits = "".join(f"{x:08b}" for x in b); at = 24
    def u(n): nonlocal at; at += n; return int(bits[at - n:at], 2)
    def ue():
        nonlocal at
        z = 0
        while bits[at] == "0": z += 1; at += 1
        return u(z + 1) - 1
    se = lambda: (lambda v: (v + 1) // 2 if v & 1 else -(v // 2))(ue()); profile = b[0]; ue(); chroma = 1
    if profile in (100, 110, 122, 244, 44, 83, 86, 118, 128):
        chroma = ue()
        if chroma == 3: u(1)
        ue(); ue(); u(1)
        if u(1):
            for i in range(12 if chroma == 3 else 8):
                if u(1):
                    last = nxt = 8
                    for _ in range(16 if i < 6 else 64):
                        if nxt: nxt = (last + se()) % 256
                        last = nxt or last
    ue(); order = ue()
    if order == 0: ue()
    elif order == 1:
        u(1); se(); se()
        for _ in range(ue()): se()
    ue(); u(1); w = (ue() + 1) * 16; h = ue() + 1; frames = u(1); h *= 16 * (2 - frames)
    if not frames: u(1)
    u(1)
    if u(1): l, r, t, b_ = ue(), ue(), ue(), ue(); w -= (l + r) * (2 if chroma in (1, 2) else 1); h -= (t + b_) * (2 if chroma == 1 else 1) * (2 - frames)
    return w, h
codec = lambda sps: "avc1." + sps[1:4].hex()
def start(sps, pps):
    """The beginning of every file and live view."""
    w, h = size(sps); one = struct.pack(">9I", 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000); avcc = box(b"avcC", b"\1" + sps[1:4] + b"\xff\xe1" + struct.pack(">H", len(sps)) + sps + b"\1" + struct.pack(">H", len(pps)) + pps)
    avc1 = box(b"avc1", bytes(6) + b"\0\1" + bytes(16) + struct.pack(">HHIIIH", w, h, 0x480000, 0x480000, 0, 1) + bytes(32) + b"\0\x18\xff\xff", avcc); none = lambda k: full(k, 0, 0, bytes(4))
    stbl = box(b"stbl", full(b"stsd", 0, 0, struct.pack(">I", 1), avc1), none(b"stts"), none(b"stsc"), full(b"stsz", 0, 0, bytes(8)), none(b"stco"))
    minf = box(b"minf", full(b"vmhd", 0, 1, bytes(8)), box(b"dinf", full(b"dref", 0, 0, struct.pack(">I", 1), full(b"url ", 0, 1))), stbl)
    mdia = box(b"mdia", full(b"mdhd", 0, 0, struct.pack(">4IHH", 0, 0, 90000, 0, 0x55C4, 0)), full(b"hdlr", 0, 0, bytes(4) + b"vide" + bytes(12) + b"Camera\0"), minf)
    trak = box(b"trak", full(b"tkhd", 0, 3, struct.pack(">5I", 0, 0, 1, 0, 0), bytes(8) + bytes(8), one, struct.pack(">II", w << 16, h << 16)), mdia)
    return box(b"ftyp", b"isom\0\0\2\0isomiso5avc1mp41") + box(b"moov", full(b"mvhd", 0, 0, struct.pack(">4I", 0, 0, 1000, 0), struct.pack(">IH", 0x10000, 0x100), bytes(10), one, bytes(24), struct.pack(">I", 2)), trak, box(b"mvex", full(b"trex", 0, 0, struct.pack(">5I", 1, 1, 0, 0, 0))))
def piece(n, at, pictures):
    """A bit of video. at: when it begins, in 1/90000 s. pictures: [(how long, data, is it a whole picture?)]"""
    runs = b"".join(struct.pack(">3I", long, len(d), 0x02000000 if whole else 0x01010000) for long, d, whole in pictures)
    def moof(offset): return box(b"moof", full(b"mfhd", 0, 0, struct.pack(">I", n)), box(b"traf", full(b"tfhd", 0, 0x20000, struct.pack(">I", 1)), full(b"tfdt", 1, 0, struct.pack(">Q", at)), full(b"trun", 0, 0x701, struct.pack(">II", len(pictures), offset), runs)))
    return moof(len(moof(0)) + 8) + box(b"mdat", *[d for _, d, _ in pictures])
