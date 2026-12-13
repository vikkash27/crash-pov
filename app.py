"""Run Sightline on loopback only. No persisted case data."""
import argparse
import sys
import json
import logging
import mimetypes
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

from engine import ROOT, Engine, load_upload, DETECTORS
import report
import public_sources
import companion_routes
import immersive
import evidence_manifest


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, content, mime="application/json; charset=utf-8", code=200):
        if isinstance(content, dict):
            content = json.dumps(content, allow_nan=False)
        if isinstance(content, str):
            content = content.encode()
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        viewer = urlsplit(self.path).path in ("/immersive", "/views", "/replay")
        self.send_header("Referrer-Policy", "strict-origin" if viewer else "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", immersive.ATLAS_CSP if urlsplit(self.path).path == "/static/next/index.html" else immersive.CSP if viewer else "default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def handle_request(self):
        host = self.headers.get("Host")
        port = self.server.server_port
        if host not in (f"localhost:{port}", f"127.0.0.1:{port}") or self.headers.get("Origin",f"http://{host}") != f"http://{host}":
            return self.send({"error":"Local requests only."}, code=403)
        if self.command not in ("GET", "POST"):
            return self.send({"error":"Method not allowed."}, code=405)
        app = self.server.engine
        req = urlsplit(self.path)
        path = req.path
        args = {k:v[0] for k,v in parse_qs(req.query).items()}
        if self.command == "GET":
            if companion_routes.get(self, path, app):
                return
            if path.startswith("/static/"):
                asset = (ROOT / path[1:]).resolve()
                if asset.is_relative_to(ROOT / "static") and asset.is_file():
                    return self.send(asset.read_bytes(),mimetypes.guess_type(asset.name)[0] or "application/octet-stream")
            if path == "/api/state":
                return self.send(app.current().snapshot())
            if path == "/public-sources":
                return self.send(public_sources.render(app.current().snapshot()),"text/html; charset=utf-8")
            if path == "/api/public-sources":
                run = app.current(args.get("run_id"))
                return self.send({"sources":public_sources.directory(run.snapshot())})
            if path == "/api/summary":
                return self.send(app.current(args.get("run_id")).summary())
            if path == "/api/addresses":
                return self.send(dict(addresses=app.current(args.get("run_id")).ranked(args.get("frame_id"))))
            if path == "/api/report":
                try:
                    run = app.current(args.get("run_id",""))
                except ValueError:
                    # A person reads this in a browser tab, so answer with a page, not JSON.
                    return self.send(report.superseded(),"text/html; charset=utf-8",code=400)
                with run.lock:
                    state, images = run.snapshot(), run.images.copy()
                return self.send(report.render(state,images),"text/html; charset=utf-8")
            if path == "/api/manifest":
                # Local record of the served bytes behind the report. No coordinates, addresses or notes.
                run = app.current(args.get("run_id",""))
                with run.lock:
                    state, images = run.snapshot(), run.images.copy()
                return self.send(evidence_manifest.build(state["id"],report.reportable(state,images),images))
            match = re.fullmatch(r"/image/([0-9a-f]{16})/([0-9a-f]{16})(-small)?\.jpg",path)
            if match:
                rid, fid, small = match.groups()
                run = app.current(rid)
                buf = (run.thumbs if small else run.images).get(fid)
                if buf:
                    return self.send(buf,"image/jpeg")
        if self.command == "POST":
            length = int(self.headers.get("Content-Length",0))
            if self.headers.get_content_type() != "application/json" or not (0 < length <= (14*1024**2 if path == "/api/upload" else 16384)):
                return self.send({"error":"Expected a JSON request within size limits."},code=400)
            body = json.loads(self.rfile.read(length))
            if not isinstance(body,dict):
                raise ValueError("Expected an object.")
            if path == "/api/street-frame":
                if self.headers.get("Origin") != f"http://{host}" or not hasattr(self.server, "viewer"):
                    return self.send({"error":"Open the local viewer."}, code=403)
                return self.send(self.server.viewer.frame(app, body), "image/jpeg")
            if path in companion_routes.POSTS:
                return self.send(companion_routes.post(path, body, app))
            if path == "/api/run":
                return self.send(app.start("live",body.get("lat"),body.get("lng")).snapshot())
            if path == "/api/sample":
                return self.send(app.start("sample").snapshot())
            if path == "/api/verify-property":
                run = app.current(body.get("run_id") or "")
                return self.send(run.verify_property(body.get("address")))
            if path in ("/api/mark","/api/review","/api/upload"):
                run = app.current(body.get("run_id") or "")
                if path == "/api/upload":
                    run.add(load_upload(body),uploaded=True)
                else:
                    run.decide(body,mark=path=="/api/mark")
                return self.send(run.snapshot())
        self.send({"error":"No such resource."},code=404)

    def do_GET(self):
        try:
            self.handle_request()
        except (BrokenPipeError, ConnectionResetError):
            return
        except (ValueError, TypeError, OverflowError) as e:
            self.send({"error":str(e) if type(e) is ValueError else "Invalid request."},code=400)
        except Exception as e:
            logging.error("Request failed (%s)",type(e).__name__)
            self.send({"error":"Could not process this request."},code=500)

    # Every other method goes through the same Host check and headers before it is refused.
    do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_HEAD = do_GET


def main():
    arg = argparse.ArgumentParser(description="Sightline • local camera evidence review")
    arg.add_argument("--port",type=int,default=8765)
    arg.add_argument("--model",choices=(*DETECTORS,"manual"),default="owl")
    arg.add_argument("--views",type=int,default=10,help="KartaView limit, plus up to four Commons images")
    arg.add_argument("--no-places",action="store_true",help="Avoid all billable contact requests")
    opts=arg.parse_args()
    server=ThreadingHTTPServer(("127.0.0.1",opts.port),Handler)
    server.viewer=immersive.Viewer()
    if sys.stdout.isatty():
        print("Local Street View pairing code for this session:", server.viewer.code, flush=True)
    server.engine=Engine(opts.model,opts.views,not opts.no_places)
    if not server.engine.info["ready"]:
        print("Running manual review only. Download the detector and restart to enable it.",flush=True)
    server.engine.start("sample")
    print(f"Sightline ready at http://127.0.0.1:{server.server_port}",flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
