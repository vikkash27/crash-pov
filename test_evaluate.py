"""Offline metric contracts on temporary synthetic images and labels only."""

import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image

import evaluate as ev


def hit(box, score=.8):
    return {"box": box, "score": score}


class MatchingTests(unittest.TestCase):
    def test_half_open_iou_including_touching_edges(self):
        truth = [2, 3, 12, 13]
        self.assertEqual(ev.overlap(truth, truth), 1)
        self.assertEqual(ev.overlap(truth, [12, 3, 22, 13]), 0)
        self.assertEqual(ev.overlap(truth, [2, 3, 7, 13]), .5)
        self.assertEqual(ev.overlap(truth, [0, 0, 0, 0]), 0)
        self.assertEqual(ev.overlap([0, 0, 0, 0], [0, 0, 0, 0]), 0)

    def test_exact_half_counts_but_rounding_cannot_create_a_match(self):
        truth = [[0, 0, 3000, 30]]
        self.assertEqual(ev.match([hit([0, 0, 1500, 30])], truth), [.5])
        self.assertEqual(ev.match([hit([0, 0, 1499, 30])], truth), [])

    def test_small_fixture_localisation_tolerance(self):
        # An 8-pixel object shifted by 2 px still matches. At 3 px IoU falls below 0.5.
        truth = [[10, 10, 18, 18]]
        self.assertEqual(ev.match([hit([12, 10, 20, 18])], truth), [.6])
        self.assertEqual(ev.match([hit([13, 10, 21, 18])], truth), [])

    def test_highest_score_gets_first_match_only(self):
        truth = [[10, 10, 30, 30]]
        proposals = [hit(truth[0], .55), hit([10, 10, 20, 30], .95)]
        self.assertEqual(ev.match(proposals, truth), [.5])
        self.assertEqual(ev.match(proposals, []), [])
        self.assertEqual(ev.match([], truth), [])
        self.assertEqual(proposals[0]["score"], .55)

    def test_one_proposal_cannot_claim_two_housings(self):
        truth = [[0, 0, 10, 10], [10, 0, 20, 10]]
        self.assertEqual(ev.match([hit([0, 0, 20, 10])], truth), [.5])
        self.assertEqual(ev.match([hit(box) for box in truth], truth), [1., 1.])


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.photos = self.root / "samples"
        self.photos.mkdir()
        self.labels = self.photos / "manifest.json"
        self.sums = self.photos / "SHA256SUMS"
        self.rows = [
            {"file": "first.jpg", "boxes": [[1, 1, 10, 10], [12, 5, 21, 14]]},
            {"file": "second.jpg", "boxes": []},
            {"file": "third.jpg", "boxes": []},
        ]
        for i, row in enumerate(self.rows):
            exif = Image.Exif()
            exif[274] = 6  # 90 degrees clockwise
            exif[270] = "synthetic annotation"
            Image.new("L", (64, 32), i * 100).save(
                self.photos / row["file"], exif=exif, comment=b"synthetic annotation")
        self.write_manifest()
        self.detector = Mock()
        self.detector.status.return_value = {"ready": True, "model": "offline"}
        self.detector.detect.side_effect = [
            [hit([1, 1, 10, 10]), hit([1, 1, 10, 10])],
            [hit([2, 2, 14, 14]), hit([16, 16, 29, 29])],
            [],
        ]

    def write_manifest(self):
        self.labels.write_text(json.dumps(self.rows))
        entries = [self.photos / row["file"] for row in self.rows] + [self.labels]
        self.sums.write_text("".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()} *{path.name}\n" for path in entries
        ))

    def evaluate(self):
        def read_labels(data):
            # Labels must be parsed after inference on every test image.
            self.assertEqual(self.detector.detect.call_count, 3)
            return json.loads(data)

        importer = Mock(return_value=self.detector)
        with patch.object(ev, "__file__", str(self.root / "evaluate.py")), \
                patch.object(ev, "importlib", SimpleNamespace(import_module=importer)), \
                patch.object(ev, "json", SimpleNamespace(loads=read_labels)), \
                redirect_stdout(io.StringIO()):
            result = ev.evaluate("samples", "owl")
        importer.assert_called_once_with("owl_detector")
        return result

    def test_counts_include_duplicate_predictions_and_negative_frames(self):
        result = self.evaluate()
        self.assertEqual(result["frames"], 3)
        self.assertEqual(result["true_positive"], 1)
        self.assertEqual(result["false_positive"], 3)
        self.assertEqual(result["missed"], 1)
        self.assertEqual(result["negative_frames"], 2)
        self.assertEqual(result["triggered_negatives"], 1)

    def test_labels_and_filenames_not_passed_to_detector(self):
        self.evaluate()
        self.assertEqual(self.detector.detect.call_count, 3)
        for call in self.detector.detect.call_args_list:
            self.assertEqual(call.kwargs, {})
            self.assertEqual(len(call.args), 1)
            image = call.args[0]
            self.assertIsInstance(image, Image.Image)
            self.assertEqual(image.size, (32, 64))
            self.assertEqual(image.mode, "RGB")
            self.assertFalse(getattr(image, "filename", None))
            self.assertEqual(image.info, {})
            self.assertNotIn(270, image.getexif())

    def test_corrupt_photo_never_enters_inference(self):
        (self.photos / "first.jpg").write_bytes(b"invalid")
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.evaluate()
        self.detector.detect.assert_not_called()

    def test_checksum_includes_manifest_if_listed(self):
        self.labels.write_text("[]")
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.evaluate()

    def test_mismatched_image_set_cannot_publish_counts(self):
        self.rows[0]["file"] = "unknown.jpg"
        self.labels.write_text(json.dumps(self.rows))
        self.sums.write_text("\n".join(self.sums.read_text().splitlines()[:-1]) + "\n")
        with self.assertRaisesRegex(ValueError, "Manifest mismatch"):
            self.evaluate()

    def test_duplicate_label_row_never_inflates_true_positives(self):
        self.labels.write_text(json.dumps([*self.rows, self.rows[0]]))
        hashes = self.sums.read_text().splitlines()
        hashes[-1] = f"{hashlib.sha256(self.labels.read_bytes()).hexdigest()} *manifest.json"
        self.sums.write_text("\n".join(hashes) + "\n")
        with self.assertRaisesRegex(ValueError, "Manifest mismatch"):
            self.evaluate()

    def test_duplicate_checksum_photo_never_runs_twice(self):
        hashes = self.sums.read_text().splitlines()
        self.sums.write_text("\n".join([hashes[0], *hashes]) + "\n")
        with self.assertRaisesRegex(ValueError, "Duplicate photo"):
            self.evaluate()
        self.assertEqual(self.detector.detect.call_count, 1)

    def test_unavailable_detector_is_not_an_empty_result(self):
        self.detector.status.return_value = {"ready": False, "model": "offline"}
        with self.assertRaises(SystemExit):
            self.evaluate()
        self.detector.detect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
