"""Offline integration checks for the case engine, the HTTP service and the report.

Providers and the detector are replaced with local fakes. Nothing here touches the network.
"""
import hashlib
import http.client
import json
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

from PIL import Image

import report
from app import Handler
from engine import Engine, postal

ADDRESS = "123 Main St, Boston, MA 02110"
LAT, LNG = 42.3555, -71.0565


class FakeDetector:
    """Two proposals per photo, in original pixels. One malformed box that must be dropped."""

    @staticmethod
    def status():
        return dict(ready=True, model="Fake detector", threshold=0.5, license="Test")

    @staticmethod
    def detect(image):
        return [dict(box=[10, 10, 50, 50], score=0.9, label="Camera", model="Fake detector"),
                dict(box=[60, 60, 100, 100], score=0.6),
                dict(box=[0, 0, image.width + 5, 20], score=0.8)]


class BrokenDetector(FakeDetector):
    @staticmethod
    def detect(image):
        raise RuntimeError("inference failed")


def views(count, start=0):
    def iter_views(lat, lng, limit=10):
        for n in range(start, start + count):
            yield dict(image=Image.new("RGB", (640, 480), (n * 40 % 256, 90, 120)),
                       source="Test imagery", source_url=f"https://example.org/photo/{n}",
                       credit="Test photographer", license="CC BY-SA 4.0", date="2024-05-01",
                       lat=lat, lng=lng, heading=90)
    return iter_views


def nothing(lat, lng, limit=10):
    return iter(())


def unavailable(*args, **kwargs):
    raise ConnectionError("provider down")


