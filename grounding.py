"""Local advisory checks for pending OWLv2 proposals. Never alter review decisions."""

from io import BytesIO
from urllib.parse import unquote

from PIL import Image

import corroborate
import detector
import frontage
import report
from visual_check import _proposal  # Eligibility only. Never invoke the external check.


_LIMIT = 30
_UNAVAILABLE = "Local fixture check unavailable. Review the original photo."


def _eligible(case, fid, mark):
    """Check provenance, status and native coordinates under case.lock."""
    frame = case.frames.get(fid)
    if not frame or not mark.get("model", "").startswith("OWLv2"):
        return None
    if report._RESTRICTED.search(unquote(frame.get("credit", ""))):
        return None
    try:
        data, box = _proposal(case, fid, mark["id"])
    except (TypeError, ValueError):
        return None
    x, y, right, bottom = box
    if 0 <= x < right <= frame["width"] and 0 <= y < bottom <= frame["height"]:
        return data, box


def _check(image, box, score):
    # Same local context, overlap and competing-fixture rules as the optional
    # OWLv2 / YOLOE detector. A miss is not evidence against the proposal.
    with detector._slots:
        rows = detector._predict(image, *corroborate._context(image.size, box))
    nearby = [r for r in rows if detector._overlap(r, box) > corroborate._IOU]
    split = len(detector.CAMERAS)
    rival = max((r for r in nearby if r[5] >= split), key=lambda r: r[4], default=None)
    name = detector.DISTRACTORS[int(rival[5])-split] if rival else None
    if rival and not corroborate._keep({"box": box, "score": score}, nearby):
        return "conflict", f"YOLOE suggests a different fixture here ({name})."
    if detector._select(nearby):
        if rival and rival[4] >= detector.THRESHOLD:
            return "supported", f"YOLOE also flagged a camera candidate. Check for a competing fixture ({name})."
        return "supported", "YOLOE also flagged a camera candidate at this spot."
    if rival and rival[4] >= detector.THRESHOLD:
        return "unclear", f"YOLOE is inconclusive. Check for a competing fixture ({name})."
    return "unclear", "YOLOE found no clear match. Inspect the original photo."


def _current(case, fid, data, job):
    mark, box, score = job
    result = _eligible(case, fid, mark)
    return (result is not None and result[0] is data and result[1] == box
            and mark["score"] == score and any(m is mark for m in case.frames[fid]["detections"]))


def _prune(case):
    """A reviewer may decide another proposal while local checks are running."""
    for fid, frame in case.frames.items():
        for mark in frame["detections"]:
            mid = mark["id"]
            if mid in case._grounding and not _eligible(case, fid, mark):
                case._grounding.pop(mid)


def _hints(case, fid, data, jobs, image):
    with case.lock:
        if (not case.addr or fid in getattr(case, "_second_look_hints", {})
                or fid in case._grounding_hints
                or not any(_current(case, fid, data, j) for j in jobs)):
            return
        addresses = list(case.addr)
    try:
        hints = frontage.match(image, addresses)
    except (ValueError, OSError, RuntimeError):
        return
    with case.engine.lock, case.lock:
        if (fid not in getattr(case, "_second_look_hints", {})
                and any(_current(case, fid, data, j) for j in jobs)):
            case._grounding_hints[fid] = hints


def run(case):
    """Check up to 30 proposals per case. Return the number newly published."""
    with case.lock:
        if case.mode != "live" or case.cancel.is_set() or case.engine.active is not case:
            return 0
        if not hasattr(case, "_grounding"):
            case._grounding = {}
        if not hasattr(case, "_grounding_hints"):
            case._grounding_hints = {}
        if not hasattr(case, "_grounding_seen"):
            case._grounding_seen = set(case._grounding)
        _prune(case)
        queue = {}
        for fid, frame in case.frames.items():
            for mark in frame["detections"]:
                mid = mark["id"]
                if mid in case._grounding_seen or len(case._grounding_seen) >= _LIMIT:
                    continue
                eligible = _eligible(case, fid, mark)
                if eligible:
                    data, box = eligible
                    case._grounding_seen.add(mid)
                    _, jobs = queue.setdefault(fid, (data, []))
                    jobs.append((mark, box, mark["score"]))
    if not queue:
        return 0

    ready = detector.status()["ready"]
    checked = set()
    for fid, (data, jobs) in queue.items():
        if case.cancel.is_set():
            break
        try:
            with Image.open(BytesIO(data), formats=("JPEG",)) as src:
                with case.lock:
                    frame = case.frames.get(fid)
                    if not frame or src.size != (frame["width"], frame["height"]):
                        continue
                image = src.convert("RGB")
        except (ValueError, OSError, Image.DecompressionBombError):
            continue
        with image:
            for job in jobs:
                mark, box, score = job
                with case.lock:
                    if not _current(case, fid, data, job):
                        continue
                verdict, reason = "unclear", _UNAVAILABLE
                if ready:
                    try:
                        verdict, reason = _check(image, box, score)
                    except Exception:  # ONNX provider failures must not expose case data.
                        pass
                with case.engine.lock, case.lock:
                    if _current(case, fid, data, job):
                        case._grounding[mark["id"]] = dict(verdict=verdict, reason=reason)
                        checked.add(mark["id"])
            _hints(case, fid, data, jobs, image)
    with case.engine.lock, case.lock:
        _prune(case)
        return len(checked.intersection(case._grounding))
