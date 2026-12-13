"""Isolated viewer credential boundaries, no external calls."""
import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

import immersive


class ViewerTests(TestCase):
    def test_only_an_explicit_separate_browser_key_is_returned(self):
        key = "AI" + "za" + "x" * 35
        with patch.dict(os.environ, {}, clear=True), patch.object(Path, "read_text") as file:
            file.return_value = "GOOGLE_STREETVIEW_API_KEY=" + key
            self.assertFalse(immersive.browser_key())
            os.environ["GOOGLE_MAPS_BROWSER_KEY"] = key
            self.assertFalse(immersive.browser_key())
            file.return_value = "GOOGLE_PLACES_API_KEY=some-other-key"
            self.assertEqual(immersive.browser_key(), key)

    @patch("street_frame.get",return_value=b"image")
    def test_pairing_lockout_and_no_user_chosen_coordinates(self, get):
        viewer=immersive.Viewer()
        engine=Mock()
        for bad in ("", None, True, "nonascii→", 3):
            with self.assertRaises(ValueError):
                viewer.frame(engine, dict(code=bad))
        get.assert_not_called()
        body=dict(run_id="test", code=viewer.code, heading=90, pitch=10, lat=5, lng=8)
        self.assertEqual(viewer.frame(engine,body), b"image")
        get.assert_called_once_with(engine.current.return_value,90,10)
        for _ in range(5):
            with self.assertRaises(ValueError):
                viewer.frame(engine, {})
        with self.assertRaises(ValueError):
            viewer.frame(engine,body)
        self.assertEqual(get.call_count,1)
