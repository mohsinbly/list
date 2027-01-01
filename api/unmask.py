from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib.nfsa import BASE, new_session, fetch, parse_cards, json_error
from lib.unmask import fetch_key_register, match_cards


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            q = parse_qs(urlparse(self.path).query)
            phh_val = q.get("phh_val", [""])[0].strip()
            aay_val = q.get("aay_val", [""])[0].strip()
            fps_id = q.get("fpsId", [""])[0].strip()
            month = q.get("month", [""])[0].strip()
            year = q.get("year", [""])[0].strip()
            dist_code = q.get("distCode", [""])[0].strip()
            afso_code = q.get("afsoCode", [""])[0].strip()

            if not (phh_val or aay_val):
                return self.send_json(400, {"ok": False, "error": "phh_val या aay_val आवश्यक है।"})
            if not (fps_id and month and year and dist_code and afso_code):
                return self.send_json(400, {"ok": False, "error": "fpsId, month, year, distCode, afsoCode आवश्यक हैं।"})

            session = new_session()
            cards = []
            if phh_val:
                html = fetch(session, BASE + "ReportRegidWise.aspx", {"val": phh_val})
                cards.extend(parse_cards(html, "PHH"))
            if aay_val:
                html = fetch(session, BASE + "ReportRegidWise.aspx", {"val": aay_val})
                cards.extend(parse_cards(html, "AAY"))

            kr = fetch_key_register(fps_id, month, year, dist_code, afso_code)
            results = match_cards(cards, kr["records"], month, year)

            matched = sum(1 for r in results if r["matched"])
            ambiguous = sum(1 for r in results if r["ambiguous"] and not r["matched"])
            unmatched = len(results) - matched - ambiguous

            self.send_json(200, {
                "ok": True,
                "keyRegisterHeader": kr["header"],
                "keyRegisterCount": len(kr["records"]),
                "nfsaCount": len(results),
                "summary": {
                    "total": len(results),
                    "matched": matched,
                    "ambiguous": ambiguous,
                    "unmatched": unmatched,
                },
                "results": results,
            })
        except Exception as exc:
            self.send_json(502, json_error(exc))

    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
