"""Scripted terminal sessions. No credentials or network required."""
from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

if __package__:
    from . import storefronts as cli
else:
    import storefronts as cli


POINT = "40, -75"
STORE = dict(name="Demo Cafe", address="14 Sample St, Exampleton, PA 19101",
             phone="", email="", website="https://democafe.com/", distance=53.2,
             source=cli.open_business.ATTRIBUTION, source_url="https://www.openstreetmap.org/node/123",
             complete=False)
MATCH = dict(address_match=True, review_required=True, phone="(215) 555-0100",
             excerpt="14 Sample St, Exampleton, PA 19101 (215) 555-0100",
             url="https://democafe.com/store")


class StorefrontTest(unittest.TestCase):
    def setUp(self):
        self.lookup = self.enterContext(patch.object(cli.open_business, "lookup", return_value=[STORE.copy()]))
        self.search = self.enterContext(patch.object(cli.web_sources, "search", return_value=[MATCH.copy()]))
        self.enterContext(patch("builtins.open", side_effect=AssertionError("No filesystem I/O")))
        self.enterContext(patch("pathlib.Path.open", side_effect=AssertionError("No credential or output files")))
        self.enterContext(patch("socket.socket", side_effect=AssertionError("No network")))

    def session(self, answers, provider=None):
        output = StringIO()
        replies = iter(answers)

        def ask(prompt):
            print(prompt)
            try:
                return next(replies)
            except StopIteration:
                raise EOFError from None

        args = ["--provider", provider] if provider else []
        with patch("builtins.input", side_effect=ask), redirect_stdout(output):
            code = cli.main(args)
        return code, output.getvalue()

    def test_review_only_and_attribution(self):
        code, output = self.session([POINT, "1"])
        self.assertEqual(code, 0)
        self.lookup.assert_called_once_with(40., -75.)
        self.search.assert_not_called()
        for text in (STORE["name"], "53.2 m", STORE["source"], STORE["source_url"], "ODbL",
                     STORE["address"], STORE["website"], "Email", "Phone", "Missing", "Review only"):
            self.assertIn(text, output)

    def test_reject_invalid_coordinates_and_invalid_store(self):
        for point in ("nan, -75", "40, 195", "0,0,0", "bad"):
            self.assertEqual(self.session([point], "linkup")[0], 2)
        self.lookup.assert_not_called()
        for choice in ("0", "-1", "2", "1,2", "abc"):
            self.assertEqual(self.session([POINT, choice, "INDEPENDENT"], "tavily")[0], 2)
        self.search.assert_not_called()

    def test_no_implicit_billing(self):
        for answers in ([POINT], [POINT, ""], [POINT, "1"], [POINT, "1", ""], [POINT, "1", "yes"]):
            self.session(answers, "tavily")
            self.session(answers, "parallel")
        self.search.assert_not_called()

    def test_hide_website_credentials_and_query_strings(self):
        for website in ("https://example.org/branch?access_token=private-value",
                        "https://user:private-value@example.org/"):
            self.lookup.return_value = [dict(STORE, website=website)]
            code, output = self.session([POINT, ""])
            self.assertEqual(code, 0)
            self.assertNotIn("private-value", output)

    def test_untrusted_incomplete_or_out_of_radius_not_eligible(self):
        self.lookup.return_value = [dict(STORE, source="Untrusted"),
                                   dict(STORE, source_url=STORE["source_url"] + "?private=1"),
                                   dict(STORE, distance=100.1), dict(STORE, name="a\x1b[31m")]
        self.assertEqual(self.session([POINT, "1", "INDEPENDENT"], "linkup")[0], 1)
        self.lookup.return_value = [dict(STORE, address="Sample St")]
        code, output = self.session([POINT, "1", "INDEPENDENT"], "linkup")
        self.assertEqual(code, 1)
        self.assertIn("No search sent", output)
        self.search.assert_not_called()

    def test_selection_sends_only_name_and_address_once(self):
        self.lookup.return_value.insert(0, dict(STORE, name="Other Store", source_url=STORE["source_url"]+"4"))
        for provider, limit in (("linkup", 1), ("tavily", 2), ("parallel", 1)):
            self.search.reset_mock()
            code, output = self.session([POINT, "2", "INDEPENDENT"], provider)
            self.assertEqual(code, 0)
            self.search.assert_called_once_with(STORE["name"], STORE["address"], provider=provider, independent=True)
            self.assertLess(output.index(STORE["source_url"]), output.index("INDEPENDENT"))
            self.assertIn(f"up to {limit} billable", output)
            self.assertIn(MATCH["url"], output)
            self.assertIn(MATCH["excerpt"], output)
            self.assertEqual(self.lookup.return_value[1], STORE)

    def test_source_limits(self):
        self.lookup.return_value = [dict(STORE, source_url=STORE["source_url"]+str(i)) for i in range(90)]
        self.search.return_value = [dict(MATCH, url=MATCH["url"]+str(i)) for i in range(5)]
        code, output = self.session([POINT, "1", "INDEPENDENT"], "linkup")
        self.assertEqual(code, 0)
        self.assertIn("80 to review", output)
        self.assertEqual(output.count("Review candidate"), 3)
        self.search.assert_called_once()

    def test_empty_and_failed_lookups(self):
        self.lookup.return_value = []
        self.assertEqual(self.session([POINT])[0], 1)
        self.lookup.side_effect = RuntimeError("sensitive-provider-detail")
        code, output = self.session([POINT])
        self.assertEqual(code, 2)
        self.assertNotIn("sensitive-provider-detail", output)
        self.search.assert_not_called()

    def test_unmatched_or_failed_enrichment(self):
        self.search.return_value = [dict(MATCH, address_match=False), dict(MATCH, url="javascript:alert(1)")]
        code, output = self.session([POINT, "1", "INDEPENDENT"], "linkup")
        self.assertEqual(code, 1)
        self.assertNotIn(MATCH["phone"], output)
        self.search.side_effect = RuntimeError("sensitive-provider-detail")
        code, output = self.session([POINT, "1", "INDEPENDENT"], "tavily")
        self.assertEqual(code, 2)
        self.assertNotIn("sensitive-provider-detail", output)


if __name__ == "__main__":
    unittest.main()
