"""Mapillary link provider checks using synthetic responses. No credentials or network."""

import json
import unittest
from unittest.mock import mock_open, patch
from urllib.parse import parse_qs, urlsplit

import requests

if __package__:
    from . import mapillary_views as mly
else:
    import mapillary_views as mly


def row(n=1, lat=40, lng=-74, **fields):
    return {
        "id": str(n),
        "geometry": {"type": "Point", "coordinates": [lng, lat]},
        "captured_at": 1704067200000,
        "camera_type": "perspective",
        "creator": {"username": "example.contributor"},
        "compass_angle": 37.5,
        **fields,
    }


class MapillaryTests(unittest.TestCase):
    def setUp(self):
        self.settings = {"MAPILLARY_REVIEW": "1", "MAPILLARY_TOKEN": "fixture|client"}
        self.enterContext(patch.object(mly.os, "getenv", side_effect=self.settings.get))
        self.read = self.enterContext(patch.object(mly.Path, "open", mock_open(read_data="")))
        self.get = self.enterContext(patch.object(mly.requests, "get"))
        self.response = self.get.return_value.__enter__.return_value
        self.response.status_code = 200
        self.rows(row())

    def rows(self, *entries):
        self.response.iter_content.return_value = [json.dumps({"data": entries}).encode()]

    def test_opt_in_and_token_both_required(self):
        self.settings.pop("MAPILLARY_REVIEW")
        self.assertEqual(mly.review_links(40, -74), [])
        self.read.assert_not_called()
        self.settings.clear()
        self.settings["MAPILLARY_REVIEW"] = "1"
        self.assertEqual(mly.review_links(40, -74), [])
        self.settings["MAPILLARY_TOKEN"] = "bad\nheader"
        self.assertEqual(mly.review_links(40, -74), [])
        self.get.assert_not_called()

    def test_local_token_only_if_enabled_and_env_absent(self):
        self.settings.pop("MAPILLARY_TOKEN")
        contents = 'UNRELATED=ignored\nMAPILLARY_TOKEN="fixture|local"\n'
        with patch.object(mly.Path, "open", mock_open(read_data=contents)):
            self.assertEqual(len(mly.review_links(40, -74)), 1)
            self.assertEqual(
                self.get.call_args.kwargs["headers"], {"Authorization": "OAuth fixture|local"}
            )

    def test_zero_limit_invalid_input_and_map_link_make_no_request(self):
        link = urlsplit(mly.map_url(40, -74))
        self.assertEqual(link.hostname, "www.mapillary.com")
        self.assertEqual(
            parse_qs(link.query), {"lat": ["40.000000"], "lng": ["-74.000000"], "z": ["18"]}
        )
        self.assertEqual(mly.review_links(40, -74, limit=0), [])
        for a, b in ((91, 0), (0, -181), (float("nan"), 0)):
            with self.assertRaises(ValueError):
                mly.review_links(a, b)
            with self.assertRaises(ValueError):
                mly.map_url(a, b)
        self.get.assert_not_called()

    def test_detector_input_remains_empty_even_when_enabled(self):
        self.assertEqual(list(mly.iter_views(40, -74)), [])
        self.get.assert_not_called()

    def test_authorized_metadata_request_only(self):
        self.rows(row(1234, thumb_original_url="https://example.org/unused", extra="fixture|client"))
        (item,) = mly.review_links(40, -74)
        self.get.assert_called_once()
        self.assertEqual(self.get.call_args.args, ("https://graph.mapillary.com/images",))
        args = self.get.call_args.kwargs
        self.assertEqual(args["headers"], {"Authorization": "OAuth fixture|client"})
        self.assertFalse(args["allow_redirects"])
        self.assertLessEqual(sum(args["timeout"]), 6)
        params = args["params"]
        self.assertNotIn("fixture", str(params))
        self.assertNotIn("thumb", params["fields"])
        west, south, east, north = map(float, params["bbox"].split(","))
        self.assertTrue(west < -74 < east and south < 40 < north)
        self.assertLess((east - west) * (north - south), 0.01)
        self.assertEqual(item["source_url"], "https://www.mapillary.com/app/?pKey=1234&focus=photo")
        self.assertEqual(item["credit"], "example.contributor")
        self.assertEqual(item["license_url"], "https://creativecommons.org/licenses/by-sa/4.0/")
        self.assertEqual(item["date"], "2024-01-01")
        self.assertEqual(item["heading"], 37.5)
        self.assertFalse(item["inference_allowed"])
        self.assertNotIn("image", item)
        self.assertNotIn("fixture", str(item))
        self.assertNotIn("unused", str(item))

    def test_radius_order_dedup_and_limit(self):
        self.rows(
            row(1),
            row(2, lat=40.00003, camera_type="spherical"),
            row(2, lat=40.0007),
            row(3, lat=40.0008),
            row(4, lat=40.001),
            row(5, lat=39.9996),
        )
        links = mly.review_links(40, -74)
        self.assertEqual([v["id"] for v in links], ["mly-2", "mly-5", "mly-3"])
        self.assertTrue(links[0]["is_pano"])
        self.assertIsNone(links[0]["heading"])
        self.assertEqual(len(mly.review_links(40, -74, limit=1)), 1)

    def test_malformed_rows_and_no_untrusted_url(self):
        self.rows(
            None,
            {},
            row(1, lat=float("nan")),
            row("1&foo=2"),
            row(3, geometry={"type": "LineString"}),
            row(4, creator={"username": "bad/path<script>"}),
        )
        (link,) = mly.review_links(40, -74)
        self.assertEqual(link["credit_url"], "")
        self.assertEqual(link["id"], "mly-4")

    def test_timeout_rate_limit_redirect_invalid_payload_fail_closed(self):
        for code in (302, 401, 429, 500):
            self.response.status_code = code
            self.assertEqual(mly.review_links(40, -74), [])
        self.response.status_code = 200
        for payload in (b"not json", b"{}", b'{"error":{},"data":[]}', b"x" * 524289):
            self.response.iter_content.return_value = [payload]
            self.assertEqual(mly.review_links(40, -74), [])
        self.get.side_effect = requests.Timeout("fixture|client")
        self.assertEqual(mly.review_links(40, -74), [])
        self.assertEqual(self.get.call_count, 9)


if __name__ == "__main__":
    unittest.main()
