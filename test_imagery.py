"""Offline, synthetic fixtures. Run with python3 -m unittest test_imagery."""

import unittest
from io import BytesIO
from unittest.mock import MagicMock, Mock, patch

import requests
from PIL import Image

if __package__:
    from . import imagery as kv
else:
    import imagery as kv


def row(n=1, **changes):
    fixture = {
        "id": str(n),
        "projection": "PLANE",
        "visibility": "public",
        "status": "active",
        "sequenceId": "17",
        "sequenceIndex": str(n),
        "user": {"username": "demo"},
        "shotDate": "2025-03-01 02:03:04",
        "heading": "42",
        "lat": "40",
        "lng": "-74",
        "imageProcUrl": f"https://cdn.kartaview.org/demo-{n}",
    }
    return dict(fixture, **changes)


def encode(image):
    data = BytesIO()
    image.save(data, format="PNG")
    return data.getvalue()


def frame():
    image = Image.new("RGB", (960, 540), "white")
    image.paste("black", (0, 350, 960, 540))
    return encode(image)


def metadata(rows):
    response = Mock(status_code=200)
    response.json.return_value = {"status": {"apiCode": 600}, "result": {"data": rows}}
    return response


class ImageryTest(unittest.TestCase):
    def setUp(self):
        stub = patch.object(kv.requests, "get")
        self.get = stub.start()
        self.addCleanup(stub.stop)

    def test_zero_limit_bad_location(self):
        self.assertEqual(list(kv.iter_views(40, -74, 0)), [])
        for lat, lng in [(float("nan"), 1), (91, 0), (0, -181)]:
            with self.assertRaises(ValueError):
                list(kv.iter_views(lat, lng))
        self.get.assert_not_called()

    def test_metadata_timeout_and_provider_error_are_reported(self):
        self.get.side_effect = requests.Timeout
        with self.assertRaises(kv.KartaViewUnavailable):
            list(kv.iter_views(40, -74))
        self.assertEqual(self.get.call_count, 2)
        self.get.side_effect = None
        self.get.return_value = Mock(status_code=200)
        self.get.return_value.json.return_value = {
            "status": {"apiCode": 401},
            "result": {"data": [row()]},
        }
        with self.assertRaises(kv.KartaViewUnavailable):
            list(kv.iter_views(40, -74))

    def test_clean_empty_and_ineligible_results_are_sparse(self):
        for rows in ([], [row(visibility="private"), row(lat=41)]):
            self.get.return_value = metadata(rows)
            self.assertEqual(list(kv.iter_views(40, -74)), [])
        self.assertEqual(self.get.call_count, 4)

    def test_failed_query_then_empty_fallback_is_unavailable(self):
        self.get.side_effect = [Mock(status_code=500), metadata([])]
        with self.assertRaises(kv.KartaViewUnavailable):
            list(kv.iter_views(40, -74))

    def test_all_cdn_downloads_http_500_are_reported_with_bounded_attempts(self):
        rows = [row(i, lat=40 + (i - 9) * 0.00009) for i in range(18)]
        outage = MagicMock()
        outage.__enter__.return_value.status_code = 500
        response = metadata(rows)
        self.get.side_effect = lambda url, **kwargs: response if url == kv._API else outage
        with self.assertRaises(kv.KartaViewUnavailable):
            list(kv.iter_views(40, -74, 10))
        self.assertGreater(outage.__enter__.call_count, 0)
        # Four failed downloads on this route, plus up to three already queued.
        self.assertLessEqual(outage.__enter__.call_count, 7)

    def test_metadata_fallback_and_partial_downloads_preserve_valid_views(self):
        self.get.side_effect = [
            requests.Timeout,
            metadata([row(), row(2, lat=40.0002), row(3, lat=40.0004)]),
        ]
        with patch.object(kv, "_download", side_effect=lambda p: frame() if p.id == "2" else None):
            results = list(kv.iter_views(40, -74, 3))
        self.assertEqual([v["id"] for v in results], ["kv-2-front"])

    def test_quality_rejection_alone_is_not_an_outage(self):
        self.get.return_value = metadata([row()])
        blank = encode(Image.new("RGB", (960, 540), "grey"))
        with patch.object(kv, "_download", return_value=blank):
            self.assertEqual(list(kv.iter_views(40, -74, 1)), [])

    def test_only_public_active_nearby_frames(self):
        for bad in [
            None,
            {},
            row(visibility="private"),
            row(status="inactive"),
            row(lat="40.00091", distance="0.00"),
            row(lng="nan"),
            row(imageProcUrl=None),
            row(projection="UNKNOWN"),
        ]:
            self.assertIsNone(kv._photo(bad, 40, -74))
        inside = kv._photo(row(lat="40.00089", heading="", shotDate="unknown"), 40, -74)
        self.assertTrue(98 < inside.distance < 100)
        self.assertIsNone(inside.heading)
        self.assertEqual(inside.date, "")

    def test_processed_cdn_only(self):
        for url in ["http://cdn.kartaview.org/raw", "https://cdn.kartaview.org.example/"]:
            self.assertIsNone(kv._download(kv._photo(row(imageProcUrl=url), 40, -74)))
        self.get.assert_not_called()
        self.get.side_effect = requests.Timeout
        self.assertIsNone(kv._download(kv._photo(row(), 40, -74)))
        self.assertFalse(self.get.call_args.kwargs["allow_redirects"])

    def test_decode_failure_blank_and_too_small(self):
        photo = kv._photo(row(), 40, -74)
        for data in [
            None,
            b"not an image",
            frame()[:50],
            encode(Image.new("RGB", (1000, 700), "grey")),
            encode(Image.new("RGB", (120, 70))),
        ]:
            self.assertEqual(kv._views(photo, data), [])

    def test_panorama_projects_both_sides_and_preserves_attribution(self):
        # Distinct halves and horizon test left/right direction and upward pitch.
        pano = Image.new("RGB", (3600, 1800), "white")
        pano.paste("red", (0, 0, 1800, 900))
        pano.paste("blue", (1800, 0, 3600, 900))
        data = encode(pano)
        with (
            patch.object(kv, "_metadata", return_value=[row(projection="SPHERE")]),
            patch.object(kv, "_download", return_value=data),
        ):
            left, right = list(kv.iter_views(40, -74, 2))
            self.assertEqual(len(list(kv.iter_views(40, -74, 1))), 1)
        self.assertEqual(left["image"].getpixel((400, 240)), (255, 0, 0))
        self.assertEqual(right["image"].getpixel((400, 240)), (0, 0, 255))
        self.assertEqual(right["image"].getpixel((400, 450)), (255, 255, 255))
        self.assertIsNone(left["heading"])
        self.assertNotEqual(left["id"], right["id"])
        self.assertEqual(left["source_url"], "https://kartaview.org/details/17/1/track-info")
        self.assertEqual(left["license_url"], "https://creativecommons.org/licenses/by-sa/4.0/")
        self.assertEqual(left["credit"], "© Grab and KartaView Contributors · demo")
        self.assertIn("panorama", left["modification"])

    def test_missing_first_frame_recovers_adjacent_keeps_creator(self):
        def photos(**params):
            if "nwLat" in params:
                return []
            if "lat" in params:
                self.assertEqual(params["radius"], 100)
                return [row()]
            self.assertEqual(params["sequenceId"], "17")
            self.assertLessEqual(params["itemsPerPage"], 150)
            return [
                row(),
                row(2, lat=40.0004, user=None),
                row(3, lat=40.004),
                row(4, lat=40.000405),
                row(5, lat=40.0008, sequenceId="18"),
            ]

        with (
            patch.object(kv, "_metadata", side_effect=photos),
            patch.object(kv, "_download", side_effect=lambda p: frame() if p.id != "1" else None),
        ):
            (result,) = list(kv.iter_views(40, -74, 4))
        self.assertEqual(result["id"], "kv-2-front")
        self.assertEqual(result["heading"], 42)
        self.assertEqual(result["date"], "2025-03-01")
        self.assertIn("demo", result["credit"])
        self.assertEqual(result["image"].mode, "RGB")
        self.assertEqual(result["image"].size, (960, 540))

    def test_bbox_uses_all_positions_but_rechecks_distance(self):
        # Last point is in the box corner but outside the permitted circle.
        data = [
            row(),
            row(2, lat=40.0004),
            row(3, lat=39.9995),
            row(4, lat=40.0008, lng=-73.999),
            row(5, visibility="private"),
        ]
        with (
            patch.object(kv, "_metadata", return_value=data) as query,
            patch.object(kv, "_download", return_value=frame()),
        ):
            results = list(kv.iter_views(40, -74, 4))
        query.assert_called_once()
        params = query.call_args.kwargs
        self.assertTrue(params["seLat"] < 40 < params["nwLat"])
        self.assertTrue(params["nwLng"] < -74 < params["seLng"])
        self.assertEqual({v["id"] for v in results}, {"kv-1-front", "kv-2-front", "kv-3-front"})

    def test_saturated_box_adds_other_routes_and_deduplicates(self):
        pages = [[row()] * 150, [row(), row(2, sequenceId="18"), row(3, lng=-73.99)]]
        with patch.object(kv, "_metadata", side_effect=pages) as query:
            self.assertEqual(set(kv._local_photos(40, -74)), {"1", "2"})
        self.assertEqual(query.call_count, 2)
        self.assertEqual(query.call_args.kwargs["radius"], 100)

    def test_daylight_beats_dark_capture_at_same_position(self):
        daytime = kv._photo(row(shotDate="2023-01-01 17:00:00"), 40, -74)
        night = kv._photo(row(shotDate="2023-01-01 04:00:00"), 40, -74)
        self.assertGreater(kv._score(daytime, []), kv._score(night, []))

    def test_inverted_dashcam_disclosed(self):
        im = Image.open(BytesIO(frame())).transpose(Image.Transpose.ROTATE_180)
        (view,) = kv._views(kv._photo(row(), 40, -74), encode(im))
        self.assertEqual(view["modification"], "Rotated 180°")
        self.assertEqual(view["image"].getpixel((50, 10)), (255, 255, 255))


if __name__ == "__main__":
    unittest.main()
