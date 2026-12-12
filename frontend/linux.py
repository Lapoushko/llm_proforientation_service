#!/usr/bin/env python3
"""Run the built frontend in an isolated Chromium application window."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shutil import which
from subprocess import run
from tempfile import TemporaryDirectory
from threading import Thread

ROOT = Path(__file__).resolve().parent / "dist"
MIME = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript"}
FILES = {"/": ROOT / "index.html"}
FILES.update({"/assets/" + p.name: p for p in (ROOT / "assets").glob("*") if p.suffix in MIME})


class Static(BaseHTTPRequestHandler):
    def do_GET(self):
        path = FILES.get(self.path.split("?")[0])
        if not path or self.headers.get("Host") != "127.0.0.1:5173":
            return self.send_error(404)
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", MIME[path.suffix])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def main():
    browser = which("chromium") or which("chromium-browser") or which("google-chrome")
    if not browser:
        raise SystemExit("Установите Chromium или Google Chrome.")
    if not FILES["/"].is_file():
        raise SystemExit("Выполните npm run build в frontend.")
    with TemporaryDirectory(prefix="pulse-") as profile:
        with ThreadingHTTPServer(("127.0.0.1", 5173), Static) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                run([browser, "--user-data-dir=" + profile, "--no-first-run",
                     "--no-default-browser-check", "--app=http://127.0.0.1:5173/"], check=True)
            finally:
                server.shutdown()


if __name__ == "__main__":
    main()
