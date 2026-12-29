"""Authenticated local card studio and API."""
import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
import time
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "card-studio"
STORE = ROOT / ".studio-private"
PASSWORD = STORE / "admin-password.txt"
COOKIE = "ny_admin"
CAP = 12 * 1024 * 1024


def init():
    STORE.mkdir(mode=0o700, exist_ok=True)
    if not PASSWORD.exists():
        try:
            with os.fdopen(os.open(PASSWORD, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
                f.write(secrets.token_urlsafe(32) + "\n")
        except FileExistsError:
            pass


def password():
    return PASSWORD.read_text().strip()


def signature(value):
    return hmac.new(password().encode(), value.encode(), hashlib.sha256).hexdigest()


def auth(handler):
    try:
        c = SimpleCookie(handler.headers.get("Cookie", ""))
        value, mac = c[COOKIE].value.rsplit(".", 1)
        expires = int(value.split("-", 1)[0])
        return expires > time.time() and hmac.compare_digest(mac.encode(), signature(value).encode())
    except (KeyError, ValueError):
        return False


def reply(h, status, data=b"", media="text/html; charset=utf-8", **headers):
    if isinstance(data, str):
        data = data.encode()
    h.send_response(status)
    h.send_header("Content-Type", media)
    h.send_header("Cache-Control", "no-store")
    h.send_header("X-Content-Type-Options", "nosniff")
    h.send_header("Content-Length", str(len(data)))
    for key, value in headers.items():
        h.send_header(key.replace("_", "-"), value)
    h.end_headers()
    if data:
        h.wfile.write(data)


def js(h, value, status=200):
    reply(h, status, json.dumps(value, ensure_ascii=False), "application/json; charset=utf-8")


def read_body(h, limit):
    n = h.headers.get("Content-Length", "")
    if not n.isascii() or not n.isdecimal() or len(n) > 9 or not 0 < int(n) <= limit:
        raise ValueError("파일 또는 입력 크기를 확인해 주세요.")
    return h.rfile.read(int(n))


def image_type(b):
    if b.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if b.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate(d):
    def require(test):
        if not test:
            raise ValueError("카드 편집 데이터의 형식 또는 위치를 확인해 주세요.")
    def s(v,n):
        return isinstance(v,str) and len(v)<=n
    def bounded(b,k,lo,hi):
        return type(b.get(k)) is int and lo<=b[k]<=hi
    def color(v):
        return s(v,7) and re.fullmatch(r"#[0-9a-fA-F]{6}",v)
    require(isinstance(d,dict) and s(d.get("title"),240) and s(d.get("source"),2048))
    require(not d["source"] or re.match(r"^https?://[^/\s]+",d["source"]))
    require(isinstance(d.get("cards"),list) and len(d["cards"])==4)
    for c in d["cards"]:
        require(isinstance(c,dict) and color(c.get("bg")) and isinstance(c.get("layers"),list) and len(c["layers"])<=20)
        for b in c["layers"]:
            require(isinstance(b,dict) and bounded(b,"x",0,1000) and bounded(b,"y",0,1350)
                    and bounded(b,"w",80,1080) and b["x"]+b["w"]<=1080)
            if b.get("type")=="image":
                require(s(b.get("media"),32) and re.fullmatch(r"[a-f0-9]{32}",b["media"])
                        and bounded(b,"h",60,1350) and b["y"]+b["h"]<=1350)
                require((STORE / ("media-"+b["media"])).is_file())
            else:
                require(b.get("type")=="text" and s(b.get("content"),2500) and color(b.get("color"))
                        and b.get("font") in ("serif","sans-serif","monospace") and bounded(b,"size",16,180)
                        and b.get("weight") in (400,700) and b.get("align") in ("left","center","right"))


def get_login(h,message="",status=200):
    reply(h,status,(STATIC/"login.html").read_text().replace("__MESSAGE__",message))


def dispatch(h):
    path, method = h.path, h.command
    if method == "GET" and path in ("/studio-assets/style.css","/studio-assets/editor.js","/studio-assets/login.js"):
        name=path.rsplit("/",1)[1]
        reply(h,200,(STATIC/name).read_bytes(),"text/css" if name.endswith(".css") else "text/javascript")
        return True
    if method == "POST" and path == "/admin/login":
        try:
            posted=parse_qs(read_body(h,2048).decode()).get("password",[""])[0]
            valid=hmac.compare_digest(posted.encode(),password().encode())
        except (ValueError,UnicodeError):
            valid=False
        if not valid:
            time.sleep(.25)
            if h.headers.get("Accept")=="application/json":
                js(h,{"error":"비밀번호를 확인해 주세요."},401)
            else:
                get_login(h,"비밀번호를 확인해 주세요.",401)
            return True
        value=f"{int(time.time())+28800}-{secrets.token_hex(12)}"
        secure="; Secure" if h.headers.get("X-Forwarded-Proto")=="https" else ""
        session=f"{COOKIE}={value}.{signature(value)}; Path=/; Max-Age=28800; HttpOnly; SameSite=Strict{secure}"
        if h.headers.get("Accept")=="application/json":
            reply(h,200,b'{"ok":true}',"application/json",Set_Cookie=session)
        else:
            reply(h,303,Location="/admin",Set_Cookie=session)
        return True
    if method == "GET" and path == "/admin" and not auth(h):
        get_login(h)
        return True
    protected = path.startswith(("/admin/", "/cardnews"))
    if protected and not auth(h):
        if path.startswith("/admin/api/") or method!="GET":
            js(h,{"error":"관리자 로그인이 필요합니다."},401)
        else:
            reply(h,303,Location="/admin")
        return True
    if method=="POST" and path=="/admin/logout":
        reply(h,303,Location="/admin",Set_Cookie=f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict")
        return True
    if method=="GET" and path=="/admin/cards":
        reply(h,200,(STATIC/"index.html").read_bytes())
        return True
    if not path.startswith("/admin/api/"):
        return False
    name=path.removeprefix("/admin/api/")
    if method!="GET" and h.headers.get("X-Studio-Action")!="1":
        js(h,{"error":"편집기에서 다시 시도해 주세요."},403)
        return True
    try:
        target=STORE/"document.json"
        if method=="GET" and name=="document":
            reply(h,200,target.read_bytes() if target.exists() else b"null","application/json")
        elif method=="GET" and name=="exports":
            from datetime import datetime, timezone
            rows=sorted(STORE.glob("export-*"),key=lambda p:p.stat().st_mtime,reverse=True)[:20]
            js(h,[{"id":p.name.removeprefix("export-"),"date":datetime.fromtimestamp(p.stat().st_mtime,timezone.utc).isoformat()} for p in rows])
        elif method=="GET" and name=="legacy":
            reply(h,200,(STATIC/"legacy.json").read_bytes(),"application/json")
        elif method=="PUT" and name=="document":
            d=json.loads(read_body(h,700000)); validate(d)
            with tempfile.NamedTemporaryFile(dir=STORE,delete=False) as t:
                t.write(json.dumps(d,ensure_ascii=False).encode()); tmp=Path(t.name)
            tmp.replace(target)
            js(h,{"ok":True})
        elif method=="DELETE" and name=="document":
            target.unlink(missing_ok=True)
            js(h,{"ok":True})
        elif method=="POST" and name in ("media","export"):
            b=read_body(h,CAP if name=="export" else 5*1024*1024)
            mime=image_type(b)
            if not mime or (name=="export" and mime!="image/png"):
                raise ValueError("JPG, PNG 또는 WebP 이미지를 확인해 주세요.")
            key=secrets.token_hex(16)
            (STORE/(name+"-"+key)).write_bytes(b)
            js(h,{"id":key},201)
        elif method=="GET" and re.fullmatch(r"(media|export)/[a-f0-9]{32}",name):
            file=STORE/name.replace("/","-")
            if file.is_file():
                b=file.read_bytes(); reply(h,200,b,image_type(b) or "application/octet-stream")
            else:
                js(h,{"error":"파일을 찾을 수 없습니다."},404)
        else:
            js(h,{"error":"경로를 찾을 수 없습니다."},404)
    except (ValueError,UnicodeError) as e:
        js(h,{"error":str(e)},400)
    return True
