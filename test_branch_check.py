"""Offline contract tests. All records, excerpts and credentials are synthetic."""
from contextlib import redirect_stdout
from io import StringIO
import json
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

if __package__:
    from . import branch_check as bc
else:
    import branch_check as bc


SOURCE = "https://records.example.org/registered-shops/demo"
SITE = "https://locations.democafe.com/uptown"
ARGS = ("Demo Cafe", "14 Example St", "Exampleton", SOURCE)
RECORD = "Demo Cafe · 14 Example Street, Exampleton, NY 10001"
BRANCH = "Demo Cafe\n14 Example St.\nExampleton, NY 10001"


def page(url, excerpt):
    return dict(url=url, title="Demo Cafe", publish_date=None, excerpts=[excerpt])


def extract(*rows):
    return dict(extract_id="extract_demo", results=list(rows), errors=[], warnings=None,
                usage=[{"name": "sku_extract_excerpts", "count": len(rows)}])


def search(*urls):
    # Search snippets alone must never count as verification.
    return dict(search_id="search_demo", results=[page(url, BRANCH) for url in urls], warnings=None)


def response(payload, status=200):
    res = MagicMock(status=status)
    res.read.return_value = json.dumps(payload).encode()
    return res


class BranchTest(unittest.TestCase):
    def setUp(self):
        fake = SimpleNamespace(environ={"PARALLEL_API_KEY": "mock-credential"})
        env = patch.object(bc, "os", fake)
        self.addCleanup(env.stop)
        self.env = env.start().environ
        connection = patch.object(bc, "HTTPSConnection")
        self.addCleanup(connection.stop)
        self.https = connection.start()
        self.api = self.https.return_value
        self.cli = ["--name", ARGS[0], "--street", ARGS[1], "--city", ARGS[2], "--source-url", SOURCE]

    def check(self, *payloads):
        self.api.getresponse.side_effect = [response(p) for p in payloads]
        return bc.check(*ARGS, live=True, independent=True)

    def test_cli_dry_run_default_and_explicit(self):
        self.env.clear()
        for extra in ([], ["--dry-run"]):
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(bc.main(self.cli + extra), 0)
            result = json.loads(output.getvalue())
            self.assertEqual((result["status"], result["requests"]), ("dry_run", 0))
        self.https.assert_not_called()

    def test_live_requires_separate_provenance_confirmation_and_key(self):
        with self.assertRaises(ValueError):
            bc.check(*ARGS, live=True)
        self.env.clear()
        with self.assertRaisesRegex(RuntimeError, "PARALLEL_API_KEY"):
            bc.check(*ARGS, live=True, independent=True)
        self.https.assert_not_called()

    def test_unsafe_inputs_never_leave_the_process(self):
        for url in ("https://maps.google.com/place/123", "https://maps.app.goo.gl/a",
                    "https://google.co.uk/x", "https://records.example.org/?token=abc",
                    "https://user:pass@records.example.org", "http://records.example.org",
                    "https://127.0.0.1/a", "https://records.example.org/%40name"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                bc.check(*ARGS[:3], url, live=True, independent=True)
        for name in ("person@example.org", "(212) 555-0100", "Google Maps", "https://example.org"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                bc.check(name, *ARGS[1:], live=True, independent=True)
        self.https.assert_not_called()

    def test_v1_contract_quotes_only_and_exact_first_party_url(self):
        source = page(SOURCE, "Section Title: Public record\nContent:\n" + RECORD)
        brand = page(SITE, BRANCH + "\n(212) 555-0100\nprivate@example.org")
        result = self.check(extract(source),
                            search("https://www.yelp.com/biz/demo", "https://democafe.com.evil.org/",
                                   "https://maps.google.com/demo", SITE, SITE),
                            extract(brand))
        self.assertEqual(result, dict(status="candidate", review_required=True,
                                      source_url=SOURCE, source_quote=RECORD,
                                      candidate_url=SITE, candidate_quote=BRANCH))
        calls = self.api.request.call_args_list
        self.assertEqual([c.args[1] for c in calls], ["/v1/extract", "/v1/search", "/v1/extract"])
        self.assertEqual(self.api.close.call_count, 3)
        for connection in self.https.call_args_list:
            self.assertEqual(connection.args, ("api.parallel.ai",))
        for call in calls:
            self.assertEqual(call.args[0], "POST")
            self.assertEqual(call.args[3]["x-api-key"], "mock-credential")
            self.assertNotIn("mock-credential", call.args[2])
        first, query, last = [json.loads(c.args[2]) for c in calls]
        self.assertNotIn("Demo Cafe", first["objective"])
        self.assertEqual(first["urls"], [SOURCE])
        self.assertEqual(last["urls"], [SITE])
        self.assertIn("NY 10001", query["search_queries"][0])
        self.assertNotIn("max_results", query)
        self.assertIn("google.com", query["advanced_settings"]["source_policy"]["exclude_domains"])

    def test_source_gate_requires_a_single_complete_address_in_one_quote(self):
        for text in (RECORD.replace("14 ", "114 "), RECORD.replace("Cafe", "Bakery"),
                     RECORD.replace("Street", "Street #2"), RECORD.replace("10001", ""),
                     RECORD.replace("Exampleton", "Smallville"), RECORD.replace("NY", "ZZ"),
                     RECORD + "\n" + RECORD.replace("NY", "NJ")):
            with self.subTest(text=text):
                self.api.reset_mock()
                result = self.check(extract(page(SOURCE, text)))
                self.assertEqual(result["status"], "abstain")
                self.api.request.assert_called_once()

    def test_wrong_branch_in_extract_beats_matching_search_snippet(self):
        for text in (BRANCH.replace("14 ", "15 "), BRANCH.replace("10001", "10002"),
                     BRANCH.replace("NY", "NJ"), BRANCH.replace("Cafe", "Company"),
                     BRANCH + "\n" + BRANCH.replace("10001", "12345")):
            with self.subTest(text=text):
                result = self.check(extract(page(SOURCE, RECORD)), search(SITE), extract(page(SITE, text)))
                self.assertEqual(result["status"], "abstain")
                self.assertNotIn("candidate_url", result)

    def test_multiple_matching_locations_or_too_many_urls_abstain(self):
        other = SITE + "-other"
        result = self.check(extract(page(SOURCE, RECORD)), search(SITE, other),
                            extract(page(SITE, BRANCH), page(other, BRANCH)))
        self.assertEqual(result["status"], "abstain")
        result = self.check(extract(page(SOURCE, RECORD)), search(*(SITE + str(k) for k in range(4))))
        self.assertEqual(result["status"], "abstain")

    def test_conflicting_zip_extensions_abstain(self):
        result = self.check(extract(page(SOURCE, RECORD + "-0123")), search(SITE),
                            extract(page(SITE, BRANCH + "-1234")))
        self.assertEqual(result["status"], "abstain")

    def test_reject_malformed_and_partial_extraction(self):
        for row in ({"url": SOURCE, "excerpts": {RECORD: "bad shape"}},
                    {"url": [SOURCE], "excerpts": [RECORD]},
                    {"url": SOURCE, "excerpts": [RECORD, None]}):
            with self.subTest(row=row), self.assertRaises(RuntimeError):
                self.check(extract(row))
        with self.assertRaises(RuntimeError):
            self.check(extract(page(SOURCE, RECORD)), search(SITE, SITE + "-other"),
                       extract(page(SITE, BRANCH)))

    def test_errors_are_distinct_and_do_not_dump_response_or_key(self):
        self.api.getresponse.side_effect = [response({"error": "private failure"}, 429)]
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(bc.main(self.cli + ["--independent", "--live"]), 2)
        self.assertIn("HTTP 429", output.getvalue())
        self.assertNotIn("private failure", output.getvalue())
        self.assertNotIn("mock-credential", output.getvalue())
        with self.assertRaises(RuntimeError):
            self.check(dict(errors=[{"error":"not found"}], results=[]))
        with self.assertRaises(RuntimeError):
            self.check(extract(page(SITE, RECORD)))


if __name__ == "__main__":
    unittest.main()
