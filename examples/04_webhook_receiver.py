import os
from http.server import BaseHTTPRequestHandler, HTTPServer

from apidly import verify_webhook_request

SECRET = os.environ["APIDLY_WEBHOOK_SECRET"]  # shown once when the webhook is created


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))  # verify the raw bytes
        if not verify_webhook_request(raw, dict(self.headers.items()), SECRET, tolerance_sec=300):
            self.send_response(400)
            self.end_headers()
            return
        print("received", raw.decode("utf-8"))
        self.send_response(200)
        self.end_headers()


HTTPServer(("", 8787), Handler).serve_forever()
