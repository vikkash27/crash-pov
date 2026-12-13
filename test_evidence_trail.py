"""Offline checks for the address-level figure index in the printable report."""
import re
import unittest

if __package__:
    from . import report
    from .test_report import detection, example
else:
    import report
    from test_report import detection, example


def trails(page):
    return re.findall(r'<div class="trail">(.*?)</div>', page, re.S)


class EvidenceTrailTest(unittest.TestCase):
    def test_one_view_links_to_its_figure_and_credited_source(self):
        state, images = example(detection())
        page = report.render(state, images)
        trail, = trails(page)
        self.assertIn("1 figure · 1 source link", trail)
        self.assertIn('href="#figure-01">Fig. 01</a>', trail)
        self.assertIn('id="figure-01"', page)
        self.assertIn("2025-06-08", trail)
        self.assertIn('href="https://example.org/source?a=1&amp;b=2"', trail)
        self.assertIn("Open archive", trail)
        self.assertIn("Grouped by address only", trail)
        self.assertIn("retained footage", page)

    def test_repeated_crops_share_one_link_without_losing_either_finding(self):
        state, images = example(detection(id="first"), detection(id="second", box=[31, 25, 60, 50]))
        page = report.render(state, images)
        trail, = trails(page)
        self.assertIn("2 figures · 1 source link", trail)
        self.assertIn("Crops from one frame", trail)
        self.assertEqual(trail.count("https://example.org/source"), 1)
        self.assertEqual(trail.count("2025-06-08"), 1)
        self.assertEqual(page.count("<section>"), 2)
        self.assertEqual(page.count("data:image/jpeg"), 1)
        self.assertEqual(page.count("<blockquote>"), 2)

    def test_shared_panorama_and_separate_sources_keep_print_order_and_units(self):
        unit = "13 Test Lane Unit 2, New York, NY 10001"
        state, images = example(detection(id="a"), detection(id="b", address=unit))
        first = state["frames"][0]
        first.update(source_url="https://example.org/photo?id=1#left")
        for fid, suffix, date in [("right", "1#right", first["date"]), ("later", "2", "2025-08-17")]:
            state["frames"].append(dict(first, id=fid, date=date, source_url="https://example.org/photo?id="+suffix,
                                        detections=[detection(id=fid, address="13 TEST LANE , New York,NY 10001")]))
            images[fid] = images["photo"]
        page = report.render(state, images)
        main, separate = trails(page)
        self.assertIn("3 figures · 2 source links", main)
        self.assertIn("Shared source link", main)
        self.assertEqual(main.count("https://example.org/photo?id=1"), 1)
        self.assertIn("2025-08-17", main)
        self.assertEqual(re.findall(r'Fig\. (\d+)', main), ["01", "02", "03"])
        self.assertEqual(re.findall(r'Fig\. (\d+)', separate), ["04"])
        self.assertNotIn("2025-08-17", separate)
        self.assertEqual(re.findall(r'id="figure-(\d+)"', page), ["01", "02", "03", "04"])
        self.assertEqual([d["id"] for _, d in report.reportable(state, images)], ["a", "right", "later", "b"])

    def test_skipped_and_superseded_findings_have_no_trail_entry(self):
        state, images = example(detection(id="initial"), detection(refined_from="initial"),
                                detection(status="pending"), detection(status="rejected"))
        frame = state["frames"][0]
        for fid, url in [("restricted", "https://maps.google.com"), ("missing", "https://example.org/gone")]:
            state["frames"].append(dict(frame, id=fid, source_url=url, date="OMITTED"))
        images["restricted"] = images["photo"]
        page = report.render(state, images)
        trail, = trails(page)
        self.assertEqual(trail.count("Fig."), 1)
        self.assertNotIn("OMITTED", page)
        self.assertNotIn("google.com", page)
        self.assertFalse(trails(report.render(dict(state, mode="sample"), images)))
        self.assertFalse(trails(report.render(state, {})))

    def test_no_links_to_invalid_sources_or_leaked_contact_details(self):
        for url in ("", "javascript:bad()", "https://:private@example.org/photo",
                    "https://example.org/?person=a%40b.test"):
            with self.subTest(url=url):
                state, images = example(detection())
                state["frames"][0].update(source_url=url, date="<script>(212) 555-0123")
                page = report.render(state, images)
                trail, = trails(page)
                self.assertIn("0 source links", trail)
                self.assertIn("Source link unavailable", trail)
                for forbidden in ("javascript:", ":private@", "a%40b", "555-0123", "<script>"):
                    self.assertNotIn(forbidden, page)
