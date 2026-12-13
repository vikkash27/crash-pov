"""Exercise the practice guest using in-memory HTTP requests and synthetic pixels."""

import json
import re
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

import preview_guest as guest
from engine import Case, Engine


class PreviewGuestTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("socket.socket", side_effect=AssertionError("Unexpected network")))
        self.enterContext(patch("app.Handler.handle_request", side_effect=AssertionError("Live dispatcher")))
        engine = Engine(model="manual", contacts=False)
        self.server = SimpleNamespace(engine=engine, server_port=8080)
        self.case = engine.active = Case(engine, "sample", None, None)
        self.fid = self.case.add(dict(image=Image.new("RGB", (640, 400)), source="Fixture"))
        for stage in self.case.stages:
            self.case.stage(stage, "done")

    def request(self, path, expected=200, method="GET"):
        body = b'{"lat":0,"lng":0}' if method == "POST" else b""
        request = (f"{method} {path} HTTP/1.0\r\nHost: sensitive.invalid\r\n"
                   f"Origin: https://sensitive.invalid\r\nX-Forwarded-Host: sensitive.invalid\r\n"
                   f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n")
        out = BytesIO()
        client = SimpleNamespace(makefile=lambda *_: BytesIO(request.encode() + body), sendall=out.write)
        guest.Handler(client, ("127.0.0.1", 0), self.server)
        headers, data = out.getvalue().split(b"\r\n\r\n", 1)
        self.assertEqual(int(headers.split()[1]), expected, path)
        self.assertIn(b"Referrer-Policy: no-referrer", headers)
        self.assertIn(b"Content-Security-Policy: " + guest.CSP.encode(), headers)
        self.assertNotIn(b"sensitive.invalid", out.getvalue())
        self.assertNotIn(b"Access-Control-Allow-Origin", headers)
        return data

    def test_read_only_pages_and_all_dependencies_are_local(self):
        for route in guest.ASSETS:
            with self.subTest(route=route):
                self.assertTrue(self.request(route))
        for page in ("/", "/views", "/tour", "/recap"):
            html = self.request(page + "?run=sensitive.invalid").decode()
            self.assertNotIn("strict-origin", html)
            for path in re.findall(r'(?:src|href)="([^"]+)"', html):
                if not path.startswith(("data:", "#")):
                    self.assertIn(path, guest.ASSETS)
        self.assertIn(b"Read-only practice", self.request("/"))
        self.assertIn(b'id="biztab" disabled', self.request("/"))
        self.assertIn("connect-src 'self'", guest.CSP)
        self.assertIn("frame-src 'none'", guest.CSP)
        self.assertNotIn("https:", guest.CSP)

    def test_only_current_sample_images_and_state(self):
        state = json.loads(self.request("/api/state"))
        self.assertEqual((state["mode"], state["businesses"], state["addresses"]), ("sample", [], []))
        self.assertEqual(json.loads(self.request("/api/summary"))["mode"], "sample")
        frame = state["frames"][0]
        self.assertEqual(self.request(frame["url"]), self.case.images[self.fid])
        self.assertEqual(self.request(frame["thumbnail"]), self.case.thumbs[self.fid])
        self.request(frame["url"].replace(state["id"], "0" * 16), 404)
        self.request(frame["url"].replace(self.fid, "0" * 16), 404)
        self.case.mode = "live"
        for path in ("/api/state", "/api/summary", frame["url"], "/"):
            self.request(path, 503)

    def test_no_live_routes_arbitrary_files_or_external_lookup(self):
        for path in ("/api/immersive", "/immersive", "/api/addresses", "/api/report", "/api/zones",
                     "/api/agencies", "/public-sources", "/api/street-frame", "/api/branch-check",
                     "/api/visual-check", "/api/shops", "/api/incident-sources", "/.env.local",
                     "/static/index.html", "/static/../app.py", "/static/%2e%2e/app.py", "/samples/manifest.json"):
            self.request(path, 404)

    def test_no_writes_or_sample_restart(self):
        before = self.case.snapshot()
        for route in ("run", "sample", "mark", "review", "upload", "verify-property", "auto-review",
                      "second-look", "street-frame", "shops", "branch-check", "visual-check", "state"):
            self.request("/api/" + route, 405, "POST")
        self.request("/", 405, "PUT")
        self.assertEqual(self.server.engine.current().snapshot(), before)

    def test_startup_requires_installed_owl_and_never_loads_contacts(self):
        with patch.object(guest, "Engine") as factory, patch.object(guest, "ThreadingHTTPServer") as server:
            engine = factory.return_value
            engine.info = {"ready": False}
            with self.assertRaises(SystemExit):
                guest.main()
            server.assert_not_called()
            factory.assert_called_once_with("owl", contacts=False)
            engine.info["ready"] = True
            guest.main()
            server.assert_called_once_with(("0.0.0.0", 8080), guest.Handler)
            engine.start.assert_called_once_with("sample")
            server.return_value.__enter__.return_value.serve_forever.assert_called_once()


if __name__ == "__main__":
    unittest.main()
