"""Offline address-draft checks with fictional records and cached OCR output."""

from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from addresses import AddressResults
from draft_address import for_frame
from engine import Case, Engine


LABEL = "321 Example Street, Sampleton, MA 02110"
BOX = [40, 120, 82, 145]
URL = "https://services.arcgis.com/example/query?objectIds=1"


def record(**updates):
    return dict(address=LABEL, source="US DOT National Address Database",
                source_url=URL, complete=True, distance=82) | updates


def hint(**updates):
    return dict(address=LABEL, matched_number="321", box=BOX.copy()) | updates


class DraftAddressTests(TestCase):
    def setUp(self):
        for name in ("requests.sessions.Session.request", "frontage.match", "westkite.check"):
            call = self.enterContext(patch(name, side_effect=AssertionError(name)))
            self.addCleanup(call.assert_not_called)
        engine = Engine(model="manual", contacts=False)
        self.case = engine.active = Case(engine, "live", 0, 0)
        self.case.frames["a"] = dict(width=800, height=500, source="KartaView",
                                     detections=[dict(status="pending", address="", proof="")])
        self.case.addr = [record()]
        self.case._grounding_hints = {"a": [hint()]}

    def blocked(self, fid="a"):
        result = for_frame(self.case, fid)
        self.assertTrue(result["reason"])
        self.assertEqual(result, dict(address="", source_url="", box=[], reason=result["reason"]))

    def test_unique_number_is_review_only_from_either_scan(self):
        before = deepcopy(self.case.frames)
        self.case.addr.insert(0, record(address=LABEL.replace("321", "3210"), distance=2))
        for scans in (("grounding",), ("second_look",), ("grounding", "second_look")):
            self.case._grounding_hints = {"a": [hint()]} if "grounding" in scans else {}
            self.case._second_look_hints = {"a": [hint()]} if "second_look" in scans else {}
            with self.case.lock:
                result = for_frame(self.case, "a")
            self.assertEqual(result["address"], LABEL)
            self.assertEqual(result["source_url"], URL)
            self.assertIn("321", result["reason"])
            self.assertIn("Check", result["reason"])
            self.assertEqual(result["box"], BOX)
            result["box"].clear()
            self.assertEqual(for_frame(self.case, "a")["box"], BOX)
        self.assertEqual(self.case.frames, before)
        self.assertFalse(self.case.property_checks)

    def test_site_two_visible_sign_but_no_matched_number(self):
        # Nearby records and an exact business label cannot establish a number.
        self.case.biz = [dict(name="Example Shop", address=LABEL)]
        self.case._grounding_hints = {"a": [], "b": [hint()]}
        self.case._second_look_hints = {"a": []}
        self.blocked()

    def test_year_like_cached_hint_needs_same_public_street(self):
        for number in ("1900", "2025", "2099"):
            label = LABEL.replace("321", number)
            self.case.addr = [record(address=label)]
            cached = hint(address=label, matched_number=number)
            self.case._grounding_hints = {"a": [cached]}
            self.blocked()
            cached["matched_street"] = "Example Road"
            self.blocked()
            cached["matched_street"] = "Example Street"
            self.assertEqual(for_frame(self.case, "a")["address"], label)

    def test_site_three_branch_absent_from_public_records(self):
        self.case.addr = [record(address=LABEL.replace("321", "411"), distance=1)]
        self.case.biz = [dict(name="Example Office", address=LABEL)]
        self.blocked()
        self.case.addr = []
        self.blocked()

    def test_same_number_different_streets_units_or_repeated_rows(self):
        for label in (LABEL, LABEL.replace("Street", "Road"), LABEL.replace("321", "321A"),
                      LABEL.replace("Street", "Street Apt 2")):
            self.case.addr = [record(), record(address=label, distance=3)]
            self.blocked()
        self.case.addr = AddressResults([record()], partial=True)
        self.blocked()

    def test_multiple_numbers_repeated_sightings_and_disagreement(self):
        for other in (hint(), hint(matched_number="456"), hint(box=[1, 2, 14, 30])):
            self.case._grounding_hints["a"] = [hint(), other]
            self.blocked()
        self.case._grounding_hints["a"] = [hint()]
        self.case._second_look_hints = {"a": [hint(box=[1, 2, 14, 30])]}
        self.blocked()

    def test_untrusted_incomplete_or_out_of_scope_records(self):
        for row in (record(complete=False), record(source="Google Places"), record(distance=101),
                    record(source_url="https://services.arcgis.com@untrusted.invalid/"),
                    record(source_url="javascript:void(0)"), record(source_url="https://[invalid"),
                    record(address=LABEL[:-6]), record(address=LABEL.replace("02110", "00000")),
                    record(address=LABEL.replace("MA", "XX"))):
            self.case.addr = [row]
            self.case._grounding_hints["a"] = [hint(address=row["address"])]
            self.blocked()
        self.case.addr = [record(source="LA County CAMS", source_url=None)]
        self.case._grounding_hints["a"] = [hint()]
        result = for_frame(self.case, "a")
        self.assertEqual((result["address"], result["source_url"]), (LABEL, ""))

    def test_bad_or_unlocated_hints(self):
        for item in (None, {}, hint(matched_number=321), hint(matched_number="31"),
                     hint(address=LABEL.upper()), hint(box=[0, 1, 900, 12]),
                     hint(box=[True, 0, 5, 10]), hint(box=[]), hint(box=[10, 20, 4, 35])):
            self.case._grounding_hints["a"] = [item]
            self.blocked()

    def test_stale_sample_or_unsupported_photo(self):
        self.blocked("missing")
        with patch.dict(self.case.frames["a"], source="Google Street View"):
            self.blocked()
        self.case.mode = "sample"
        self.blocked()
        self.case.mode = "live"
        self.case.cancel.set()
        self.blocked()
