"""No external requests, real customer records or credentials."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import os
import unittest
from unittest.mock import Mock, mock_open, patch

import requests
import web_sources as web


NAME = 'Demo Cafe'
ADDRESS = '14 Example St, Exampleton, MA 02110'
URL = 'https://locations.democafe.com/exampleton'
TITLE = 'Demo Cafe | Exampleton'
TEXT = '14 Example Street, Exampleton, MA 02110 Phone: (617) 555-0100'
CLI = ['--name', NAME, '--address', ADDRESS]


def reply(*rows, status=200):
    mock = Mock(status_code=status)
    mock.json.return_value = {'results': list(rows)}
    return mock


def lookup(provider='tavily', address=ADDRESS):
    return web.search(NAME, address, provider, independent=True)


class WebSourceTests(unittest.TestCase):
    def setUp(self):
        self.post = self.enterContext(patch('web_sources.requests.post'))
        self.enterContext(patch.dict(os.environ, {
            'TAVILY_API_KEY': 'synthetic-only-one',
            'LINKUP_API_KEY': 'synthetic-only-two',
            'PARALLEL_API_KEY': 'synthetic-only-three'
        }, clear=True))
        self.local = self.enterContext(patch('web_sources.Path.open', side_effect=FileNotFoundError))

    def test_cli_defaults_to_dry_run(self):
        with patch('web_sources._credential') as key, redirect_stdout(io.StringIO()) as out:
            web.main(CLI)
            self.assertEqual(json.loads(out.getvalue())['requests'], 0)
            key.assert_not_called()
            self.post.assert_not_called()

    def test_consent_and_valid_business_inputs_before_credentials(self):
        with self.assertRaises(ValueError):
            web.search(NAME, ADDRESS)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            web.main(CLI + ['--live'])
        for name, address in [(NAME, '14 Example Street'), ('Google Maps', ADDRESS),
                              ('(212) 555-0123', ADDRESS), ('https://bad', ADDRESS),
                              (NAME, '14 Oak St Apt 4, Exampleton, MA 02110'),
                              (NAME, '14 Oak St, Exampleton, ZZ 02110')]:
            with self.assertRaises(ValueError):
                web.search(name, address, independent=True)
        self.post.assert_not_called()
        self.local.assert_not_called()

    def test_tavily_uses_extract_not_a_search_summary(self):
        search = reply(dict(url=URL, title=TITLE, content='Wrong snippet'))
        self.post.side_effect = [search, reply(dict(url=URL, raw_content=TEXT))]
        rows = lookup()
        self.assertEqual(rows, [dict(url=URL, title=TITLE, excerpt=TEXT, address_match=True,
                                     phone='(617) 555-0100', review_required=True)])
        a, b = self.post.call_args_list
        self.assertEqual(a.args, ('https://api.tavily.com/search',))
        self.assertEqual(b.args, ('https://api.tavily.com/extract',))
        self.assertEqual(b.kwargs['json']['urls'], [URL])
        for request in (a, b):
            self.assertFalse(request.kwargs['allow_redirects'])
            self.assertNotIn('synthetic', str(request.kwargs['json']))
            self.assertEqual(request.kwargs['headers']['Authorization'], 'Bearer synthetic-only-one')
        self.local.assert_not_called()

    def test_no_extraction_for_directories_auth_or_lookalikes(self):
        for url in ['https://yelp.com/democafe', URL + '?token=abc', URL + '/login',
                    'https://democafe.com.evil.biz', 'http://democafe.com',
                    'https://democafe.com@evil.biz', 'https://127.0.0.1', URL + '/%61uth']:
            self.post.reset_mock()
            self.post.return_value = reply(dict(url=url, title=TITLE, content=TEXT))
            self.assertEqual(lookup(), [])
            self.post.assert_called_once()

    def test_dedupe_batch_limit_and_reordered_partial_extract(self):
        urls = [URL + str(i) for i in (1, 1, 2, 3, 4)]
        extracts = reply(dict(url=urls[2], raw_content=TEXT),
                         dict(url=urls[0], raw_content='Other branch'),
                         dict(url='https://evil.biz', raw_content=TEXT))
        extracts.json.return_value['failed_results'] = [dict(url=urls[3])]
        self.post.side_effect = [reply(*(dict(url=url, title=TITLE) for url in urls)), extracts]
        self.assertEqual([r['url'] for r in lookup()], [urls[2]])
        self.assertEqual(self.post.call_args.kwargs['json']['urls'], [urls[0], urls[2], urls[3]])

    def test_extract_failure_does_not_fall_back_to_a_summary(self):
        self.post.side_effect = [reply(dict(url=URL, title=TITLE, content=TEXT)), reply()]
        self.assertEqual(lookup(), [])

    def test_linkup_one_standard_search_no_fallback(self):
        self.post.return_value = reply(dict(url=URL, name=TITLE, content=TEXT))
        with redirect_stdout(io.StringIO()) as out:
            web.main(CLI + ['--live', '--independent', '--provider', 'linkup'])
        self.assertEqual(json.loads(out.getvalue())['status'], 'needs_review')
        self.assertNotIn('synthetic', out.getvalue())
        self.post.assert_called_once()
        request = self.post.call_args
        self.assertEqual(request.args, ('https://api.linkup.so/v1/search',))
        self.assertEqual(request.kwargs['json']['outputType'], 'searchResults')
        self.assertEqual(request.kwargs['headers']['Authorization'], 'Bearer synthetic-only-two')

    def test_parallel_v1_one_bounded_search_and_exact_excerpt(self):
        self.post.return_value = reply(dict(url=URL, title=TITLE, publish_date=None,
                                            excerpts=['Other branch.', 'Location details\n' + TEXT]))
        with redirect_stdout(io.StringIO()) as out:
            web.main(CLI + ['--live', '--independent', '--provider', 'parallel'])
        report = json.loads(out.getvalue())
        self.assertEqual(report['status'], 'needs_review')
        self.assertNotIn('synthetic', out.getvalue())
        self.assertEqual(report['results'], [dict(url=URL, title=TITLE, excerpt=TEXT,
                         phone='(617) 555-0100', address_match=True, review_required=True)])
        self.post.assert_called_once()
        request = self.post.call_args
        self.assertEqual(request.args, ('https://api.parallel.ai/v1/search',))
        self.assertEqual(request.kwargs['headers'], {'x-api-key': 'synthetic-only-three'})
        self.assertFalse(request.kwargs['allow_redirects'])
        self.assertEqual(request.kwargs['timeout'], (3, 12))
        payload = request.kwargs['json']
        self.assertNotIn('synthetic', str(payload))
        self.assertEqual(len(payload['search_queries']), 1)
        self.assertIn(ADDRESS, payload['search_queries'][0])
        self.assertNotIn('source_policy', payload)
        self.assertNotIn('max_results', payload)
        settings = payload['advanced_settings']
        self.assertEqual(settings['max_results'], 5)
        self.assertIn('democafe.com', settings['source_policy']['include_domains'])
        self.assertNotIn('fetch_policy', settings)
        self.local.assert_not_called()

    def test_parallel_preflight_and_known_domain_narrowing(self):
        with patch('web_sources._credential') as key, redirect_stdout(io.StringIO()) as out:
            web.main(CLI + ['--provider', 'parallel'])
            self.assertEqual(json.loads(out.getvalue())['max_live_requests'], 1)
            with self.assertRaises(ValueError):
                web.search(NAME, ADDRESS, 'parallel')
            with self.assertRaises(ValueError):
                web.search(NAME, ADDRESS, 'parallel', independent=True, official_domain='evil.biz')
            key.assert_not_called()
            self.post.assert_not_called()
        self.post.return_value = reply(dict(url=URL, title=TITLE, excerpts=[TEXT]))
        self.assertEqual(web.search(NAME, ADDRESS, 'parallel', independent=True,
                                    official_domain='democafe.org'), [])
        settings = self.post.call_args.kwargs['json']['advanced_settings']
        self.assertEqual(settings['source_policy']['include_domains'], ['democafe.org'])

    def test_parallel_does_not_stitch_excerpts_or_accept_raw_summary(self):
        self.post.return_value = reply(
            dict(url=URL, title=TITLE, excerpts=['14 Example Street,', 'Exampleton, MA 02110']),
            dict(url=URL+'/other', title=TITLE, content=TEXT, excerpts=TEXT),
            dict(url=URL+'/a', title='Different brand', excerpts=[TEXT]),
            dict(url='https://democafe.com.evil.biz/', title=TITLE, excerpts=[TEXT]),
            dict(url=URL+'/b', title=TITLE, excerpts=[TEXT.replace('14', '114')]))
        self.assertEqual(lookup('parallel'), [])
        self.post.assert_called_once()

    def test_parallel_deduplicates_source_and_suppresses_conflicts(self):
        self.post.return_value = reply(dict(url=URL, title=TITLE, excerpts=[
            ADDRESS, '(617) 555-0100', TEXT, TEXT.replace('0100', '0199')]))
        row, = lookup('parallel')
        self.assertEqual(row['phone'], '')
        self.assertNotIn('555', row['excerpt'])
        self.post.return_value = reply(dict(url=URL, title=TITLE, excerpts=[ADDRESS, '(617) 555-0100']))
        self.assertEqual(lookup('parallel')[0]['phone'], '')

    def test_parallel_failure_does_not_chain_or_retry(self):
        self.post.return_value = reply(status=302)
        with self.assertRaisesRegex(RuntimeError, 'HTTP 302'):
            lookup('parallel')
        self.post.assert_called_once()

    def test_compact_state_and_agreeing_markdown_phone(self):
        text = ('## Address\n\n14 Example Street  \nExampleton,MA02110\n\n'
                '[(617) 555-0100](tel:+1-617-555-0100)\n\n## Store Hours')
        self.post.return_value = reply(dict(url=URL + '?ct-referrer=perplexity',
                                            title=TITLE, excerpts=[text]))
        row, = lookup('parallel')
        self.assertEqual(row['url'], URL)
        self.assertEqual(row['phone'], '(617) 555-0100')
        self.assertEqual(row['excerpt'], '14 Example Street Exampleton, MA 02110 (617) 555-0100')
        self.post.assert_called_once()

    def test_unsafe_referrals_and_paths_stay_blocked(self):
        for suffix in ('?ct-referrer=foo&redirect=evil', '?ct-referrer=https://evil.example',
                       '?ct-referrer=foo%2Fbar', '?ct-referrer=foo#bad', '?redirect=safe',
                       '?ct-referrer=bar?token=hidden', '/login?ct-referrer=safe',
                       '/redirect?ct-referrer=safe', '/../admin?ct-referrer=safe'):
            with self.subTest(suffix=suffix):
                self.post.return_value = reply(dict(url=URL + suffix, title=TITLE, excerpts=[TEXT]))
                self.assertEqual(lookup('parallel'), [])

    def test_no_phone_from_mismatched_or_malicious_markdown(self):
        for link in ('[(617) 555-0100](tel:+1-617-555-0199)',
                     '[(617) 555-0100](https://bad.example)',
                     '[(617) 555-0100](tel:+1-617-555-0100?redirect=bad)',
                     '[(617) 555-0100](tel:+44-617-555-0100)',
                     '[(617) 555-0100](tel:+1-617-555-0100) or 212-555-0199',
                     '[Call us](tel:+1-617-555-0100)'):
            with self.subTest(link=link):
                self.post.return_value = reply(dict(url=URL, title=TITLE, excerpts=[ADDRESS + ' ' + link]))
                row, = lookup('parallel')
                self.assertEqual(row['phone'], '')
                self.assertEqual(row['excerpt'], ADDRESS)

    def test_compact_state_requires_exact_complete_address_within_one_excerpt(self):
        for excerpts in (['14 Example Street Exampleton,MA021100'],
                         ['14 Example Street Exampleton,MA02110-1000'],
                         ['14 Example Street Exampleton,MA02111'],
                         ['14 Example Street Exampleton,ma02110'],
                         ['14 Example Street Exampleton MA02110'],
                         ['114 Example Street Exampleton,MA02110'],
                         ['14 Example Street Exampleton,MA', '02110']):
            with self.subTest(excerpts=excerpts):
                self.post.return_value = reply(dict(url=URL, title=TITLE, excerpts=excerpts))
                self.assertEqual(lookup('parallel'), [])

    def test_different_branch_substrings_moved_and_wrong_brand_rejected(self):
        for text in [TEXT.replace('14', '114'), TEXT.replace('14', '12-14'),
                     TEXT.replace('02110', '02111'), TEXT.replace('MA', 'CA'),
                     TEXT.replace('Exampleton', 'Other'), TEXT.replace('Street', 'Road'),
                     'Permanently closed ' + TEXT, TEXT.replace('Street', 'Street Suite 7')]:
            self.post.return_value = reply(dict(url=URL, name=TITLE, content=text))
            self.assertEqual(lookup('linkup'), [])
        self.post.return_value = reply(dict(url=URL, name='Demo Cafeteria', content=TEXT))
        self.assertEqual(lookup('linkup'), [])

    def test_suite_must_match(self):
        address = ADDRESS.replace('St,', 'St, Suite 5,')
        self.post.return_value = reply(dict(url=URL, name=TITLE, content=TEXT))
        self.assertEqual(lookup('linkup', address), [])
        self.post.return_value = reply(dict(url=URL, name=TITLE, content=TEXT.replace('Street', 'Street Ste. 5')))
        self.assertTrue(lookup('linkup', address)[0]['address_match'])

    def test_no_phone_guess_for_ambiguous_or_personal_numbers(self):
        for text in [ADDRESS, TEXT + ' or (212) 555-0112', TEXT.replace('Phone', 'Fax'),
                     TEXT.replace('Phone', 'Owner mobile'), TEXT + ' ext 10']:
            self.post.return_value = reply(dict(url=URL, name=TITLE, content=text))
            row, = lookup('linkup')
            self.assertEqual(row['phone'], '')
            self.assertNotIn('555', row['excerpt'])

    def test_withhold_conflicting_phones_across_pages(self):
        self.post.return_value = reply(
            dict(url=URL, name=TITLE, content=TEXT),
            dict(url=URL + '/contact', name=TITLE, content=TEXT.replace('0100', '0199')))
        rows = lookup('linkup')
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(not row['phone'] and '555' not in row['excerpt'] for row in rows))

    def test_mississippi_postal_code_does_not_trigger_title_filter(self):
        address = '14 Oak St, Demo Town, MS 39000'
        self.post.return_value = reply(dict(url=URL, name=TITLE, content=address))
        self.assertTrue(lookup('linkup', address)[0]['address_match'])

    def test_credential_source_is_provider_specific_and_never_printed(self):
        os.environ.clear()
        with self.assertRaisesRegex(RuntimeError, 'TAVILY_API_KEY'):
            lookup()
        self.post.assert_not_called()
        self.local.side_effect = None
        self.local.return_value = mock_open(read_data='OTHER=ignore\nLINKUP_API_KEY="demo-only"\n')()
        self.post.return_value = reply()
        self.assertEqual(lookup('linkup'), [])
        self.assertEqual(self.post.call_args.kwargs['headers']['Authorization'], 'Bearer demo-only')

    def test_sanitise_failures_no_retry_or_provider_switch(self):
        self.post.side_effect = [requests.Timeout('hidden text'), reply(status=302),
                                 reply(status=401), reply(status=429)]
        for _ in range(4):
            with self.assertRaises(RuntimeError) as caught:
                lookup()
            self.assertNotIn('hidden', str(caught.exception))
            self.assertNotIn('synthetic', str(caught.exception))
        self.assertEqual(self.post.call_count, 4)


if __name__ == '__main__':
    unittest.main()
