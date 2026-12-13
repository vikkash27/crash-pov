"""Offline SDK contract tests. Never create a real sandbox or read credentials."""

import contextlib
import io
import json
import sys
import unittest
from unittest.mock import MagicMock, patch

if __package__:
    from . import daytona_check as check
else:
    import daytona_check as check


class DaytonaCheckTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict("os.environ", {"DAYTONA_API_KEY": "synthetic-only"}))
        self.sdk = MagicMock()
        modules = patch.dict(sys.modules, {"daytona": self.sdk, "daytona.v2": self.sdk.v2})
        modules.start()
        self.addCleanup(modules.stop)
        self.api = self.sdk.Daytona.return_value.__enter__.return_value.v2
        self.sandbox = self.api.create.return_value
        self.sandbox.state = "started"
        self.response = self.sandbox.exec.return_value
        self.response.exit_code = 0
        self.metrics = {
            "model": "yolo",
            "dataset": "holdout",
            "frames": 4,
            "true_positive": 1,
            "false_positive": 2,
            "missed": 4,
            "elapsed_seconds": 5.3,
            "ignore": "sensitive",
        }
        self.response.stdout = "log text\n" + json.dumps(self.metrics) + "\n"

    def invoke(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = check.main(list(args))
        self.assertNotIn("sensitive", out.getvalue() + err.getvalue())
        if code:
            self.assertEqual(out.getvalue(), "")
            self.assertIn("sandbox removal", err.getvalue())
            return None
        return json.loads(out.getvalue())

    def test_dry_run_never_constructs_daytona_or_accepts_abbreviation(self):
        plan = self.invoke()
        self.assertEqual(plan["mode"], "dry-run")
        self.assertEqual(plan["sandboxes_created"], 0)
        self.assertEqual(plan["files"], list(check.FILES))
        with self.assertRaises(SystemExit):
            self.invoke("--li")
        self.sdk.Daytona.assert_not_called()

    def test_one_sandbox_fixed_public_input_and_verified_cleanup(self):
        report = self.invoke("--live")
        self.sdk.DaytonaConfig.assert_called_once_with(api_key="synthetic-only")
        self.sdk.Daytona.assert_called_once_with(self.sdk.DaytonaConfig.return_value)
        self.api.create.assert_called_once()
        setup = self.api.create.call_args.kwargs
        self.assertFalse(setup["persistent"])
        self.assertEqual(setup["lifecycle_policy"], {"timeout_seconds": 240, "on_timeout": "delete"})
        self.assertFalse(set(setup) & {"env", "volumes", "secrets", "ports"})
        self.sandbox.exec.assert_called_once()
        call = self.sandbox.exec.call_args.kwargs
        self.assertNotIn("env", call)
        self.assertLess(call["execution_timeout"], call["timeout"])
        self.assertLess(call["timeout"], check.LIFETIME)
        self.assertIn(check.REVISION, call["argv"][-3])
        self.assertEqual(json.loads(call["argv"][-2]), list(check.FILES))
        self.assertFalse(any(".env" in arg for arg in call["argv"]))
        compile(call["argv"][3], "<remote>", "exec")
        self.sandbox.delete.assert_called_once_with(timeout=25)
        self.assertEqual(report["true_positive"], 1)
        self.assertEqual(report["inference_seconds"], 5.3)
        self.assertTrue(report["deleted"])

    def test_unstarted_sandbox_is_deleted_without_work(self):
        self.sandbox.state = "error"
        self.assertIsNone(self.invoke("--live"))
        self.sandbox.exec.assert_not_called()
        self.sandbox.delete.assert_called_once()

    def test_timeout_still_cleans_up(self):
        self.sandbox.exec.side_effect = TimeoutError("sensitive")
        self.assertIsNone(self.invoke("--live"))
        self.sandbox.delete.assert_called_once()

    def test_cleanup_failure_prevents_success(self):
        self.sandbox.delete.side_effect = RuntimeError("sensitive")
        self.assertIsNone(self.invoke("--live"))
        self.api.create.assert_called_once()

    def test_invalid_or_incomplete_results_are_not_published(self):
        for update in (
            {"frames": 3},
            {"missed": 5},
            {"false_positive": -1},
            {"elapsed_seconds": float("nan")},
            {"model": "owl"},
        ):
            self.response.stdout = json.dumps(self.metrics | update)
            self.assertIsNone(self.invoke("--live"))
        self.response.stdout = "sensitive"
        self.assertIsNone(self.invoke("--live"))
        self.response.exit_code = 1
        self.response.stdout = json.dumps(self.metrics)
        self.assertIsNone(self.invoke("--live"))
        self.assertEqual(self.sandbox.delete.call_count, 7)


if __name__ == "__main__":
    unittest.main()
