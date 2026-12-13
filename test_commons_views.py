"""Offline synthetic Commons API, licensing and original JPEG tests."""
from hashlib import sha1
from io import BytesIO
import unittest
from unittest.mock import MagicMock, patch

from PIL import Image
import requests

if __package__:
    from . import commons_views as commons
else:
    import commons_views as commons


def jpeg(orientation=1, blank=False):
    im = Image.new("RGB", (1000, 900))
    if not blank:
        im.paste("white", (0, 0, 500, 900))
    exif = Image.Exif()
    exif[274] = orientation
    buf = BytesIO()
    im.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


def page(data, title="Hotel entrance", **fields):
    meta = dict(Artist="<b>Test &amp; Co</b>", LicenseShortName="CC BY-SA 4.0",
                LicenseUrl="https://creativecommons.org/licenses/by-sa/4.0/",
                DateTimeOriginal="Taken on 15 November 2023, 12:00:00",
                GPSLatitude="40", GPSLongitude="-70", ImageDescription="Example")
    meta.update(fields)
    info = dict(mime="image/jpeg", sha1=sha1(data).hexdigest(), width=1000, height=900,
                size=len(data), url="https://upload.wikimedia.org/wikipedia/commons/a/ab/Test.jpg",
                extmetadata={k: {"value": v} for k, v in meta.items()})
    return dict(ns=6, pageid=1, title=f"File:{title}.jpg", imageinfo=[info])


