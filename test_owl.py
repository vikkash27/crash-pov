"""Offline OWLv2 and run-isolation contracts. No weights, credentials or downloads."""

import hashlib
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

import owl_detector as owl


def logits(count):
    # Two positive camera prompts, all distractors rejected.
    values = np.full((count, len(owl._QUERIES) + len(owl._DISTRACTORS)), -5.0)
    values[:, :2] = [1.5, 0.5]
    return values


class ProposalTests(unittest.TestCase):
    def test_nonfinite_outputs_discard_only_affected_rows(self):
        boxes = np.array([[x, .2, .08, .08] for x in (.1, .3, .5, .7, .9)])
        scores = logits(len(boxes))
        boxes[0, 2] = np.inf
        boxes[1, 3] = np.inf
        scores[2, 0] = np.inf
        scores[3, -1] = -np.inf
        out = owl._proposals(scores, boxes, (1000, 600))
        self.assertEqual([p["box"] for p in out], [[860, 160, 940, 240]])
        json.dumps(out, allow_nan=False)

    def test_overlapping_boxes_keep_best_not_first(self):
        boxes = np.array([[.2, .2, .1, .1], [.2, .2, .04, .04], [.2, .2, .1, .1],
                          [.30, .2, .1, .1]])
        scores = logits(len(boxes))
        scores[2, 0] = 3
        hits = owl._proposals(scores, boxes, (1000, 600))
        self.assertEqual([p["box"] for p in hits], [[150, 150, 250, 250], [250, 150, 350, 250]])
        self.assertGreater(hits[0]["score"], hits[1]["score"])
        json.dumps(hits, allow_nan=False)

    def test_suppression_strict_overlap_boundaries(self):
        # At exactly 40% containment the IoU is 25%, so neither test should fire.
        self.assertFalse(owl._overlap([0, 0, 10, 10], [6, 0, 16, 10]))
        self.assertTrue(owl._overlap([0, 0, 10, 10], [5, 0, 15, 10]))
        self.assertTrue(owl._overlap([0, 0, 80, 80], [8, 12, 16, 20]))

    def test_prompt_agreement_and_distractor_ties(self):
        scores = logits(4)
        scores[0, 1] = -10
        scores[1, len(owl._QUERIES)] = scores[1, 0]
        scores[2, :2] = -1
        boxes = np.array([[x, .3, .1, .1] for x in (.1, .3, .5, .7)])
        out = owl._proposals(scores, boxes, (1000, 400))
        self.assertEqual([p["box"] for p in out], [[650, 250, 750, 350]])

    def test_threshold_applies_before_score_rounding(self):
        probabilities = np.array([[owl._THRESHOLD - 1e-6, .26],
                                  [owl._THRESHOLD + 1e-6, .26],
                                  [.65, .25 - 1e-6],
                                  [.65, .25 + 1e-6]])
        scores = logits(4)
        scores[:, :2] = np.log(probabilities / (1 - probabilities))
        boxes = np.array([[x, .3, .1, .1] for x in (.1, .3, .5, .7)])
        out = owl._proposals(scores, boxes, (1000, 400))
        self.assertEqual([p["box"] for p in out],
                         [[650, 250, 750, 350], [250, 250, 350, 350]])

    def test_square_coordinates_clip_edges_exclude_padded_centres(self):
        boxes = np.array([[.01, .01, .06, .08], [.99, .49, .08, .1],
                          [.10, .50, .08, .08], [.5, .75, .2, .1]])
        for portrait in (False, True):
            size = (500, 1000) if portrait else (1000, 500)
            order = [1, 0, 3, 2] if portrait else [0, 1, 2, 3]
            hits = owl._proposals(logits(4), boxes[:, order], size)
            expected = np.array([[0, 0, 40, 50], [950, 440, 1000, 500]])
            self.assertCountEqual([p["box"] for p in hits], expected[:, order].tolist())

    def test_minimal_fixture_and_invalid_coordinates(self):
        boxes = np.array([[.1, .1, .008, .008], [.2, .2, .006, .01],
                          [.3, .3, -.5, .02], [.4, .4, .08, 0],
                          [.5, .5, .05, .008], [np.nan, .6, .1, .1],
                          [.7, .7, .1, np.nan], [np.inf, .8, .08, .08],
                          [.9, .9, .03, .03]])
        scores = logits(len(boxes))
        scores[-1, 0] = np.nan
        out = owl._proposals(scores, boxes, (1000, 1000))
        self.assertEqual([p["box"] for p in out], [[96, 96, 104, 104]])

    def test_pixels_grayscale_and_padding(self):
        arr = owl._pixels(Image.new("L", (4, 2), 255))
        self.assertEqual(arr.shape, (1, 3, owl._SIDE, owl._SIDE))
        self.assertEqual(arr.dtype, np.float32)
        self.assertTrue(arr.flags.c_contiguous)
        mean = np.array([.48145466, .4578275, .40821073])
        std = np.array([.26862954, .26130258, .27577711])
        midpoint = owl._SIDE // 2
        np.testing.assert_allclose(arr[0, :, midpoint - 1, 0] * std + mean, 1, atol=1e-6)
        np.testing.assert_allclose(arr[0, :, midpoint, 0] * std + mean, .5, atol=1e-6)


class InstallationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "model.onnx"
        self.content = b"dummy model"
        files = patch.multiple(owl, _FILE=self.file, _SIZE=len(self.content),
                               _DIGEST=hashlib.sha256(self.content).hexdigest())
        files.start()
        self.addCleanup(files.stop)
        self.addCleanup(owl._verified.cache_clear)

    @patch("requests.get")
    @patch.object(owl, "_session")
    def test_missing_and_corrupt_weights_never_silently_install(self, session, get):
        for contents in (None, b"x" * len(self.content)):
            if contents:
                self.file.write_bytes(contents)
            state = owl.status()
            self.assertFalse(state["ready"])
            self.assertIn("--download", state["error"])
            with self.assertRaises(RuntimeError):
                owl.detect(Image.new("RGB", (32, 32)))
        get.assert_not_called()
        session.assert_not_called()

    @patch("requests.get")
    def test_download_failure_preserves_existing_file(self, get):
        self.file.write_bytes(b"old")
        response = get.return_value.__enter__.return_value
        for data in (b"tiny", self.content + b"x", b"x" * len(self.content)):
            response.iter_content.return_value = [data]
            with self.assertRaises(ValueError):
                owl.download()
            self.assertEqual(self.file.read_bytes(), b"old")
            self.assertEqual(list(self.file.parent.iterdir()), [self.file])

    @patch("requests.get")
    def test_checksum_success_reused_without_downloading_twice(self, get):
        get.return_value.__enter__.return_value.iter_content.return_value = [
            self.content[:5], self.content[5:]]
        owl.download()
        owl.download()
        get.assert_called_once()
        self.assertEqual(get.call_args.args[0], owl._URL)
        self.assertEqual(self.file.read_bytes(), self.content)
        self.assertTrue(owl._valid())

    def test_same_size_model_replacement_invalidates_cached_digest(self):
        self.file.write_bytes(self.content)
        self.assertTrue(owl._valid())
        replacement = self.file.with_suffix(".tmp")
        replacement.write_bytes(b"x" * len(self.content))
        replacement.replace(self.file)
        self.assertFalse(owl._valid())

    @patch.object(owl, "_session")
    def test_runtime_unavailable_explicit(self, session):
        self.file.write_bytes(self.content)
        session.side_effect = RuntimeError("private runtime details")
        state = owl.status()
        self.assertFalse(state["ready"])
        self.assertNotIn("private runtime details", state["error"])


class ConcurrencyTests(unittest.TestCase):
    def test_parallel_calls_keep_own_dimensions_and_serialize_inference(self):
        def infer(outputs, inputs):
            self.assertTrue(owl._INFERENCE_LOCK.locked())
            self.assertEqual(outputs, ["logits", "pred_boxes"])
            ids = inputs["input_ids"]
            np.testing.assert_array_equal(inputs["attention_mask"], ids != 0)
            self.assertTrue(np.all(ids[:, 0] == 49406))
            return logits(1)[None], np.array([[[.2, .2, .1, .1]]])

        model = Mock()
        model.run.side_effect = infer
        images = [Image.new("RGB", size) for size in ((200, 100), (100, 400))]
        with patch.object(owl, "_valid", return_value=True), \
                patch.object(owl, "_session", return_value=model), \
                ThreadPoolExecutor(max_workers=2) as pool:
            out = list(pool.map(owl.detect, images))
        self.assertEqual([hits[0]["box"] for hits in out], [[30, 30, 50, 50], [60, 60, 100, 100]])

    def test_replacement_run_discards_stale_queue_and_results(self):
        from engine import Case, Engine

        entered, release = threading.Event(), threading.Event()
        starts = []
        calls = []

        def detect(image):
            calls.append(image.width)
            if image.width == 100:
                entered.set()
                if not release.wait(timeout=5):
                    raise TimeoutError("Missing release of controlled worker")
            return [{"box": [1, 1, 16, 16], "score": .8}] if image.width == 100 else []

        model = Mock()
        model.status.return_value = {"ready": True, "model": "offline"}
        model.detect.side_effect = detect
        app = Engine(contacts=False, detector=model)
        with ThreadPoolExecutor(max_workers=2) as pool, patch.object(Case, "begin"), \
                patch.object(Case, "spawn", side_effect=lambda fn: starts.append(pool.submit(fn))):
            try:
                old = app.start("sample")
                old.add({"image": Image.new("RGB", (100, 50))})
                self.assertTrue(entered.wait(timeout=5))
                old.add({"image": Image.new("RGB", (150, 50))})
                new = app.start("sample")
                key = new.add({"image": Image.new("RGB", (200, 50))})
            finally:
                release.set()
            for future in starts:
                future.result(timeout=5)
        self.assertTrue(old.cancel.is_set())
        self.assertIs(app.current(), new)
        self.assertEqual(calls, [100, 200])
        self.assertTrue(new.frames[key]["analysed"])
        self.assertEqual(new.frames[key]["detections"], [])
        self.assertEqual(new.errors, 0)


if __name__ == "__main__":
    unittest.main()
