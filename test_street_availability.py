"""Synthetic coordinates and mocked credentials only. No provider calls."""
import os
import unittest
from unittest.mock import patch, mock_open
from urllib.parse import parse_qs, urlsplit

import requests

import street_availability as street


class StreetAvailabilityTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {'GOOGLE_STREETVIEW_API_KEY': 'synthetic-key'},
                                     clear=True))
        self.local = self.enterContext(patch('street_availability.Path.open',
                                             side_effect=FileNotFoundError))
        self.get = self.enterContext(patch('street_availability.requests.get'))
        self.response = self.get.return_value
        self.response.status_code = 200
        self.response.json.return_value = dict(status='OK', pano_id='pano_test-001', date='2024-09',
                                               url='https://invalid.example/', error_message='private')

    def local_text(self, text):
        self.local.side_effect = None
        self.local.return_value = mock_open(read_data=text)()

    def test_metadata_only_and_keyless_maps_link(self):
        result = street.check('0', '0')
        self.local.assert_not_called()
        self.get.assert_called_once_with(
            'https://maps.googleapis.com/maps/api/streetview/metadata',
            params=dict(source='outdoor', radius=50, location='0.0000000,0.0000000', key='synthetic-key'),
            allow_redirects=False, timeout=5)
        self.assertEqual(set(result), {'status', 'date', 'url'})
        self.assertEqual(result['status'], 'available')
        self.assertEqual(result['date'], '2024-09')
        url = urlsplit(result['url'])
        self.assertEqual((url.scheme, url.netloc, url.path), ('https', 'www.google.com', '/maps/@'))
        self.assertEqual(parse_qs(url.query), dict(api=['1'], map_action=['pano'],
                                                  viewpoint=['0.0000000,0.0000000'],
                                                  pano=['pano_test-001']))
        self.assertNotIn('synthetic-key', str(result))

    def test_no_key_is_disabled(self):
        os.environ.clear()
        self.assertEqual(street.check(0, 0), dict(status='disabled', date='', url=''))
        self.get.assert_not_called()

    def test_trailing_period_stays_in_one_opaque_panorama_query_value(self):
        # A synthetic 35-character token followed by a period matches the observed format.
        for pano in ['A_b-123' * 5 + '.', 'x' * 255 + '.', 'x' * 256]:
            with self.subTest(length=len(pano)):
                self.response.json.return_value['pano_id'] = pano
                result = street.check(0, 0)
                self.assertEqual(result['status'], 'available')
                url = urlsplit(result['url'])
                self.assertEqual((url.scheme, url.netloc, url.path),
                                 ('https', 'www.google.com', '/maps/@'))
                self.assertEqual(parse_qs(url.query), dict(api=['1'], map_action=['pano'],
                                                          viewpoint=['0.0000000,0.0000000'],
                                                          pano=[pano]))

    def test_panorama_id_rejects_extra_punctuation_and_delimiters(self):
        for pano in ['.', '..', '.abc', 'abc..', 'abc..def', 'abc./def', 'abc.\\def',
                     'abc.def?ghi', 'abc.def&key=other', 'abc.def#ghi', 'abc.%2Fdef',
                     'abc. def', 'abc.é', 'abc.\n', 'x-synthetic-key.', 'x' * 256 + '.']:
            self.response.json.return_value['pano_id'] = pano
            self.assertEqual(street.check(0, 0), dict(status='unavailable', date='', url=''))

    def test_local_streetview_before_fallback(self):
        os.environ.clear()
        os.environ['GOOGLE_PLACES_API_KEY'] = 'mock-fallback'
        self.local_text('UNRELATED_KEY=x\nGOOGLE_STREETVIEW_API_KEY="mock-primary"\n')
        street.check(0, 0)
        self.assertEqual(self.get.call_args.kwargs['params']['key'], 'mock-primary')

    def test_fallback_keys(self):
        os.environ.clear()
        os.environ['GOOGLE_PLACES_API_KEY'] = 'mock-fallback'
        street.check(0, 0)
        self.assertEqual(self.get.call_args.kwargs['params']['key'], 'mock-fallback')
        os.environ.clear()
        self.local_text("GOOGLE_PLACES_API_KEY='mock-local'\n")
        street.check(0, 0)
        self.assertEqual(self.get.call_args.kwargs['params']['key'], 'mock-local')

    def test_invalid_centres_never_sent(self):
        for values in [(91, 0), (0, -190), (None, 0), (True, 0), ('nan', 0), (0, 'inf')]:
            self.assertEqual(street.check(*values)['status'], 'unavailable')
        self.get.assert_not_called()
        self.local.assert_not_called()

    def test_status_mapping_with_no_raw_data(self):
        for status, expected in [('ZERO_RESULTS', 'empty'), ('NOT_FOUND', 'empty'),
                                 ('REQUEST_DENIED', 'denied'), ('INVALID_REQUEST', 'unavailable'),
                                 ('OVER_QUERY_LIMIT', 'unavailable'), ('UNKNOWN_ERROR', 'unavailable'),
                                 (['OK'], 'unavailable'), ('ok', 'unavailable')]:
            self.response.json.return_value.update(status=status, error_message='synthetic-key')
            self.assertEqual(street.check(0, 0), dict(status=expected, date='', url=''))

    def test_malformed_metadata_and_echoed_key(self):
        for value in [None, [], {}, 'invalid', {'status': 'OK'}]:
            self.response.json.return_value = value
            self.assertEqual(street.check(0, 0)['status'], 'unavailable')
        for pano in ['', '?pano=bad', 'https://invalid.example', 'x&key=abc', None,
                     'synthetic-key', 'x'*257, 'abc\n', {}, 42]:
            self.response.json.return_value = dict(status='OK', pano_id=pano)
            self.assertEqual(street.check(0, 0), dict(status='unavailable', date='', url=''))

    def test_month_is_optional_and_never_invented(self):
        for value in ['2020', '', '2020-13', '2020-00', '2020-01-01', 'x', None, 2020]:
            self.response.json.return_value['date'] = value
            result = street.check(0, 0)
            self.assertEqual((result['status'], result['date']), ('available', ''))

    def test_http_errors_and_redirects(self):
        for code in [301, 302, 401, 403, 429, 500]:
            self.response.status_code = code
            self.assertEqual(street.check(0, 0)['status'], 'denied' if code in (401, 403)
                             else 'unavailable')
        self.response.json.assert_not_called()
        self.assertEqual(self.get.call_count, 6)

    def test_timeout_and_invalid_json(self):
        self.response.json.side_effect = ValueError('synthetic-key')
        self.assertEqual(street.check(0, 0), dict(status='unavailable', date='', url=''))
        self.get.side_effect = requests.Timeout('synthetic-key')
        self.assertEqual(street.check(0, 0), dict(status='unavailable', date='', url=''))
        self.assertEqual(self.get.call_count, 2)
