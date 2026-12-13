"""Private photo-integrity manifest for the findings a report prints. Local record keeping only."""
from datetime import datetime, timezone
import hashlib
from urllib.parse import urlsplit

SCHEMA = "sightline.evidence-manifest/1"
LIMITS = [
    "Each SHA-256 hash covers the copy of the photo that this service retrieved and served, "
    "which may have been re-encoded from the provider's original.",
    "A matching hash shows only that the served copy has not changed since the moment of retrieval.",
    "It does not prove that the photo is authentic or that it was unaltered before retrieval.",
    "It does not prove when or where the photo was taken.",
    "It does not prove that any camera recorded anything.",
    "This manifest is for local record keeping.",
]


def _text(value, limit=200):
    return " ".join(str(value).split())[:limit] if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""


def _url(value):
    try:
        parts = urlsplit(value) if isinstance(value, str) else None
    except ValueError:
        parts = None
    return value if parts and parts.scheme in ("http", "https") and parts.netloc else ""


def _size(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _box(value):
    if (isinstance(value, (list, tuple)) and len(value) == 4
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value)):
        return list(value)
    return None


def _finding(detection):
    item = dict(id=_text(detection.get("id")), box=_box(detection.get("box")))
    if detection.get("refined_from"):
        item.update(origin="refined", refined_from=_text(detection["refined_from"]),
                    proposed_by=_text(detection.get("proposed_by")))
    elif detection.get("model") == "Manual":
        item.update(origin="manual")
    else:
        item.update(origin="model", model=_text(detection.get("model")))
    return item


def build(run_id, findings, images, generated_at=None):
    """Hash the served JPEG of every frame with a printed finding; copy only public source fields."""
    entries, missing = {}, []
    for frame, detection in findings:
        frame_id, data = frame.get("id"), None
        if isinstance(frame_id, str):
            data = images.get(frame_id)
        if not isinstance(data, (bytes, bytearray)) or not data:
            missing.append(_text(detection.get("id")))
            continue
        if frame_id not in entries:
            entries[frame_id] = dict(
                id=frame_id, sha256=hashlib.sha256(data).hexdigest(), bytes=len(data),
                width=_size(frame.get("width")), height=_size(frame.get("height")),
                source=_text(frame.get("source")), license=_text(frame.get("license")),
                date=_text(frame.get("date"), 40), source_url=_url(frame.get("source_url")), findings=[])
        entries[frame_id]["findings"].append(_finding(detection))
    return dict(schema=SCHEMA, run_id=_text(run_id),
                generated_at=generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                limits=list(LIMITS), images=list(entries.values()), missing=missing)


def verify(manifest, images):
    """Return the frame ids whose current bytes are absent or no longer match the manifest."""
    changed = []
    for entry in manifest.get("images", []):
        data = images.get(entry.get("id"))
        if (not isinstance(data, (bytes, bytearray)) or len(data) != entry.get("bytes")
                or hashlib.sha256(data).hexdigest() != entry.get("sha256")):
            changed.append(entry.get("id"))
    return changed
