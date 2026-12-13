"""Offline public reference points, synthetic border checks and asset failures."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import state_hint as states

# Approximate interior points for every state and the District of Columbia.
POINTS = {
    "AL": (33.52, -86.81), "AK": (61.18, -149.85), "AZ": (33.45, -112.07),
    "AR": (34.74, -92.27), "CA": (34.05, -118.24), "CO": (39.74, -104.99),
    "CT": (41.76, -72.68), "DE": (39.16, -75.52), "DC": (38.91, -77.04),
    "FL": (28.54, -81.38), "GA": (33.75, -84.39), "HI": (21.316, -157.83),
    "ID": (43.62, -116.21), "IL": (39.80, -89.65), "IN": (39.77, -86.16),
    "IA": (41.59, -93.62), "KS": (37.69, -97.34), "KY": (38.04, -84.50),
    "LA": (30.45, -91.12), "ME": (44.31, -69.78), "MD": (39.35, -76.64),
    "MA": (42.26, -71.80), "MI": (42.73, -84.56), "MN": (44.98, -93.27),
    "MS": (32.30, -90.18), "MO": (38.58, -92.17), "MT": (46.59, -112.03),
    "NE": (40.81, -96.68), "NV": (36.17, -115.14), "NH": (43.21, -71.54),
    "NJ": (40.49, -74.45), "NM": (35.09, -106.65), "NY": (40.75, -73.98),
    "NC": (35.78, -78.64), "ND": (46.81, -100.78), "OH": (39.96, -83.00),
    "OK": (35.47, -97.52), "OR": (44.05, -123.09), "PA": (40.27, -76.88),
    "RI": (41.83, -71.46), "SC": (34.00, -81.03), "SD": (44.37, -100.35),
    "TN": (36.16, -86.78), "TX": (30.27, -97.74), "UT": (40.76, -111.89),
    "VT": (44.26, -72.58), "VA": (37.54, -77.44), "WA": (47.66, -122.31),
    "WV": (38.35, -81.63), "WI": (43.07, -89.45), "WY": (41.14, -104.82),
}


class StateHints(unittest.TestCase):
    def test_all_states_and_dc(self):
        self.assertEqual(len(POINTS), 51)
        for state, coords in POINTS.items():
            with self.subTest(state=state):
                self.assertEqual(states.suggest(*coords), state)

    def test_sparse_regions_and_positive_aleutian_longitude(self):
        for coord, expected in [((52.91, 173.17), "AK"), ((68.0, -151.0), "AK"),
                                ((42.3, -107.9), "WY"), ((38.5, -116.7), "NV"),
                                ((19.52, -155.5), "HI")]:
            self.assertEqual(states.suggest(*coord), expected)

    def test_border_and_both_sides(self):
        # At this longitude the Census CO/NM segment crosses 36.99591° N,
        # about 455 m south of the nominal 37th parallel.
        for lat in (36.988, 36.99591, 37.004):
            self.assertEqual(states.suggest(lat, -105.5), "")
        self.assertEqual(states.suggest(36.98, -105.5), "NM")
        self.assertEqual(states.suggest(37.02, -105.5), "CO")
        self.assertEqual(states.suggest(36.999, -109.045), "")

    def test_no_match_for_water_other_countries_or_territories(self):
        for coords in [(0, 0), (48.86, 2.35), (43.65, -79.38), (18.46, -66.12),
                       (36.5, -71), (50, 179.95), (25.5, -145)]:
            self.assertEqual(states.suggest(*coords), "")

    def test_invalid_values(self):
        for coord in [(True, -100), (40, False), (40, "west"), (42, -181), (45, 181),
                      ("NaN", -99), (float("inf"), -100), (40, None), ([], {})]:
            self.assertEqual(states.suggest(*coord), "")

    def test_missing_corrupt_or_removed_after_load(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "copy.gz"
            original = states._DATA.read_bytes()
            with patch.object(states, "_DATA", path):
                self.assertEqual(states.suggest(*POINTS["TX"]), "")
                path.write_bytes(b"broken")
                self.assertEqual(states.suggest(*POINTS["TX"]), "")
                path.write_bytes(original[:-1] + b"Z")
                self.assertEqual(states.suggest(*POINTS["TX"]), "")
                path.write_bytes(original)
                self.assertEqual(states.suggest(*POINTS["TX"]), "TX")
                path.unlink()
                self.assertEqual(states.suggest(*POINTS["TX"]), "")


if __name__ == "__main__":
    unittest.main()
