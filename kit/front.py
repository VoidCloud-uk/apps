"""Stands between VoidCloud's gate and a program that can't be told in its own settings who is there. Every connection carries one
request, because the gate asks for that. look(method, path, headers, who, admin) sees each one first and gives nothing (pass it on),
a dict of headers to put in place, (another program, headers) to pass it on elsewhere, or (code, kind, body, more headers) to answer it here.
A program is a port on 127.0.0.1, or the path of its socket: other apps on this computer can't get at that one."""
import hmac, os, select, socket, sys, threading
KEY = os.environ.get("VOIDCLOUD_KEY", "")

def run(program, inner, look):
    """program: a subprocess.Popen that listens at inner, a port or the path of a socket. Ends when it ends."""
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try: s.bind(("127.0.0.1", int(os.environ["PORT"]))); s.listen(64)
    except OSError: program.kill(); program.wait(); raise  # or it would stand in the way of the next try
    def serve():
        while True:
            c, _ = s.accept(); threading.Thread(target=guest, args=(c, inner, look), daemon=True).start()
    threading.Thread(target=serve, daemon=True).start(); sys.exit(program.wait() or 1)

def guest(c, inner, look):
    there = None
    try:
        c.settimeout(30); raw = b""
        while b"\r\n\r\n" not in raw:
            more = c.recv(1 << 14)
            if not more or len(raw) > 1 << 17: return
            raw += more
        head, _, rest = raw.partition(b"\r\n\r\n"); lines = head.decode("latin-1").split("\r\n"); method, path, _ = lines[0].split(" ", 2); fields = [tuple(x.split(": ", 1)) if ": " in x else (x.rstrip(":"), "") for x in lines[1:]]; have = {k.lower(): v for k, v in fields}
        real = bool(KEY) and hmac.compare_digest(have.get("x-voidcloud-key", ""), KEY); who = have.get("x-voidcloud-user", "") if real else ""
        out = look(method, path, have, who, real and have.get("x-voidcloud-admin") == "1")
        whole = isinstance(out, tuple) and len(out) == 2 and out[1] is None  # it checks VoidCloud's marks itself
        if isinstance(out, tuple) and len(out) == 2: inner, out = out
        if isinstance(out, tuple):
            code, kind, body, more = out; c.sendall(f"HTTP/1.1 {code} OK\r\nContent-Type: {kind}\r\nContent-Length: {len(body)}\r\nCache-Control: no-store\r\nConnection: close\r\n{''.join(f'{k}: {v}' + chr(13) + chr(10) for k, v in more.items())}\r\n".encode("latin-1") + body); return
        new = {k.lower(): (k, v) for k, v in (out or {}).items()}; fields = [(k, v) for k, v in fields if k.lower() not in new and (whole or not k.lower().startswith("x-voidcloud")) and (k.lower() != "connection" or "upgrade" in v.lower())] + [x for x in new.values() if x[1]]
        if "upgrade" not in have.get("connection", "").lower(): fields.append(("Connection", "close"))
        try:
            if isinstance(inner, str): there = socket.socket(socket.AF_UNIX); there.connect(inner)
            else: there = socket.create_connection(("127.0.0.1", inner), 10)
        except OSError: c.sendall(b"HTTP/1.1 503 Starting\r\nContent-Type: text/html\r\nConnection: close\r\nRetry-After: 2\r\n\r\n<meta http-equiv=refresh content=2><p>Starting"); return
        there.sendall((f"{lines[0]}\r\n" + "".join(f"{k}: {v}\r\n" for k, v in fields) + "\r\n").encode("latin-1") + rest); c.settimeout(None); there.settimeout(None); ends = {c: there, there: c}
        while ends:
            for x in select.select(list(ends), [], [], 3600)[0] or list(ends):
                d = x.recv(1 << 17); to = ends[x]
                if d: to.sendall(d); continue
                del ends[x]
                if x is there: return
                to.shutdown(socket.SHUT_WR)
    except (OSError, ValueError): pass
    finally: c.close(); there and there.close()
