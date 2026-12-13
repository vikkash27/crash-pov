"""Optional local OWLv2 proposal check using YOLOE. No automatic approval.

Both installed models are required. See README.md (OWLv2, Apache-2.0) and
DETECTOR.md (YOLOE, AGPL-3.0) for downloads and licensing. Neither model trains
on case photos. This module neither installs weights nor sends images anywhere.

Keep an OWLv2 proposal when YOLOE is inconclusive. A competing fixture can
veto a proposal. Both models can make the same mistake. Scores remain OWLv2
ranking scores. Check original imagery and address attribution before use.
"""

from PIL import Image

import detector as yolo
import owl_detector as owl

_MODEL = "OWLv2 with YOLOE fixture check"
_STRONG = 0.50
_IOU = 0.35


def status():
    """Fail closed when either model is unavailable. Never change model silently."""
    primary, check = owl.status(), yolo.status()
    info = {
        "ready": primary["ready"] and check["ready"],
        "model": _MODEL,
        "device": "CPU",
        "license": "Apache-2.0 AND AGPL-3.0",
        "source": primary["source"],
        "check_source": check["source"],
        "threshold": primary["threshold"],
    }
    if not info["ready"]:
        info["error"] = " ".join(
            model.get("error", "Detector unavailable.")
            for model in (primary, check) if not model["ready"]
        )
    return info


def _context(size, box):
    # Aim for an 80 px object at 640 px input, retaining surroundings and
    # limiting enlargement to 4x. Shift the crop inside the image near edges.
    width, height = size
    x1, y1, x2, y2 = box
    side = min(max(size), max(160, 8 * max(x2 - x1, y2 - y1)))
    x = max(0, min(width - side, (x1 + x2 - side) // 2))
    y = max(0, min(height - side, (y1 + y2 - side) // 2))
    return x, y, side


def _keep(proposal, rows):
    # _predict returns original-pixel coordinates and prompt indices. Compare
    # only the relevant object. A nearby lamp should not veto a real camera.
    nearby = [r for r in rows if yolo._overlap(r, proposal["box"]) > _IOU]
    split = len(yolo.CAMERAS)
    camera = max((r[4] for r in nearby if r[5] < split), default=0)
    fixture = max((r[4] for r in nearby if r[5] >= split), default=0)
    if proposal["score"] < _STRONG:
        # Require evidence for an alternative class before discarding a weak
        # OWLv2 detection. A miss by YOLOE alone is insufficient for rejection.
        return fixture < 0.20 or bool(yolo._select(nearby))
    return not (fixture >= _STRONG and fixture > camera)


def _check(image, proposals):
    if not proposals:
        return []
    if image.mode != "RGB":
        image = image.convert("RGB")
    retained = []
    with yolo._slots:
        for proposal in proposals:
            rows = yolo._predict(image, *_context(image.size, proposal["box"]))
            if _keep(proposal, rows):
                retained.append({**proposal, "model": _MODEL})
    return retained


def detect(image: Image.Image) -> list[dict]:
    """Return filtered OWLv2 review proposals in the supplied image's pixels."""
    if image.width < 1 or image.height < 1:
        raise ValueError("Expected a non-empty image")
    info = status()
    if not info["ready"]:
        raise RuntimeError(info["error"])
    return _check(image, owl.detect(image))
