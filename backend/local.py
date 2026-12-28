"""Loopback-only development server. Never use this server as a public origin."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from time import monotonic

from cloudassist import Assistant
from .api import MAX_BODY, ROUTES, Service, error
from .storage import MemoryStore

LIMITS = {"/chat": (2, 4), "/feedback": (1, 2), "/health": (1, 2)}


class LocalServer(HTTPServer):
    def __init__(self, port=8787, *, throttle=True):
        self.service = Service(Assistant(), MemoryStore())
        self.throttle = throttle
        self.buckets = {}
        super().__init__(("127.0.0.1", port), Handler)

    def allowed(self, path, now):
        if not self.throttle or path not in LIMITS:
            return True
        rate, burst = LIMITS[path]
        balance, previous = self.buckets.get(path, (burst, now))
        balance = min(burst, balance + rate*(now-previous))
        self.buckets[path] = (balance-1 if balance >= 1 else balance, now)
        return balance >= 1

    def handle_error(self, request, client_address):
        # Do not let socketserver print addresses or unsanitized exceptions.
        pass


class Handler(BaseHTTPRequestHandler):
    timeout = 4

    def log_message(self, *args):
        pass

    def send_error(self, code, message=None, explain=None):
        self.respond(error(400))

    def respond(self, response):
        self.close_connection = True
        data = response.body().encode("utf8")
        self.send_response_only(response.status)
        for k,v in response.headers().items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def route(self):
        for key in ("Host", "Content-Length", "Content-Type", "Origin"):
            if len(self.headers.get_all(key, [])) > 1:
                return error(400)
        host = self.headers.get("Host", "")
        if host not in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}:
            return error(400)
        if "Origin" in self.headers and self.headers["Origin"] not in {
                "http://" + host, "http://localhost:5173", "http://127.0.0.1:5173"}:
            return error(400)
        if "Transfer-Encoding" in self.headers or "Content-Encoding" in self.headers:
            return error(400)
        raw_length = self.headers.get("Content-Length", "0")
        if not raw_length.isascii() or not raw_length.isdecimal() or len(raw_length) > 10:
            return error(400)
        length = int(raw_length)
        if length > MAX_BODY:
            return error(413)
        path, query, _ = self.path.partition("?")
        if self.command == ROUTES.get(path) and not self.server.allowed(path, monotonic()):
            return error(429)
        data = self.rfile.read(length)
        if len(data) != length:
            return error(400)
        return self.server.service.handle(self.command, path, data,
                                          self.headers.get("Content-Type", ""), bool(query))

    def do_GET(self):
        self.respond(self.route())

    do_POST = do_HEAD = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_GET


if __name__ == "__main__":
    with LocalServer() as server:
        print("Local CloudAssist AI on http://127.0.0.1:8787/health (Ctrl+C to stop)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
