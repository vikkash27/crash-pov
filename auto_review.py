"""One bounded, local detail pass after a live search. Proposals stay pending."""

import os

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
    with case.lock:
        progress["state"] = "partial" if case.cancel.is_set() or progress["errors"] else "complete"
