"""Offline checks with generated JPEG fixtures. Run with python3 -m unittest test_report."""
import base64
from io import BytesIO
import unittest
from unittest.mock import patch

from PIL import Image

if __package__:
    from . import report
else:
    import report


def detection(**changes):
    return dict(dict(id="mark", address="13 Test Lane, New York, NY 10001", proof="Number and sign match.",
                     status="confirmed", model="Manual", box=[10, 5, 30, 21]), **changes)


def example(*detections):
    image = Image.new("RGB", (140, 100), "#438484")
    image.paste("#ffd54a", (10, 5, 30, 21))
    output = BytesIO()
    image.save(output, "JPEG")
    frame = dict(id="photo", width=image.width, height=image.height,
                 source="Open archive", source_url="https://example.org/source?a=1&b=2",
                 license="CC BY-SA 4.0", license_url="https://creativecommons.org/licenses/by-sa/4.0/",
                 credit="Test Author", date="2025-06-08", modification="Perspective from panorama",
                 detections=list(detections))
    state = dict(mode="live", lat=40.77, lng=-73.98, frames=[frame],
                 businesses=[{"name":"PRIVATE BRAND", "phone":"(212) 555-0123"}])
    return state, {"photo": output.getvalue()}


class ReportTest(unittest.TestCase):
    def test_only_confirmed_and_one_embedding_per_frame(self):
        state, images = example(
            detection(), detection(address=" 13  TEST Lane,New York , NY 10001 ", model="Detector A"),
            detection(address="13 Test Lane Unit 2, New York, NY 10001"),
            detection(proof="NOT REVIEWED", status="pending"), detection(proof="NOT VALID", status="rejected"))
        with patch("socket.socket", side_effect=AssertionError("No network")):
            page = report.render(state, images)
        self.assertEqual(page.count("<article "), 2)
        self.assertEqual(page.count("<blockquote>"), 3)
        self.assertEqual(page.count(base64.b64encode(images["photo"]).decode()), 1)
        self.assertIn('viewBox="0 0 140 100"', page)
        self.assertIn('viewBox="0 0 40 40"', page)
        self.assertIn('x="10" y="5" width="20" height="16"', page)
        self.assertIn("Reviewer marked", page)
        self.assertIn("Model suggestion · Detector A", page)
        self.assertIn("Test Author", page)
        self.assertIn("Perspective from panorama", page)
        self.assertIn("https://example.org/source?a=1&amp;b=2", page)
        self.assertIn("2025-06-08", page)
        self.assertIn("CC BY-SA 4.0", page)
        self.assertIn("break-before:page", page)
        self.assertNotIn("NOT REVIEWED", page)
        self.assertNotIn("NOT VALID", page)
        self.assertNotIn("PRIVATE BRAND", page)
        self.assertNotIn("555-0123", page)

    def test_sample_and_empty_states(self):
        state, images = example(detection())
        for mode, text in [("sample", "Sample images"), ("empty", "Start a live search")]:
            page = report.render(dict(state, mode=mode), images)
            self.assertIn(text, page)
            self.assertNotIn("Test Lane", page)
            self.assertNotIn("base64,", page)
        page = report.render(dict(state, frames=[], running=True), images)
        self.assertIn("Search in progress", page)
        self.assertIn("0 frames available", page)

    def test_repeated_premises_across_frames_keeps_both_sources(self):
        state, images = example(detection(address_source="Address office",
                                          address_url="https://example.org/address"))
        frame = state["frames"][0]
        state["frames"].append(dict(frame, id="second", credit="Second Author",
                                    detections=[detection(address="13 TEST LANE ,New York,NY 10001")]))
        images["second"] = images["photo"]
        page = report.render(state, images)
        self.assertEqual(page.count("<article "), 1)
        self.assertEqual(page.count("<blockquote>"), 2)
        self.assertIn("Second Author", page)
        self.assertIn("Test Author", page)
        self.assertIn('href="https://example.org/address"', page)
        self.assertIn("Address office", page)

    def test_invalid_or_missing_evidence_is_withheld(self):
        state, images = example(detection(proof=""), detection(box=[5, 8, 150, 10]),
                                detection(address=""), detection(box=[15, 15, 3, 3]))
        self.assertNotIn("base64,", report.render(state, images))
        state, images = example(detection())
        for assets in ({}, {"photo": b"not an image"}):
            self.assertNotIn("Test Lane", report.render(state, assets))
        state["frames"][0]["source_url"] = "https://maps.google.com/"
        self.assertNotIn("Test Lane", report.render(state, images))

    def test_reportable_is_what_prints_in_print_order(self):
        other = "14 Test Lane, New York, NY 10001"
        state, images = example(detection(id="a"), detection(id="b", address=other), detection(id="c", proof=""))
        frame = state["frames"][0]
        state["frames"] += [dict(frame, id="second", detections=[detection(id="d")]),
                            dict(frame, id="third", source="Street View", detections=[detection(id="e")]),
                            dict(frame, id="lost", detections=[detection(id="f")])]
        images["second"] = images["third"] = images["photo"]
        pairs = report.reportable(state, images)
        self.assertEqual([(f["id"], d["id"]) for f, d in pairs], [("photo", "a"), ("second", "d"), ("photo", "b")])
        page = report.render(state, images)
        self.assertEqual(page.count("<section>"), len(pairs))
        self.assertEqual(page.count("<article "), len({report.canonical(d["address"]) for _, d in pairs}))
        self.assertIn("3 incomplete or ineligible findings omitted", page)
        self.assertEqual(report.reportable(dict(state, mode="sample"), images), [])

    def test_confirmed_refinement_replaces_its_proposal(self):
        proposal = detection(id="a", model="Detector <A>", proof="Proposal proof text.")
        refinement = detection(id="b", refined_from="a", proposed_by="Detector <A>", box=[8, 4, 32, 22])
        state, images = example(proposal, refinement, detection(id="c", refined_from="x", proposed_by=""))
        page = report.render(state, images)
        self.assertEqual([d["id"] for _, d in report.reportable(state, images)], ["b", "c"])
        self.assertEqual(page.count("Model suggestion · Detector &lt;A&gt; · Reviewer refined and confirmed"), 1)
        self.assertEqual(page.count("Reviewer marked and confirmed"), 1)
        self.assertNotIn("Proposal proof text.", page)
        self.assertNotIn("omitted", page)
        refinement["status"] = "pending"
        page = report.render(state, images)
        self.assertEqual([d["id"] for _, d in report.reportable(state, images)], ["a", "c"])
        self.assertIn("Model suggestion · Detector &lt;A&gt; · Reviewer confirmed", page)

    def test_html_urls_and_private_contact_details(self):
        state, images = example(detection(proof="Wall <script>unsafe</script> & proof. (212) 555-0123 a@b.test"))
        state["frames"][0].update(credit='A <img src=x>', license_url="javascript:alert(1)",
                                 source_url='https://example.org/" onclick="alert(1)')
        page = report.render(state, images)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("A &lt;img src=x&gt;", page)
        for denied in ("<script>", "<img src=x>", "javascript:", "onclick=", "555-0123", "a@b.test"):
            self.assertNotIn(denied, page)


if __name__ == "__main__":
    unittest.main()
