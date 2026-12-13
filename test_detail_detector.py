"""Offline tests. Set RUN_DETAIL_CALIBRATION=1 to exercise the real CPU model."""
import json
import os
from pathlib import Path
from time import monotonic
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import detail_detector as d


def _hit(box, score=.58):
    return dict(box=box, score=score, model="OWLv2", label="Security camera")


def _iou(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    total = sum((r - l) * (bottom - top) for l, top, r, bottom in (a, b))
    return w * h / (total - w * h)


class DetailTests(unittest.TestCase):
    def test_whole_frame_only_when_already_small(self):
        with patch.object(d.owl, "detect", return_value=[]) as full, \
                patch.object(d, "_detail_pass") as zoom:
            image = Image.new("L", (960, 480))
            self.assertEqual(d.detect(image), [])
            full.assert_called_once_with(image)
            zoom.assert_not_called()

    def test_two_bounded_overlapping_windows(self):
        for size in [(961, 700), (710, 1400), (3000, 3000), (9000, 1700), (2, 2000)]:
            first, last = d._windows(size)
            axis = int(size[1] > size[0])
            self.assertEqual(first[axis], 0)
            self.assertEqual(last[axis + 2], size[axis])
            self.assertLess(last[axis], first[axis + 2])
            for l, t, r, b in (first, last):
                self.assertTrue(0 <= l < r <= size[0] and 0 <= t < b <= size[1])

    def test_offsets_and_internal_tile_edges(self):
        view = (900, 100, 2000, 1200)
        size = (2000, 1500)
        self.assertEqual(d._map_box([1060, 420, 1100, 467], view, size),
                         [1960, 520, 2000, 567])
        for box in ([0, 4, 50, 32], [11, 1, 31, 42], [21, 1020, 88, 1099],
                    [80, 50, 88, 65], [100, 100, 410, 400]):
            self.assertIsNone(d._map_box(box, view, size))

    def test_original_wins_and_only_best_new_hit_kept(self):
        size = (2000, 1200)
        full = _hit([200, 120, 320, 210])
        left, right = d._windows(size)

        def local(box, window, score):
            return _hit([v - window[i % 2] for i, v in enumerate(box)], score)

        target = [975, 240, 1020, 270]
        passes = [[local(full["box"], left, .95), local(target, left, .61)],
                  [local(target, right, .75)]]
        with patch.object(d.owl, "detect", return_value=[full]), \
                patch.object(d, "_detail_pass", side_effect=passes):
            out = d.detect(Image.new("RGB", size))
        self.assertEqual(out[0], full)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[1]["box"], target)
        self.assertEqual(out[1]["score"], .75)
        self.assertTrue(out[1]["model"].endswith("detail"))
        json.dumps(out, allow_nan=False)

    def test_mounts_and_adjacent_housings(self):
        self.assertTrue(d._duplicate([83, 183, 99, 201], [100, 100, 200, 200]))
        self.assertFalse(d._duplicate([205, 100, 310, 190], [100, 100, 200, 200]))

    def test_floodlight_competition_and_prompt_agreement(self):
        n = len(d.owl._QUERIES) + len(d.owl._DISTRACTORS) + len(d._EXTRA)
        scores = np.full((1, 4, n), .01, dtype=np.float32)
        scores[0, :, :2] = [.60, .52]
        scores[0, 1, 1] = .2  # A single positive prompt.
        floodlight = n - len(d._EXTRA) + list(d._EXTRA).index("a floodlight")
        scores[0, 2, floodlight] = .57  # Camera score wins by too little.
        scores[0, 3, floodlight] = .74
        boxes = np.array([[[x, .25, .1, .1] for x in [.25, .45, .65, .85]]])
        with patch.object(d.owl, "_session") as session:
            session.return_value.run.return_value = [np.log(scores / (1 - scores)), boxes]
            out = d._detail_pass(Image.new("RGB", (1000, 800)))
        self.assertEqual([h["box"] for h in out], [[200, 200, 300, 300]])

    def test_unavailable_and_failed_pass_are_explicit(self):
        state = dict(model="OWLv2", ready=False, error="missing")
        with patch.object(d.owl, "status", return_value=state):
            self.assertFalse(d.status()["ready"])
            self.assertEqual(d.status()["error"], "missing")
        with patch.object(d.owl, "detect", return_value=[]), \
                patch.object(d, "_detail_pass", side_effect=RuntimeError("failed")):
            with self.assertRaisesRegex(RuntimeError, "failed"):
                d.detect(Image.new("RGB", (1024, 600)))


@unittest.skipUnless(os.getenv("RUN_DETAIL_CALIBRATION") == "1", "Opt-in calibration")
class Calibration(unittest.TestCase):
    samples = Path(__file__).parent / "samples"

    def test_originals(self):
        self.assertTrue(d.status()["ready"])
        for row in json.loads((self.samples / "manifest.json").read_text()):
            with self.subTest(photo=row["file"]), Image.open(self.samples / row["file"]) as image:
                started = monotonic()
                out = d.detect(image)
                print(row["file"], round(monotonic() - started, 2), "seconds", out)
                self.assertEqual(len(out), len(row["boxes"]))
                remaining = [h["box"] for h in out]
                for truth in row["boxes"]:
                    match = max(remaining, key=lambda box: _iou(box, truth))
                    self.assertGreaterEqual(_iou(match, truth), .5)
                    remaining.remove(match)

    def test_doubled_width(self):
        # Synthetic scale stress only. Reuse the same photo on opposite sides.
        # Never save these inputs or pass them on as photographic evidence.
        with Image.open(self.samples / "fl-gift-shop.jpg") as shop, \
                Image.open(self.samples / "fl-cafe.jpg") as cafe:
            w, h = shop.size
            for offset in (0, w):
                with self.subTest(offset=offset), Image.new("RGB", (2 * w, h)) as pair:
                    pair.paste(shop, (offset, 0))
                    pair.paste(cafe, (w - offset, 0))
                    out = d.detect(pair)
                    print("Doubled width", offset, out)
                    truth = [offset + 1331, 1267, offset + 1366, 1295]
                    extra = [h for h in out if h["model"].endswith("detail")]
                    self.assertEqual(sum(_iou(h["box"], truth) >= .5 for h in out), 1)
                    self.assertTrue(all(_iou(h["box"], truth) >= .5 for h in extra))


if __name__ == "__main__":
    unittest.main()
