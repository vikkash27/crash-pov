"""Offline checks for the public incident reference directory."""
import unittest
from urllib.parse import urlsplit

if __package__:
    from .incident_sources import for_state
    from .state_directory import DIRECTORY, SOURCE_URL
else:
    from incident_sources import for_state
    from state_directory import DIRECTORY, SOURCE_URL


class IncidentSourcesTest(unittest.TestCase):
    def test_every_state_and_dc_get_national_references(self):
        for code, state in DIRECTORY.items():
            with self.subTest(code=code):
                rows = for_state(code)
                self.assertIn(state["url"], [row["url"] for row in rows])
                self.assertIn("Fatal crashes only", [row["kind"] for row in rows])
                self.assertIn("Hourly weather observations", [row["kind"] for row in rows])
                self.assertEqual(len(rows), len({row["url"] for row in rows}))
                for row in rows:
                    self.assertEqual(set(row), {"agency", "kind", "url", "limit"})
                    self.assertTrue(all(isinstance(v, str) and v.strip() for v in row.values()))
                    url = urlsplit(row["url"])
                    self.assertEqual(url.scheme, "https")
                    self.assertTrue(url.hostname)
                    self.assertFalse(url.username)

    def test_unknown_state_never_echoes_input(self):
        for code in ("", None, "ZZ", "TX/foreign", "https://invalid.example"):
            rows = for_state(code)
            self.assertEqual(len(rows), 3)
            self.assertIn(SOURCE_URL, [row["url"] for row in rows])
            self.assertNotIn("invalid.example", str(rows))

    def test_local_sources_scoped_by_state(self):
        for code, city in (("TX", "Houston"), ("TX", "Austin"), ("GA", "Atlanta"),
                           ("AZ", "Phoenix"), ("OH", "Columbus")):
            for other in ("TX", "GA", "AZ", "OH", "WY"):
                self.assertEqual(code == other, any(city in row["agency"] for row in for_state(other)))

    def test_live_feed_vs_historical_data(self):
        tx = {row["url"].rsplit("/", 1)[-1]: row["limit"] for row in for_state(" tx ")}
        self.assertIn("five minutes", tx["dx9v-zd7x"])
        self.assertIn("two weeks", tx["y2wy-tgr5"])
        self.assertIn("do not record", next(row for row in for_state("GA")
                                           if row["url"] == "https://511ga.org/about/faq")["limit"])

    def test_rows_are_independent(self):
        rows = for_state("GA")
        rows[0]["url"] = "changed"
        rows[-1]["limit"] = "changed"
        self.assertNotIn("changed", str(for_state("GA")))


if __name__ == "__main__":
    unittest.main()
