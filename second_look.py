"""One reviewer-requested local detail scan per eligible frame and live case."""

import io
import logging
import math
import threading
from copy import deepcopy

from PIL import Image

import detail_detector
from commons_views import _license
from engine import box_pixels, text, uid

LOG = logging.getLogger("sightline")


def _frame(case, frame_id):
    """Read under case.lock. The source is server-supplied, never a request field."""
    if case.cancel.is_set() or case.mode != "live":
        raise ValueError("Use a current live search for a second look.")
    frame = case.frames.get(frame_id) if isinstance(frame_id, str) else None
    if not frame or not case.images.get(frame_id):
        raise ValueError("Select a photo from this search.")
    if (frame.get("source") not in ("KartaView", "Wikimedia Commons")
            or not _license(text(frame.get("license")), text(frame.get("license_url")))):
        raise ValueError("Choose a licensed KartaView or Wikimedia Commons photo.")
    if not frame.get("analysed") and case.detector_running:
        raise ValueError("Wait for the initial photo scan to finish.")
    return frame


def _candidates(hits, width, height):
    """Clip endpoints in native pixels before enforcing the app's box contract."""
    records = []
    for hit in hits:
        try:
            raw, score = hit["box"], hit["score"]
            if not isinstance(raw, (list, tuple)) or len(raw) != 4 or isinstance(score, bool):
                continue
            values, score = [float(x) for x in raw], float(score)
            if not all(map(math.isfinite, values)) or not 0 <= score <= 1:
                continue
            box = box_pixels([max(0, min(v, end)) for v, end in
                              zip(values, (width, height, width, height))], width, height)
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        records.append({"id": uid(), "box": box, "score": round(score, 4),
                        "label": text(hit.get("label")) or "Camera candidate",
                        "model": (text(hit.get("model")) or "OWLv2") + " · second look",
                        "status": "pending", "address": "", "proof": ""})
    return sorted(records, key=lambda item: -item["score"])


def _rediscover(case, frame_id, image):
    """Optional second detector for empty views after a real OWLv2 scan."""
    with case.lock:
        frame = _frame(case, frame_id)
        if (frame["detections"] or not frame.get("analysed")
                or case.engine.model != "owl" or not case.engine.info["ready"]
                or case.engine.detector is not detail_detector.owl):
            return []
    try:
        import rediscover

        if not rediscover.status()["ready"]:
            return []
    except Exception as exc:
        LOG.warning("Optional rediscovery unavailable (%s)", type(exc).__name__)
        return []
    # A decision or cancellation can arrive while the optional model loads.
    with case.lock:
        existing = list(_frame(case, frame_id)["detections"])
    if existing:
        return []
    try:
        return _candidates(rediscover.fallback(image, existing), *image.size)
    except Exception as exc:
        # Do not lose the completed detail scan or OCR if the extra model fails.
        LOG.warning("Optional rediscovery failed (%s)", type(exc).__name__)
        return []


def _scan(case, frame_id, data, size):
    # Never hold case.lock during decoding, model loading/inference or OCR.
    with case.engine.detect_lock:
        with case.lock:
            _frame(case, frame_id)
        try:
            if not detail_detector.status()["ready"]:
                raise RuntimeError
            with Image.open(io.BytesIO(data), formats=("JPEG",)) as src:
                if src.size != size:
                    raise ValueError
                image = src.convert("RGB")
            records = _candidates(detail_detector.detect(image), *size)
        except Exception as exc:  # noqa: BLE001 - ONNX providers expose different exception types.
            LOG.warning("Second look unavailable (%s)", type(exc).__name__)
            raise ValueError("Detail scan unavailable. Check this photo manually or retry.") from None
        from_fallback = not records
        if from_fallback:
            records = _rediscover(case, frame_id, image)

    with case.lock:
        _frame(case, frame_id)
        rows = list(case.addr)
    try:
        import frontage

        hints = frontage.match(image, rows)
    except (ImportError, OSError, ValueError, RuntimeError) as exc:
        LOG.warning("Optional building number hints unavailable (%s)", type(exc).__name__)
        # Address hints are optional and never determine the proposal or decision.
        hints = []
    return records, hints, from_fallback


def run(case, frame_id):
    """Append only new proposals. Repeats share the first successful scan's hints."""
    with case.lock:
        _frame(case, frame_id)
        if not hasattr(case, "_second_look_locks"):
            case._second_look_locks = {}
            case._second_look_hints = {}
        lock = case._second_look_locks.setdefault(frame_id, threading.Lock())

    with lock:
        with case.lock:
            frame = _frame(case, frame_id)
            if frame_id in case._second_look_hints:
                return {"added": 0, "already_checked": True,
                        "hints": deepcopy(case._second_look_hints[frame_id])}
            data = case.images[frame_id]
            size = (frame["width"], frame["height"])

        records, hints, from_fallback = _scan(case, frame_id, data, size)

        # Engine.start switches active cases under engine.lock. Compare against
        # current decisions, including rejections and manual boxes drawn mid-scan.
        with case.engine.lock, case.lock:
            if _frame(case, frame_id) is not frame or case.images[frame_id] is not data:
                raise ValueError("The selected photo changed. Refresh your search.")
            existing = frame["detections"]
            # Even a non-overlapping manual mark ends fallback eligibility.
            if from_fallback and existing:
                records = []
            added = 0
            for proposal in records:
                if len(existing) >= 60:
                    break
                if any(detail_detector._duplicate(proposal["box"], prior["box"])
                       for prior in existing):
                    continue
                existing.append(proposal)
                added += 1
            case._second_look_hints[frame_id] = deepcopy(hints)
            return {"added": added, "already_checked": False, "hints": hints}
