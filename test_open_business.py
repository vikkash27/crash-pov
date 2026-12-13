"""No network or provider credentials. All business details are synthetic."""
from unittest import TestCase, main
from unittest.mock import Mock, patch

if __package__:
    from . import open_business as ob
else:
    import open_business as ob


ORIGIN = (40.0, -75.0)


def node(key="101", y=40., x=-75., **tags):
    data = dict(osm_id2=key, shop="bakery", name="Fixture Bakes", addr_housenumber="14-10",
                addr_street="Example Street", addr_unit="2B", addr_city="Exampleton",
                addr_state="PA", addr_postcode="19101", phone="+1 (215) 555-0100",
                website="https://example.org/store")
    return {"geometry": {"x": x, "y": y}, "attributes": dict(data, **tags)}


def response(*features):
    reply = Mock()
    reply.json.return_value = {"features": list(features)}
    return reply


class PublicBusinessTest(TestCase):
    def setUp(self):
        patcher = patch.object(ob.requests, "get")
        self.get = patcher.start()
        self.addCleanup(patcher.stop)

    def test_public_fields_radius_and_one_call(self):
        self.get.return_value = response(node())
        row, = ob.lookup(*ORIGIN)
        self.assertEqual(row, dict(name="Fixture Bakes",
                         address="14-10 Example Street #2B, Exampleton, PA 19101",
                         phone="+1 (215) 555-0100", website="https://example.org/store", email="",
                         source="© OpenStreetMap contributors", source_url="https://www.openstreetmap.org/node/101",
                         distance=0.0, lat=40., lng=-75., complete=True))
        self.get.assert_called_once()
        call = self.get.call_args
        self.assertIn("OSM_NA_Shops", call.args[0])
        self.assertEqual(call.kwargs["params"]["geometry"], "-75.0000000,40.0000000")
        self.assertEqual(call.kwargs["params"]["distance"], 100)
        self.assertLessEqual(call.kwargs["params"]["resultRecordCount"], 80)
        self.assertNotIn("operator", call.kwargs["params"]["outFields"])
        self.assertFalse(call.kwargs["allow_redirects"])
        self.assertIsNotNone(call.kwargs["timeout"])

    def test_sort_deduplicate_and_filter_distance(self):
        self.get.return_value = response(node("103", 40.0005, addr_housenumber="22"),
                                         node(), node(), node("104", 40.001), node("105", x=-75.01))
        rows = ob.lookup(*ORIGIN)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["distance"], 0.0)
        self.assertAlmostEqual(rows[1]["distance"], 55.6, places=1)

    def test_omit_unreliable_and_nonbusiness_records(self):
        self.get.side_effect = [response(node(shop="vacant"), node(shop="closed"),
                                         node(name=None), node(building="residential"), node(addr_country="CA"),
                                         node("0"), node("a/b"), node(y=float("nan")), {}),
                                response(node(amenity="school"), node(amenity="hospital"))]
        self.assertEqual(ob.lookup(*ORIGIN), [])

    def test_incomplete_rows_have_no_invented_contact_or_address(self):
        self.get.return_value = response(node(addr_city=None, phone="555", website="javascript:alert(0)"),
                                         node("105", website="https://maps.google.com/test"),
                                         node("106", addr_state=None, addr_postcode="00000"))
        rows = ob.lookup(*ORIGIN)
        self.assertEqual(len(rows), 3)
        self.assertFalse(any(r["complete"] for r in rows))
        self.assertEqual(rows[0]["phone"], "")
        self.assertEqual(rows[0]["website"], "")
        self.assertNotIn("Exampleton", rows[0]["address"])
        self.assertEqual(rows[1]["website"], "")

    def test_fallback_on_no_rows_and_service_timeout(self):
        for first in (response(), ob.requests.Timeout()):
            self.get.reset_mock()
            self.get.side_effect = [first, response(node(amenity="cafe", shop=None))]
            row, = ob.lookup(*ORIGIN)
            self.assertTrue(row["complete"])
            self.assertEqual(self.get.call_count, 2)
            self.assertIn("OSM_NA_Amenities", self.get.call_args.args[0])

    def test_missing_coverage_distinguished_from_errors(self):
        self.get.side_effect = [response(), response()]
        self.assertEqual(ob.lookup(*ORIGIN), [])
        bad = Mock()
        bad.json.return_value = {"error": {"message": "provider detail"}}
        self.get.side_effect = [bad, ob.requests.Timeout()]
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            ob.lookup(*ORIGIN)

    def test_bad_coordinates_do_not_call_provider(self):
        for args in ((91,0), (0,181), (False,0), (float('nan'),0)):
            with self.assertRaises(ValueError):
                ob.lookup(*args)
        self.get.assert_not_called()


if __name__ == "__main__":
    main()
