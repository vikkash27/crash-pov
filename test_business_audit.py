"""Synthetic, offline tests for the read-only business review summary."""
from copy import deepcopy
import unittest

if __package__:
    from .business_audit import summary
else:
    from business_audit import summary


def store(**changes):
    return dict(dict(name="Example & Co.", address="31-15 Sample Street, Suite 1, Astoria, NY 11102, USA",
                     phone="+1 (212) 555-0100", website="https://example.org/location",
                     email="", complete=True), **changes)


class AuditTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(summary([]), dict(total=0, complete=0, duplicate_groups=[], needs_review=[]))

    def test_duplicate_keys_do_not_mutate_rows_or_count_a_pair_twice(self):
        rows = [store(), store(name="  EXAMPLE and Co ", phone="212.555.0100",
                               address="31-15 SAMPLE ST. STE 1, Astoria, NY 11102")]
        before = deepcopy(rows)
        self.assertEqual(summary(rows), dict(total=2, complete=2, duplicate_groups=[[0, 1]],
                                             needs_review=[0, 1]))
        self.assertEqual(rows, before)

    def test_different_suites_and_tenants_remain_separate(self):
        rows = [store(), store(name="Other Tenant"), store(phone="2125550101",
                address="31-15 Sample Street #2, Astoria, NY 11102")]
        self.assertEqual(summary(rows), dict(total=3, complete=3, duplicate_groups=[], needs_review=[]))

    def test_phone_or_address_overlap_is_not_transitive(self):
        rows = [store(phone="212-555-0123"), store(), store(address="25 New St, Albany, NY 12207")]
        self.assertEqual(summary(rows)["duplicate_groups"], [[0, 1], [1, 2]])

    def test_invalid_rows_are_flagged_even_if_claimed_complete(self):
        for missing in (dict(name=""), dict(phone="123-123-1234"), dict(phone="555"),
                        dict(address="Sample St, Denver, CO 80202"), dict(address="5 Oak, CA 92001"),
                        dict(address="5 Oak, Town, CA 00000"), dict(address="5 Oak, Town, CA 1234"),
                        dict(address="5 Oak, Town, XX 12345"), dict(complete=False),
                        dict(website="", email="bad-email"), dict(website="javascript:alert(1)"),
                        dict(website="https://:secret@example.org/"), dict(source_url="https://bad..org"),
                        dict(website="https://example.org:99999/"), dict(website="https://127.0.0.1/")):
            with self.subTest(missing=missing):
                self.assertEqual(summary([store(**missing)]), dict(
                    total=1, complete=0, duplicate_groups=[], needs_review=[0]))

    def test_email_alternative_and_incomplete_address_match(self):
        rows = [None, store(website="", email="office@example.org"), store(phone="", complete=False)]
        self.assertEqual(summary(rows), dict(total=3, complete=1, duplicate_groups=[[1, 2]],
                                             needs_review=[0, 1, 2]))

    def test_empty_fields_do_not_create_false_matches(self):
        rows = [store(phone="", address="", complete=False)] * 3
        self.assertEqual(summary(rows), dict(total=3, complete=0, duplicate_groups=[],
                                             needs_review=[0, 1, 2]))


if __name__ == "__main__":
    unittest.main()
