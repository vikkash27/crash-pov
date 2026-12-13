"""Same-origin companion tools. Resolve all provider inputs from the current case."""
import json
import mimetypes
from pathlib import Path

import agencies
import auto_review
import immersive
import business_audit
import context_links
import mapillary_views
import open_business
import street_availability
import web_sources
import zones
import visual_check

BASE = Path(__file__).resolve().parent
ASSETS = {
    **{"/" + name + ext: "companion/" + name + (ext or ".html")
       for name in ("views", "leads", "recap", "tour", "immersive") for ext in ("", ".js", ".css")},
    "/orientation.js": "companion/orientation.js",
    "/orientation.css": "companion/orientation.css",
    "/zones": "companion/zones.html",
    "/zones.js": "companion/zones.js",
    "/zones.css": "companion/zones.css",
    **{"/" + name + ext: "companion/" + name + ext
       for name in ("earth", "pano") for ext in (".js", ".css")},
    "/map-loader.js": "companion/map-loader.js",
    "/location-map.js": "companion/location-map.js",
    "/refine.js": "companion/refine.js",
    "/checks.js": "companion/checks.js",
    "/review-tools.js": "companion/review-tools.js",
    "/replay": "replay/index.html",
    **{"/replay/" + name: "replay/" + name for name in (
        "scene.js", "parse.js", "player.js", "style.css")},
}
POSTS = {"/api/visual-check", "/api/auto-review", "/api/shops", "/api/branch-check", "/api/street-view", "/api/mapillary", "/api/second-look"}


def coverage(case):
    with case.lock:
        state = case.snapshot()
        shops = getattr(case, "_local_shops", None)
        if getattr(case, "_shop_error", False):
            state["stages"]["shops"] = "failed"
    info = zones.summarize(state, shops)
    info.update(id=case.id, running=state["running"], point="", links=[], shops=[],
                mapillary_enabled=mapillary_views.review_enabled())
    if info["available"]:
        info["point"] = f"{case.lat:.6f}, {case.lng:.6f}"
        info["links"] = context_links.links(case.lat, case.lng)
        for shop in shops or []:
            item = {k: shop[k] for k in ("name", "source_url", "address", "distance")}
            try:
                web_sources._inputs(item["name"], item["address"])
                item["searchable"] = True
            except ValueError:
                item["searchable"] = False
            info["shops"].append(item)
    return info


def get(handler, path, engine):
    if path in ASSETS:
        file = BASE / ASSETS[path]
        handler.send(file.read_bytes(), mimetypes.guess_type(str(file))[0] or "application/octet-stream")
    elif path == "/":
        # Keep the team's standalone UI files independent of these optional tools.
        html = (BASE / "static/index.html").read_text(encoding="utf-8")
        hook = '<script defer src="/review-tools.js"></script>'
        hook += '<script defer src="/checks.js"></script>'
        hook += '<script defer src="/refine.js"></script>'
        handler.send(html.replace('</head>', hook + '</head>', 1), "text/html; charset=utf-8")
    elif path == "/api/immersive":
        handler.send(immersive.config(engine))
    elif path == "/api/state":
        case = engine.current()
        with case.lock:
            state = case.snapshot()
            detail = auto_review.status(case)
            if detail["state"] == "waiting" and not hasattr(case, "_auto_review"):
                detail["state"] = "idle"
            state["auto_review"] = detail
            if case.mode == "live":
                # No pending checks leave the server until a user chooses the proposed crops.
                state["checks"] = _checks(case)
        handler.send(state)
    elif path == "/api/agencies":
        state = engine.current().snapshot()
        handler.send(dict(agencies.options(state), id=state["id"]))
    elif path == "/api/zones":
        handler.send(coverage(engine.current()))
    elif path == "/api/example":
        example = json.loads((BASE / "companion/practice.json").read_text())
        handler.send(dict(example, id="practice", example=True, running=False, point="", links=[], shops=[]))
    else:
        return False
    return True


def _checks(case):
    """Snapshot local cues and completed visual opinions for the final review."""
    attempts = getattr(case, "_visual_attempts", {})
    hints = getattr(case, "_second_look_hints", {})
    eligible, opinions = [], {}
    for fid, frame in case.frames.items():
        for mark in frame["detections"]:
            mid = mark["id"]
            try:
                _, (x, y, right, bottom) = visual_check._proposal(case, fid, mid)
            except ValueError:
                continue
            if attempts.get(mid):
                opinions[mid] = attempts[mid].copy()
            elif (mid not in attempts and 8 <= right-x <= frame["width"]/4
                  and 8 <= bottom-y <= frame["height"]/4):
                eligible.append(mid)
    return dict(available=visual_check.enabled(), remaining=max(0, 3-len(attempts)),
                eligible=eligible, opinions=opinions, business=business_audit.summary(case.biz),
                numbers={fid: [h["address"] for h in rows] for fid, rows in hints.items() if rows})


def _lookup_shops(case):
    try:
        rows = open_business.lookup(case.lat, case.lng)
    except (RuntimeError, ValueError, OSError):
        rows = None
    with case.lock:
        if case.cancel.is_set():
            raise ValueError("This search has changed.")
        case._local_shops = rows
        case._shop_error = rows is None
    return coverage(case)


def _branch(case, body):
    # Never accept a free-form name or postal address from this endpoint.
    if body.get("independent") is not True or body.get("provider") not in ("linkup", "tavily", "parallel"):
        raise ValueError("Check the business record and select a provider first.")
    with case.lock:
        rows = getattr(case, "_local_shops", None) or []
        row = next((r for r in rows if r["source_url"] == body.get("source_url")), None)
        if not row or case.cancel.is_set():
            raise ValueError("Choose an independent storefront in this case.")
        query = (row["name"], row["address"])
        if query != (body.get("name"), body.get("address")):
            raise ValueError("This record changed. Check it again.")
    try:
        result = web_sources.search(*query, provider=body["provider"], independent=True)
    except (RuntimeError, OSError):
        raise ValueError("Provider check failed. Check provider access or try later.") from None
    return {"results": result}


def post(path, body, engine):
    case = engine.current(body.get("run_id") or "")
    if case.mode != "live" or case.cancel.is_set():
        raise ValueError("Start a live search before using this tool.")
    if path == "/api/visual-check":
        if body.get("consent") is not True:
            raise ValueError("Review the public crop before requesting a visual check.")
        result = visual_check.check(case, body.get("frame_id"), body.get("detection_id"))
    elif path == "/api/auto-review":
        auto_review.start(case)
        result = {"auto_review": auto_review.status(case)}
    elif path == "/api/shops":
        result = _lookup_shops(case)
    elif path == "/api/street-view":
        result = street_availability.check(case.lat, case.lng)
    elif path == "/api/mapillary":
        result = {"links": mapillary_views.review_links(case.lat, case.lng)}
    elif path == "/api/branch-check":
        result = _branch(case, body)
    elif path == "/api/second-look":
        import second_look
        result = second_look.run(case, body.get("frame_id"))
    else:
        raise ValueError("Unknown operation.")
    engine.current(case.id)
    return dict(result, id=case.id)
