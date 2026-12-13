"""Offline advisory checks with synthetic photos and supplied detector rows."""

from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from engine import Case, Engine
import grounding
import report


BOX = [70, 100, 90, 120]
LAMP = len(grounding.detector.CAMERAS) + grounding.detector.DISTRACTORS.index("outdoor lamp")


class GroundingTests(TestCase):
    def setUp(self):
        http = self.enterContext(patch("requests.sessions.Session.request",
                                       side_effect=AssertionError("No external requests")))
        self.addCleanup(http.assert_not_called)
        external = self.enterContext(patch("visual_check.check"))
        self.addCleanup(external.assert_not_called)
        self.ready = self.enterContext(patch("detector.status", return_value={"ready": True}))
        self.predict = self.enterContext(patch("detector._predict", return_value=[]))
        self.ocr = self.enterContext(patch("frontage.match", return_value=[]))
        self.engine = Engine(model="manual", contacts=False)
        self.case = self.engine.active = Case(self.engine, "live", 0, 0)
        self.case.biz = [dict(name="Contact-only", address="Excluded address")]
        self.case.addr = [dict(address="123 Fixture St, Example, MA 02110", complete=True,
                               source="US DOT National Address Database")]

    def photo(self, count=1, **changes):
        n = len(self.case.frames)
        item = dict(image=Image.new("RGB", (400, 300), (30, 20*n, 75)), source="KartaView",
                    source_url=f"https://kartaview.org/details/1/{n}/track-info",
                    credit="Synthetic", license="CC BY-SA 4.0",
                    license_url="https://creativecommons.org/licenses/by-sa/4.0/")
        fid = self.case.add(dict(item, **changes))
        frame = self.case.frames[fid]
        frame["analysed"] = True
        frame["detections"] = [
            dict(id=f"hit-{n}-{i}", model="OWLv2 · second look", status="pending",
                 address="", proof="", box=BOX.copy(), score=.42) for i in range(count)
        ]
        return fid, frame["detections"]

    def test_overlapping_support_competing_fixture_and_misses_preserve_decisions(self):
        fid, marks = self.photo(5)
        marks[4]["score"] = .67
        prior = deepcopy(self.case.frames)
        self.predict.side_effect = [
            [[*BOX, .62, 0], [10, 10, 40, 40, .96, LAMP]],
            [[*BOX, .71, LAMP]],
            [[10, 10, 40, 40, .96, 0]],
            [[*BOX, .4, 0]],  # No corroborating prompt.
            [[*BOX, .36, LAMP]],  # Weak competing prompt against a strong proposal.
        ]
        self.assertEqual(grounding.run(self.case), 5)
        rows = [self.case._grounding[m["id"]] for m in marks]
        self.assertEqual([r["verdict"] for r in rows],
                         ["supported", "conflict", "unclear", "unclear", "unclear"])
        self.assertIn("outdoor lamp", rows[1]["reason"])
        self.assertIn("outdoor lamp", rows[4]["reason"])
        self.assertEqual(self.predict.call_args.args[1:], grounding.corroborate._context((400, 300), BOX))
        self.assertEqual(self.case.frames, prior)
        self.assertEqual(self.case.summary()["premises_reportable"], 0)
        self.assertNotIn("YOLOE", report.render(self.case.snapshot(), self.case.images))
        self.assertEqual(self.case._grounding_hints, {fid: []})
        self.ocr.assert_called_once()
        self.assertEqual(self.ocr.call_args.args[1], self.case.addr)

    def test_only_pending_licensed_unreviewed_owl_hits(self):
        for kwargs in (dict(source="Public upload"), dict(source="Google Street View"),
                       dict(source_url="https://maps.google.com/"), dict(credit="Google Maps"),
                       dict(license="All rights reserved"), dict(license_url=""), dict(credit="")):
            self.photo(**kwargs)
        fid, rows = self.photo(7)
        rows[0]["status"] = "confirmed"
        rows[1]["status"] = "rejected"
        rows[2]["model"] = "YOLOE"
        rows[3]["model"] = "Manual"
        rows[4]["box"] = [10, 10, 900, 100]
        rows[5]["score"] = float("nan")
        self.case.decide(dict(frame_id=fid, detection_id=rows[6]["id"], status="pending"))
        self.assertEqual(grounding.run(self.case), 0)
        self.ready.assert_not_called()
        self.predict.assert_not_called()
        self.ocr.assert_not_called()

    def test_cached_second_look_and_new_frame_hints_stay_separate(self):
        cached, _ = self.photo()
        fresh, _ = self.photo(2, source="Wikimedia Commons",
                              source_url="https://commons.wikimedia.org/?curid=1",
                              license="CC0", license_url="https://creativecommons.org/publicdomain/zero/1.0/")
        self.case._second_look_hints = {cached: []}
        self.ocr.return_value = [dict(address=self.case.addr[0]["address"], matched_number="123", box=BOX)]
        self.assertEqual(grounding.run(self.case), 3)
        self.assertEqual(grounding.run(self.case), 0)
        self.assertEqual(self.case._second_look_hints, {cached: []})
        self.assertEqual(self.case._grounding_hints, {fresh: self.ocr.return_value})
        self.ocr.assert_called_once()
        self.assertEqual(self.predict.call_count, 3)

    def test_no_start_for_inactive_sample_or_cancelled(self):
        self.photo()
        self.case.mode = "sample"
        self.assertEqual(grounding.run(self.case), 0)
        self.case.mode = "live"
        self.engine.active = None
        self.assertEqual(grounding.run(self.case), 0)
        self.engine.active = self.case
        self.case.cancel.set()
        self.assertEqual(grounding.run(self.case), 0)
        self.ready.assert_not_called()
        self.ocr.assert_not_called()

    def test_review_or_cancellation_during_inference_discards_new_results(self):
        fid, rows = self.photo(2)

        def revise(*args):
            if self.predict.call_count == 1:
                self.case.decide(dict(frame_id=fid, detection_id=rows[0]["id"], status="rejected"))
            else:
                self.case.cancel.set()
            return [[*BOX, .8, 0]]

        self.predict.side_effect = revise
        self.assertEqual(grounding.run(self.case), 0)
        self.assertEqual(self.case._grounding, {})
        self.assertEqual(rows[0]["status"], "rejected")
        self.ocr.assert_not_called()

    def test_per_case_cap_survives_repeated_calls(self):
        self.photo(18)
        self.photo(15)
        self.assertEqual(grounding.run(self.case), 30)
        self.assertEqual(grounding.run(self.case), 0)
        self.assertEqual(self.predict.call_count, 30)
        self.assertEqual(self.ocr.call_count, 2)

    def test_support_preserves_competing_fixture(self):
        _, rows = self.photo()
        self.predict.return_value = [[*BOX, .75, 0], [*BOX, .32, LAMP]]
        self.assertEqual(grounding.run(self.case), 1)
        result = self.case._grounding[rows[0]["id"]]
        self.assertEqual(result["verdict"], "supported")
        self.assertIn("outdoor lamp", result["reason"])

    def test_late_decision_blocks_ocr_and_discards_the_previous_suggestion(self):
        fid, rows = self.photo()

        def decide(*args):
            self.case.decide(dict(frame_id=fid, detection_id=rows[0]["id"], status="rejected"))
            return [dict(address=self.case.addr[0]["address"])]

        self.ocr.side_effect = decide
        self.assertEqual(grounding.run(self.case), 0)
        self.assertEqual(self.case._grounding, {})
        self.assertEqual(self.case._grounding_hints, {})
        self.assertEqual(rows[0]["status"], "rejected")

    def test_failures_never_expose_exceptions_or_stop_review(self):
        _, rows = self.photo(2)
        self.predict.side_effect = [RuntimeError("sensitive backend details"), [[*BOX, .83, 3]]]
        self.ocr.side_effect = OSError("sensitive OCR details")
        self.assertEqual(grounding.run(self.case), 2)
        self.assertEqual(self.case._grounding[rows[0]["id"]]["verdict"], "unclear")
        self.assertEqual(self.case._grounding[rows[1]["id"]]["verdict"], "supported")
        self.ready.return_value = {"ready": False, "error": "sensitive local path"}
        _, pending = self.photo()
        self.assertEqual(grounding.run(self.case), 1)
        self.assertEqual(self.case._grounding[pending[0]["id"]]["verdict"], "unclear")
        self.assertNotIn("sensitive", str(self.case._grounding))
        self.assertEqual(self.predict.call_count, 2)
