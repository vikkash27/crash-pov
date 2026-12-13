"""Synthetic, offline tests for reviewer-requested rescans."""

import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from unittest.mock import patch

from PIL import Image

import second_look as scan
from engine import Case, Engine


def hit(box, score=.62345):
    return {"box": box, "score": score, "model": "OWLv2", "label": "Security camera"}


class SecondLookTests(unittest.TestCase):
    def setUp(self):
        engine = Engine(model="manual", contacts=False)
        case = self.case = engine.active = Case(engine, "live", 0, 0)
        case.elapsed = 4.2
        case.addr = [{"address": "123 Example Rd, Example, MA 01111"}]
        self.key = case.add({"image": Image.new("RGB", (640, 400)), "source": "KartaView",
                             "credit": "Mock", "license": "CC BY-SA 4.0",
                             "license_url": "https://creativecommons.org/licenses/by-sa/4.0/"})
        self.frame = case.frames[self.key]
        self.frame["analysed"] = True
        self.hints = [{"address": case.addr[0]["address"], "matched_number": "123",
                       "box": [120, 90, 180, 110]}]
        self.ready = self.enterContext(patch("detail_detector.status", return_value={"ready": True}))
        self.detect = self.enterContext(patch("detail_detector.detect", return_value=[]))
        self.match = self.enterContext(patch("frontage.match", return_value=self.hints))

    def check(self):
        return scan.run(self.case, self.key)

    def enable_rediscovery(self):
        engine = self.case.engine
        engine.model = "owl"
        engine.detector = scan.detail_detector.owl
        engine.info["ready"] = True
        self.available = self.enterContext(patch("rediscover.status", return_value={"ready": True}))
        candidate = {**hit([200, 100, 230, 140]), "model": "YOLOE tiled · OWLv2 crop check"}
        self.fallback = self.enterContext(patch("rediscover.fallback", return_value=[candidate]))

    def test_empty_frame_fallback_is_pending_and_cached(self):
        self.enable_rediscovery()
        self.assertEqual(self.check()["added"], 1)
        result, = self.frame["detections"]
        self.assertEqual(result["model"], "YOLOE tiled · OWLv2 crop check · second look")
        self.assertEqual((result["status"], result["proof"], result["address"]), ("pending", "", ""))
        self.assertTrue(self.check()["already_checked"])
        self.fallback.assert_called_once_with(self.detect.call_args.args[0], [])
        self.match.assert_called_once()

    def test_existing_owl_detail_result_skips_rediscovery(self):
        self.enable_rediscovery()
        self.detect.return_value = [hit([200, 10, 240, 60])]
        self.assertEqual(self.check()["added"], 1)
        self.available.assert_not_called()
        self.fallback.assert_not_called()

    def test_existing_manual_or_rejected_boxes_each_block_rediscovery(self):
        self.enable_rediscovery()
        for model, status in [("Manual", "pending"), ("OWLv2", "rejected"), ("OWLv2", "confirmed")]:
            with self.subTest(model=model, status=status):
                self.frame["detections"][:] = [{**hit([5, 10, 25, 30]), "model": model,
                                                "status": status, "proof": "Unchanged"}]
                before = deepcopy(self.frame["detections"])
                self.assertEqual(self.check()["added"], 0)
                self.assertEqual(self.frame["detections"], before)
                self.case._second_look_hints.clear()
        self.available.assert_not_called()
        self.fallback.assert_not_called()

    def test_fallback_requires_real_owl_engine(self):
        self.enable_rediscovery()
        self.case.engine.detector = object()
        self.assertEqual(self.check()["added"], 0)
        self.available.assert_not_called()
        self.fallback.assert_not_called()

    def test_optional_missing_or_failed_preserves_hints(self):
        self.enable_rediscovery()
        self.available.return_value = {"ready": False}
        self.assertEqual(self.check()["hints"], self.hints)
        self.fallback.assert_not_called()
        self.case._second_look_hints.clear()
        self.available.return_value = {"ready": True}
        self.fallback.side_effect = RuntimeError("private error")
        with self.assertLogs("sightline") as logs:
            self.assertEqual(self.check()["hints"], self.hints)
        self.assertNotIn("private error", str(logs.output))
        self.assertEqual(self.frame["detections"], [])

    def test_manual_mark_during_fallback_discards_even_unrelated_results(self):
        self.enable_rediscovery()

        def mark(image, existing):
            self.assertTrue(self.case.engine.detect_lock.locked())
            self.case.decide({"frame_id": self.key, "box": [10, 10, 40, 40]}, mark=True)
            return [hit([200, 100, 230, 140])]

        self.fallback.side_effect = mark
        self.assertEqual(self.check()["added"], 0)
        self.assertEqual([row["model"] for row in self.frame["detections"]], ["Manual"])

    def test_cancel_during_fallback_prevents_ocr_and_commit(self):
        self.enable_rediscovery()

        def cancel(image, existing):
            self.case.cancel.set()
            return [hit([10, 20, 30, 40])]

        self.fallback.side_effect = cancel
        with self.assertRaises(ValueError):
            self.check()
        self.match.assert_not_called()
        self.assertEqual(self.frame["detections"], [])

    def test_pending_proposals_preserve_decisions_and_elapsed(self):
        for i, status in enumerate(["confirmed", "rejected", "pending"]):
            self.case.decide({"frame_id": self.key, "box": [100*i, 0, 100*i+40, 40]}, mark=True)
            self.frame["detections"][-1].update(status=status, address="Unchanged", proof="Original")
        before = deepcopy(self.frame["detections"])
        self.detect.return_value = [
            hit([2, 2, 40, 39]), hit([102, 2, 141, 42]), hit([202, 2, 239, 40]),
            hit([605, 345, 650, 410], .45), hit([603, 344, 652, 408], .84),
        ]
        self.assertEqual(self.check(), {"added": 1, "already_checked": False, "hints": self.hints})
        self.assertEqual(self.frame["detections"][:3], before)
        result = self.frame["detections"][-1]
        self.assertEqual(result["box"], [603, 344, 640, 400])
        self.assertEqual(result["score"], .84)
        self.assertEqual(result["model"], "OWLv2 · second look")
        self.assertEqual((result["status"], result["proof"], result["address"]), ("pending", "", ""))
        self.assertTrue(result["id"])
        self.assertEqual(self.case.elapsed, 4.2)
        self.assertEqual(self.match.call_args.args[1], self.case.addr)
        self.assertEqual(self.detect.call_args.args[0].size, (640, 400))

    def test_bad_boxes_and_scores_ignored(self):
        self.detect.return_value = [None, {}, hit([0, 0]), hit([20, 20, 10, 0]),
                                    hit([0, 0, float("inf"), 42]), hit([-20, 0, 2, 8]),
                                    hit([0, 0, 12, 12], float("nan")), hit([0, 0, 12, 12], 1.5),
                                    hit([40, 40, 52, 52], True), hit([-4, -5, 13, 19])]
        self.assertEqual(self.check()["added"], 1)
        self.assertEqual(self.frame["detections"][0]["box"], [0, 0, 13, 19])

    def test_cap_and_repeat_with_cached_hints(self):
        self.detect.return_value = [hit([i*10, 15, i*10+8, 25]) for i in range(63)]
        first = self.check()
        self.assertEqual(first["added"], 60)
        first["hints"].clear()
        again = self.check()
        self.assertTrue(again["already_checked"])
        self.assertEqual(again["added"], 0)
        self.assertEqual(again["hints"][0]["matched_number"], "123")
        self.detect.assert_called_once()
        self.match.assert_called_once()
        self.assertEqual(len(self.frame["detections"]), 60)

    def test_source_license_and_current_run(self):
        for field, value in [("source", "Public upload"), ("source", "Street View"),
                             ("license", "All rights reserved"), ("license_url", "")]:
            with patch.dict(self.frame, {field: value}), self.assertRaises(ValueError):
                self.check()
        for key in ("missing", None, []):
            with self.assertRaises(ValueError):
                scan.run(self.case, key)
        self.case.mode = "sample"
        with self.assertRaises(ValueError):
            self.check()
        self.case.mode = "live"
        self.case.cancel.set()
        with self.assertRaises(ValueError):
            self.check()
        self.detect.assert_not_called()

    def test_commons_and_optional_ocr_failure(self):
        self.frame.update(source="Wikimedia Commons", license="CC0",
                          license_url="https://creativecommons.org/publicdomain/zero/1.0/")
        self.match.side_effect = RuntimeError("private")
        self.detect.return_value = [hit([10, 10, 20, 20])]
        with self.assertLogs("sightline"):
            result = self.check()
        self.assertEqual(result, {"added": 1, "already_checked": False, "hints": []})

    def test_no_duplicate_scan_before_initial_pass(self):
        self.frame["analysed"] = False
        self.case.detector_running = True
        with self.assertRaises(ValueError):
            self.check()
        self.detect.assert_not_called()

    def test_missing_model_or_failed_scan_can_be_retried(self):
        self.ready.return_value = {"ready": False, "error": "private"}
        with self.assertLogs("sightline"), self.assertRaisesRegex(ValueError, "^Detail scan unavailable"):
            self.check()
        self.detect.assert_not_called()
        self.ready.return_value = {"ready": True}
        self.detect.side_effect = RuntimeError("private")
        with self.assertLogs("sightline"), self.assertRaises(ValueError) as err:
            self.check()
        self.assertNotIn("private", str(err.exception))
        self.detect.side_effect = None
        self.assertFalse(self.check()["already_checked"])
        self.assertTrue(self.check()["already_checked"])

    def test_cancel_during_inference_or_ocr_prevents_commit(self):
        def cancel(*args):
            self.case.cancel.set()
            return [hit([10, 10, 30, 30])]
        self.detect.side_effect = cancel
        with self.assertRaises(ValueError):
            self.check()
        self.match.assert_not_called()
        self.case.cancel.clear()
        self.detect.side_effect = None
        self.detect.return_value = [hit([10, 10, 30, 30])]
        self.match.side_effect = cancel
        with self.assertRaises(ValueError):
            self.check()
        self.assertEqual(self.frame["detections"], [])

    def test_concurrent_rescan_allows_snapshot_and_manual_review(self):
        entered, release = threading.Event(), threading.Event()

        def detect(_image):
            self.assertTrue(self.case.engine.detect_lock.locked())
            entered.set()
            self.assertTrue(release.wait(4))
            return [hit([5, 15, 33, 42]), hit([75, 75, 90, 93])]

        self.detect.side_effect = detect
        with ThreadPoolExecutor(max_workers=3) as pool:
            try:
                first = pool.submit(self.check)
                self.assertTrue(entered.wait(3))
                second = pool.submit(self.check)
                self.assertEqual(pool.submit(self.case.snapshot).result(2)["counts"]["pending"], 0)
                self.case.decide({"frame_id": self.key, "box": [5, 15, 33, 42]}, mark=True)
            finally:
                release.set()
            self.assertEqual(first.result(2)["added"], 1)
            self.assertTrue(second.result(2)["already_checked"])
        self.assertEqual(len(self.frame["detections"]), 2)
        self.detect.assert_called_once()
        self.match.assert_called_once()


if __name__ == "__main__":
    unittest.main()
