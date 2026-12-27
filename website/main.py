import os, shutil, tempfile, zipfile
from pathlib import Path
from kit import DATA, App, File, Stop
app, site = App("Website", home="/manage"), DATA / "site"; site.mkdir(exist_ok=True); site = site.resolve()
WELCOME = '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Website</title><link rel="stylesheet" href="/kit/style.css"><body class="app"><main><h1>This site is empty</h1><p>An admin can add pages at <a href="/manage">/manage</a>.</p></main>'
def inside(rel):
    parts = [p for p in rel.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or ".." in parts or any(ord(c) < 32 for c in rel): raise Stop(400, "that path can't be used")
    p = site.joinpath(*parts)
    if not p.resolve().is_relative_to(site): raise Stop(400, "that path can't be used")
    return p
@app.fallback
def show(path):
    p = inside(path) if path.strip("/") else site
    if p.is_dir(): p = p / "index.html"
    if p.is_file(): return File(p)
    if p == site / "index.html": return WELCOME
    raise Stop(404, "page not found")
@app.on("GET", "/manage/files")
def files(r):
    out = [{"path": p.relative_to(site).as_posix(), "size": p.stat().st_size} for p in sorted(site.rglob("*")) if p.is_file()]; return {"files": out[:500], "count": len(out)}
@app.on("PUT", "/manage/file")
def put(r): p = inside(r.get("path")); p.parent.mkdir(parents=True, exist_ok=True); r.save(p); return {"ok": True}
@app.on("DELETE", "/manage/file")
def delete(r): inside(r.get("path")).unlink(missing_ok=True); return {"ok": True}
@app.on("PUT", "/manage/zip")
def replace(r):
    """The whole site from a .zip. The old site stays until the new one is completely unpacked."""
    with tempfile.TemporaryDirectory(dir=DATA) as tmp:
        tmp = Path(tmp); r.save(tmp / "up.zip"); new = tmp / "new"; new.mkdir(); total = 0
        if not zipfile.is_zipfile(tmp / "up.zip"): raise Stop(400, "that is not a .zip file")
        with zipfile.ZipFile(tmp / "up.zip") as z:
            if len(z.infolist()) > 20000: raise Stop(413, "too many files")
            for i in z.infolist():
                parts = [p for p in i.filename.replace("\\", "/").split("/") if p not in ("", ".")]
                if i.is_dir() or not parts or parts[0] == "__MACOSX" or parts[-1] == ".DS_Store": continue
                if ".." in parts or i.filename.startswith("/"): raise Stop(400, "that zip has unsafe paths")
                out = new.joinpath(*parts); out.parent.mkdir(parents=True, exist_ok=True)
                with z.open(i) as a, open(out, "wb") as b:
                    while c := a.read(1 << 16):
                        total += len(c)
                        if total > 1 << 30: raise Stop(413, "sites can be up to 1 GB")
                        b.write(c)
        top = list(new.iterdir()); root = top[0] if len(top) == 1 and top[0].is_dir() else new
        if not (root / "index.html").is_file(): raise Stop(400, "there is no index.html in that zip")
        site.rename(tmp / "old"); root.rename(site)
    return {"ok": True}
app.run()
