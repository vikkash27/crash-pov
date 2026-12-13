"""Run with python3 -m unittest test_detector. The live test needs local weights."""
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

import detector as d


class DetectorTest(unittest.TestCase):
    def test_tiles_cover_edges_with_bounded_cost(self):
        for w, h in [(1, 1), (640, 639), (1280, 721), (9696, 3388), (4671, 4671)]:
            overview, *tiles = d._tiles(w, h)
            self.assertEqual(overview, (0, 0, max(w, h)))
            self.assertLessEqual(len(tiles), 16)
            if max(w, h) <= d.EDGE:
                self.assertEqual(tiles, [])
                continue
            side = tiles[0][2]
            for axis, length in enumerate((w, h)):
                offsets = sorted({t[axis] for t in tiles})
                self.assertEqual(offsets[0], 0)
                self.assertGreaterEqual(offsets[-1] + side, length)
                self.assertTrue(all(b - a < side for a, b in zip(offsets, offsets[1:])))

    def test_nms_light_veto_and_ambiguous_doorbell(self):
        rows = [
            [10, 10, 26, 26, .7, 1], [11, 11, 25, 25, .6, 2],
            [40, 40, 74, 74, .75, 3], [40, 40, 74, 74, .8, len(d.CAMERAS)],
            [80, 80, 94, 94, .44, 5],
            [95, 95, 99, 99, .8, 1],
            [100, 100, 121, 121, .33, 0], [101, 101, 122, 122, .27, 2],
        ]
        out = d._select(rows)
        self.assertEqual([p["box"] for p in out], [rows[0][:4], rows[-2][:4]])
        json.dumps(out, allow_nan=False)

    def test_original_coordinates_and_padding(self):
        class Session:
            def run(self, _, feed):
                self.feed = feed
                return [np.array([[[30, 40, 95, 80, .8, 1],
                                   [40, 50, np.nan, 500, .91, 0],
                                   [80, 320, 90, 340, .99, 2]]], dtype=np.float32)]

        session = Session()
        with patch.object(d, "_load", return_value=(session, None)):
            rows = d._predict(Image.new("RGB", (2000, 900), "red"), 300, 400, 1280)
        self.assertEqual(session.feed["images"].shape, (1, 3, 640, 640))
        self.assertEqual(len(rows), 2)
        self.assertEqual(d._select(rows)[0]["box"], [360, 480, 490, 560])
        self.assertEqual(len(d._select(rows)), 1)

    def test_missing_or_invalid_model_never_counts_as_an_empty_search(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(d, "_runtime", None), \
                patch.object(d, "MODEL_DIR", Path(tmp)):
            self.assertFalse(d.status()["ready"])
            Path(tmp, "camera-prompts.npy").write_bytes(b"invalid")
            self.assertFalse(d.status()["ready"])
            with self.assertRaises(ValueError):
                d.detect(Image.new("RGB", (640, 640)))

    @unittest.skipUnless((d.MODEL_DIR / "yoloe-26s-seg-embin.onnx").exists(),
                         "Local weights unavailable")
    def test_parallel_real_model(self):
        self.assertTrue(d.status()["ready"])
        sample = Path(__file__).parent / "samples" / "nc-hotel.jpg"
        if not sample.exists():
            self.skipTest("Control image unavailable")
        with Image.open(sample) as img:
            small = img.resize((640, 427))
        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.map(d.detect, (small, small.copy()))
        self.assertEqual(first, second)
        self.assertTrue(any(d._overlap(item["box"], [71, 69, 159, 152]) > .5
                            for item in first), first)


if __name__ == "__main__":
    unittest.main()
