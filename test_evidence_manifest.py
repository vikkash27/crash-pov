"""Offline checks with synthetic bytes. Run with python3 -m unittest test_evidence_manifest."""
import hashlib
import json
import re
import unittest

if __package__:
    from . import evidence_manifest
else:
    import evidence_manifest

NOW = "2026-01-02T03:04:05Z"
PRIVATE = ("40.771234", "-73.981234", "13 Test Lane", "Number and sign match", "REVIEWER NOTE",
           "PRIVATE BRAND", "555-0123", "WESTKITE RESULT", "westkite.example", "FREE TEXT DESCRIPTION",
           "Test Author", "address.example", "Perspective from panorama")


def frame(frame_id="photo", **changes):
    return dict(dict(id=frame_id, width=140, height=100, source="Open archive",
                     source_url="https://example.org/source?a=1&b=2", license="CC BY-SA 4.0",
                     license_url="https://creativecommons.org/licenses/by-sa/4.0/", date="2025-06-08",
                     lat=40.771234, lng=-73.981234, credit="Test Author",
                     description="FREE TEXT DESCRIPTION", modification="Perspective from panorama",
                     businesses=[{"name": "PRIVATE BRAND", "phone": "(212) 555-0123"}]), **changes)


def detection(det_id="mark", **changes):
    return dict(dict(id=det_id, box=[10, 5, 30, 21], model="Detector A", status="confirmed",
                     score=0.91, address="13 Test Lane, New York, NY 10001", proof="Number and sign match.",
                     note="REVIEWER NOTE", address_source="Reviewer", address_url="https://address.example/x",
                     address_check={"result": "WESTKITE RESULT", "source_url": "https://westkite.example/y"},
                     lat=40.771234, lng=-73.981234,
                     business={"name": "PRIVATE BRAND", "phone": "(212) 555-0123"}), **changes)