class CommonsTest(unittest.TestCase):
    def setUp(self):
        session = patch.object(commons.requests, "Session")
        self.get = session.start().return_value.__enter__.return_value.get
        self.addCleanup(session.stop)
        self.data = jpeg()

    def run_query(self, *pages, payload=None):
        api = MagicMock(status_code=200)
        api.json.return_value = {"query": {"pages": list(pages)}}
        response = MagicMock(status_code=200)
        response.__enter__.return_value = response
        response.iter_content.return_value = [self.data if payload is None else payload]
        self.get.side_effect = [api, response]
        return list(commons.iter_views(40, -70))

    def test_live_contract_without_network(self):
        row = page(self.data)
        view, = self.run_query(page(self.data, "Hotel"), row)
        self.assertEqual(view["image"].size, (1000, 900))
        self.assertEqual(view["image"].mode, "RGB")
        self.assertEqual(view["date"], "2023-11-15")
        self.assertEqual(view["credit"], "Test & Co · Hotel entrance.jpg")
        self.assertEqual(view["source_url"], "https://commons.wikimedia.org/?curid=1")
        self.assertEqual(view["license_url"], "https://creativecommons.org/licenses/by-sa/4.0/")
        self.assertEqual(self.get.call_count, 2)
        params = self.get.call_args_list[0].kwargs["params"]
        self.assertEqual((params["ggsradius"], params["ggsnamespace"]), (100, 6))
        self.assertFalse(self.get.call_args.kwargs["allow_redirects"])

    def test_exclude_missing_or_conflicting_rights(self):
        for changes in ({"Artist": ""}, {"LicenseShortName": "CC BY-NC 4.0"},
                        {"LicenseShortName": "CC BY 4.0"}, {"Restrictions": "personality"},
                        {"LicenseUrl": "https://creativecommons.org.invalid/licenses/by-sa/4.0"},
                        {"ImageDescription": "Please credit and link back to our site"}):
            self.assertIsNone(commons._candidate(page(self.data, **changes), 40, -70))
        url = "http://creativecommons.org/publicdomain/zero/1.0/deed.en"
        self.assertEqual(commons._license("CC0", url), "https://creativecommons.org/publicdomain/zero/1.0/")

    def test_reject_bad_dates_geotags_and_subjects_before_downloading(self):
        rows = [page(self.data, title) for title in
                ("Hotel interior", "Aerial storefront", "Sculpture", "Concert at theatre", "Landscape")]
        rows += [page(self.data, GPSLatitude="40.001"), page(self.data, GPSLongitude="nan"),
                 page(self.data, DateTimeOriginal="2025-02-31"), page(self.data, DateTimeOriginal=""),
                 page(self.data, DateTimeOriginal="1900-01-01"), {}, None]
        self.assertEqual(self.run_query(*rows), [])
        self.assertEqual(self.get.call_count, 1)

    def test_reject_untrusted_urls_and_oversize_files(self):
        for override in ({"url": "https://other.example/wikipedia/commons/f.jpg"},
                         {"width": 5000, "height": 4001}, {"size": 20_000_000}):
            row = page(self.data)
            row["imageinfo"][0].update(override)
            self.assertIsNone(commons._candidate(row, 40, -70))

    def test_skip_events_and_small_details_before_download(self):
        rows = [
            page(self.data, "Artist at the North Street Entry"),
            page(self.data, "Local forum building-community-networks"),
            page(self.data, "Seminar at Downtown Hotel"),
            page(self.data, "Performing at Riverside Theatre"),
            page(self.data, "Club awards", Categories="Hotels|Group_photos"),
            page(self.data, "Old shop", Categories="Doorstep mosaics in Europe"),
            page(self.data, "Sidewalk art near a bank"),
            page(self.data, "Close-up of a doorknob", Categories="Hotel entrances"),
            page(self.data, "Cafe", ImageDescription="Detail of the menu at a restaurant"),
        ]
        self.assertEqual(self.run_query(*rows), [])
        self.assertEqual(self.get.call_count, 1)

    def test_keep_exterior_views_and_contextual_detail(self):
        for title, categories in (
            ("Main entry", "Town centre"),
            ("Close-up of front door and storefront", "Shops"),
            ("Street entrance to meeting rooms", "Hotels"),
            ("Old Meeting House", "Historic buildings"),
            ("Theatre facade", "Music venues"),
            ("Old school building", "Town centre"),
            ("Market Square", "Historic office buildings"),
        ):
            with self.subTest(title=title):
                row = page(self.data, title, Categories=categories)
                self.assertIsNotNone(commons._candidate(row, 40, -70))

    def test_reject_blank_corrupt_or_changed_bytes(self):
        for data in (jpeg(blank=True), b"invalid"):
            with self.assertRaises(commons.CommonsUnavailable):
                self.run_query(page(data), payload=data)
        altered = b"x" + self.data[1:]
        with self.assertRaises(commons.CommonsUnavailable):
            self.run_query(page(self.data), payload=altered)

    def test_exif_orientation_is_disclosed(self):
        data = jpeg(orientation=6)
        row = page(data)
        row["imageinfo"][0].update(width=900, height=1000)
        view, = self.run_query(row, payload=data)
        self.assertEqual(view["image"].size, (900, 1000))
        self.assertIn("EXIF", view["modification"])

    def test_invalid_inputs_and_unavailable_api(self):
        with self.assertRaises(ValueError):
            list(commons.iter_views(float("nan"), 0))
        self.assertEqual(list(commons.iter_views(40, -70, 0)), [])
        self.get.assert_not_called()
        self.get.side_effect = requests.Timeout
        with self.assertRaises(commons.CommonsUnavailable):
            list(commons.iter_views(40, -70))
        self.get.assert_called_once()

    def test_multi_author_default_pin_filtered_before_subject_checks(self):
        rows = [page(self.data, Artist="Alex"), page(self.data, "Interior", Artist="Blair",
                                                    GPSLatitude="40.000000")]
        self.assertEqual(self.run_query(*rows), [])
        self.get.assert_called_once()
        # Do not group nearby but different tags by rounding.
        distinct = page(self.data, Artist="Casey", GPSLatitude="40.000001")
        view, = self.run_query(*rows, distinct)
        self.assertEqual(view["lat"], 40.000001)

    def test_default_pin_even_with_one_author_but_allow_small_sequences(self):
        repeated = [dict(page(self.data), pageid=i + 1) for i in range(43)]
        other = [page(self.data, "Interior", GPSLatitude="40.0001") for _ in range(7)]
        self.assertEqual(self.run_query(*repeated, *other), [])
        self.get.assert_called_once()
        self.assertEqual(len(self.run_query(*repeated[:2])), 1)

    def test_empty_search_and_provider_failure_differ(self):
        for body in ({"batchcomplete": True}, {"query": {"pages": []}}):
            self.get.return_value.status_code = 200
            self.get.return_value.json.return_value = body
            self.assertEqual(list(commons.iter_views(40, -70)), [])
        for status, body in ((403, {}), (503, {}), (200, {"error": {"code": "maxlag"}}),
                             (200, {"query": {"pages": None}}), (200, {})):
            self.get.return_value.status_code = status
            self.get.return_value.json.return_value = body
            with self.subTest(status=status, body=body), self.assertRaises(commons.CommonsUnavailable):
                list(commons.iter_views(40, -70))

    def test_failed_downloads_and_partial_success(self):
        api = MagicMock(status_code=200)
        api.json.return_value = {"query": {"pages": [page(self.data), page(jpeg(blank=True))]}}
        def media(status):
            response = MagicMock(status_code=status)
            response.__enter__.return_value = response
            response.iter_content.return_value = [self.data]
            return response
        for failures in ([requests.Timeout], [media(429)], [media(404), media(404)]):
            self.get.side_effect = [api, *failures]
            with self.assertRaises(commons.CommonsUnavailable):
                list(commons.iter_views(40, -70))
        self.get.side_effect = [api, media(200), requests.Timeout]
        self.assertEqual(len(list(commons.iter_views(40, -70))), 1)


if __name__ == "__main__":
    unittest.main()
