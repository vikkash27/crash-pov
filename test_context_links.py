"""Offline tests of point formatting, public URL shapes and input validation."""
import unittest
from urllib.parse import parse_qs, urlsplit

if __package__:
    from . import context_links
else:
    import context_links


class ContextLinksTest(unittest.TestCase):
    def test_links_use_public_https_viewers(self):
        rows = context_links.links(38.5, -98.3)
        self.assertEqual(len(rows), 6)
        self.assertEqual(len({row["url"] for row in rows}), len(rows))
        for row in rows:
            self.assertEqual(set(row), {"title", "url", "description"})
            self.assertTrue(all(isinstance(value, str) and value for value in row.values()))
            url = urlsplit(row["url"])
            self.assertEqual(url.scheme, "https")
            self.assertIn(url.netloc, {"www.openstreetmap.org", "www.google.com",
                                       "www.mapillary.com", "ngmdb.usgs.gov", "api.panoramax.xyz"})
            self.assertNotIn("key", parse_qs(url.query))

    def test_viewpoints_and_map_centers(self):
        urls = {row["title"]: urlsplit(row["url"]) for row in context_links.links(38.5, -98.3)}
        osm = urls["OpenStreetMap"]
        self.assertEqual(parse_qs(osm.query), {"mlat": ["38.500000"], "mlon": ["-98.300000"]})
        self.assertEqual(osm.fragment, "map=19/38.500000/-98.300000")
        self.assertEqual(parse_qs(urls["Google Street View"].query),
                         {"api": ["1"], "map_action": ["pano"], "viewpoint": ["38.500000,-98.300000"]})
        self.assertEqual(parse_qs(urls["Google Maps satellite"].query),
                         {"api": ["1"], "map_action": ["map"], "center": ["38.500000,-98.300000"],
                          "basemap": ["satellite"], "zoom": ["19"]})
        self.assertEqual(parse_qs(urls["Mapillary"].query),
                         {"lat": ["38.500000"], "lng": ["-98.300000"], "z": ["17"]})
        self.assertEqual(parse_qs(urls["Panoramax"].query),
                         {"focus": ["map"], "map": ["17/38.500000/-98.300000"]})
        self.assertEqual(urls["USGS topoView"].fragment, "15/38.500000/-98.300000")

    def test_invalid_input_cannot_build_links(self):
        for lat, lng in [(None, None), ("1&url=bad", 1), (True, -80), (91, 0), (0, -181),
                         (float("nan"), 0), (0, float("inf"))]:
            with self.subTest(lat=lat, lng=lng), self.assertRaises(ValueError):
                context_links.links(lat, lng)


if __name__ == "__main__":
    unittest.main()
