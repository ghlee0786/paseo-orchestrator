"""Desktop-only dashboard for the existing two-host playlist. No public listener."""
import argparse
import json
import os
import secrets
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from bridge import Bridge
from playlist import HOME, ROOT, SIDES

ASSETS = {"": ("live.html", "text/html"), "index.css": ("index.css", "text/css"),
          "live.css": ("live.css", "text/css"), "live.js": ("live.js", "text/javascript")}
STATE = HOME / "dashboard.instance.json"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def respond(self, data, code=200, content_type="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; "
                         "img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.route(False)

    def do_POST(self):
        self.route(True)

    def route(self, post):
        app = self.server
        if self.headers.get("Host") != app.address:
            return self.respond({}, 403)
        if not post and self.path[1:] in ASSETS:
            file, mime = ASSETS[self.path[1:]]
            return self.respond((ROOT.parent / "dashboard" / file).read_bytes(), 200, mime)
        if (not secrets.compare_digest(self.headers.get("X-Dashboard", "").encode(), app.token.encode())
                or self.headers.get("Origin", "" if post else app.origin) != app.origin):
            return self.respond({}, 403)
        if not post and self.path == "/state":
            app.touch()
            return self.respond(app.bridge.state())
        if not post or self.path not in ("/send", "/open", "/exit"):
            return self.respond({}, 404)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 24576 or self.headers.get("Content-Type") != "application/json":
                raise ValueError("bad body")
            req = json.loads(self.rfile.read(size))
            if not isinstance(req, dict):
                raise ValueError("bad body")
            app.touch()
            if self.path == "/exit":
                app.stop.set()
                return self.respond({"status": "stopping"})
            result = (app.bridge.open_agent(req["role"]) if self.path == "/open"
                      else app.bridge.send(req))
            app.touch()
            return self.respond(result)
        except (ValueError, TypeError, KeyError, AttributeError):
            return self.respond({"status": "refused"}, 409)
        except Exception:
            return self.respond({"status": "uncertain"}, 503)


class Server(ThreadingHTTPServer):
    daemon_threads = False

    def __init__(self, bridge):
        super().__init__(("127.0.0.1", 0), Handler)
        self.address = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.address
        self.token = secrets.token_urlsafe(32)
        self.bridge = bridge
        self.stop = threading.Event()
        self.touch()
        self.timeout = 1

    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(10)
        return sock, address

    def touch(self):
        self.last = time.monotonic()

    def poll(self, side):
        while not self.stop.is_set():
            if time.monotonic() - self.last < 78:
                self.bridge.refresh(side)
            self.stop.wait(5 if side == "desk" else 7)

    def run(self):
        for s in SIDES:
            threading.Thread(target=self.poll, args=(s,), daemon=True).start()
        while time.monotonic() - self.last < 125 and not self.stop.is_set():
            self.handle_request()
        self.stop.set()


def existing():
    try:
        data = json.loads(STATE.read_text())
        url = "http://127.0.0.1:" + str(int(data["port"]))
        req = urllib.request.Request(url + "/state", headers={"X-Dashboard": data["token"]})
        cli = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with cli.open(req, timeout=3) as res:
            if "hosts" in json.load(res):
                return url + "/#" + data["token"]
    except Exception:
        return None


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--headless", action="store_true")
    args = cli.parse_args()
    active = existing()
    if active:
        if not args.headless:
            webbrowser.open(active)
        return
    import msvcrt
    with (HOME / "dashboard.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            time.sleep(1)
            active = existing()
            if active and not args.headless:
                webbrowser.open(active)
            return
        with Server(Bridge()) as app:
            spec = dict(port=app.server_port, token=app.token, pid=os.getpid())
            tmp = STATE.with_suffix(".tmp")
            tmp.write_text(json.dumps(spec))
            tmp.replace(STATE)
            try:
                if not args.headless:
                    webbrowser.open(app.origin + "/#" + app.token)
                app.run()
            finally:
                STATE.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        if sys.executable.lower().endswith("pythonw.exe"):
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, "플리 대시보드 시작 실패. 플리 설치와 로컬 설정을 확인하세요.",
                                            "Paseo Orchestration", 16)
        else:
            raise
