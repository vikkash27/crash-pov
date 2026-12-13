import json
import unittest

from agencies import options
from test_state_hint import POINTS


class AgencyRouting(unittest.TestCase):
    def test_all_states_plus_dc(self):
        for state, (lat, lng) in POINTS.items():
            data = options(dict(mode="live", lat=lat, lng=lng))
            self.assertEqual(data["suggestion"], state)
            self.assertTrue(data["states"][state]["url"].startswith("https://"))

    def test_mixed_postal_states_and_near_borders(self):
        fixtures = [dict(mode="sample", lat=34.05, lng=-118.24),
                    dict(mode="live", lat=36.99591, lng=-105.5),
                    dict(mode="live", lat=34.05, lng=-118.24, addresses=[
                        dict(address="1 Example St, Test, CA 90001"),
                        dict(address="2 Example St, Test, NV 89001")])]
        for state in fixtures:
            data = options(state)
            self.assertEqual(data["suggestion"], "")
            self.assertNotIn("Example St", json.dumps(data))

    def test_agencies_are_scoped_and_editable(self):
        states = options({})["states"]
        self.assertEqual(states["WY"]["policies"], [])
        self.assertEqual(len(states["TX"]["policies"]), 2)
        self.assertEqual(len(states["OH"]["policies"]), 2)
        for row in states.values():
            for entry in row["policies"]:
                self.assertTrue(entry["agency"] and entry["text"] and entry["url"].startswith("https://"))
        states["TX"]["policies"].clear()
        self.assertEqual(len(options({})["states"]["TX"]["policies"]), 2)
