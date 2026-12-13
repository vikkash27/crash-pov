"""Exercise companion helpers without a listener, credentials, models or network."""

from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, call, patch

import addresses
import companion_routes as routes
from engine import Case, Engine


class CompanionRoutes(TestCase):
    def setUp(self):
        self.engine = Engine(model="manual", contacts=False)
        self.case = self.engine.active = Case(self.engine, "live", 40.0, -70.0)
        self.google = dict(name="Google-only shop", address="99 Hidden St, Example, MA 02110",
                           phone="contact-only", website="https://private.invalid",
                           source_url="https://places.invalid/hidden", lat=40.0002, lng=-70.0)
        self.case.biz = [self.google.copy()]
        self.shop = dict(name="Example Bakery", address="12 Mock St, Example, MA 02110",
                         source_url="https://shops.invalid/1", lat=40.0001, lng=-70.0,
                         distance=11, phone="omitted", website="https://omitted.invalid")
        self.branch = {key: self.shop[key] for key in ("name", "address", "source_url")}
        self.branch.update(provider="tavily", independent=True)
        stack = ExitStack()
        self.addCleanup(stack.close)

        def stub(name):
            return stack.enter_context(patch(name))

        self.http = stub("requests.sessions.Session.request")
        self.http.side_effect = AssertionError("Unexpected external request")
        self.lookup = stub("open_business.lookup")
        self.lookup.return_value = [self.shop.copy()]
        self.search = stub("web_sources.search")
        self.search.return_value = [{"url": "https://bakery.invalid/branch"}]
        self.street = stub("street_availability.check")
        self.street.return_value = {"status": "unavailable"}
        self.mapillary = stub("mapillary_views.review_links")
        self.mapillary.return_value = [{"url": "https://viewer.invalid/1"}]
        stub("mapillary_views.review_enabled").return_value = False
        self.scan = stub("second_look.run")
        self.scan.return_value = {"added": 1}
        self.addCleanup(self.http.assert_not_called)

    def get(self, path):
        handler = Mock(spec=["send"])
        self.assertTrue(routes.get(handler, path, self.engine))
        handler.send.assert_called_once()
        return handler.send.call_args.args[0]

    def post(self, path, **fields):
        return routes.post(path, {"run_id": self.case.id, **fields}, self.engine)

    def test_companion_pages_load_all_their_local_assets(self):
        for path in ('/views','/leads','/recap','/tour','/immersive','/zones','/replay'):
            import re
            page = self.get(path).decode('utf-8')
            for asset in re.findall(r'(?:src|href)="(/[^"]+\.(?:css|js))"', page):
                self.assertTrue(self.get(asset), asset)

    def test_business_check_flags_without_duplicating_contacts_in_payload(self):
        self.case.biz.append(self.google.copy())
        checks = self.get("/api/state")["checks"]
        self.assertEqual(checks["business"]["duplicate_groups"], [[0, 1]])
        self.assertNotIn(self.google["address"], json.dumps(checks))
        self.assertNotIn(self.google["phone"], json.dumps(checks))
        self.assertEqual(len(self.case.biz), 2)

    def test_incident_directory_and_override(self):
        handler = Mock(spec=["send", "path"])
        handler.path = "/api/incident-sources?state=tx"
        self.assertTrue(routes.get(handler, "/api/incident-sources", self.engine))
        result = handler.send.call_args.args[0]
        self.assertEqual(result["state"], "TX")
        # All states, DC and the four additional jurisdictions in the FHWA directory.
        self.assertEqual(result["states"], sorted(routes.agencies.DIRECTORY))
        self.assertEqual(len(set(result["states"]) - {"PR", "GU", "MP", "VI"}), 51)
        self.assertTrue({"DC", "PR", "GU", "MP", "VI"}.issubset(result["states"]))
        self.assertGreater(len(result["sources"]), 3)
        self.assertNotIn("lat", result)
        self.assertNotIn("lng", result)
        self.assertEqual(result["id"], self.case.id)

    def test_outer_ring_is_private_and_separate(self):
        rows = addresses.AddressResults([dict(distance=x) for x in [99,100,100.1,150,151]], partial=True)
        with patch("addresses.lookup_extended",return_value=rows) as query:
            result = self.post("/api/outer-addresses",lat=42,lng=-7)
            query.assert_called_once_with(self.case.lat,self.case.lng)
        self.assertEqual(result["rows"],[dict(distance=100.1),dict(distance=150)])
        self.assertTrue(result["partial"])
        self.assertEqual(self.case.addr,[])
        self.assertEqual(len(self.case.biz),1)

    def test_optional_visual_opinion_needs_consent_and_cannot_approve(self):
        with patch("visual_check.check") as check, patch("visual_check.enabled", return_value=True):
            check.return_value = {"verdict":"unclear","feature":"unknown","model":"test"}
            self.assertEqual(self.get("/api/state")["checks"]["remaining"], 3)
            for consent in (None, "true", 1, False):
                with self.assertRaises(ValueError):
                    self.post("/api/visual-check", consent=consent)
            check.assert_not_called()
            res = self.post("/api/visual-check", consent=True, frame_id="f", detection_id="d",
                            notes="discard", address="discard", image="discard")
            check.assert_called_once_with(self.case, "f", "d")
            self.assertEqual(res["verdict"], "unclear")
            self.assertEqual(self.case.snapshot()["counts"]["confirmed"], 0)

    def test_auto_review_post_is_scoped_and_read_only_in_manual_mode(self):
        self.assertFalse(hasattr(self.case, "_auto_review"))
        self.assertEqual(self.get("/api/state")["auto_review"]["state"], "disabled")
        self.assertFalse(hasattr(self.case, "_auto_review"))
        self.assertEqual(self.post("/api/auto-review")["auto_review"]["state"], "disabled")
        self.scan.assert_not_called()
        self.assertEqual(self.get("/api/state")["counts"]["confirmed"], 0)

    def test_preview_is_public_and_does_not_read_the_current_case(self):
        example = dict(sectors=[{"direction": "N", "photos": 2}], point="discard",
                       id="discard", shops=[self.shop], links=["discard"], running=True)
        with patch.object(Path, "read_text", return_value=json.dumps(example)), \
                patch.object(self.engine, "current", side_effect=AssertionError):
            result = self.get("/api/example")
        self.assertEqual(result, dict(sectors=example["sectors"], id="practice", example=True,
                                      running=False, point="", shops=[], links=[]))
        self.lookup.assert_not_called()

    def test_assets_only_serve_declared_paths_and_inject_hook_once(self):
        with TemporaryDirectory() as directory, patch.object(routes, "BASE", Path(directory)):
            index = routes.BASE / "static/index.html"
            index.parent.mkdir()
            index.write_text("<html><head></head><body></body></html>")
            page = self.get("/")
            self.assertEqual(page.count('src="/review-tools.js"'), 1)
            self.assertLess(page.index("review-tools.js"), page.index("</head>"))
            self.assertNotIn("review-tools.js", index.read_text())
            for path, filename in (("/zones", "companion/zones.html"),
                                   ("/replay/scene.js", "replay/scene.js"),
                                   ("/review-tools.js", "companion/review-tools.js")):
                asset = routes.BASE / filename
                asset.parent.mkdir(exist_ok=True)
                asset.write_bytes(filename.encode())
                self.assertEqual(self.get(path), filename.encode())

    def test_path_traversal_and_unknown_routes_never_open_files(self):
        handler = Mock(spec=["send"])
        with patch.object(Path, "read_bytes", side_effect=AssertionError), \
                patch.object(Path, "read_text", side_effect=AssertionError):
            for path in ("/replay/../engine.py", "/replay/%2e%2e/engine.py",
                         "/zones/../../engine.py", "/static/../engine.py", "/replay/unknown.js"):
                self.assertFalse(routes.get(handler, path, self.engine))
        handler.send.assert_not_called()
        with self.assertRaises(ValueError):
            self.post("/api/unknown")

    def test_each_action_requires_current_live_case_before_provider_access(self):
        sample = Case(self.engine, "sample", None, None)
        stale = Case(self.engine, "live", 40.0, -70.0)
        stale.cancel.set()
        for active, run_id in ((sample, sample.id), (stale, stale.id),
                               (self.case, None), (self.case, "old-run")):
            self.engine.active = active
            for path in routes.POSTS:
                with self.subTest(path=path, mode=active.mode, run_id=run_id):
                    with self.assertRaises(ValueError):
                        routes.post(path, dict(self.branch, run_id=run_id), self.engine)
        for provider in (self.lookup, self.search, self.mapillary, self.street, self.scan):
            provider.assert_not_called()

    def test_sample_and_live_coverage_are_separate(self):
        self.engine.active = Case(self.engine, "sample", None, None)
        preview = self.get("/api/zones")
        self.assertFalse(preview["available"])
        self.assertEqual((preview["point"], preview["links"], preview["sectors"]), ("", [], []))
        self.engine.active = self.case
        live = self.get("/api/zones")
        self.assertTrue(live["available"])
        self.assertEqual(live["id"], self.case.id)
        self.assertEqual(live["point"], "40.000000, -70.000000")
        self.assertEqual(len(live["sectors"]), 8)
        self.assertEqual(live["status"]["shops"], "unknown")
        self.assertEqual(live["shops"], [])
        self.assertFalse(live["mapillary_enabled"])
        self.lookup.assert_not_called()

    def test_cached_independent_shops_exclude_contact_panel_and_unneeded_fields(self):
        self.lookup.return_value.append(dict(self.shop, address="", source_url="https://shops.invalid/2"))
        data = self.post("/api/shops", lat=0, lng=0, shops=[self.google])
        self.assertEqual(data, self.get("/api/zones"))
        self.lookup.assert_called_once_with(self.case.lat, self.case.lng)
        self.assertEqual(data["status"]["shops"], "ready")
        self.assertEqual(sum(s["shops"] for s in data["sectors"]), 2)
        self.assertEqual([r["searchable"] for r in data["shops"]], [True, False])
        self.assertEqual(set(data["shops"][0]), {"source_url", "name", "address", "distance", "searchable"})
        for value in self.google.values():
            if isinstance(value, str):
                self.assertNotIn(value, json.dumps(data))
        self.assertEqual(self.case.biz, [self.google])

    def test_failed_lookup_clears_cached_rows_and_distinguishes_empty_results(self):
        self.post("/api/shops")
        self.lookup.side_effect = OSError("private diagnostic")
        failed = self.post("/api/shops")
        self.assertEqual(failed["status"]["shops"], "unavailable")
        self.assertEqual(failed["shops"], [])
        self.assertNotIn("private diagnostic", json.dumps(failed))
        with self.assertRaises(ValueError):
            self.post("/api/branch-check", **self.branch)
        self.search.assert_not_called()
        self.lookup.side_effect = None
        self.lookup.return_value = []
        self.assertEqual(self.post("/api/shops")["status"]["shops"], "empty")

    def test_branch_requires_exact_cached_record_and_explicit_consent(self):
        with self.assertRaises(ValueError):
            self.post("/api/branch-check", **self.branch)
        self.post("/api/shops")
        for override in ({"independent": False}, {"independent": 1}, {"independent": "true"},
                         {"provider": "other"}, {"source_url": self.google["source_url"]},
                         {"address": self.google["address"]}, {"name": self.google["name"]}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                self.post("/api/branch-check", **(self.branch | override))
        self.search.assert_not_called()
        for provider in ("tavily", "linkup", "parallel"):
            result = self.post("/api/branch-check", **dict(self.branch, provider=provider,
                                                           phone=self.google["phone"], notes="irrelevant"))
            self.assertEqual(result, {"results": self.search.return_value, "id": self.case.id})
        self.assertEqual(self.search.call_args_list, [
            call(self.shop["name"], self.shop["address"], provider=p, independent=True)
            for p in ("tavily", "linkup", "parallel")
        ])

    def test_replacement_case_cannot_reuse_previous_store_or_google_row(self):
        self.post("/api/shops")
        self.case.cancel.set()
        self.case = self.engine.active = Case(self.engine, "live", 40.0, -70.0)
        self.case.biz = [self.google]
        self.assertEqual(self.get("/api/zones")["shops"], [])
        for record in (self.branch, self.branch | self.google):
            with self.assertRaises(ValueError):
                self.post("/api/branch-check", **record)
        self.search.assert_not_called()
        self.lookup.assert_called_once()

    def test_branch_failure_redacts_upstream_message(self):
        self.post("/api/shops")
        self.search.side_effect = RuntimeError("private diagnostic")
        with self.assertRaises(ValueError) as error:
            self.post("/api/branch-check", **self.branch)
        self.assertNotIn("private diagnostic", str(error.exception))

    def test_map_metadata_and_second_look_use_only_active_inputs(self):
        supplied = {"lat": 0, "lng": 0, "address": "ignore", "source_url": "ignore"}
        self.assertEqual(self.post("/api/street-view", **supplied),
                         {"status": "unavailable", "id": self.case.id})
        self.assertEqual(self.post("/api/mapillary", **supplied),
                         {"links": self.mapillary.return_value, "id": self.case.id})
        for provider in (self.street, self.mapillary):
            provider.assert_called_once_with(self.case.lat, self.case.lng)
        self.assertEqual(self.post("/api/second-look", frame_id="frame", **supplied),
                         {"added": 1, "id": self.case.id})
        self.scan.assert_called_once_with(self.case, "frame")

    def test_late_provider_result_cannot_reach_replacement_case(self):
        def replace(*args):
            self.case.cancel.set()
            self.engine.active = Case(self.engine, "live", 41.0, -71.0)
            return [self.shop]

        self.lookup.side_effect = replace
        with self.assertRaises(ValueError):
            self.post("/api/shops")
        self.assertEqual(self.get("/api/zones")["shops"], [])
        self.case = self.engine.active
        self.mapillary.side_effect = replace
        with self.assertRaises(ValueError):
            self.post("/api/mapillary")
