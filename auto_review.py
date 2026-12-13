"""One bounded detail pass and optional public address checks per live search."""

import os
from urllib.parse import unquote

from imagery import _distance


def _initial(case):
    state = "waiting"
    if (case.mode != "live" or case.cancel.is_set() or case.engine.model == "manual"
            or os.getenv("SIGHTLINE_AUTO_REVIEW") == "0"):
        state = "disabled"
    elif not case.engine.info["ready"]:
        state = "unavailable"
    return dict(state=state, total=0, checked=0, added=0, errors=0)


def status(case):
    """Return just progress counts. No photo, address, model output or exception."""
    with case.lock:
        if not hasattr(case, "_auto_review"):
            return _initial(case)
        return case._auto_review.copy()


def start(case):
    """Safe on every state poll. The first poll can precede the initial results."""
    with case.lock:
        if hasattr(case, "_auto_review"):
            return
        case._auto_review = _initial(case)
        if case._auto_review["state"] == "waiting":
            case.spawn(_worker, case)


def _same_view(a, b):
    # KartaView can return opposite sides of the very same panorama with no heading.
    if (a["source_url"] and a["source_url"] == b["source_url"]
            and a["modification"].startswith("Perspective from panorama")):
        return a["modification"] == b["modification"]
    if a["heading"] is not None and b["heading"] is not None:
        if abs((a["heading"] - b["heading"] + 180) % 360 - 180) > 45:
            return False
    if None not in (a["lat"], a["lng"], b["lat"], b["lng"]):
        return _distance(a["lat"], a["lng"], b["lat"], b["lng"]) < 15
    # Case.add already rejects byte-identical photos. Do not assume two unknown
    # locations are the same point.
    return bool(a["source_url"] and a["source_url"] == b["source_url"])


def _select(case, scan):
    """Under case.lock, reuse the same licence and zoom rules as a manual scan."""
    candidates = []
    for fid in case.frames:
        if fid in getattr(case, "_second_look_hints", {}):
            continue
        try:
            frame = scan._frame(case, fid)
        except ValueError:
            continue
        size = frame["width"], frame["height"]
        if len(frame["detections"]) < 60 and next(scan.detail_detector._windows(size), None):
            candidates.append(frame)

    def priority(frame):
        return not frame["detections"], frame["width"] * frame["height"], frame["date"]

    selected = []
    for frame in sorted(candidates, key=priority, reverse=True):
        if not any(_same_view(frame, prior) for prior in selected):
            selected.append(frame)
            if len(selected) == 3:
                break
    return [frame["id"] for frame in selected]


def _current(case):
    return case.mode == "live" and not case.cancel.is_set() and case.engine.active is case


def _county(case):
    import county_check

    with case.lock:
        if (not _current(case) or not case.addr or getattr(case, "_county_check", None)
                or not county_check._supported(case.lat, case.lng)):
            return
        records = case.addr
    result = county_check.lookup(case.lat, case.lng, records)
    with case.lock:
        if _current(case) and records is case.addr:
            case._county_check = result


def _eligible(case, fid):
    """Under case.lock, reuse the public proposal gate without sending any pixels."""
    import report
    from visual_check import _proposal

    frame = case.frames[fid]
    if report._RESTRICTED.search(unquote(frame.get("credit", ""))):
        return False
    for mark in frame["detections"]:
        try:
            _, (x, y, right, bottom) = _proposal(case, fid, mark["id"])
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= x < right <= frame["width"] and 0 <= y < bottom <= frame["height"]:
            return True
    return False


def _draft_checks(case):
    import draft_address

    with case.lock:
        if not _current(case) or not case.addr:
            return
        frames = list(case.frames)
    attempted = set()
    for fid in frames:
        try:
            with case.lock:
                if not _current(case) or len(attempted) >= 3:
                    return
                if not _eligible(case, fid):
                    continue
                address = draft_address.for_frame(case, fid)["address"]
                if (not address or address in attempted or address in case.property_checks
                        or not any(row.get("address") == address for row in case.addr)):
                    continue
                attempted.add(address)
            # Never hold the case lock over a provider request. verify_property
            # rechecks cancellation and public membership, then caches successes.
            case.verify_property(address)
        except Exception:
            # Count failed attempts against the limit and continue with other views.
            continue


def _finish_checks(case):
    with case.lock:
        if not _current(case) or getattr(case, "_auto_checks_started", False):
            return
        case._auto_checks_started = True
    try:
        import grounding
        grounding.run(case)
    except Exception:
        pass  # Optional local inference may be absent.
    for flag, check in (("SIGHTLINE_COUNTY_CHECK", _county),
                        ("SIGHTLINE_DRAFT_CHECK", _draft_checks)):
        if _current(case) and os.getenv(flag) != "0":
            try:
                check(case)
            except Exception:
                # Provider availability is independent of detail-scan progress.
                continue


def _worker(case):
    progress = case._auto_review
    # Mirror Case.snapshot's running flag without copying the full review state.
    while not case.cancel.is_set():
        with case.lock:
            if not any(stage in ("pending", "running") for stage in case.stages.values()):
                break
        case.cancel.wait(.2)
    if case.cancel.is_set():
        with case.lock:
            progress["state"] = "disabled"
        return

    try:
        import second_look

        with case.lock:
            selected = _select(case, second_look)
        # Loading the optional local model must never stall a state request.
        if selected and not second_look.detail_detector.status()["ready"]:
            with case.lock:
                progress["state"] = "unavailable"
            return
    except Exception:  # Optional detector dependencies and runtime may be absent.
        with case.lock:
            progress["state"] = "unavailable"
        return

    with case.lock:
        progress.update(state="running", total=len(selected))
    for fid in selected:
        if case.cancel.is_set():
            break
        try:
            result = second_look.run(case, fid)
        except Exception:  # Keep the remaining views usable on a failed scan.
            if case.cancel.is_set():
                break
            with case.lock:
                progress["errors"] += 1
        else:
            with case.lock:
                progress["checked"] += 1
                progress["added"] += result["added"]
    _finish_checks(case)
    with case.lock:
        progress["state"] = "partial" if case.cancel.is_set() or progress["errors"] else "complete"