def settle(run, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        state = run.snapshot()
        if not state["running"]:
            return state
        time.sleep(0.01)
    raise AssertionError("The case did not finish.")


class LiveCase(unittest.TestCase):
    def live(self, detector=FakeDetector, imagery=None, commons=nothing, addresses=None,
             businesses=None, contacts=True):
        places = [dict(address=ADDRESS, source="Test register", source_url="https://example.org/register",
                       lat=LAT, lng=LNG)]
        patches = [
            mock.patch("imagery.iter_views", imagery or views(2)),
            mock.patch("commons_views.iter_views", commons),
            mock.patch("addresses.lookup", addresses or (lambda lat, lng: list(places))),
            mock.patch("businesses.lookup", businesses or (lambda lat, lng: [dict(name="Test Cafe")])),
            mock.patch("westkite.check", lambda address: {"status": "disabled"}),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.engine = Engine("owl", views=4, contacts=contacts, detector=detector)
        run = self.engine.start("live", LAT, LNG)
        return run, settle(run)

    def test_contacts_and_imagery_are_reported_separately(self):
        run, state = self.live()
        self.assertEqual(state["stages"], dict(imagery="done", detection="done", addresses="done", businesses="done"))
        self.assertEqual((state["counts"]["frames"], state["counts"]["analysed"]), (2, 2))
        self.assertEqual((state["counts"]["businesses"], state["counts"]["addresses"]), (1, 1))
        self.assertEqual(state["counts"]["automatic"], 4)
        for frame in state["frames"]:
            self.assertEqual([d["box"] for d in frame["detections"]], [[10, 10, 50, 50], [60, 60, 100, 100]])
            self.assertEqual({d["status"] for d in frame["detections"]}, {"pending"})
            self.assertEqual(frame["detections"][0]["model"], "Fake detector")
        self.assertIn("first_image", state["times"])
        self.assertIn("first_detection", state["times"])

    def test_failed_contacts_leave_photos_reviewable(self):
        run, state = self.live(businesses=unavailable)
        self.assertEqual(state["stages"]["businesses"], "failed")
        self.assertEqual(state["stages"]["imagery"], "done")
        self.assertEqual(state["counts"]["frames"], 2)
        self.assertEqual(state["businesses"], [])
        self.assertTrue(any("Business lookup unavailable" in m for m in state["messages"]))

    def test_partial_contacts_are_flagged_not_reported_as_complete_coverage(self):
        class Rows(list):
            partial = True
        for rows in (Rows([dict(name="Test Cafe", complete=True)]), Rows()):
            run, state = self.live(businesses=lambda lat, lng, rows=rows: rows)
            self.assertEqual(state["stages"]["businesses"], "done")
            self.assertIs(state["businesses_partial"], True)
            self.assertIs(run.summary()["businesses_partial"], True)
            self.assertEqual(len(state["businesses"]), len(rows))
            # The batch runner reads the provider's own flag from the snapshot rows.
            self.assertIs(getattr(state["businesses"], "partial", False), True)
            self.assertTrue(any("Business coverage is partial" in m for m in state["messages"]))
            self.assertFalse(any("No nearby businesses" in m for m in state["messages"]))
            json.dumps(state)
        run, state = self.live()
        self.assertIs(state["businesses_partial"], False)

    def test_partial_address_coverage_is_flagged(self):
        class Rows(list):
            partial = True
        row = dict(address=ADDRESS, source="Test register", source_url="https://example.org/register", lat=LAT, lng=LNG)
        for rows in (Rows([row]), Rows()):
            run, state = self.live(addresses=lambda lat, lng, rows=rows: rows)
            self.assertEqual(state["stages"]["addresses"], "done")
            self.assertIs(state["addresses_partial"], True)
            self.assertIs(run.summary()["addresses_partial"], True)
            self.assertTrue(any("Address coverage is partial" in m for m in state["messages"]))
            json.dumps(state)
        run, state = self.live()
        self.assertIs(state["addresses_partial"], False)

    def test_disabled_contacts_make_no_lookup(self):
        lookup = mock.Mock(return_value=[])
        run, state = self.live(businesses=lookup, contacts=False)
        lookup.assert_not_called()
        self.assertEqual(state["stages"]["businesses"], "done")
        self.assertIn("Contact lookup is disabled for this session.", state["messages"])

    def test_one_imagery_provider_failing_keeps_the_other(self):
        run, state = self.live(imagery=unavailable, commons=views(1))
        self.assertEqual(state["stages"]["imagery"], "done")
        self.assertEqual(state["counts"]["frames"], 1)
        self.assertIn("KartaView was unavailable for this search.", state["messages"])

    def test_a_provider_that_stalls_once_is_tried_again(self):
        calls = []
        def flaky(lat, lng, limit=10):
            calls.append(1)
            if len(calls) == 1:
                raise ConnectionError("stalled")
            return views(2)(lat, lng, limit)
        run, state = self.live(imagery=nothing, commons=flaky)
        self.assertEqual((len(calls), state["counts"]["frames"]), (2, 2))
        self.assertNotIn("Wikimedia Commons was unavailable for this search.", state["messages"])

    def test_a_provider_that_fails_after_its_first_photo_is_not_repeated(self):
        calls = []
        def broken(lat, lng, limit=10):
            calls.append(1)
            yield from views(1)(lat, lng, limit)
            raise ConnectionError("dropped")
        run, state = self.live(imagery=nothing, commons=broken)
        self.assertEqual((len(calls), state["counts"]["frames"]), (1, 1))
        self.assertIn("Wikimedia Commons was unavailable for this search.", state["messages"])

    def test_missing_coverage_is_a_failure_not_an_empty_success(self):
        run, state = self.live(imagery=nothing, addresses=unavailable)
        self.assertEqual(state["stages"]["imagery"], "failed")
        self.assertEqual(state["stages"]["addresses"], "failed")
        self.assertEqual(state["counts"]["frames"], 0)
        self.assertTrue(any("does not rule out cameras" in m for m in state["messages"]))

    def test_model_failure_differs_from_no_proposals(self):
        run, state = self.live(detector=BrokenDetector)
        self.assertEqual(state["stages"]["detection"], "failed")
        self.assertEqual(state["counts"]["analysed"], 0)
        self.assertTrue(any("could not be analysed" in m for m in state["messages"]))

        class Quiet(FakeDetector):
            detect = staticmethod(lambda image: [])
        run, state = self.live(detector=Quiet)
        self.assertEqual(state["stages"]["detection"], "done")
        self.assertEqual((state["counts"]["analysed"], state["counts"]["automatic"]), (2, 0))

    def test_report_holds_confirmed_evidence_only(self):
        run, state = self.live()
        first, second = state["frames"]
        confirmed, rejected = first["detections"]
        run.decide(dict(frame_id=first["id"], detection_id=confirmed["id"], status="confirmed",
                        address=ADDRESS, proof="Dome camera above the door numbered 123."))
        run.decide(dict(frame_id=first["id"], detection_id=rejected["id"], status="rejected",
                        address="125 Main St, Boston, MA 02110", proof="Street lamp, rejected."))
        run.decide(dict(frame_id=second["id"], box=[200, 200, 240, 240]), mark=True)
        state = run.snapshot()
        self.assertEqual(state["counts"]["confirmed"], 1)
        self.assertEqual(state["counts"]["rejected"], 1)
        self.assertEqual(state["counts"]["pending"], 3)
        self.assertEqual(state["counts"]["manual"], 1)
        self.assertEqual(state["frames"][0]["detections"][0]["address_source"], "Test register")
        html = report.render(state, run.images.copy())
        self.assertEqual(html.count("<section>"), 1)
        self.assertIn("Dome camera above the door numbered 123.", html)
        self.assertIn("Model suggestion · Fake detector · Reviewer confirmed", html)
        self.assertNotIn("Street lamp, rejected.", html)
        self.assertNotIn("125 Main St", html)
        self.assertNotIn("https://example.org/photo/1", html)

        summary = run.summary()
        self.assertEqual({k: summary[k] for k in (
            "views", "views_analysed", "proposals", "proposals_confirmed", "proposals_rejected",
            "proposals_pending", "manual_additions", "manual_confirmed", "premises_confirmed",
            "address_candidates", "businesses", "businesses_complete", "running", "detector")},
            dict(views=2, views_analysed=2, proposals=4, proposals_confirmed=1, proposals_rejected=1,
                 proposals_pending=2, manual_additions=1, manual_confirmed=0, premises_confirmed=1,
                 address_candidates=1, businesses=1, businesses_complete=0, running=False,
                 detector="Fake detector"))
        self.assertEqual({k: summary[k] for k in ("premises_reportable", "findings_reportable",
                                                  "refined_additions", "refined_confirmed")},
                         dict(premises_reportable=1, findings_reportable=html.count("<section>"),
                              refined_additions=0, refined_confirmed=0))
        self.assertIsNotNone(summary["first_proposal_seconds"])
        published = json.dumps(summary)
        for private in (ADDRESS, "Main St", "Dome camera", "Test Cafe", str(LAT), str(LNG), "example.org"):
            self.assertNotIn(private, published)

        run.decide(dict(frame_id=first["id"], detection_id=confirmed["id"], status="pending"))
        html = report.render(run.snapshot(), run.images.copy())
        self.assertIn("No reportable premises", html)

    def test_confirmation_needs_an_address_and_a_reason(self):
        run, state = self.live()
        frame = state["frames"][0]
        choice = dict(frame_id=frame["id"], detection_id=frame["detections"][0]["id"], status="confirmed")
        for address, proof in (("", "Camera above the door."), ("Main St", "Camera above the door."), (ADDRESS, "")):
            with self.assertRaises(ValueError):
                run.decide(dict(choice, address=address, proof=proof))
        self.assertEqual(run.snapshot()["counts"]["confirmed"], 0)

    def test_stale_run_cannot_change_the_next_case(self):
        old, state = self.live()
        frame = state["frames"][0]
        choice = dict(frame_id=frame["id"], detection_id=frame["detections"][0]["id"], status="confirmed",
                      address=ADDRESS, proof="Camera above the door.")
        new = self.engine.start("live", LAT, LNG)
        settle(new)
        with self.assertRaises(ValueError):
            self.engine.current(old.id)
        with self.assertRaises(ValueError):
            old.add(dict(image=Image.new("RGB", (64, 64), "white")))
        self.assertIs(self.engine.current(new.id), new)
        self.assertNotIn(frame["id"], new.frames)
        counts = new.snapshot()["counts"]
        self.assertEqual((counts["confirmed"], counts["rejected"], counts["manual"]), (0, 0, 0))

    def test_postal_address_needs_a_city_state_and_real_zip(self):
        for good in (ADDRESS, "N123 W456 Main St, Waukesha, WI 53186", "12-34 Queens Blvd, Queens, NY 11101",
                     "123 Main St, Apt 4, Boston, MA 02110", "1 Elm Ave, St. Louis, MO, 63101-1234",
                     "9 Oak Rd, Coeur d'Alene, ID 83814, USA", "5 Pine St, Washington, DC 20001"):
            self.assertTrue(postal(good), good)
        for bad in ("123 Main St, MA, 02110", "123 Main St, Suite 4, MA 02110", "123 Main St, Boston, MA 00000",
                    "123 Main St, Boston, ZZ 02110", "123 Main St, Boston, MA", "Main St, Boston, MA 02110",
                    "123 Main St, MA, MA 02110", "123 Main St Boston MA 02110"):
            self.assertFalse(postal(bad), bad)

    def test_address_ranking_refuses_a_frame_from_another_case(self):
        old, state = self.live()
        new = self.engine.start("live", LAT, LNG)
        settle(new)
        with self.assertRaises(ValueError):
            new.ranked(state["frames"][0]["id"])
        self.assertIsInstance(new.ranked(new.snapshot()["frames"][0]["id"]), list)

    def test_late_upload_keeps_the_initial_search_time(self):
        run, state = self.live()
        time.sleep(0.3)
        run.add(dict(image=Image.new("RGB", (320, 240), "white"), source_url="https://example.org/late",
                     credit="Test", license="CC0"), uploaded=True)
        after = settle(run)
        self.assertEqual(after["counts"]["frames"], 3)
        self.assertEqual(after["counts"]["analysed"], 3)
        self.assertEqual((after["elapsed"], after["times"]), (state["elapsed"], state["times"]))

    def test_report_keeps_source_links_with_numeric_photo_ids(self):
        photo = "https://commons.wikimedia.org/wiki/File:Main_Street_(7175289540).jpg"
        for url, kept in ((photo, True), ("https://example.org/p?call=212-555-0123", False),
                          ("https://example.org/p#2125550123", False),
                          ("https://example.org/owner@example.com/photo", False)):
            run, state = self.live(imagery=lambda lat, lng, limit=10, url=url: iter([dict(
                image=Image.new("RGB", (640, 480), "gray"), source="Test imagery", source_url=url,
                credit="Test photographer", license="CC BY-SA 4.0", lat=lat, lng=lng)]))
            frame = state["frames"][0]
            run.decide(dict(frame_id=frame["id"], detection_id=frame["detections"][0]["id"], status="confirmed",
                            address=ADDRESS, proof="Camera above the door numbered 123."))
            html = report.render(run.snapshot(), run.images.copy())
            self.assertEqual(html.count("<section>"), 1)
            self.assertEqual("Source URL unavailable" not in html, kept, url)
            self.assertEqual(url.split("//")[1][:30] in html, kept, url)

    def test_sample_photos_never_enter_a_report(self):
        engine = Engine("owl", detector=FakeDetector)
        run = engine.start("sample")
        state = settle(run)
        self.assertEqual(state["counts"]["frames"], 5)
        frame = state["frames"][0]
        with self.assertRaises(ValueError):
            run.decide(dict(frame_id=frame["id"], detection_id=frame["detections"][0]["id"],
                            status="confirmed", address=ADDRESS, proof="Camera above the door."))
        self.assertIn("No reportable premises", report.render(run.snapshot(), run.images.copy()))


class Service(unittest.TestCase):
    def setUp(self):
        for name, fake in (("imagery.iter_views", views(1)), ("commons_views.iter_views", nothing),
                           ("addresses.lookup", lambda lat, lng: []), ("businesses.lookup", lambda lat, lng: []),
                           ("westkite.check", lambda address: {"status": "disabled"})):
            patch = mock.patch(name, fake)
            patch.start()
            self.addCleanup(patch.stop)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.engine = Engine("owl", detector=FakeDetector)
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(connection.close)
        headers = dict(headers or {})
        if body is not None:
            body = json.dumps(body)
            headers.setdefault("Content-Type", "application/json")
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        data = response.read()
        if data and response.getheader("Content-Type", "").startswith("application/json"):
            data = json.loads(data)
        return response.status, data

    def finished(self):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            status, state = self.call("GET", "/api/state")
            if not state["running"]:
                return state
            time.sleep(0.01)
        raise AssertionError("The case did not finish.")

    def test_review_flow_over_http(self):
        status, state = self.call("POST", "/api/run", dict(lat=LAT, lng=LNG))
        self.assertEqual(status, 200)
        state = self.finished()
        frame = state["frames"][0]
        keep, drop = frame["detections"]
        status, image = self.call("GET", frame["url"])
        self.assertEqual((status, image[:2]), (200, b"\xff\xd8"))
        status, state = self.call("POST", "/api/review", dict(
            run_id=state["id"], frame_id=frame["id"], detection_id=keep["id"], status="confirmed",
            address=ADDRESS, proof="Camera above the door numbered 123."))
        self.assertEqual((status, state["counts"]["confirmed"]), (200, 1))
        status, state = self.call("POST", "/api/review", dict(
            run_id=state["id"], frame_id=frame["id"], detection_id=drop["id"], status="rejected"))
        self.assertEqual((status, state["counts"]["rejected"]), (200, 1))
        status, html = self.call("GET", "/api/report?run_id=" + state["id"])
        self.assertEqual(status, 200)
        self.assertEqual(html.count(b"<section>"), 1)
        self.assertIn(ADDRESS.encode(), html)

    def test_refined_crop_keeps_the_model_origin_and_prints_once(self):
        self.call("POST", "/api/run", dict(lat=LAT, lng=LNG))
        state = self.finished()
        frame = state["frames"][0]
        proposal = frame["detections"][0]
        mark = dict(run_id=state["id"], frame_id=frame["id"], box=[12, 12, 48, 48])
        status, state = self.call("POST", "/api/mark", dict(mark, refined_from=proposal["id"]))
        self.assertEqual(status, 200)
        refined = state["frames"][0]["detections"][-1]
        self.assertEqual((refined["model"], refined["refined_from"], refined["proposed_by"]),
                         ("Manual", proposal["id"], "Fake detector"))
        self.assertEqual((state["counts"]["manual"], state["counts"]["pending"]), (1, 3))
        for bad in ("unknown", refined["id"]):
            status, answer = self.call("POST", "/api/mark", dict(mark, refined_from=bad))
            self.assertEqual(status, 400, bad)
            self.assertIn("error", answer)
        for detection in (proposal, refined):
            status, state = self.call("POST", "/api/review", dict(
                run_id=state["id"], frame_id=frame["id"], detection_id=detection["id"], status="confirmed",
                address=ADDRESS, proof="Camera above the door numbered 123."))
            self.assertEqual(status, 200)
        self.assertEqual((state["counts"]["confirmed"], len(state["frames"][0]["detections"])), (2, 3))
        status, html = self.call("GET", "/api/report?run_id=" + state["id"])
        self.assertEqual((status, html.count(b"<section>")), (200, 1))
        self.assertEqual(html.count("Model suggestion · Fake detector · Reviewer refined and confirmed".encode()), 1)
        self.assertNotIn(b"Reviewer confirmed", html)
        status, summary = self.call("GET", "/api/summary?run_id=" + state["id"])
        self.assertEqual({k: summary[k] for k in ("proposals_confirmed", "manual_confirmed", "refined_additions",
                                                  "refined_confirmed", "premises_reportable", "findings_reportable")},
                         dict(proposals_confirmed=1, manual_confirmed=1, refined_additions=1, refined_confirmed=1,
                              premises_reportable=1, findings_reportable=1))
        # The manifest lists exactly what printed, hashes the served bytes and carries no case details.
        status, manifest = self.call("GET", "/api/manifest?run_id=" + state["id"])
        self.assertEqual((status, len(manifest["images"]), manifest["missing"]), (200, 1, []))
        entry = manifest["images"][0]
        status, served = self.call("GET", f"/image/{state['id']}/{frame['id']}.jpg")
        self.assertEqual((entry["sha256"], entry["bytes"]), (hashlib.sha256(served).hexdigest(), len(served)))
        self.assertEqual([(f["id"], f["origin"], f["proposed_by"]) for f in entry["findings"]],
                         [(refined["id"], "refined", "Fake detector")])
        dumped = json.dumps(manifest)
        for private in (ADDRESS, "door numbered 123", str(LAT), str(LNG)):
            self.assertNotIn(private, dumped)
        self.assertEqual(self.call("GET", "/api/manifest?run_id=0000000000000000")[0], 400)
        self.assertEqual(self.call("GET", "/api/manifest")[0], 400)

    def test_stale_run_id_is_refused_and_changes_nothing(self):
        self.call("POST", "/api/run", dict(lat=LAT, lng=LNG))
        old = self.finished()
        frame = old["frames"][0]
        self.call("POST", "/api/run", dict(lat=LAT, lng=LNG))
        new = self.finished()
        self.assertNotEqual(old["id"], new["id"])
        review = dict(run_id=old["id"], frame_id=frame["id"], detection_id=frame["detections"][0]["id"],
                      status="confirmed", address=ADDRESS, proof="Camera above the door.")
        for path, body in (("/api/review", review),
                           ("/api/verify-property", dict(run_id=old["id"], address=ADDRESS)),
                           ("/api/mark", dict(run_id=old["id"], frame_id=frame["id"], box=[1, 1, 30, 30])),
                           ("/api/review", {k: v for k, v in review.items() if k != "run_id"})):
            status, answer = self.call("POST", path, body)
            self.assertEqual(status, 400, path)
            self.assertIn("error", answer)
        status, page = self.call("GET", "/api/report?run_id=" + old["id"])
        self.assertEqual(status, 400)
        self.assertIn(b"This report is no longer available", page)
        self.assertNotIn(b"<section>", page)
        self.assertNotIn(ADDRESS.encode(), page)
        self.assertEqual(self.call("GET", "/api/report")[0], 400)
        self.assertEqual(self.call("GET", "/api/public-sources?run_id=" + old["id"])[0], 400)
        self.assertEqual(self.call("GET", "/api/summary?run_id=" + old["id"])[0], 400)
        self.assertEqual(self.call("GET", "/api/addresses?frame_id=" + frame["id"])[0], 400)
        self.assertEqual(self.call("GET", "/api/addresses?run_id=" + old["id"] + "&frame_id=" + new["frames"][0]["id"])[0], 400)
        self.assertEqual(self.call("GET", "/api/addresses?run_id=" + new["id"] + "&frame_id=" + new["frames"][0]["id"])[0], 200)
        status, summary = self.call("GET", "/api/summary?run_id=" + new["id"])
        self.assertEqual((status, summary["run_id"], summary["views"]), (200, new["id"], 1))
        self.assertEqual(self.call("GET", frame["url"])[0], 400)
        after = self.finished()
        self.assertEqual(after["id"], new["id"])
        self.assertEqual((after["counts"]["confirmed"], after["counts"]["manual"]), (0, 0))

    def test_only_local_same_origin_json_is_accepted(self):
        self.assertEqual(self.call("GET", "/api/state", headers={"Host": "example.org"})[0], 403)
        self.assertEqual(self.call("POST", "/api/sample", {}, {"Origin": "https://example.org"})[0], 403)
        self.assertEqual(self.call("POST", "/api/run", dict(lat=LAT, lng=LNG),
                                   {"Content-Type": "text/plain"})[0], 400)
        self.assertEqual(self.call("POST", "/api/run", dict(lat="north", lng=LNG))[0], 400)
        self.assertEqual(self.call("GET", "/static/../engine.py")[0], 404)
        self.assertEqual(self.call("GET", "/api/unknown")[0], 404)

    def test_other_methods_are_refused_behind_the_same_host_check(self):
        for method in ("PUT", "PATCH", "DELETE", "OPTIONS"):
            self.assertEqual(self.call(method, "/api/run", headers={"Host": "example.org"})[0], 403, method)
            status, answer = self.call(method, "/api/run")
            self.assertEqual((status, answer), (405, {"error": "Method not allowed."}), method)
        self.assertEqual(self.call("HEAD", "/api/state", headers={"Host": "example.org"})[0], 403)
        self.assertEqual(self.call("HEAD", "/api/state")[0], 405)

    def test_street_image_route_needs_an_explicit_local_origin(self):
        self.assertEqual(self.call("POST", "/api/street-frame", dict(code="0", heading=0, pitch=0))[0], 403)
        origin = {"Origin": f"http://127.0.0.1:{self.port}"}
        # No viewer is attached to this test server, so even a local page is refused.
        self.assertEqual(self.call("POST", "/api/street-frame", dict(code="0", heading=0, pitch=0), origin)[0], 403)

    def test_map_script_policy_stays_off_the_report_and_api(self):
        def policy(path):
            connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            self.addCleanup(connection.close)
            connection.request("GET", path)
            response = connection.getresponse()
            response.read()
            return response.getheader("Content-Security-Policy"), response.getheader("Referrer-Policy")
        self.call("POST", "/api/run", dict(lat=LAT, lng=LNG))
        state = self.finished()
        for path in ("/", "/api/state", "/api/summary", "/api/report?run_id=" + state["id"], "/public-sources"):
            csp, referrer = policy(path)
            self.assertNotIn("googleapis", csp, path)
            self.assertNotIn("unsafe-eval", csp, path)
            self.assertEqual(referrer, "no-referrer", path)


if __name__ == "__main__":
    unittest.main()
