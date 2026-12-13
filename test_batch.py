"""Offline batch tests. The spawned test worker uses a fake engine only."""

import contextlib
import io
import json
import multiprocessing
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import batch


class FakeCase:
    def __init__(self, position, contacts, stalled=False):
        self.cancel = threading.Event()
        self.position, self.contacts, self.stalled = position, contacts, stalled

    def snapshot(self):
        # The payload deliberately contains data that must never enter a report.
        return {
            "running": self.stalled,
            "detector": {"ready": True, "model": "sensitive_model"},
            "frames": [
                {"detections": [{"box": [1, 2, 3, 4]}], "source_url": "sensitive_url"}
            ],
            "businesses": [{"name": "sensitive_name", "complete": True}]
            if self.contacts
            else [],
            "counts": {
                "frames": self.position,
                "analysed": self.position,
                "automatic": 1,
                "addresses": 3,
                "businesses": int(self.contacts),
                "token": "sensitive_secret",
            },
            "stages": dict.fromkeys(batch.STAGES, "done"),
            "times": {"first_detection": 2, "first_image": 1, "sensitive_time": 5},
            "messages": ["sensitive_server_message"],
            "lat": "sensitive_lat",
            "lng": "sensitive_lng",
        }


class FakeEngine:
    def __init__(self, model, views, contacts):
        self.contacts = contacts
        self.position = 0
        self.active = None

    def start(self, mode, lat, lng):
        print("sensitive_worker_text")
        assert mode == "live"
        assert self.active is None or self.active.cancel.is_set()
        self.position += 1
        if lat == -2:
            raise RuntimeError("sensitive_failure")
        self.active = FakeCase(self.position, self.contacts, lat == -1)
        return self.active


def _offline_engine(**settings):
    """Only used in a spawned child. Exercise real stages with isolated mocks."""
    from PIL import Image

    import engine

    ready = threading.Event()
    ready.set()

    def views(*args, **kwargs):
        assert ready.is_set(), "prior provider thread still active"
        ready.clear()
        # Finish the iterator before one background task has drained.
        threading.Thread(
            target=lambda: (time.sleep(0.3), ready.set()), daemon=True
        ).start()
        yield {"image": Image.new("RGB", (40, 25)), "source": "sensitive_source"}

    sys.modules["imagery"] = SimpleNamespace(iter_views=views)
    sys.modules["commons_views"] = SimpleNamespace(iter_views=lambda *a, **kw: ())
    engine.addresses.lookup = lambda *args: [{"address": "sensitive_address"}]
    engine.businesses.lookup = lambda *args: (_ for _ in ()).throw(
        AssertionError("disabled")
    )
    detector = SimpleNamespace(
        status=lambda: {"ready": True, "model": "fixture"},
        detect=lambda image: [{"box": [2, 3, 13, 17], "score": 0.6}],
    )
    return engine.Engine(**settings, detector=detector)


