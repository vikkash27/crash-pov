"""Synthetic offline tests for optional tiled rediscovery."""
import unittest
from unittest.mock import patch

from PIL import Image

import rediscover as r


def _hit(box, score=.6):
    return {"box": box, "score": score, "model": "YOLOE",
            "label": "Security camera candidate"}


class RediscoveryTests(unittest.TestCase):
    def setUp(self):
        self.image = Image.new("L", (1000, 700))
        self.hit = _hit([400, 300, 420, 320])
        self.ready = self.enterContext(patch.object(r, "status", return_value={"ready": True}))
        self.discover = self.enterContext(patch.object(r.yolo, "detect", return_value=[self.hit]))
        self.check = self.enterContext(patch.object(r.detail, "_detail_pass", return_value=[]))

    def test_existing_skips_all_work(self):
        for state in ("pending", "rejected", "manual"):
            self.assertEqual(r.fallback(self.image, [{"status": state}]), [])
        with patch.object(r.detail, "detect", return_value=[self.hit]):
            self.assertEqual(r.detect(self.image), [self.hit])
        self.ready.assert_not_called()
        self.discover.assert_not_called()
        self.check.assert_not_called()

    def test_missing_model_and_invalid_image(self):
        self.ready.return_value = {"ready": False}
        with self.assertRaises(RuntimeError):
            r.fallback(self.image, [])
        with self.assertRaises(ValueError):
            r.fallback(Image.new("RGB", (0, 2)), [])
        self.discover.assert_not_called()

    def test_empty_yolo_skips_owl(self):
        self.discover.return_value = []
        self.assertEqual(r.fallback(self.image, []), [])
        self.check.assert_not_called()

    def test_native_coordinates_and_score_unchanged(self):
        self.check.return_value = [_hit([70, 70, 90, 90], .9)]
        with patch.object(r.detail, "detect", return_value=[]):
            self.assertEqual(r.detect(self.image), [{**self.hit, "model": r._MODEL}])
        self.assertEqual(self.discover.call_args.args[0].mode, "RGB")
        self.assertEqual(self.hit["model"], "YOLOE")

    def test_nearby_object_and_no_match_are_insufficient(self):
        self.discover.return_value = [self.hit, _hit([0, 0, 12, 12]), _hit([50, 60, 75, 85])]
        self.check.side_effect = [[_hit([88, 70, 108, 90])], []]
        self.assertEqual(r.fallback(self.image, []), [])
        self.assertEqual(self.check.call_count, 2)

    def test_right_edge_on_short_image(self):
        hit = _hit([980, 30, 1000, 50])
        self.discover.return_value = [hit]
        self.check.return_value = [_hit([140, 30, 160, 50])]
        result = r.fallback(Image.new("RGB", (1000, 80)), [])
        self.assertEqual(result[0]["box"], hit["box"])
        self.assertEqual(self.check.call_args.args[0].size, (160, 80))


if __name__ == "__main__":
    unittest.main()
