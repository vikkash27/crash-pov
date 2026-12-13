"""Synthetic offline tests. No case inputs, network or real tile cache."""
import gzip
import io
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import prepare_map as demo


def _layer(name):
    data = bytes([10, len(name)]) + name + b"\x78\x02"
    return bytes([26, len(data)]) + data


TILE = _layer(b"building") + _layer(b"transportation")
TEMPLATE = "https://tiles.openfreemap.org/planet/20261122_124456_pt/{z}/{x}/{y}.pbf"
NAME = "14-4824-6157.pbf"


class Response:
    def __init__(self, data, status=200):
        self.status_code = status
        self.raw = self
        self.body = io.BytesIO(data)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.body.close()

    def read(self, amount, *, decode_content):
        assert not decode_content
        return self.body.read(amount)


class DemoMapTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.directory = self.root / ".cache" / "demo-map"
        root = patch.object(demo, "_ROOT", self.root)
        root.start()
        self.addCleanup(root.stop)
        http = patch.object(demo.requests.Session, "get", autospec=True)
        self.http = http.start()
        self.addCleanup(http.stop)
        self.template = TEMPLATE
        self.body = gzip.compress(TILE)
        self.http.side_effect = self.fetch

    def fetch(self, session, url, **kwargs):
        self.assertIn("Sightline", session.headers["User-Agent"])
        self.assertFalse(kwargs["allow_redirects"])
        self.assertTrue(kwargs["stream"])
        if url == demo._PLANET:
            return Response(json.dumps({"maxzoom": 14, "tiles": [self.template]}).encode())
        self.assertRegex(url, r"^https://tiles\.openfreemap\.org/planet/20261122_124456_pt/"
                              r"14/482[345]/615[678]\.pbf$")
        return Response(self.body)

    def test_maplibre_source_matches_public_xyz_grid(self):
        source = demo.SOURCE
        self.assertEqual(source["minzoom"], 14)
        self.assertEqual(source["maxzoom"], 14)
        self.assertIn("openstreetmap.org/copyright", source["attribution"])
        self.assertIn("openmaptiles.org", source["attribution"])
        self.assertIn("openfreemap.org", source["attribution"])
        west, south, east, north = source["bounds"]
        x = lambda lng: int((lng + 180) / 360 * 16384)
        y = lambda lat: int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) * 8192)
        self.assertEqual((x(-73.98455), y(40.74847)), (4824, 6157))
        urls = {source["tiles"][0].format(z=14, x=i, y=j)
                for i in range(x(west), x(east - 1e-8) + 1)
                for j in range(y(north), y(south) + 1)}
        self.assertEqual(urls, {"/demo-map/" + name for name in demo._TILES})

    def test_one_time_download_and_repair(self):
        self.assertFalse(demo.ready())
        self.assertFalse(self.directory.exists())
        self.assertEqual(demo.prepare(), 9)
        self.assertTrue(demo.ready())
        self.assertEqual(demo.read_tile(NAME), TILE)
        self.assertEqual(demo.prepare(), 0)
        self.assertEqual(self.http.call_count, 10)
        (self.directory / NAME).write_bytes(TILE[:-1])
        self.assertFalse(demo.ready())
        self.body = TILE
        self.assertEqual(demo.prepare(), 1)
        self.assertEqual(self.http.call_count, 12)
        self.assertTrue(demo.ready())

    def test_untrusted_urls_and_redirects(self):
        for target in [TEMPLATE.replace(".org/", ".org.example.com/"),
                       TEMPLATE.replace("_pt/", "_pt/../"), TEMPLATE + "?x=1",
                       TEMPLATE.replace("https:", "http:")]:
            self.template = target
            with self.assertRaises(ValueError):
                demo.prepare()
        self.assertEqual(self.http.call_count, 4)
        self.http.side_effect = None
        self.http.return_value = Response(b"", status=302)
        with self.assertRaises(ValueError):
            demo.prepare()
        self.assertFalse(demo.ready())

    def test_refuses_invalid_payloads(self):
        with patch.object(demo, "_MAX", 128):
            for self.body in (b"", b"<html>", TILE[:-1], b"\x1a\x80",
                              b"A" * 129, gzip.compress(b"B" * 129)):
                with self.assertRaises(ValueError):
                    demo.prepare()
                self.assertFalse(list(self.directory.iterdir()))

    def test_no_directory_escape_or_link_following(self):
        outside = self.root / "unrelated"
        outside.mkdir()
        (self.root / ".cache").symlink_to(outside)
        with self.assertRaises(OSError):
            demo.prepare()
        self.http.assert_not_called()
        (self.root / ".cache").unlink()
        self.directory.mkdir(parents=True)
        target = outside / NAME
        target.write_bytes(TILE + _layer(b"other"))
        (self.directory / NAME).symlink_to(target)
        for name in (NAME, "../" + NAME, str(target), "14-4822-6157.pbf", NAME + "\x00"):
            self.assertIsNone(demo.read_tile(name))
        demo.prepare()
        self.assertEqual(target.read_bytes(), TILE + _layer(b"other"))
        self.assertEqual(demo.read_tile(NAME), TILE)
