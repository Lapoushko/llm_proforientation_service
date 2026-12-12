import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).parent


class Handler(BaseHTTPRequestHandler):
    def respond(self, data, mime="application/json", code=200):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/config.js":
            config = f"export const base={json.dumps(base)}, mock={json.dumps(args.mock)}, profile={json.dumps(args.profile)}"
            return self.respond(config.encode(), "text/javascript")
        files = {"/": "text/html", "/style.css": "text/css",
                 "/api.js": "text/javascript", "/app.js": "text/javascript"}
        if self.path in files:
            name = self.path[1:] or "index.html"
            return self.respond((ROOT / name).read_bytes(), files[self.path])
        if args.mock and self.path in fixtures["cards"]:
            return self.respond(fixtures["cards"][self.path])
        self.send_error(404)

    def do_POST(self):
        if not args.mock or self.path != "/chat":
            return self.send_error(404)
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        session = body.get("session_id")
        state = "ready" if session else "clarify"
        if "ваканси" in body["message"].lower():
            state = "insufficient_catalog"
        self.respond(dict(fixtures[state], status=state, session_id=session or str(uuid4())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--port", type=int, default=5173)
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--profile", default="student-partial")
    args = parser.parse_args()
    base = args.api.rstrip("/")
    if args.mock:
        base = f"http://127.0.0.1:{args.port}"
        fixtures = json.loads((ROOT / "fixtures.json").read_text(encoding="utf-8-sig"))
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()