class BatchTests(unittest.TestCase):
    def test_partial_addresses_without_places(self):
        data = FakeCase(1, False).snapshot()
        data["addresses_partial"] = True
        self.assertIn("addresses_partial", batch._metrics(data, False)["flags"])

    def test_partial_contacts_are_flagged_with_primary_rows_retained(self):
        from businesses import BusinessResults
        data = FakeCase(1, True).snapshot()
        rows = BusinessResults(data["businesses"])
        rows.partial = True
        data["businesses"] = rows
        report = batch._metrics(data, True)
        self.assertIn("businesses_partial", report["flags"])
        self.assertEqual(report["counts"]["complete_contacts"], 1)
        self.assertNotIn("businesses_partial", batch._metrics(data, False)["flags"])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.csv = self.root / "sensitive_path.csv"
        self.reports = self.root / "reports"
        target = patch.object(batch, "REPORTS", self.reports)
        target.start()
        self.addCleanup(target.stop)

    def call(self, content, *flags, code=0, factory=FakeEngine):
        self.csv.write_text(content, encoding="utf-8")
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
            try:
                returned = batch.main([str(self.csv), *flags], factory=factory)
            except SystemExit as exc:
                returned = exc.code
        output = captured.getvalue()
        self.assertEqual(returned, code, output)
        self.assertNotIn("sensitive", output)
        return output

    def report(self, stem):
        (path,) = self.reports.glob(f"batch-*/{stem}.json")
        body = path.read_text()
        self.assertNotIn("sensitive", body)
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        return json.loads(body)

    def test_dry_run_bom_optional_alias_and_five_rows(self):
        with patch.object(batch, "SerialRunner", side_effect=AssertionError):
            out = self.call(
                "\ufefflng,case_id,lat\r\n"
                + "".join(f"0,sensitive_{i},{i}\r\n" for i in range(5))
            )
        self.assertIn("5/5", out)
        self.assertFalse(self.reports.exists())

    def test_validate_entire_file_before_live(self):
        for content in (
            "lat,lng\n",
            "lat,lng\n" + "0,0\n" * 6,
            "lat,lat\n0,0",
            "lat,lng,x\n1,1,1",
            "lat,lng\n0,1,2",
            "lat,lng\n0,0\n91,0",
            "lat,lng\n0,181",
            "lat,lng\nNaN,0",
            "lat,lng\n0,-Inf",
            "lat,lng\n0,sensitive_input",
            "lat,lng,case_id\n0,1,A\n0,2,a",
            "lat,lng,case_id\n0,0,../bad",
        ):
            with (
                self.subTest(length=len(content)),
                patch.object(batch, "SerialRunner", side_effect=AssertionError),
            ):
                self.call(content, "--live", code=2)
        self.assertFalse(self.reports.exists())

    def test_places_needs_explicit_live_and_limits(self):
        for flags in (("--places",), ("--liv",), ("--timeout", "0"), ("--views", "17")):
            self.call("lat,lng\n0,0", *flags, code=2)
        self.assertFalse(self.reports.exists())

    def test_one_engine_and_no_contacts_by_default(self):
        self.call("lat,lng,case_id\n0,0,sensitive_alias\n1,0,b", "--live")
        summary = self.report("summary")
        self.assertEqual(summary["model"], "owl")
        self.assertEqual(summary["counts"]["views"], 3)
        self.assertEqual(summary["cases_with_proposals"], 2)
        self.assertEqual(summary["missing_from_five"], 3)
        self.assertFalse(summary["places_requested"])
        self.assertEqual(self.report("case-02")["counts"]["businesses"], 0)
        self.assertEqual(len(list(self.reports.rglob("*"))), 4)

    def test_explicit_mock_contacts_only_export_totals(self):
        self.call(
            "lat,lng\n0,0", "--live", "--places", "--views", "4", "--model", "detail"
        )
        summary = self.report("summary")
        self.assertEqual(summary["counts"]["complete_contacts"], 1)
        self.assertTrue(summary["places_requested"])
        self.assertEqual(summary["kartaview_limit"], 4)
        self.assertEqual(summary["model"], "detail")

    def test_real_engine_with_mocked_providers_and_inference(self):
        self.call("lat,lng\n0,0\n1,0", "--live", factory=_offline_engine)
        summary = self.report("summary")
        self.assertEqual(summary["counts"]["proposals"], 2)
        self.assertEqual(summary["counts"]["analysed"], 2)
        self.assertEqual(summary["counts"]["address_candidates"], 2)
        self.assertEqual(summary["counts"]["businesses"], 0)
        timings = self.report("case-02")["timings_s"]
        self.assertIn("first_image", timings)
        self.assertIn("first_detection", timings)
        self.assertNotIn("businesses", timings)

    def test_timeout_retains_progress_and_retires_worker(self):
        before = set(multiprocessing.active_children())
        out = self.call("lat,lng\n-1,0\n0,0", "--live", "--timeout", "2", code=1)
        self.assertIn("PARTIAL timeout", out)
        self.assertEqual(self.report("case-01")["counts"]["views"], 1)
        self.assertEqual(self.report("case-02")["counts"]["views"], 1)
        self.assertEqual(self.report("summary")["timeouts"], 1)
        self.assertFalse(set(multiprocessing.active_children()) - before)

    def test_worker_crash_is_partial_and_next_row_runs(self):
        self.call("lat,lng\n-2,0\n0,0", "--live", code=1)
        self.assertIn("worker_failed", self.report("case-01")["flags"])
        self.assertFalse(self.report("case-02")["partial"])

    def test_counts_only_and_partial_failures(self):
        state = FakeCase(2, False).snapshot()
        state["counts"].update(addresses=0, analysed=0)
        state["stages"]["detection"] = "failed"
        state["detector"]["ready"] = False
        state["messages"].append("KartaView was unavailable for this search.")
        record = batch._metrics(state, False)
        self.assertEqual(
            set(record["flags"]),
            {
                "model_unavailable",
                "detection_failed",
                "incomplete_analysis",
                "no_addresses",
                "imagery_provider_unavailable",
            },
        )
        self.assertNotIn("sensitive", json.dumps(record))


if __name__ == "__main__":
    unittest.main()
