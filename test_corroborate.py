"""Offline tests. Run python3 test_corroborate.py --benchmark for development counts.

The optional benchmark only uses samples/. Resized versions repeat the same
objects, so report them separately from originals. These are diagnostic checks,
not independent field estimates. No model downloads or network requests.
"""

import hashlib
import json
import sys
import unittest
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from PIL import Image, ImageOps

import corroborate as c


class TestCheck(unittest.TestCase):
    def setUp(self):
        self.weak = {"box": [80, 90, 120, 110], "score": .40,
                     "label": "Security camera", "model": "owl"}
        self.strong = {**self.weak, "score": .65}
        self.fixture = len(c.yolo.CAMERAS)

    def test_nearby_fixture_only(self):
        lamp = [80, 90, 120, 110, .70, self.fixture + 1]
        other = [0, 0, 40, 20, .95, self.fixture + 1]
        for p in (self.weak, self.strong):
            self.assertFalse(c._keep(p, [lamp]))
            self.assertTrue(c._keep(p, [other]))
            self.assertTrue(c._keep(p, []))

    def test_traffic_signal_and_camera(self):
        signal = [80, 90, 120, 110, .41, self.fixture + c.yolo.DISTRACTORS.index("traffic light")]
        camera = [80, 90, 120, 110, .75, 0]
        self.assertFalse(c._keep(self.weak, [signal]))
        self.assertTrue(c._keep(self.strong, [signal]))
        self.assertTrue(c._keep(self.weak, [signal, camera]))
        self.assertTrue(c._keep(self.strong, [signal, camera]))

    def test_native_geometry_at_edges(self):
        for size, box in [
            ((1280, 720), [0, 0, 24, 20]),
            ((1280, 720), [1252, 689, 1280, 720]),
            ((200, 600), [14, 450, 62, 500]),
            ((64, 32), [8, 7, 23, 27]),
        ]:
            x, y, side = c._context(size, box)
            self.assertTrue(0 <= x <= box[0] < box[2] <= min(size[0], x + side))
            self.assertTrue(0 <= y <= box[1] < box[3] <= min(size[1], y + side))
            self.assertLessEqual(side, max(size))

    def test_missing_secondary_model_is_an_error(self):
        primary = {"ready": True, "source": "a", "threshold": .37}
        secondary = {"ready": False, "source": "b", "error": "Missing model"}
        with patch.object(c.owl, "status", return_value=primary), \
                patch.object(c.yolo, "status", return_value=secondary), \
                patch.object(c.owl, "detect") as detect:
            self.assertFalse(c.status()["ready"])
            with self.assertRaisesRegex(RuntimeError, "Missing model"):
                c.detect(Image.new("RGB", (20, 20)))
            detect.assert_not_called()

    def test_proposals_only_and_immutable(self):
        with patch.object(c, "status", return_value={"ready": True}), \
                patch.object(c.owl, "detect", side_effect=[[], [self.weak]]), \
                patch.object(c.yolo, "_predict", return_value=[]) as inspect:
            photo = Image.new("L", (640, 480))
            self.assertEqual(c.detect(photo), [])
            inspect.assert_not_called()
            self.assertEqual(c.detect(photo), [{**self.weak, "model": c._MODEL}])
            self.assertEqual(self.weak["model"], "owl")
            self.assertEqual(inspect.call_count, 1)
            self.assertEqual(inspect.call_args.args[0].mode, "RGB")


def benchmark():
    """Run a paired comparison sharing identical baseline proposals."""
    from evaluate import match

    info = c.status()
    if not info["ready"]:
        raise SystemExit(info["error"])
    samples = Path(__file__).parent / "samples"
    results = []
    for line in (samples / "SHA256SUMS").read_text().splitlines():
        expected, name = line.split(None, 1)
        path = samples / name.strip().lstrip("*")
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Invalid sample checksum")
        with Image.open(path) as im:
            src = ImageOps.exif_transpose(im).convert("RGB")
        for edge in (0, 640, 960, 1200, 1600, 1920):
            image = src.copy()
            if edge:
                image.thumbnail((edge, edge))
            t = perf_counter()
            proposals = c.owl.detect(image)
            t1 = perf_counter()
            filtered = c._check(image, proposals)
            t2 = perf_counter()
            results.append((path.name, edge, src.size, image.size, proposals, filtered,
                            t1 - t, t2 - t1))
    labels = {r["file"]: r["boxes"] for r in json.loads((samples / "manifest.json").read_text())}
    for group, edges in (("originals", [0]), ("resized", [640, 960, 1200, 1600, 1920])):
        frames = truth = length = retained = hits = found = 0
        base = extra = 0.
        for name, edge, src, size, raw, filtered, elapsed, additional in results:
            if edge not in edges:
                continue
            boxes = [[v * size[i % 2] / src[i % 2] for i, v in enumerate(b)] for b in labels[name]]
            frames += 1
            truth += len(boxes)
            length += len(raw)
            retained += len(filtered)
            hits += len(match(raw, boxes))
            found += len(match(filtered, boxes))
            base += elapsed
            extra += additional
        print(f"{group} ({frames} views, {truth} labels) at IoU >= 0.50")
        print(f"  OWLv2 matched {hits}/{length} proposals in {base:.2f}s")
        print(f"  Checked matched {found}/{retained} proposals, +{extra:.2f}s")


if __name__ == "__main__":
    if sys.argv[1:] == ["--benchmark"]:
        benchmark()
    else:
        unittest.main()
