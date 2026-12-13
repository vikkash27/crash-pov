"""No credentials, external requests or real case material needed."""
from unittest import TestCase
from unittest.mock import patch
from PIL import Image
from engine import Case, Engine, box_pixels, coordinates, postal
import report


class CaseReview(TestCase):
    def setUp(self):
        self.app = Engine(model="manual", contacts=False)
        run = self.app.active = self.run_case = Case(self.app, "live", 40.0, -70.0)
        self.addr = "100 Main St, Boston, MA 02110"
        run.addr = [dict(address=self.addr, source="Local addresses",
                         source_url="https://example.org/public", complete=True)]
        self.frame = run.add(dict(image=Image.new("RGB", (100, 50)), source="Public upload",
                                  source_url="https://example.org/view",license="CC0",credit="Mock"))
        run.decide(dict(frame_id=self.frame, box=[10, 10, 30, 40]), mark=True)
        d = run.frames[self.frame]["detections"][0]
        self.info = dict(frame_id=self.frame,detection_id=d["id"],status="confirmed",
                         address=self.addr,proof="The sign and street number match.")

    def test_requires_address_and_proof(self):
        for field in ("address","proof"):
            with self.assertRaises(ValueError):
                self.run_case.decide(self.info | {field:""})
        self.run_case.mode = "sample"
        with self.assertRaises(ValueError):
            self.run_case.decide(self.info)

    def test_only_supported_coordinates_and_bounds(self):
        for invalid in [(None,12),(True,1),(-91,155),("nan",0),(45,181)]:
            with self.assertRaises(ValueError):
                coordinates(*invalid)
        for invalid in ([1,2,3,4],[100,90,200,200],[-10,0,4,50]):
            with self.assertRaises(ValueError):
                box_pixels(invalid,100,50)
        self.assertTrue(postal(self.addr))
        self.assertFalse(postal("123 Unknown St"))

    @patch('westkite.check')
    def test_never_send_free_text_or_duplicate(self, provider):
        run = self.run_case
        provider.return_value = {"status":"street_match","source_url":"https://app.westkite.com/properties/demo"}
        run.decide(self.info | {"address":"122 Main St, Boston, MA 02110"})
        provider.assert_not_called()
        run.decide(self.info)
        run.decide(self.info)
        provider.assert_called_once_with(self.addr)
        rendered = report.render(run.snapshot(),run.images)
        self.assertIn("West Kite street match", rendered)
        self.assertIn("Reviewer marked", rendered)
        run.decide(self.info | {"status":"rejected"})
        self.assertNotIn("street match",report.render(run.snapshot(),run.images))
        with self.assertRaises(ValueError):
            run.verify_property("Other addresses are not part of this case")

    def test_summary_counts_what_the_report_prints(self):
        run = self.run_case
        other = "122 Main St, Boston, MA 02110"
        hidden = run.add(dict(image=Image.new("RGB", (100, 50), "white"), source="Street View"))
        run.decide(dict(frame_id=hidden, box=[10, 10, 30, 40]), mark=True)
        run.decide(self.info | {"address": other})
        run.decide(dict(self.info, frame_id=hidden, detection_id=run.frames[hidden]["detections"][0]["id"],
                        address="124 Main St, Boston, MA 02110"))
        summary = run.summary()
        page = report.render(run.snapshot(), run.images)
        self.assertEqual((summary["premises_confirmed"], summary["manual_confirmed"]), (2, 2))
        self.assertEqual((summary["premises_reportable"], summary["findings_reportable"]), (1, 1))
        self.assertEqual((page.count("<article "), page.count("<section>")), (1, 1))
        self.assertEqual((summary["refined_additions"], summary["refined_confirmed"]), (0, 0))

    def test_refinement_keeps_the_proposal_origin(self):
        run = self.run_case
        frame = run.frames[self.frame]
        first = frame["detections"][0]
        mark = dict(frame_id=self.frame, box=[12, 12, 28, 38])
        run.decide(mark | {"refined_from": first["id"]}, mark=True)
        manual = frame["detections"][1]
        self.assertEqual((manual["model"], manual["refined_from"], manual["proposed_by"]), ("Manual", first["id"], ""))
        first["model"] = "Detector A"
        run.decide(mark | {"refined_from": first["id"]}, mark=True)
        refined = run.snapshot()["frames"][0]["detections"][2]
        self.assertEqual((refined["model"], refined["refined_from"], refined["proposed_by"]),
                         ("Manual", first["id"], "Detector A"))
        other = run.add(dict(image=Image.new("RGB", (100, 50), "white"), source="Public upload"))
        for bad, frame_id in (("unknown", self.frame), (refined["id"], self.frame), (first["id"], other)):
            with self.assertRaises(ValueError):
                run.decide(dict(mark, frame_id=frame_id, refined_from=bad), mark=True)
        self.assertEqual(len(frame["detections"]), 3)
        self.assertNotIn("refined_from", first)
        info = self.info | {"address": "122 Main St, Boston, MA 02110"}
        run.decide(info)
        run.decide(info | {"detection_id": refined["id"]})
        page = report.render(run.snapshot(), run.images)
        self.assertEqual(page.count("<section>"), 1)
        self.assertIn("Model suggestion · Detector A · Reviewer refined and confirmed", page)
        summary = run.summary()
        self.assertEqual({k: summary[k] for k in ("proposals_confirmed", "manual_additions", "manual_confirmed",
                                                  "refined_additions", "refined_confirmed", "premises_confirmed",
                                                  "premises_reportable", "findings_reportable")},
                         dict(proposals_confirmed=1, manual_additions=2, manual_confirmed=1, refined_additions=2,
                              refined_confirmed=1, premises_confirmed=1, premises_reportable=1, findings_reportable=1))

    def test_stale_run(self):
        with self.assertRaises(ValueError):
            self.app.current("another-case")
        self.run_case.cancel.set()
        with self.assertRaises(ValueError):
            self.run_case.verify_property(self.addr)

    def test_only_publish_with_complete_comparison(self):
        run = self.run_case
        def during_lookup(address):
            self.assertEqual(run.snapshot()["counts"]["confirmed"], 0)
            return {"status":"no_exact_match"}
        with patch("westkite.check", side_effect=during_lookup):
            run.decide(self.info)
        self.assertIn("No exact West Kite match", report.render(run.snapshot(),run.images))

    def test_rejection_during_lookup_takes_precedence(self):
        run = self.run_case
        def reject(address):
            run.decide(self.info | {"status":"rejected"})
            return {"status":"no_exact_match"}
        with patch("westkite.check",side_effect=reject), self.assertRaises(ValueError):
            run.decide(self.info)
        self.assertEqual(run.snapshot()["counts"]["rejected"],1)
