"""Synthetic images only. Never open a key file or make external requests."""

import io
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from email.message import Message
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from PIL import Image

import street_frame
from engine import Case, Engine


def _image(size=(640, 400), fmt="JPEG"):
    out = io.BytesIO()
    Image.new("RGB", size, "blue").save(out, format=fmt, comment=b"mock marker")
    return out.getvalue()


def _response(data, status=200, mime="image/jpeg"):
    headers = Message()
    headers["Content-Type"] = mime
    headers["Content-Length"] = str(len(data))
    return Mock(status=status, headers=headers, read1=io.BytesIO(data).read1)


class StreetFrameTests(unittest.TestCase):
    def setUp(self):
        self.engine = Engine(model="manual", contacts=False)
        self.case = self.engine.active = Case(self.engine, "live", 0, 0)
        key = patch.object(
            street_frame.street_availability, "_key", return_value="dummy"
        )
        self.key = key.start()
        self.addCleanup(key.stop)
        network = patch.object(street_frame.http.client, "HTTPSConnection")
        self.https = network.start()
        self.addCleanup(network.stop)
        self.conn = self.https.return_value
        self.raw = _image()
        self.conn.getresponse.side_effect = lambda: _response(self.raw)

    def test_exact_bytes_and_server_parameters_no_case_media(self):
        out = street_frame.get(self.case, 315, -10)
        self.assertEqual(out, self.raw)
        self.https.assert_called_once_with("maps.googleapis.com", timeout=7)
        method, path = self.conn.request.call_args.args
        self.assertEqual(method, "GET")
        self.assertEqual(urlsplit(path).path, "/maps/api/streetview")
        self.assertEqual(
            parse_qs(urlsplit(path).query),
            {
                "heading": ["315"],
                "pitch": ["-10"],
                "return_error_code": ["true"],
                "size": ["640x400"],
                "key": ["dummy"],
                "radius": ["50"],
                "fov": ["90"],
                "source": ["outdoor"],
                "location": ["0.0000000,0.0000000"],
            },
        )
        self.assertEqual(
            self.conn.request.call_args.kwargs["headers"]["Cache-Control"], "no-store"
        )
        self.conn.close.assert_called_once()
        self.assertFalse(self.case.images or self.case.thumbs or self.case.frames)
        self.assertFalse(
            any(isinstance(v, (bytes, bytearray)) for v in vars(self.case).values())
        )

    def test_no_cache_and_eight_call_cap(self):
        for i in range(8):
            self.assertEqual(
                street_frame.get(self.case, 45 * i, [-10, 0, 10, 20][i % 4]), self.raw
            )
        with self.assertRaisesRegex(ValueError, "eight"):
            street_frame.get(self.case, 0, 0)
        self.assertEqual(self.conn.request.call_count, 8)

    def test_invalid_inputs_never_bill(self):
        for bad in [False, 0.0, None, "45", -45, 15, 360, [], {}]:
            with self.assertRaises(ValueError):
                street_frame.get(self.case, bad, 0)
        for bad in [True, 0.0, "10", -20, 5, 30, None]:
            with self.assertRaises(ValueError):
                street_frame.get(self.case, 0, bad)
        for field, value in [
            ("mode", "sample"),
            ("lat", float("nan")),
            ("lng", 181),
            ("lat", True),
        ]:
            with patch.object(self.case, field, value), self.assertRaises(ValueError):
                street_frame.get(self.case, 0, 0)
        with patch.object(self.engine, "active", None), self.assertRaises(ValueError):
            street_frame.get(self.case, 0, 0)
        self.key.assert_not_called()
        self.key.return_value = ""
        with self.assertRaisesRegex(ValueError, "not configured"):
            street_frame.get(self.case, 0, 0)
        self.https.assert_not_called()

    def test_failures_consume_budget_and_never_echo_provider_details(self):
        self.conn.getresponse.side_effect = [
            TimeoutError("dummy-key"),
            _response(self.raw, 302),
            _response(b"dummy-key", 404),
            _response(self.raw, mime="text/html"),
            _response(_image((100, 100))),
            _response(_image(fmt="PNG")),
            _response(self.raw[:-2]),
            _response(b"x" * (street_frame._MAX_BYTES + 1)),
        ]
        for _ in range(8):
            with self.assertRaisesRegex(ValueError, "unavailable") as err:
                street_frame.get(self.case, 0, 0)
            self.assertNotIn("dummy", str(err.exception))
        with self.assertRaisesRegex(ValueError, "eight"):
            street_frame.get(self.case, 0, 0)
        self.assertEqual(self.conn.request.call_count, 8)
        self.assertEqual(self.conn.close.call_count, 8)

    def test_streaming_size_limit_even_without_length(self):
        response = _response(b"x" * (street_frame._MAX_BYTES + 1))
        del response.headers["Content-Length"]
        self.conn.getresponse.side_effect = [response]
        with self.assertRaisesRegex(ValueError, "unavailable"):
            street_frame.get(self.case, 45, 20)

    def test_concurrent_rejection_cancellation_and_stale_reply(self):
        entered, release = threading.Event(), threading.Event()

        def wait():
            entered.set()
            self.assertTrue(release.wait(3))
            return _response(self.raw)

        self.conn.getresponse.side_effect = wait
        with ThreadPoolExecutor(2) as pool:
            first = pool.submit(street_frame.get, self.case, 90, 10)
            try:
                self.assertTrue(entered.wait(1))
                second = pool.submit(street_frame.get, self.case, 135, 10)
                with self.assertRaisesRegex(ValueError, "progress"):
                    second.result(timeout=1)
                self.case.cancel.set()
            finally:
                release.set()
            with self.assertRaises(ValueError):
                first.result(timeout=1)
        with self.assertRaises(ValueError):
            street_frame.get(self.case, 0, 0)
        self.conn.request.assert_called_once()
        self.assertFalse(self.case._street_busy)


if __name__ == "__main__":
    unittest.main()
