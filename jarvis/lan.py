"""LAN access for the HUD.

Loopback connections (the local Jarvis window) are always allowed. Other devices on the same network need the token
kept in ~/.jarvis/lan_token.txt:

    http://<this-pc-ip>:8766/?token=<token>

serves the HUD files (a cookie keeps the sub-resources authorised) and the voice WebSocket on :8765 checks the same
token in its query string. Without a token, LAN requests are refused with 403 / WebSocket close 1008.
"""
import http.server
import os
import secrets
import threading
import urllib.parse
from pathlib import Path

from .paths import DATA

TOKEN_FILE = DATA / "lan_token.txt"
HUD = Path(__file__).resolve().parent.parent / "hud"
HTTP_PORT = int(os.environ.get("JARVIS_LAN_PORT", "8766"))
COOKIE = "jarvis_lan"
_loopback = ("127.0.0.1", "::1", "localhost")


def token(create=True):
    try:
        t = TOKEN_FILE.read_text(encoding="utf-8").strip()
        if t:
            return t
    except Exception:
        pass
    if not create:
        return ""
    t = secrets.token_urlsafe(18)
    DATA.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(t, encoding="utf-8")
    return t


def _ws_path(ws):
    try:
        req = getattr(ws, "request", None)
        if req is not None and getattr(req, "path", None):
            return req.path
    except Exception:
        pass
    return getattr(ws, "path", "") or ""


def _ws_headers(ws):
    for attr in ("request", "request_headers"):
        try:
            h = getattr(ws, attr, None)
            if h is None:
                continue
            h = getattr(h, "headers", h)
            if h:
                return h
        except Exception:
            pass
    return {}


def origin_ok(origin, host_header):
    """A browser must not be able to open a socket to us from a page it is not serving.
    No Origin (a CLI, the desktop window) or a null/file origin is fine; otherwise the origin
    has to be the same host as the request's Host header."""
    o = (origin or "").strip()
    if not o or o == "null" or o.startswith("file:"):
        return True
    try:
        oh = urllib.parse.urlsplit(o).hostname or ""
    except Exception:
        return False
    hh = (host_header or "").split(":")[0].strip().lower()
    return bool(oh) and oh.lower() == hh


def allow_ws(ws):
    """True for loopback clients, or for a LAN client that carries the token; a cross-origin browser
    page is always refused (CSWSH guard)."""
    try:
        peer = (getattr(ws, "remote_address", None) or ("", 0))[0]
    except Exception:
        peer = ""
    hdrs = _ws_headers(ws)
    try:
        origin = hdrs.get("Origin") or hdrs.get("origin") or ""
        host = hdrs.get("Host") or hdrs.get("host") or ""
    except Exception:
        origin = host = ""
    if not origin_ok(origin, host):
        return False
    if peer in _loopback:
        return True
    t = token(False)
    if not t:
        return False
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(_ws_path(ws)).query)
    return (q.get("token") or [""])[0] == t


class Handler(http.server.SimpleHTTPRequestHandler):
    _set_cookie = False

    def __init__(self, *a, **k):
        self._set_cookie = False
        super().__init__(*a, directory=str(HUD), **k)

    def log_message(self, *a):
        pass

    MAX_UPLOAD = int(os.environ.get("JARVIS_UPLOAD_MAX_MB", "200")) * 1024 * 1024

    def _authorised(self):
        t = token(False)
        if not t:
            return False
        if not origin_ok(self.headers.get("Origin", ""), self.headers.get("Host", "")):
            return False
        if (self.headers.get("X-Jarvis-Token") or "").strip() == t:
            return True
        parsed = urllib.parse.urlsplit(self.path)
        self._query = parsed.query
        q = urllib.parse.parse_qs(parsed.query)
        if (q.get("token") or [""])[0] == t:
            self._set_cookie = True
            if getattr(self, "command", "") != "POST":
                self.path = parsed.path or "/"
            return True
        ck = self.headers.get("Cookie", "")
        for part in ck.split(";"):
            if part.strip().startswith(COOKIE + "=") and part.strip().split("=", 1)[1] == t:
                return True
        return False

    def end_headers(self):
        if self._set_cookie:
            self.send_header("Set-Cookie", f"{COOKIE}={token(False)}; Path=/; SameSite=Lax; Max-Age=2592000")
        super().end_headers()

    def do_GET(self):
        if not self._authorised():
            body = ("<h3>Jarvis: 需要令牌</h3><p>用 http://&lt;这台电脑的IP&gt;:8766/?token=&lt;令牌&gt; 打开，"
                    "令牌在 ~/.jarvis/lan_token.txt</p>").encode("utf-8")
            self.send_response(403)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def do_POST(self):
        if not self._authorised():
            self.send_response(403)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if urllib.parse.urlsplit(self.path).path != "/upload":
            self.send_response(404)
            self.end_headers()
            return
        q = urllib.parse.parse_qs(getattr(self, "_query", "") or "")
        name = os.path.basename((q.get("name") or ["upload.bin"])[0]).strip() or "upload.bin"
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except Exception:
            n = 0
        if n > self.MAX_UPLOAD:
            self.send_response(413)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        up = DATA / "uploads"
        up.mkdir(parents=True, exist_ok=True)
        target = up / name
        i = 1
        while target.exists():
            target = up / f"{Path(name).stem}_{i}{Path(name).suffix}"
            i += 1
        got = 0
        try:
            with open(target, "wb") as f:
                while got < n:
                    b = self.rfile.read(min(1 << 16, n - got))
                    if not b:
                        break
                    f.write(b)
                    got += len(b)
            msg = f"saved {got} bytes to {target}"
        except Exception as e:
            msg = f"upload failed: {e}"
        body = msg.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def serve_http():
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", HTTP_PORT), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
