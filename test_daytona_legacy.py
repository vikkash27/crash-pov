"""Offline contracts for the v0 runner. No credentials or real Daytona client."""

import contextlib
import io
import json
import shlex
import sys
import unittest
from unittest.mock import MagicMock, patch

if __package__:
    from . import daytona_legacy as legacy
else:
    import daytona_legacy as legacy


class StartupTimeout(TimeoutError):
    sandbox_id = None


class LegacyTests(unittest.TestCase):
    def setUp(self):
        self.sdk, self.v0 = MagicMock(), MagicMock()
        self.v0.DaytonaTimeoutError = StartupTimeout
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(sys.modules, {"daytona": self.sdk, "daytona.v0": self.v0}))
        self.auth = stack.enter_context(patch.object(
            legacy.check, "_client_args", return_value={"api_key": "synthetic-only"}
        ))
        self.env = stack.enter_context(patch.object(legacy, "os"))
        self.env.environ = {}
        self.root = self.sdk.Daytona.return_value.__enter__.return_value
        self.client = self.root.v0
        self.box = self.client.create.return_value
        self.box.state = "started"
        self.response = self.box.process.exec.return_value
        self.response.exit_code = 0
        self.response.result = "private-log\n" + json.dumps(dict(
            model="yolo", dataset="holdout", frames=4, true_positive=3,
            false_positive=6, missed=2, elapsed_seconds=4.1, other="private-log"
        ))

    def invoke(self, *args, fail=False):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = legacy.main(list(args))
        self.assertEqual(status, int(fail))
        text = out.getvalue() + err.getvalue()
        for token in ["synthetic-only", "private-log", "private-id"]:
            self.assertNotIn(token, text)
        if fail:
            self.assertEqual(out.getvalue(), "")
            self.assertIn("verify sandbox removal", err.getvalue())
        else:
            self.assertEqual(err.getvalue(), "")
            return json.loads(out.getvalue())

    def test_explicit_live_required(self):
        info = self.invoke()
        self.assertEqual(info["sandboxes_created"], 0)
        self.assertEqual(info["api"], "v0")
        self.assertEqual(info["ttl_minutes"], 4)
        with self.assertRaises(SystemExit):
            self.invoke("--li")
        self.auth.assert_not_called()
        self.sdk.Daytona.assert_not_called()

    def test_unexpected_endpoint_rejected_before_auth(self):
        self.env.environ["DAYTONA_V0_API_URL"] = "https://example.invalid/api"
        self.invoke("--live", fail=True)
        self.auth.assert_not_called()
        self.sdk.Daytona.assert_not_called()

    def test_one_private_ephemeral_sandbox_and_fixed_public_arguments(self):
        self.env.environ["DAYTONA_V0_API_URL"] = legacy.ENDPOINT + "/"
        report = self.invoke("--live")
        self.sdk.DaytonaConfig.assert_called_once_with(api_key="synthetic-only")
        self.v0.CreateSandboxFromSnapshotParams.assert_called_once_with(
            language="python", public=False, ephemeral=True, auto_stop_interval=4, ttl_minutes=4
        )
        self.client.create.assert_called_once_with(
            self.v0.CreateSandboxFromSnapshotParams.return_value, timeout=45
        )
        self.root.v2.create.assert_not_called()
        self.box.process.exec.assert_called_once()
        call = self.box.process.exec.call_args
        self.assertEqual(call.kwargs, {"timeout": 180})
        self.assertEqual(len(call.args), 1)
        self.assertEqual(shlex.split(call.args[0]), [
            "python3", "-I", "-c", legacy.check.SCRIPT, legacy.check.BASE_URL,
            json.dumps(legacy.check.FILES), legacy.check.DIGEST,
        ])
        self.assertNotIn("synthetic-only", call.args[0])
        self.assertEqual(report["revision"], legacy.check.REVISION)
        self.assertEqual(report["true_positive"], 3)
        self.assertEqual(report["inference_seconds"], 4.1)
        self.assertTrue(report["deleted"])
        self.box.delete.assert_called_once_with(timeout=25, wait=True)

    def test_startup_timeout_only_cleans_up_attached_id(self):
        error = StartupTimeout("private-log")
        error.sandbox_id = "private-id"
        self.client.create.side_effect = error
        self.invoke("--live", fail=True)
        self.client.get.assert_called_once_with("private-id", request_timeout=10)
        recovered = self.client.get.return_value
        recovered.process.exec.assert_not_called()
        recovered.delete.assert_called_once_with(timeout=25, wait=True)

    def test_creation_failure_without_id_never_touches_another_sandbox(self):
        for error in [StartupTimeout("private-log"), PermissionError("private-log")]:
            self.client.create.side_effect = error
            self.invoke("--live", fail=True)
        self.client.get.assert_not_called()
        self.client.list.assert_not_called()
        self.box.delete.assert_not_called()

    def test_unstarted_instance_is_deleted_without_execution(self):
        self.box.state = "error"
        self.invoke("--live", fail=True)
        self.box.process.exec.assert_not_called()
        self.box.delete.assert_called_once_with(timeout=25, wait=True)

    def test_deadline_and_interrupt_still_delete(self):
        for exc in [TimeoutError("private-log"), KeyboardInterrupt()]:
            self.box.process.exec.side_effect = exc
            self.invoke("--live", fail=True)
        self.assertEqual(self.box.delete.call_count, 2)

    def test_bad_result_is_not_published(self):
        for status, output in [(1, self.response.result), (0, "private-log"), (0, '{"frames":0}')]:
            self.response.exit_code = status
            self.response.result = output
            self.invoke("--live", fail=True)
        self.assertEqual(self.box.delete.call_count, 3)

    def test_delete_failure_withholds_report(self):
        self.box.delete.side_effect = RuntimeError("private-log")
        self.invoke("--live", fail=True)
        self.box.delete.assert_called_once_with(timeout=25, wait=True)


if __name__ == "__main__":
    unittest.main()
