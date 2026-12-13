"""Offline tests for automatic second looks. All photos are synthetic."""

import json
import os
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from unittest.mock import patch

from PIL import Image

import auto_review
import second_look
from engine import Case, Engine


class AutoReviewTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, SIGHTLINE_AUTO_REVIEW="1",
                                     SIGHTLINE_COUNTY_CHECK="1", SIGHTLINE_DRAFT_CHECK="1"))
        self.engine = Engine(model="manual", contacts=False)
        self.case = self.engine.active = Case(self.engine, "live", 0, 0)
        self.ready = self.enterContext(patch("detail_detector.status", return_value={"ready": True}))
        self.detect = self.enterContext(patch("detail_detector.detect", return_value=[]))
        self.enterContext(patch("frontage.match", return_value=[]))
        self.verify = self.enterContext(patch("westkite.check"))
        self.addCleanup(self.verify.assert_not_called)
        self.ground = self.enterContext(patch("grounding.run"))
        self.county = self.enterContext(patch("county_check.lookup", return_value={"status": "ok"}))
        http = self.enterContext(patch("requests.sessions.Session.request"))
        self.addCleanup(http.assert_not_called)

    def photo(self, width=1280, **updates):
        n = len(self.case.frames)
        item = dict(image=Image.new("RGB", (width, 720), (10*n, 80, 20)),
                    source="KartaView", source_url=f"https://example.org/{n}",
                    license="CC BY-SA 4.0", license_url="https://creativecommons.org/licenses/by-sa/4.0/",
                    lat=0, lng=0, heading=0)
        item.update(updates)
        fid = self.case.add(item)
        self.case.frames[fid]["analysed"] = True
        return fid

    def finish(self):
        for stage in self.case.stages:
            self.case.stage(stage, "done")

    def enable(self):
        # Fixtures were inserted in manual mode to avoid launching real analysis.
        self.engine.model = "owl"
        self.engine.info["ready"] = True

    def review(self):
        self.enable()
        self.finish()
        with patch.object(self.case, "spawn", side_effect=lambda fn, *args: fn(*args)):
            auto_review.start(self.case)
        return auto_review.status(self.case)

    def proposal(self, number, **updates):
        n = len(self.case.frames)
        fid = self.photo(800, source_url=f"https://kartaview.org/details/1/{n}/track-info",
                         credit="Synthetic")
        mark = dict(id=f"p{n}", model="OWLv2", status="pending", score=.5,
                    address="", proof="", box=[25, 25, 50, 50])
        mark.update(updates)
        self.case.frames[fid]["detections"].append(mark)
        address = f"{number} Example Road, Exampleville, OH 43000"
        if not any(r["address"] == address for r in self.case.addr):
            self.case.addr.append(dict(address=address, complete=True, distance=11,
                                       source="US DOT National Address Database"))
        if not hasattr(self.case, "_grounding_hints"):
            self.case._grounding_hints = {}
        self.case._grounding_hints[fid] = [
            dict(address=address, matched_number=str(number), box=[80, 40, 100, 60])]
        return fid

    def test_post_scan_checks_once_and_up_to_three_distinct_drafts(self):
        self.case.lat, self.case.lng = 39.96, -83.05
        for number in [110, 110, 111, 112, 113]:
            self.proposal(number, model="YOLOE" if number == 111 else "OWLv2")
        before = deepcopy(self.case.frames)
        states = []
        self.ground.side_effect = lambda case: states.append(auto_review.status(case)["state"])
        with patch.object(self.case, "verify_property", side_effect=[RuntimeError(), {}, {}]) as verify:
            progress = self.review()
            auto_review.start(self.case)
            auto_review._finish_checks(self.case)
        self.assertEqual(states, ["running"])
        self.assertEqual(progress, dict(state="complete", total=0, checked=0, added=0, errors=0))
        self.county.assert_called_once_with(self.case.lat, self.case.lng, self.case.addr)
        self.assertEqual(self.case._county_check, {"status": "ok"})
        self.assertEqual([c.args[0] for c in verify.call_args_list],
                         [r["address"] for r in self.case.addr[:3]])
        self.assertEqual(self.case.frames, before)

    def test_draft_eligibility_and_public_membership_are_independent(self):
        self.proposal(110, model="Manual")
        self.proposal(111, status="confirmed")
        self.proposal(112, status="rejected")
        self.proposal(113)
        self.case.review_revisions["p3"] = 1
        fid = self.proposal(114)
        self.case.frames[fid]["license_url"] = ""
        fid = self.proposal(115)
        self.case.frames[fid]["credit"] = "Google"
        fid = self.proposal(116)
        with patch("draft_address.for_frame", return_value={"address": "Never a public row"}) as draft:
            self.review()
        draft.assert_called_once_with(self.case, fid)
        self.county.assert_not_called()
        self.assertFalse(hasattr(self.case, "_county_check"))

    def test_opt_out_keeps_grounding(self):
        self.case.lat, self.case.lng = 39.96, -83.05
        self.proposal(110)
        with patch.dict(os.environ, SIGHTLINE_COUNTY_CHECK="0", SIGHTLINE_DRAFT_CHECK="0"), \
                patch("draft_address.for_frame") as draft:
            self.assertEqual(self.review()["state"], "complete")
        self.ground.assert_called_once_with(self.case)
        self.county.assert_not_called()
        draft.assert_not_called()

    def test_county_opt_out_keeps_public_draft_checks_and_uses_cache(self):
        self.case.lat, self.case.lng = 39.96, -83.05
        self.proposal(110)
        self.proposal(111)
        first, second = (r["address"] for r in self.case.addr)
        self.case.property_checks[first] = {"status": "street_match"}
        with patch.dict(os.environ, SIGHTLINE_COUNTY_CHECK="0"), \
                patch("westkite.check", return_value={"status": "no_exact_match"}) as check:
            self.review()
        check.assert_called_once_with(second)
        self.assertEqual(self.case.property_checks[first]["status"], "street_match")
        self.assertEqual(self.case.property_checks[second]["status"], "no_exact_match")
        self.county.assert_not_called()

    def test_draft_opt_out_keeps_supported_county_lookup(self):
        self.case.lat, self.case.lng = 39.96, -83.05
        self.proposal(110)
        with patch.dict(os.environ, SIGHTLINE_DRAFT_CHECK="0"):
            self.review()
        self.county.assert_called_once_with(self.case.lat, self.case.lng, self.case.addr)

    def test_optional_failures_leave_progress_and_remaining_checks_intact(self):
        self.case.lat, self.case.lng = 39.96, -83.05
        self.proposal(110)
        self.ground.side_effect = RuntimeError("private")
        self.county.side_effect = RuntimeError("private")
        with patch.object(self.case, "verify_property") as verify:
            self.assertEqual(self.review(), dict(state="complete", total=0, checked=0, added=0, errors=0))
        verify.assert_called_once_with(self.case.addr[0]["address"])
        self.assertFalse(hasattr(self.case, "_county_check"))

    def test_case_switch_discards_county_results_and_skips_drafts(self):
        self.case.lat, self.case.lng = 39.96, -83.05
        self.proposal(110)
        self.county.side_effect = lambda *_: self.case.cancel.set() or {"status": "ok"}
        self.assertEqual(self.review()["state"], "partial")
        self.assertFalse(hasattr(self.case, "_county_check"))

    def test_supported_area_without_addresses_performs_no_external_lookup(self):
        self.case.lat, self.case.lng = 39.96, -83.05
        self.review()
        self.county.assert_not_called()
        self.ground.assert_called_once_with(self.case)

    def test_selects_three_distinct_high_resolution_views_without_detections_first(self):
        self.photo(960)
        self.photo(2200, source="Public upload")
        self.photo(2300, license_url="")
        self.photo(2400, license="All rights reserved")
        self.photo(1800, heading=359)
        self.photo(1700, heading=1)  # Same approach across north.
        self.photo(1500, heading=100)
        self.photo(1600, source="Wikimedia Commons", heading=None, lng=.0005)
        self.photo(1300, heading=195)
        marked = self.photo(2600, heading=275)
        self.case.decide(dict(frame_id=marked, box=[2, 3, 30, 40]), mark=True)
        self.assertEqual(self.review(), dict(state="complete", total=3, checked=3, added=0, errors=0))
        self.assertEqual([call.args[0].width for call in self.detect.call_args_list], [1800, 1600, 1500])

    def test_both_sides_of_panorama_and_no_repeat_of_requested_scan(self):
        first = self.photo(1600, heading=None, lng=.0005)
        second_look.run(self.case, first)
        self.detect.reset_mock()
        for side in ("right", "left"):
            self.photo(1400, heading=None, source_url="https://example.org/panorama",
                       modification=f"Perspective from panorama ({side})")
        result = self.review()
        self.assertEqual((result["total"], result["checked"]), (2, 2))
        self.assertEqual(self.detect.call_count, 2)

    def test_preserves_decisions_and_shares_cache_with_requested_scans(self):
        fid = self.photo()
        rows = self.case.frames[fid]["detections"]
        for i, state in enumerate(("confirmed", "rejected", "pending")):
            self.case.decide(dict(frame_id=fid, box=[100*i, 0, 100*i+40, 40]), mark=True)
            rows[-1].update(status=state, proof="Original", address="Unchanged")
        before = deepcopy(rows)
        self.detect.return_value = [dict(box=row["box"], score=.7) for row in rows]
        self.detect.return_value.append(dict(box=[300, 20, 315, 35], score=.75))
        self.assertEqual(self.review(), dict(state="complete", total=1, checked=1, added=1, errors=0))
        self.assertEqual(rows[:-1], before)
        self.assertEqual((rows[-1]["status"], rows[-1]["address"], rows[-1]["proof"]), ("pending", "", ""))
        self.assertTrue(second_look.run(self.case, fid)["already_checked"])
        self.detect.assert_called_once()

    def test_concurrent_polls_wait_then_launch_only_once_without_another_poll(self):
        self.photo()
        self.enable()
        started, release = threading.Event(), threading.Event()

        def detect(_image):
            started.set()
            release.wait(4)
            return []

        self.detect.side_effect = detect
        with ThreadPoolExecutor(max_workers=6) as pool, patch.object(self.case, "spawn", wraps=pool.submit) as spawn:
            try:
                list(pool.map(auto_review.start, [self.case] * 12))
                self.assertEqual(auto_review.status(self.case)["state"], "waiting")
                self.ready.assert_not_called()
                self.finish()
                self.assertTrue(started.wait(3))
                auto_review.start(self.case)
                info = auto_review.status(self.case)
                self.assertEqual(info, dict(state="running", total=1, checked=0, added=0, errors=0))
                info["added"] = 100
                self.assertFalse(self.case.snapshot()["running"])
            finally:
                release.set()
            spawn.assert_called_once()
        auto_review.start(self.case)
        self.detect.assert_called_once()
        self.assertEqual(auto_review.status(self.case),
                         dict(state="complete", total=1, checked=1, added=0, errors=0))

    def test_disabled_or_unavailable_never_launches(self):
        self.enable()
        for mode, model, ready, flag, expected in (
            ("sample", "owl", True, "1", "disabled"),
            ("live", "manual", False, "1", "disabled"),
            ("live", "owl", True, "0", "disabled"),
            ("live", "owl", False, "1", "unavailable"),
        ):
            with self.subTest(mode=mode, model=model, ready=ready, flag=flag):
                case = Case(self.engine, mode, 0, 0)
                self.engine.model, self.engine.info["ready"] = model, ready
                with patch.dict(os.environ, SIGHTLINE_AUTO_REVIEW=flag), patch.object(case, "spawn") as spawn:
                    auto_review.start(case)
                    spawn.assert_not_called()
                    self.assertEqual(auto_review.status(case)["state"], expected)
        self.ready.assert_not_called()

    def test_no_eligible_views_does_not_load_model(self):
        self.photo(800)
        self.assertEqual(self.review(), dict(state="complete", total=0, checked=0, added=0, errors=0))
        self.ready.assert_not_called()

    def test_missing_detail_model(self):
        self.photo()
        self.ready.return_value = {"ready": False, "error": "private"}
        self.assertEqual(self.review(), dict(state="unavailable", total=0, checked=0, added=0, errors=0))
        self.detect.assert_not_called()

    def test_error_does_not_block_next_scan_or_expose_data(self):
        self.photo()
        self.photo(heading=150)
        self.detect.side_effect = [RuntimeError("private"), []]
        with self.assertLogs("sightline") as log:
            progress = self.review()
        self.assertEqual(progress, dict(state="partial", total=2, checked=1, added=0, errors=1))
        self.assertNotIn("private", json.dumps(progress) + str(log.output))

    def test_cancel_during_inference_stops_remaining_scans_and_discards_results(self):
        self.photo()
        self.photo(heading=150)

        def cancel(_image):
            self.case.cancel.set()
            return [dict(box=[2, 3, 30, 40], score=.9)]

        self.detect.side_effect = cancel
        self.assertEqual(self.review(), dict(state="partial", total=2, checked=0, added=0, errors=0))
        self.detect.assert_called_once()
        self.assertEqual(self.case.snapshot()["counts"]["automatic"], 0)


if __name__ == "__main__":
    unittest.main()
