"""Optional local discovery for photos with no existing proposals.

YOLOE supplies ranked native boxes. OWLv2 checks fresh crops around at most
two of them. Both models can be wrong, so keep all results pending review.
Uses the same local sessions and licences as corroborate, with reversed roles.
"""

from PIL import Image

import corroborate
import detail_detector as detail
import detector as yolo

_MODEL = "YOLOE tiled · OWLv2 crop check"
_LIMIT = 2


def status():
    """Require both installed models. No downloads or external calls."""
    info = corroborate.status()
    return {**info, "model": _MODEL, "threshold": yolo.THRESHOLD,
            "source": info["check_source"], "check_source": info["source"]}


def _agrees(image, box):
    x, y, side = corroborate._context(image.size, box)
    bounds = x, y, min(x + side, image.width), min(y + side, image.height)
    with image.crop(bounds) as crop:
        checks = detail._detail_pass(crop)
    for check in checks:
        left, top, right, bottom = check["box"]
        native = [left + x, top + y, right + x, bottom + y]
        if yolo._overlap(native, box) > corroborate._IOU:
            return True
    return False


def fallback(image: Image.Image, existing) -> list[dict]:
    """Return additions only. Pass all existing boxes, including rejections."""
    if existing:
        return []
    if image.width < 1 or image.height < 1:
        raise ValueError("Expected a non-empty image")
    if not status()["ready"]:
        raise RuntimeError("Rediscovery requires both OWLv2 and YOLOE.")
    if image.mode != "RGB":
        image = image.convert("RGB")
    # detector.detect ranks and deduplicates across the overview and <=16 tiles.
    proposals = yolo.detect(image)
    return [{**hit, "model": _MODEL} for hit in proposals[:_LIMIT]
            if _agrees(image, hit["box"])]


def detect(image: Image.Image) -> list[dict]:
    """Standalone detail scan with rediscovery only on empty photos."""
    existing = detail.detect(image)
    return existing or fallback(image, existing)
