"""Offline only. All provider calls and credentials are mocked."""

import base64
import io
import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

import requests
from PIL import Image

import visual_check as vc
from engine import Case, Engine


def response(verdict="camera_like", feature="lens_and_mount"):
    payload = {"verdict": verdict, "feature": feature}
    message = {
        "type": "message",
        "role": "assistant",
        "status": "completed",
        "content": [{"type": "output_text", "text": json.dumps(payload)}],
    }
    result = Mock(status_code=200)
    result.json.return_value = {
        "status": "completed",
        "output": [{"type": "reasoning"}, message],
    }
    return result


class VisualCheckTests(unittest.TestCase):
    def setUp(self):
        credentials = patch.object(vc, "_credential", return_value="dummy-key")
        self.key = credentials.start()
        self.addCleanup(credentials.stop)
        transport = patch.object(vc.requests, "post", return_value=response())
        self.post = transport.start()
        self.addCleanup(transport.stop)
        engine = Engine(model="manual", contacts=False)
        case = self.case = engine.active = Case(engine, "live", 0, 0)
        # Mimic an already analysed server image, without opening any external files.
        photo = Image.new("RGB", (1280, 720), "red")
        photo.paste("blue", (100, 100, 420, 260))
        self.fid = case.add(
            {
                "image": photo,
                "source": "KartaView",
                "source_url": "https://kartaview.org/details/1/2/track-info",
                "license": "CC BY-SA 4.0",
                "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
                "credit": "PRIVATE-author",
                "description": "PRIVATE-text",
            }
        )
        exif = Image.Exif()
        exif[270] = "PRIVATE-description"
        stream = io.BytesIO()
        photo.save(stream, format="JPEG", exif=exif, comment=b"PRIVATE-image")
        case.images[self.fid] = stream.getvalue()
        case.addr = [{"address": "PRIVATE-address"}]
        case.biz = [{"phone": "PRIVATE-contact"}]
        self.frame = case.frames[self.fid]
        self.frame["analysed"] = True
        self.frame["detections"] = [
            {
                "id": f"PRIVATE-id{i}",
                "box": [100, 100, 420, 260],
                "model": "OWLv2 Base Patch16 Ensemble",
                "score": 0.55,
                "proof": "PRIVATE-notes",
                "status": "pending",
            }
            for i in range(5)
        ]
        self.det = self.frame["detections"][0]

    def check(self, index=0):
        return vc.check(self.case, self.fid, self.frame["detections"][index]["id"])

    def test_contract_crop_privacy_and_cache(self):
        before = self.case.snapshot()
        out = self.check()
        self.assertEqual(
            out,
            {
                "verdict": "camera_like",
                "feature": "lens_and_mount",
                "model": "gpt-6.3-astra",
            },
        )
        out["feature"] = "tamper"
        self.assertEqual(self.check()["feature"], "lens_and_mount")
        self.assertEqual(before["frames"], self.case.snapshot()["frames"])
        self.assertEqual(before["counts"], self.case.snapshot()["counts"])
        self.assertNotIn("_visual_attempts", self.case.snapshot())
        self.post.assert_called_once()
        args, kwargs = self.post.call_args
        self.assertEqual(args, ("https://api.openai.com/v1/responses",))
        self.assertFalse(kwargs["allow_redirects"])
        self.assertEqual(kwargs["timeout"], (3, 25))
        self.assertEqual(kwargs["headers"], {"Authorization": "Bearer dummy-key"})
        data = kwargs["json"]
        self.assertEqual(data["model"], "gpt-6.3-astra")
        self.assertEqual(data["max_output_tokens"], 768)
        self.assertIs(data["store"], False)
        self.assertEqual(data["reasoning"]["effort"], "low")
        self.assertTrue(data["text"]["format"]["strict"])
        self.assertFalse(data["text"]["format"]["schema"]["additionalProperties"])
        serial = json.dumps(data)
        for forbidden in ("PRIVATE", "dummy-key", "https://", self.fid, self.case.id):
            self.assertNotIn(forbidden, serial)
        (item,) = data["input"]
        (image,) = item["content"]
        self.assertEqual(image["type"], "input_image")
        self.assertEqual(image["detail"], "original")
        prefix, encoded = image["image_url"].split(",", 1)
        self.assertEqual(prefix, "data:image/png;base64")
        raw = base64.b64decode(encoded, validate=True)
        self.assertNotIn(b"PRIVATE", raw)
        with Image.open(io.BytesIO(raw)) as crop:
            self.assertEqual(crop.size, (256, 128))
            self.assertFalse(crop.getexif())
            self.assertFalse(crop.info)
            self.assertGreater(crop.getpixel((128, 64))[2], 240)

    def test_tiny_fixture_pixels_are_exact_and_no_location_is_sent(self):
        self.det["box"] = [95, 95, 130, 123]
        self.post.return_value = response("camera_like", "box_housing_and_mount")
        self.assertEqual(self.check()["feature"], "box_housing_and_mount")
        payload = self.post.call_args.kwargs["json"]
        (item,) = payload["input"]
        (image,) = item["content"]
        data = base64.b64decode(image["image_url"].split(",", 1)[1], validate=True)
        with (
            Image.open(io.BytesIO(data)) as patch_image,
            Image.open(io.BytesIO(self.case.images[self.fid])) as original,
        ):
            self.assertEqual(patch_image.size, (35, 28))
            self.assertFalse(patch_image.info)
            self.assertEqual(
                patch_image.tobytes(), original.crop(self.det["box"]).tobytes()
            )
        self.assertEqual(set(image), {"type", "image_url", "detail"})
        self.assertEqual(vc.remaining(self.case), 2)

    def test_commons_and_supported_enums(self):
        self.frame.update(
            source="Wikimedia Commons",
            source_url="https://commons.wikimedia.org/?curid=7",
            license="CC0",
            license_url="https://creativecommons.org/publicdomain/zero/1.0/",
        )
        self.det["model"] = "YOLOE-26s"
        for i, (verdict, feature) in enumerate(
            [
                ("camera_like", "dome_housing"),
                ("other_fixture", "lamp"),
                ("unclear", "unknown"),
            ]
        ):
            self.post.return_value = response(verdict, feature)
            self.assertEqual(self.check(i)["feature"], feature)

    def test_no_model_call_for_disallowed_sources_or_states(self):
        for target, edits in [
            (self.frame, {"source": "Public upload"}),
            (self.frame, {"source": "Mapillary"}),
            (self.frame, {"source_url": "https://example.org/foo"}),
            (self.frame, {"license": ""}),
            (self.frame, {"license_url": ""}),
            (self.frame, {"credit": ""}),
            (self.frame, {"analysed": False}),
            (self.det, {"status": "confirmed"}),
            (self.det, {"status": "rejected"}),
            (self.det, {"model": "Manual"}),
            (self.det, {"score": None}),
            (self.det, {"score": float("nan")}),
            (self.det, {"box": [0, 0, 1280, 720]}),
            (self.det, {"box": [-5, 2, 80, 40]}),
            (self.det, {"box": [3, 2, 8, 4]}),
        ]:
            with (
                self.subTest(keys=list(edits)),
                patch.dict(target, edits),
                self.assertRaises(ValueError),
            ):
                self.check()
        with patch.object(self.case, "mode", "sample"), self.assertRaises(ValueError):
            self.check()
        with (
            patch.object(self.case.engine, "active", None),
            self.assertRaises(ValueError),
        ):
            self.check()
        with self.assertRaises(ValueError):
            vc.check(self.case, "unknown", self.det["id"])
        with self.assertRaises(ValueError):
            vc.check(self.case, self.fid, "unknown")
        self.case.cancel.set()
        with self.assertRaises(ValueError):
            self.check()
        self.post.assert_not_called()

    def test_key_unavailable(self):
        self.assertTrue(vc.enabled())
        self.key.return_value = ""
        self.assertFalse(vc.enabled())
        with self.assertRaisesRegex(ValueError, "not configured"):
            self.check()
        self.post.assert_not_called()

    def test_failure_consumes_attempt_no_automatic_retry_or_leak(self):
        self.post.side_effect = requests.Timeout("PRIVATE-timeout dummy-key")
        for attempted, i in enumerate([0, 0, 0, 0, 1], 1):
            with self.assertRaises(ValueError) as exc:
                self.check(i)
            self.assertNotIn("PRIVATE", str(exc.exception))
            self.assertNotIn("dummy-key", str(exc.exception))
            self.assertEqual(self.post.call_count, min(attempted, 3))
            self.assertEqual(vc.remaining(self.case), max(0, 3 - attempted))
        self.assertEqual(self.post.call_count, 3)

    def test_retry_after_provider_failure_is_user_initiated_and_counts(self):
        self.post.side_effect = [Mock(status_code=503), response("unclear", "unknown")]
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.check()
        self.post.assert_called_once()
        self.assertNotIn(self.det["id"], self.case._visual_attempts)
        self.assertEqual(vc.remaining(self.case), 2)
        self.assertEqual(self.check()["verdict"], "unclear")
        self.assertEqual(self.check()["feature"], "unknown")
        self.assertEqual(vc.remaining(self.case), 1)
        self.assertEqual(self.post.call_count, 2)
        self.assertEqual(self.det["status"], "pending")

    def test_malformed_or_untrusted_responses(self):
        redirect = response()
        redirect.status_code = 302
        refusal = response()
        refusal.json.return_value["output"][1]["content"] = [
            {"type": "refusal", "refusal": "PRIVATE"}
        ]
        incomplete = response()
        incomplete.json.return_value["status"] = "incomplete"
        extra = response()
        extra.json.return_value["output"][1]["content"][0]["text"] = json.dumps(
            {"verdict": "unclear", "feature": "unknown", "reason": "PRIVATE"}
        )
        for invalid in [
            redirect,
            refusal,
            incomplete,
            extra,
            response("camera_like", "lamp"),
            response("unclear", "box_housing_and_mount"),
            response("camera_like", "unknown"),
            response("PRIVATE", "unknown"),
            response("other_fixture", "PRIVATE"),
        ]:
            self.post.return_value = invalid
            with self.assertRaisesRegex(ValueError, "unavailable"):
                self.check()
            self.assertFalse(self.case._visual_attempts)
            # Isolate each provider failure as if it occurred on a fresh case.
            self.case._visual_sent = 0

    def test_stale_before_dispatch_and_after_return(self):
        original = vc._crop

        def cancel_during_crop(data, box):
            self.case.cancel.set()
            return original(data, box)

        with (
            patch.object(vc, "_crop", side_effect=cancel_during_crop),
            self.assertRaises(ValueError),
        ):
            self.check()
        self.post.assert_not_called()
        self.case.cancel.clear()

        def review_during_request(*a, **kw):
            self.det["status"] = "rejected"
            return response()

        self.post.side_effect = review_during_request
        with self.assertRaises(ValueError):
            self.check()
        self.assertEqual(self.det["status"], "rejected")
        self.assertIsNone(self.case._visual_attempts[self.det["id"]])

    def test_replaced_case_discards_reply_and_reviewed_cache_is_inaccessible(self):
        self.check()
        self.case.review_revisions[self.det["id"]] = "changed"
        with self.assertRaises(ValueError):
            self.check()

        def replace(*args, **kwargs):
            self.case.engine.active = None
            return response()

        self.post.side_effect = replace
        with self.assertRaises(ValueError):
            self.check(1)
        self.assertEqual(self.post.call_count, 2)
        self.assertIsNone(self.case._visual_attempts["PRIVATE-id1"])

    def test_duplicate_in_flight_is_not_sent_or_locked(self):
        entered, release = threading.Event(), threading.Event()

        def waiting(*args, **kwargs):
            entered.set()
            self.assertTrue(release.wait(3))
            return response()

        self.post.side_effect = waiting
        with ThreadPoolExecutor(2) as pool:
            first = pool.submit(self.check)
            try:
                self.assertTrue(entered.wait(2))
                duplicate = pool.submit(self.check)
                with self.assertRaises(ValueError):
                    duplicate.result(timeout=1)
            finally:
                release.set()
            self.assertEqual(first.result(timeout=2), self.check())
        self.post.assert_called_once()

    def test_concurrent_limit_enforced(self):
        with ThreadPoolExecutor(5) as pool:
            tasks = [pool.submit(self.check, i) for i in range(5)]
        self.assertEqual(sum(t.exception() is None for t in tasks), 3)
        self.assertEqual(self.post.call_count, 3)
        self.assertEqual(vc.remaining(self.case), 0)

    def test_concurrent_provider_failures_do_not_release_budget(self):
        self.post.side_effect = requests.Timeout
        with ThreadPoolExecutor(5) as pool:
            tasks = [pool.submit(self.check, i) for i in range(5)]
        self.assertTrue(all(isinstance(t.exception(), ValueError) for t in tasks))
        self.assertEqual(self.post.call_count, 3)
        self.assertFalse(self.case._visual_attempts)
        self.assertEqual(vc.remaining(self.case), 0)


if __name__ == "__main__":
    unittest.main()
