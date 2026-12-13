"""Synthetic fixtures only. Run with python3 -m unittest test_businesses."""
import json
import unittest
from unittest.mock import patch

if __package__:
    from . import businesses
else:
    import businesses


def listing(pid="a", name="Example Cafe", number="31-15", **overrides):
    fields = dict(street_number=number, route="Example St", subpremise="5B",
                  sublocality_level_1="Queens", administrative_area_level_1="NY",
                  country="US", postal_code="11102")
    fields.update(overrides.pop("fields", {}))
    row = dict(id=pid, displayName={"text": name}, types=["cafe", "establishment"],
               businessStatus="OPERATIONAL", nationalPhoneNumber="(212) 555-0123",
               websiteUri="https://example.org/branch", googleMapsUri="https://maps.google.com/?id=" + pid,
               formattedAddress=f"{number} Example St #5B, Astoria, NY 11102, USA",
               addressComponents=[dict(types=[k], shortText=v) for k, v in fields.items() if v])
    return dict(row, **overrides)


class BusinessesTest(unittest.TestCase):
    def setUp(self):
        # No real API, credential, site or network access is needed.
        nearby = patch.object(businesses.places, "nearby")
        self.nearby = nearby.start()
        self.addCleanup(nearby.stop)

    def search(self, *rows):
        self.nearby.return_value = list(rows)
        return businesses.lookup(40.76, -73.93)

    def test_single_pass_and_no_cache(self):
        empty = self.search()
        self.assertEqual(empty, [])
        self.assertIs(empty.partial, False)
        self.nearby.assert_called_once_with(40.76, -73.93)
        self.assertEqual(len(self.search(listing())), 1)
        self.assertEqual(self.nearby.call_count, 2)

    def test_saturated_page_caps_calls_merges_hits_and_preserves_branches_and_tenants(self):
        def pages(lat, lng, categories=()):
            self.assertEqual((lat, lng), (40.76, -73.93))
            self.assertLessEqual(len(categories), 50)
            if not categories:
                return [listing(websiteUri="")] + [listing(types=["bus_stop"])] * 19
            if "restaurant" in categories:
                return [listing(), listing("b", number="31-23")]
            return [listing("c", "Other Tenant", types=["gas_station"])]
        self.nearby.side_effect = pages
        result = self.search()
        self.assertIs(result.partial, False)
        self.assertEqual(self.nearby.call_count, 3)
        self.assertEqual([row["name"] for row in result],
                         ["Example Cafe", "Example Cafe", "Other Tenant"])
        self.assertTrue(all(row["complete"] for row in result))

    def test_institutions_generic_pois_and_closed_locations(self):
        excluded = ("park", "tourist_attraction", "subway_station", "government_office",
                    "school", "atm", "apartment_complex", "place_of_worship", "intersection")
        rows = [listing(types=[t, "point_of_interest", "establishment"]) for t in excluded]
        self.assertEqual(self.search(*rows, listing(businessStatus="CLOSED_PERMANENTLY"),
                                     listing(name=" ")), [])
        row, = self.search(listing(types=["pizza_restaurant"], businessStatus="CLOSED_TEMPORARILY"))
        self.assertEqual(row["status"], "CLOSED_TEMPORARILY")

    def test_nyc_printed_city_unit_and_attribution(self):
        attribution = {"provider": "Example provider", "providerUri": "https://example.org/"}
        place = listing(attributions=[attribution])
        row, = self.search(place)
        self.assertEqual(row["address"], place["formattedAddress"])
        self.assertEqual(row["attributions"], [attribution])
        self.assertEqual(row["source_url"], place["googleMapsUri"])
        self.assertEqual(row["email"], "")
        self.assertIs(row["complete"], True)

    def test_postal_components_and_zip_plus_four(self):
        row, = self.search(listing(formattedAddress="", number="12",
                                    fields={"sublocality_level_1": "Manhattan", "postal_code": "10036"}))
        self.assertEqual(row["address"], "12 Example St #5B, New York, NY 10036")
        self.assertIs(row["complete"], True)
        row, = self.search(listing(formattedAddress="31-15 Example St #5B, Astoria, NY 11102-1234"))
        self.assertIs(row["complete"], True)

    def test_incomplete_fields_do_not_count(self):
        for fields in ({"street_number": ""}, {"route": ""}, {"postal_code": "1110"},
                       {"country": "CA"}, {"administrative_area_level_1": "ZZ"}):
            with self.subTest(fields=fields):
                row, = self.search(listing(fields=fields))
                self.assertIs(row["complete"], False)
        for address in ("Example St, Astoria, NY 11102", "31-15 Example St, NY 11102",
                        "31-15 Example St, Astoria, NY 11103", "31-15 Example St, Suite 3, NY 11102",
                        "31-15, Astoria, NY 11102"):
            with self.subTest(address=address):
                row, = self.search(listing(formattedAddress=address))
                self.assertIs(row["complete"], False)
        row, = self.search(listing(websiteUri="javascript:alert(1)", nationalPhoneNumber="555"))
        self.assertEqual((row["website"], row["phone"], row["complete"]), ("", "", False))

    def test_nullable_contact_fields_and_phone_extension(self):
        partial = listing(websiteUri=None, nationalPhoneNumber=None, formattedAddress=None,
                          addressComponents=None, attributions=None)
        phone = "+1 (212) 555-0123 ext. 204"
        incomplete, complete = self.search(partial, listing("b", nationalPhoneNumber=phone),
                                           listing("c", displayName=None))
        self.assertIs(incomplete["complete"], False)
        self.assertIs(complete["complete"], True)
        self.assertEqual(complete["phone"], phone)

    def test_reject_credentials_even_with_empty_user_across_all_links(self):
        for url in ("https://:secret@example.org/", "https://@example.org/",
                    "https://user@example.org/", "https://user:secret@example.org/"):
            with self.subTest(url=url):
                row, = self.search(listing(websiteUri=url, googleMapsUri=url,
                                            attributions=[{"provider": "Source", "providerUri": url}]))
                self.assertEqual((row["website"], row["source_url"], row["complete"]), ("", "", False))
                self.assertEqual(row["attributions"], [{"provider": "Source", "providerUri": ""}])

    def test_malformed_links_omitted_and_valid_links_preserved(self):
        for url in ("https://example.org:bad", "https://example.org:65536", "https://example.org:",
                    "https://bad..org", "https://example.org\\path", "https://example.org/\x00",
                    "https://example.org\n", "https://ex%40ample.org/", "https://[broken", 123):
            with self.subTest(url=url):
                row, = self.search(listing(websiteUri=url))
                self.assertEqual(row["website"], "")
                self.assertIs(row["complete"], False)
        valid = "https://shop.example.org:8443/@branch?lang=en#hours"
        self.assertEqual(self.search(listing(websiteUri=valid))[0]["website"], valid)

    def test_failures_distinct_from_no_hits(self):
        self.nearby.side_effect = RuntimeError("Places HTTP 403")
        with self.assertRaises(RuntimeError):
            self.search()
        self.nearby.assert_called_once()

    def test_supplement_failure_retains_primary_rows_and_logs_no_input_data(self):
        self.nearby.side_effect = [[listing()] * 20, TimeoutError("private error"), []]
        with self.assertLogs(businesses.__name__, level="WARNING") as warnings:
            result = self.search()
        self.assertIs(result.partial, True)
        row, = result
        self.assertIs(row["complete"], True)
        self.assertNotIn("private error", str(warnings.output))
        self.assertEqual(self.nearby.call_count, 3)

    def test_each_supplement_can_fail_independently_without_changing_list_payload(self):
        for failed in ("restaurant", "store"):
            def pages(lat, lng, categories=()):
                if not categories:
                    return [listing()] * 20
                if failed in categories:
                    raise RuntimeError("optional failure")
                return [listing("b", "Other Branch")]

            with self.subTest(failed=failed), self.assertLogs(businesses.__name__, level="WARNING"):
                self.nearby.side_effect = pages
                result = self.search()
                self.assertIsInstance(result, list)
                self.assertIs(result.partial, True)
                self.assertEqual([row["name"] for row in result], ["Example Cafe", "Other Branch"])
                self.assertEqual(json.loads(json.dumps(result)), list(result))
                self.assertNotIn("partial", result[0])

    def test_both_optional_failures_do_not_leak_to_next_lookup(self):
        self.nearby.side_effect = [[listing()] * 20, TimeoutError(), OSError(), [listing()]]
        with self.assertLogs(businesses.__name__, level="WARNING"):
            first = self.search()
        second = self.search()
        self.assertEqual(first, second)
        self.assertIs(first.partial, True)
        self.assertIs(second.partial, False)


if __name__ == "__main__":
    unittest.main()