class ManifestTest(unittest.TestCase):
    def test_entry_fields_and_hash_of_served_bytes(self):
        data = b"\xff\xd8served copy\xff\xd9"
        manifest = evidence_manifest.build("run1", [(frame(), detection())], {"photo": data, "other": b"x"}, NOW)
        self.assertEqual((manifest["schema"], manifest["run_id"], manifest["generated_at"], manifest["missing"]),
                         (evidence_manifest.SCHEMA, "run1", NOW, []))
        self.assertEqual(manifest["images"], [dict(
            id="photo", sha256=hashlib.sha256(data).hexdigest(), bytes=len(data), width=140, height=100,
            source="Open archive", license="CC BY-SA 4.0", date="2025-06-08",
            source_url="https://example.org/source?a=1&b=2",
            findings=[dict(id="mark", box=[10, 5, 30, 21], origin="model", model="Detector A")])])

    def test_three_origins(self):
        found = evidence_manifest.build("r", [
            (frame(), detection("a")), (frame(), detection("b", model="Manual")),
            (frame(), detection("c", model="Manual", refined_from="a", proposed_by="Detector A")),
            (frame(), detection("d", model="Detector B", refined_from="b"))], {"photo": b"j"}, NOW)["images"][0]["findings"]
        self.assertEqual([f["origin"] for f in found], ["model", "manual", "refined", "refined"])
        self.assertEqual(found[0]["model"], "Detector A")
        self.assertEqual(set(found[1]), {"id", "box", "origin"})
        self.assertEqual((found[2]["refined_from"], found[2]["proposed_by"]), ("a", "Detector A"))
        self.assertEqual((found[3]["refined_from"], found[3]["proposed_by"]), ("b", ""))

    def test_one_entry_per_frame_in_print_order_and_deterministic(self):
        pairs = [(frame("b"), detection("1")), (frame("a"), detection("2")), (frame("b"), detection("3"))]
        images = {"a": b"aa", "b": b"bbb", "unused": b"u"}
        manifest = evidence_manifest.build("r", pairs, images, NOW)
        self.assertEqual([(e["id"], [f["id"] for f in e["findings"]]) for e in manifest["images"]],
                         [("b", ["1", "3"]), ("a", ["2"])])
        self.assertEqual(json.dumps(manifest), json.dumps(evidence_manifest.build("r", iter(pairs), images, NOW)))

    def test_private_details_are_omitted(self):
        pairs = [(frame(), detection()), (frame(), detection("m", model="Manual")),
                 (frame("gone"), detection("lost"))]
        dump = json.dumps(evidence_manifest.build("r", pairs, {"photo": b"jpeg"}, NOW))
        for value in PRIVATE:
            self.assertNotIn(value, dump)
        for key in ("lat", "lng", "address", "proof", "note", "business", "credit", "description", "score"):
            self.assertNotIn(f'"{key}', dump)

    def test_missing_bytes_are_skipped_and_listed(self):
        pairs = [(frame("gone"), detection("lost")), (frame(), detection()), (frame("empty"), detection("void")),
                 (frame(None), detection("anon"))]
        manifest = evidence_manifest.build("r", pairs, {"photo": b"jpeg", "empty": b""}, NOW)
        self.assertEqual([e["id"] for e in manifest["images"]], ["photo"])
        self.assertEqual(manifest["missing"], ["lost", "void", "anon"])

    def test_only_web_source_links(self):
        for url in ("javascript:alert(1)", "file:///etc/passwd", "data:text/html,x", "ftp://example.org/a",
                    "//example.org/a", "https://", "http://[bad", "", None, 7):
            entry = evidence_manifest.build("r", [(frame(source_url=url), detection())], {"photo": b"j"}, NOW)["images"][0]
            self.assertEqual(entry["source_url"], "", url)
        entry = evidence_manifest.build("r", [(frame(source_url="http://example.org/a"), detection())], {"photo": b"j"}, NOW)
        self.assertEqual(entry["images"][0]["source_url"], "http://example.org/a")

    def test_untrusted_shapes_stay_serialisable(self):
        pairs = [(frame(width="140", height=True, source={"x": 1}, license=None, date=["d"]),
                  detection(box="10,5,30,21", model=None))]
        manifest = evidence_manifest.build("r", pairs, {"photo": b"j"})
        entry = json.loads(json.dumps(manifest))["images"][0]
        self.assertEqual((entry["width"], entry["height"], entry["source"], entry["license"], entry["date"]),
                         (None, None, "", "", ""))
        self.assertEqual(entry["findings"], [dict(id="mark", box=None, origin="model", model="")])
        self.assertRegex(manifest["generated_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_limits_are_plain_about_what_a_hash_shows(self):
        limits = evidence_manifest.build("r", [], {}, NOW)["limits"]
        self.assertTrue(all(isinstance(line, str) and line.endswith(".") for line in limits))
        text = " ".join(limits)
        for phrase in ("retrieved and served", "re-encoded", "provider's original", "moment of retrieval",
                       "does not prove", "authentic", "unaltered before retrieval", "when or where",
                       "any camera recorded anything", "local record keeping"):
            self.assertIn(phrase, text)
        self.assertIsNone(re.search(r"tamper-?proof|guarantee|certif|forensic", text, re.I))

    def test_verify_match_mismatch_and_missing(self):
        pairs = [(frame("a"), detection("1")), (frame("b"), detection("2")), (frame("c"), detection("3"))]
        images = {"a": b"aa", "b": b"bb", "c": b"cc"}
        manifest = json.loads(json.dumps(evidence_manifest.build("r", pairs, images, NOW)))
        self.assertEqual(evidence_manifest.verify(manifest, images), [])
        self.assertEqual(evidence_manifest.verify(manifest, {"a": b"aa", "b": b"bB"}), ["b", "c"])
        self.assertEqual(evidence_manifest.verify(manifest, {}), ["a", "b", "c"])
        self.assertEqual(evidence_manifest.verify({}, images), [])


if __name__ == "__main__":
    unittest.main()
