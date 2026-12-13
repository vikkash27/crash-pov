"""Offline county comparison checks with invented street and postal records."""
import copy
import unittest
from unittest.mock import Mock, patch

import requests

import county_check as county


LAT, LNG = 39.95567, -83.05567
ADDRESS = '10 Test Road, Exampleville, OH 43000'


def primary(label=ADDRESS, lat=LAT, lng=LNG):
    return dict(address=label, lat=lat, lng=lng, complete=True, distance=1)


def feature(lat=LAT, lng=LNG, **attrs):
    fields = dict(ADDR_NUM=10, STR_NAME='TEST', STR_TYPE='RD', USPS_CITY='EXAMPLEVILLE',
                  ZIP='43000', STATE='OH', COUNTY='FRA', OBJECTID=7, STATUS=6)
    fields.update(attrs)
    return dict(attributes=fields, geometry=dict(y=lat, x=lng))


def response(**data):
    reply = Mock()
    reply.json.return_value = data
    return reply


@patch('county_check.requests.get')
class CountyCheckTests(unittest.TestCase):
    def test_outside_and_invalid_never_queried(self, get):
        for point in [(34, -118), (40.09, LNG), (39.87, LNG), (LAT, -82.85),
                      (LAT, -83.17), (None, LNG), (True, LNG), (LAT, float('nan'))]:
            self.assertEqual(county.lookup(*point, [primary()])['status'], 'unsupported')
        get.assert_not_called()

    def test_primary_must_be_located_in_radius(self, get):
        rows = [primary(lat=LAT+.001), primary(lng=None), primary('Anonymous'),
                primary(ADDRESS.replace('OH', 'CA')), dict(primary(), complete=False)]
        result = county.lookup(LAT, LNG, rows)
        self.assertEqual(result['checked'], 0)
        self.assertEqual(result['matches'], [])
        get.assert_not_called()

    def test_labels_provenance_radius_and_no_private_fields(self, get):
        rows = [primary(), primary(), primary(ADDRESS.replace('10 ', '11 '))]
        before = copy.deepcopy(rows)
        get.return_value = response(features=[
            feature(lat=LAT+.0001, EDITOR='REDACTED'), feature(ADDR_NUM=11, lat=LAT+.001),
            feature(ADDR_NUM=12)])
        result = county.lookup(LAT, LNG, rows)
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['checked'], 2)
        self.assertEqual(result['matched'], 1)
        self.assertEqual(result['matches'], [ADDRESS])
        self.assertEqual(rows, before)
        a, b = result['details']
        self.assertEqual(a['county_status'], 'Certified')
        self.assertAlmostEqual(a['offset_m'], 11.12, places=1)
        self.assertAlmostEqual(a['distance'], 11.12, places=1)
        self.assertIn('objectIds=7', a['source_url'])
        self.assertEqual(b['status'], 'unmatched')
        self.assertIsNone(b['distance'])
        self.assertNotIn('REDACTED', str(result))
        args, kwargs = get.call_args
        self.assertEqual(args[0], county._LAYER + '/query')
        self.assertFalse(kwargs['allow_redirects'])
        params = kwargs['params']
        self.assertTrue(set(params['outFields'].split(',')).isdisjoint(
            ('OWNER', 'PID', 'UNIT_NUM', 'EDITOR', 'LOCAL_ID', '*')))
        for token in (ADDRESS, str(LAT), str(LNG)):
            self.assertNotIn(token, str(params))

    def test_undocumented_conflicting_or_inactive_do_not_match(self, get):
        rows = [primary(ADDRESS.replace('10 ', f'{n} ')) for n in range(10, 14)]
        get.return_value = response(features=[
            feature(STATUS=1), feature(ADDR_NUM=11, ZIP='43001'),
            feature(ADDR_NUM=12, STATUS=7), feature(ADDR_NUM=12, STATUS=98),
            feature(ADDR_NUM=12, COUNTY='OTHER'), feature(ADDR_NUM=12, STATE='CA'),
            feature(ADDR_NUM=13, ADDR_HALF='1/2'), feature(ADDR_NUM=13, PRE_DIR='N'),
            None, {}, dict(attributes=None), feature(STATUS=None)])
        result = county.lookup(LAT, LNG, rows)
        self.assertEqual(result['matches'], [])
        self.assertEqual(result['undocumented'], 1)
        self.assertEqual(result['conflicts'], 1)
        self.assertEqual([a['status'] for a in result['details']],
                         ['undocumented', 'conflict', 'unmatched', 'unmatched'])

    def test_pages_prioritise_exact_recognized_text(self, get):
        get.side_effect = [response(features=[feature(ZIP='43001'), feature(STATUS=1)],
                                    exceededTransferLimit=True),
                           response(features=[feature(lat=LAT+.0001, STATUS=3)])]
        result = county.lookup(LAT, LNG, [primary()])
        self.assertEqual(result['matches'], [ADDRESS])
        self.assertEqual(result['details'][0]['county_status'], 'Recognized')
        self.assertEqual([c.kwargs['params']['resultOffset'] for c in get.call_args_list],
                         [0, 2000])

    def test_incomplete_or_failed_queries_never_report_agreement(self, get):
        partial = response(features=[feature()], exceededTransferLimit=True)
        for failures in [[partial, requests.Timeout()], [partial]*3, [response(error={})],
                         [response(features=None)], [requests.HTTPError()]]:
            get.side_effect = failures
            result = county.lookup(LAT, LNG, [primary()])
            self.assertEqual(result['status'], 'unavailable')
            self.assertEqual(result['matches'], [])
            self.assertEqual(result['checked'], 0)
