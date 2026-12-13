"""Opt-in OWLv2 detail search. Same setup and pixel coordinates as owl_detector.

One whole frame plus at most two overlapping views. Only extra proposals get
the stricter checks. Crops are for inference only. Review against the original.
"""
import numpy as np
from PIL import Image

import owl_detector as owl

# Additional CLIP token IDs from the same pinned vocab.json and merges.txt
# as owl_detector. Useful at larger scales where lamps can look like cameras.
_EXTRA = {
    "a traffic light": (320, 3399, 1395),
    "a floodlight": (320, 23793, 1395),
    "a street sign": (320, 2012, 2292),
    "a satellite dish": (320, 10316, 4531),
    "a mailbox": (320, 31482),
    "a recessed ceiling light": (320, 1890, 1804, 12374, 1395),
    "a wall vent": (320, 2569, 5687),
    "a utility meter": (320, 14941, 10104),
    "a porch lantern": (320, 17154, 17185),
    "a motion sensor": (320, 7860, 15330),
    "a fire alarm": (320, 1769, 11321),
    "a downspout": (320, 1833, 48993),
    "a car side mirror": (320, 1615, 1145, 7220),
}
_SUFFIX = " · detail"


def status():
    info = owl.status()
    return {**info, "model": info["model"] + _SUFFIX}


def _windows(size):
    """Zoom roughly 1.85x with 8% frame overlap, avoiding mostly pavement and sky."""
    width, height = size
    long_side = max(size)
    if long_side <= owl._SIDE:
        return
    side = round(.54 * long_side)
    if width >= height:
        top = max(0, min(height - side, round(.42 * height - side / 2)))
        for left in (0, width - side):
            yield left, top, left + side, min(height, top + side)
    else:
        left = max(0, (width - side) // 2)
        for top in (0, height - side):
            yield left, top, min(width, left + side), top + side


def _detail_pass(crop):
    # Share the installed graph, geometry and memory lock with full-frame scans.
    prompts = {**owl._QUERIES, **owl._DISTRACTORS, **_EXTRA}
    ids = np.zeros((len(prompts), 16), dtype=np.int64)
    for i, words in enumerate(prompts.values()):
        ids[i, :len(words) + 2] = (49406, *words, 49407)
    with owl._INIT_LOCK:
        session = owl._session()
    with owl._INFERENCE_LOCK:
        logits, boxes = session.run(
            ["logits", "pred_boxes"],
            {"input_ids": ids, "attention_mask": (ids != 0).astype(np.int64),
             "pixel_values": owl._pixels(crop)},
        )
    scores = 1 / (1 + np.exp(-np.clip(logits[0], -50, 50)))
    cameras, others = np.split(scores, [len(owl._QUERIES)], axis=1)
    # A single high prompt, or a plausible competing explanation, is weak evidence.
    keep = ((cameras >= .30).sum(axis=1) >= 2) & (cameras.max(axis=1) >= others.max(axis=1) + .06)
    return owl._proposals(logits[0, keep], boxes[0, keep], crop.size)


def _map_box(box, window, size):
    """Drop fragments at internal tile seams, but allow real image boundaries."""
    left, top, right, bottom = window
    x1, y1, x2, y2 = box
    if ((left and x1 <= 2) or (top and y1 <= 2) or
            (right < size[0] and x2 >= right - left - 2) or
            (bottom < size[1] and y2 >= bottom - top - 2)):
        return None
    # Limit supplemental proposals to small housings with some actual source detail.
    if min(x2 - x1, y2 - y1) < 10 or max(x2 - x1, y2 - y1) > .14 * max(size):
        return None
    return [x1 + left, y1 + top, x2 + left, y2 + top]


def _duplicate(box, prior):
    if owl._overlap(box, prior):
        return True
    # A lens or mounting bracket can be a small, disjoint hit next to a
    # larger housing. Do not merge similarly sized adjacent housings.
    x1, y1, x2, y2 = prior
    w, h = x2 - x1, y2 - y1
    l, t, r, b = box
    return ((r - l) * (b - t) < .25 * w * h and
            x1 - .25 * w <= (l + r) / 2 <= x2 + .25 * w and
            y1 - .25 * h <= (t + b) / 2 <= y2 + .25 * h)


def detect(image: Image.Image) -> list[dict]:
    """Retain every full-frame proposal, then add non-overlapping detail hits."""
    hits = owl.detect(image)
    extra = []
    for window in _windows(image.size):
        with image.crop(window) as crop:
            for item in _detail_pass(crop):
                box = _map_box(item["box"], window, image.size)
                if box:
                    extra.append({**item, "box": box, "model": item["model"] + _SUFFIX})
    for item in sorted(extra, key=lambda hit: hit["score"], reverse=True):
        if not any(_duplicate(item["box"], prior["box"]) for prior in hits):
            hits.append(item)
    return hits
