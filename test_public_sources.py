"""Offline public directory contract and case isolation checks."""
from html.parser import HTMLParser
import unittest
from urllib.parse import urlsplit

if __package__:
    from . import public_sources as sources
else:
    import public_sources as sources


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag == "a":
            self.links.append(dict(attrs))


class PublicSourcesTest(unittest.TestCase):
    def test_directory_schema_and_policies(self):
        results = sources.directory({})
        self.assertEqual(len(results), 3)
        for item in results:
            self.assertEqual(set(item), {"agency", "region", "url", "access", "retention", "policy_url"})
            self.assertTrue(all(isinstance(s, str) and s.strip() for s in item.values()))
        by_name = {item["agency"]: item for item in results}
        self.assertEqual(by_name["NYC DOT"]["url"], "https://webcams.nyctmc.org/map")
        self.assertIn("does not record", by_name["NYC DOT"]["retention"])
        self.assertIn("does not retain", by_name["Caltrans"]["retention"])
        self.assertIn("7 days where recording is supported", by_name["Iowa DOT"]["retention"])

    def test_state_order_and_isolation(self):
        state = {"addresses": [{"address": a} for a in (
            "1 NY Ave, Test, CA 90000", "2 Main St, Test, ia 50000-0001",
            "3 Main St, Test, IA 50000, USA")]}
        rows = sources.directory(state)
        self.assertEqual([item["agency"] for item in rows], ["Iowa DOT", "Caltrans", "NYC DOT"])
        rows[0]["agency"] = "changed"
        self.assertEqual(sources.directory(state)[0]["agency"], "Iowa DOT")
        self.assertIn("appear first", sources.render(state))

    def test_general_directory_when_unsupported_or_incomplete(self):
        for items in (None, [], [{}], [None], [{"address": 1}],
                      [{"address": "4 IA Street, Test, OH 43000"}], [{"address": "CA"}]):
            state = {"addresses": items}
            self.assertEqual(sources.directory(state), sources.directory({}))
            self.assertIn("general directory", sources.render(state))

    def test_official_links_only_and_no_case_data(self):
        state = {"id": "SECRET", "lat": 12.345678, "frames": [{"url": "https://bad.example"}],
                 "addresses": [{"address": "<script>SECRET</script>, Test, CA 90000"}]}
        html = sources.render(state)
        self.assertNotIn("SECRET", html)
        self.assertNotIn("12.345678", html)
        self.assertNotIn("bad.example", html)
        parser = Links()
        parser.feed(html)
        self.assertFalse(set(parser.tags) & {"iframe", "script", "img", "video", "audio", "form", "embed"})
        urls = {link["href"] for link in parser.links}
        self.assertEqual(urls, {r[k] for r in sources.directory(state) for k in ("url", "policy_url")})
        for link in parser.links:
            self.assertIn("noreferrer", link["rel"])
            url = urlsplit(link["href"])
            self.assertEqual(url.scheme, "https")
            self.assertIn(url.netloc, {"www.nyc.gov", "webcams.nyctmc.org", "cwwp2.dot.ca.gov",
                                       "511ia.org", "iowadot.gov"})
            self.assertFalse(url.query)


if __name__ == "__main__":
    unittest.main()
