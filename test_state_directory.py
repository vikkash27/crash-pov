"""Offline completeness and link checks for the transportation directory."""

import unittest
from urllib.parse import urlsplit

if __package__:
    from .state_directory import DIRECTORY, SOURCE_URL
else:
    from state_directory import DIRECTORY, SOURCE_URL


class StateDirectoryTests(unittest.TestCase):
    def test_all_states_and_district(self):
        # USPS codes in alphabetical order by jurisdiction name.
        codes = """
            AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS
            MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY
        """.split()
        self.assertEqual(len(set(codes)), 51)
        self.assertEqual(set(DIRECTORY), set(codes) | {"GU", "MP", "PR", "VI"})
        self.assertEqual(sorted(codes, key=lambda code: DIRECTORY[code]["name"]), codes)
        self.assertEqual(DIRECTORY["DC"]["name"], "District of Columbia")
        self.assertEqual(DIRECTORY["TX"]["name"], "Texas")

    def test_official_https_pages_only(self):
        self.assertEqual(SOURCE_URL, "https://fhwaapps.fhwa.dot.gov/foisp/staffnetStateDOT.do")
        self.assertEqual(len({v["name"] for v in DIRECTORY.values()}), len(DIRECTORY))
        self.assertEqual(len({v["url"] for v in DIRECTORY.values()}), len(DIRECTORY))
        for code, entry in DIRECTORY.items():
            with self.subTest(code=code):
                self.assertEqual(set(entry), {"name", "url"})
                self.assertRegex(entry["name"], r"^[A-Z][a-zA-Z. ]+$")
                parsed = urlsplit(entry["url"])
                self.assertEqual(parsed.scheme, "https")
                self.assertEqual(parsed.netloc, parsed.hostname)
                self.assertFalse(parsed.query or parsed.fragment)
                self.assertNotRegex(entry["url"], r"\s")
                self.assertTrue(
                    parsed.hostname.endswith(".gov")
                    or parsed.hostname in {
                        "www.dot.state.al.us", "www.dot.state.mn.us", "www.dot.state.wy.us",
                        "www.modot.org", "www.scdot.org", "dpw.gov.mp",
                    }
                )

    def test_direct_agency_destinations(self):
        for code, destination in {
            "CA": "dot.ca.gov/",
            "CT": "portal.ct.gov/dot",
            "DC": "ddot.dc.gov/",
            "FL": "www.fdot.gov/",
            "NY": "www.dot.ny.gov/index",
            "PA": "www.pa.gov/agencies/penndot",
            "TX": "www.txdot.gov/",
            "WA": "wsdot.wa.gov/",
        }.items():
            with self.subTest(code=code):
                self.assertEqual(DIRECTORY[code]["url"], "https://" + destination)

    def test_unknown_codes_have_no_implied_destination(self):
        for value in (None, "", "XX", "TX/../CA", "https://example.org/"):
            self.assertIsNone(DIRECTORY.get(value))
