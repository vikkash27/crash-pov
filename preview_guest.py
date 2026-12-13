"""Private Daytona guest. One read-only practice set, no live search or proxy.

Run only in a private sandbox with the bundled sample photos and OWLv2 weights
already installed. Daytona authenticates the preview port outside this process.
"""

import mimetypes
import re
from http.server import ThreadingHTTPServer

import app
from engine import Engine, ROOT


# Keep this independent of the live server's route table. Adding a new tool to
# the desktop app must never publish it on the sample port.
ASSETS = {
    "/": "static/index.html",
    "/static/style.css": "static/style.css",
    "/static/app.js": "static/app.js",
    **{"/" + name + ext: "companion/" + name + (ext or ".html")
       for name in ("views", "tour", "recap") for ext in ("", ".js", ".css")},
    **{"/" + name: "companion/" + name for name in (
        "earth.css", "earth.js", "map-loader.js", "open-city.js", "location-map.js",
        "review-tools.js", "checks.js", "refine.js")},
}

CSP = ("default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; "
       "frame-src 'none'; form-action 'none'; connect-src 'self'; img-src 'self' data: blob:; "
       "style-src 'self' 'unsafe-inline'")

# Leave the original controls in the DOM for the review UI's event handlers.
# The server independently refuses all writes, even from the same origin.
PRACTICE = """
<script defer src="/review-tools.js"></script>
<style>
  #search, #help, #report, #mark, #reject, #biztab, #add, #try, #filter,
  .case-links a:not([href^="/views"]):not([href^="/recap"]) {display:none!important}
  header .actions {font-size:14px;color:#e1e5db;flex-wrap:wrap;justify-content:flex-end}
  header .actions a {color:white;text-decoration:underline;text-underline-offset:4px}
  @media(max-width:560px){header .actions{font-size:12px;gap:6px}}
</style>
"""


def _page(path, html):
    if path == "/":
        html = html.replace("</head>", PRACTICE + "</head>", 1)
        # Keyboard tab navigation calls .click() even on a hidden tab.
        html = html.replace('id="biztab"', 'id="biztab" disabled', 1)
        html = html.replace('<div class="actions">', '<div class="actions">'
                            '<span>Read-only practice</span><a href="/tour">Photo tour</a>', 1)
    # A signed preview can carry a bearer credential in its hostname. Even
    # viewer pages must keep the referrer private and use only local resources.
    html = html.replace('name="referrer" content="strict-origin"', 'name="referrer" content="no-referrer"')
    return re.sub(r'<a\b[^>]*href="/(?:zones|immersive|replay|static/next/index\.html)"[^>]*>[^<]*</a>', '', html)


class Handler(app.Handler):
    def send_header(self, keyword, value):
        if keyword == "Referrer-Policy":
            value = "no-referrer"
        elif keyword == "Content-Security-Policy":
            value = CSP
        super().send_header(keyword, value)

    def send_error(self, code, message=None, explain=None):
        # The standard handler echoes unknown methods and bad request lines.
        self.close_connection = True
        self.send_response(code)
        self.send_header("Content-Length", "0")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        self.end_headers()

    def handle_request(self):
        if self.command != "GET":
            return self.send({"error": "Read-only practice."}, code=405)
        case = self.server.engine.current()
        if case.mode != "sample" or case.cancel.is_set():
            return self.send({"error": "Practice set unavailable."}, code=503)
        path = self.path.partition("?")[0]
        if path in ASSETS:
            file = ROOT / ASSETS[path]
            if file.suffix == ".html":
                return self.send(_page(path, file.read_text(encoding="utf-8")), "text/html; charset=utf-8")
            return self.send(file.read_bytes(), mimetypes.guess_type(str(file))[0])
        if path == "/api/state":
            return self.send(case.snapshot())
        if path == "/api/summary":
            return self.send(case.summary())
        image = re.fullmatch(r"/image/([a-f0-9]{16})/([a-f0-9]{16})(-small)?\.jpg", path)
        if image and image[1] == case.id:
            with case.lock:
                data = (case.thumbs if image[3] else case.images).get(image[2])
            if data:
                return self.send(data, "image/jpeg")
        return self.send({"error": "Unavailable in practice."}, code=404)


def main():
    engine = Engine("owl", contacts=False)
    if not engine.info["ready"]:
        raise SystemExit("Install OWLv2 before starting the practice preview.")
    with ThreadingHTTPServer(("0.0.0.0", 8080), Handler) as server:
        server.engine = engine
        engine.start("sample")
        server.serve_forever()


if __name__ == "__main__":
    main()
