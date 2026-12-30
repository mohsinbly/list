from http.server import BaseHTTPRequestHandler
import json


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({
            "ok": True,
            "service": "nfsa-rc-unmasker",
            "env": {
                "NFSA_COOKIE": False,
                "SMARTPDS_COOKIE": bool(__import__("os").environ.get("SMARTPDS_COOKIE")),
            }
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)
