"""Offline tests using synthetic public address records."""
import json
import math
import unittest
from unittest.mock import Mock, patch

import requests

import addresses


LAT, LNG = 42.36, -71.06


def response(data):
    reply = Mock()
    reply.json.return_value = data
    return reply


def feature(y=LAT, x=LNG, **kwargs):
    fields = dict(OBJECTID=15, AddNo_Full='12', StNam_Full='  NORTH    OAK ST ',
                  Post_City='BOSTON', State='MA', Zip_Code='02110', Lifecycle='Active')
    fields.update(kwargs)
    return dict(geometry=dict(y=y, x=x), attributes=fields)


@patch('addresses.requests.get')
class LookupTests(unittest.TestCase):
    def test_extended_exact_boundaries_and_default_search_stay_separate(self, get):
        scale = math.pi * 6371008.8 / 180
        entries = [feature(d/scale, 0, AddNo_Full=str(i+1))
                   for i, d in enumerate((150.01, 150, 149.99, 100.01, 100, 99.99))]
        get.return_value = response(dict(features=entries))
        outer = addresses.lookup_extended(0, 0)
        inner = addresses.lookup(0, 0)
        self.assertIsInstance(outer, addresses.AddressResults)
        self.assertFalse(outer.partial)
        self.assertEqual([round(x['distance'], 3) for x in outer], [100.01, 149.99, 150])
        self.assertEqual([round(x['distance'], 3) for x in inner], [99.99, 100])
        self.assertEqual([c.kwargs['params']['distance'] for c in get.call_args_list], [150, 100])
        self.assertTrue(all(c.args[0] == addresses._NAD for c in get.call_args_list))

    def test_extended_uses_geometry_before_dedup_and_retains_page_on_failure(self, get):
        get.side_effect = [response(dict(exceededTransferLimit=True, features=[
            feature(LAT+.0002, OBJECTID=1, distance=120),
            feature(LAT+.0011, OBJECTID=2, distance=50),
            feature(LAT+.0012, OBJECTID=3),
            feature(LAT+.0011, OBJECTID=4, AddNo_Full='13', Zip_Code=None)])), requests.Timeout()]
        with self.assertLogs('addresses', 'WARNING'):
            rows = addresses.lookup_extended(LAT, LNG)
        self.assertTrue(rows.partial)
        self.assertEqual(len(rows), 1)
        self.assertIn('objectIds=2', rows[0]['source_url'])
        self.assertTrue(100 < rows[0]['distance'] <= 150)

    def test_extended_never_falls_back_even_in_a_local_service_area(self, get):
        get.side_effect = [response(dict(features=[])), requests.Timeout()]
        clean = addresses.lookup_extended(37.7763, -122.4327)
        self.assertEqual(clean, [])
        self.assertFalse(clean.partial)
        with self.assertLogs('addresses', 'WARNING'):
            failed = addresses.lookup_extended(34.1, -118.33)
        self.assertEqual(failed, [])
        self.assertTrue(failed.partial)
        with self.assertRaises(ValueError):
            addresses.lookup_extended(None, 0)
        self.assertEqual(get.call_count, 2)
        self.assertTrue(all(c.args[0] == addresses._NAD for c in get.call_args_list))

    def test_bad_centres_fail_before_lookup(self, get):
        for pair in [(False, 0), (91, -73), ('nan', None), (0, 189), (0, 'inf'), (float('nan'), 0)]:
            with self.assertRaises(ValueError):
                addresses.lookup(*pair)
        get.assert_not_called()

    def test_city_spelling_comes_from_same_feature_without_an_extra_service(self, get):
        get.return_value = response(dict(features=[
            feature(Post_City='BOS', Inc_Muni='BOSTON', Census_Plc=None),
            feature(Post_City='BOS', Inc_Muni='Boston', Census_Plc='BOSTON', AddNo_Full='14')]))
        rows = addresses.lookup(LAT, LNG)
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertTrue(row['address'].endswith(', Boston, MA 02110'))
            self.assertEqual(row['postal_city_original'], 'BOS')
            self.assertEqual(row['city_source'], 'NAD Inc_Muni')
            self.assertIn('Inc_Muni', row['source_url'])
        get.assert_called_once()
        params = get.call_args.kwargs['params']
        self.assertEqual(params['distance'], 100)
        self.assertIn('Inc_Muni', params['outFields'])

    def test_city_conflicts_and_missing_fields_preserve_original(self, get):
        for postal, municipality, census in [
                ('BOS', None, 'Boston'), ('BOS', 'Boston', 'Cambridge'),
                ('BOS', 'Cambridge', None), ('BOS', 'Boston District', None),
                ('BOS', 'Boston123', None), ('Ely', 'Elyria', None),
                ('Boston', 'Bostonville', None), ('BOS', 'Unincorporated', None)]:
            get.return_value = response(dict(features=[
                feature(Post_City=postal, Inc_Muni=municipality, Census_Plc=census)]))
            row, = addresses.lookup(LAT, LNG)
            self.assertIn(', ' + postal.title() + ', MA', row['address'])
            self.assertNotIn('postal_city_original', row)
            self.assertNotIn('city_source', row)

    def test_paging_order_dedupe_and_unit_privacy(self, get):
        far = feature(LAT + .0005, StNam_Full='North Oak Street', Zip_Code='02110-1234', Unit='APT 6')
        near = feature(LAT + .0001, StNam_Full='North Oak St.', OBJECTID=21, Unit='APT 7')
        get.side_effect = [
            response(dict(features=[far], exceededTransferLimit=True)),
            response(dict(features=[near, feature(AddNo_Full='12-14')]))]
        rows = addresses.lookup(LAT, LNG)
        self.assertEqual(len(rows), 2)
        self.assertFalse(rows.partial)
        self.assertEqual(rows[0]['address'], '12-14 North Oak St, Boston, MA 02110')
        self.assertAlmostEqual(rows[1]['distance'], 11.12, places=2)
        self.assertIn('objectIds=21', rows[1]['source_url'])
        self.assertNotIn('APT', repr(rows))
        self.assertEqual(set(rows[0]), {'address', 'lat', 'lng', 'distance', 'source',
                                        'source_url', 'complete'})
        first, second = [call.kwargs['params'] for call in get.call_args_list]
        self.assertEqual(first['geometry'], f'{LNG},{LAT}')
        self.assertEqual(first['distance'], 100)
        self.assertNotIn('*', first['outFields'])
        self.assertNotIn('Unit', first['outFields'])
        self.assertEqual(second['resultOffset'], 1000)

    def test_skip_invalid_partial_out_of_radius_and_retired(self, get):
        data = [None, {}, feature(y='NaN'), feature(x=LNG + .002), feature(y=LAT + .001),
                feature(Lifecycle='Retired'), feature(Lifecycle='Potential'),
                feature(Lifecycle='Proposed'), feature(Post_City='Unknown'), feature(State='XX'),
                feature(AddNo_Full=''), feature(StNam_Full=''), feature(Zip_Code=2110),
                feature(Zip_Code='00000'), feature(Zip_Code='02110-0010')]
        get.return_value = response(dict(features=data))
        rows = addresses.lookup(LAT, LNG)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]['address'].endswith('02110-0010'))
        self.assertTrue(rows[0]['complete'])
        get.assert_called_once()

    def test_pagination_has_a_hard_stop(self, get):
        get.return_value = response(dict(features=[feature()], exceededTransferLimit=True))
        with self.assertLogs('addresses', 'WARNING'):
            rows = addresses.lookup(LAT, LNG)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows.partial)
        self.assertEqual(get.call_count, 3)

    def test_keep_first_page_after_timeout(self, get):
        get.side_effect = [response(dict(features=[feature()], exceededTransferLimit=True)),
                           requests.Timeout('sensitive example text')]
        with self.assertLogs('addresses', 'WARNING') as logs:
            rows = addresses.lookup(LAT, LNG)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows.partial)
        self.assertIsInstance(rows, list)
        self.assertEqual(json.loads(json.dumps(rows)), list(rows))
        self.assertNotIn('sensitive example text', repr(logs.output))
        self.assertEqual(get.call_count, 2)

    def test_datasf_preserves_same_point_house_numbers(self, get):
        record = dict(latitude='37.77631', longitude='-122.4327',
                      street_full_street_name='OAK ST', zip_code='94117')
        get.side_effect = [response(dict(features=[])), response([
            dict(record, address_number='78', eas_address_id='123'),
            dict(record, address_number='80', eas_address_id='124')])]
        rows = addresses.lookup(37.7763, -122.4327)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['address'], '78 Oak St, San Francisco, CA 94117')
        self.assertIn('eas_address_id=123', rows[0]['source_url'])
        self.assertEqual(get.call_args.args[0], addresses._SF)

    def test_sf_circle_timeout_retries_box_and_filters_corners(self, get):
        record = dict(latitude='37.7763', longitude='-122.4327', street_full_street_name='OAK ST',
                      zip_code='94117', address_number='78')
        get.side_effect = [response(dict(features=[])), requests.Timeout(), response([
            record, dict(record, address_number='80', latitude=37.7772, longitude=-122.4316)])]
        rows = addresses.lookup(37.7763, -122.4327)
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows.partial)
        self.assertIn('within_box', get.call_args.kwargs['params']['$where'])
        self.assertEqual(get.call_args.kwargs['timeout'], (2, 3))

    def test_cams_prefers_postal_city(self, get):
        data = feature(34.1, -118.33, NumberSuffix='24', FullName='Oak St', ZipCode='90028',
                       PostComm1='Los Angeles', LegalComm='Other')
        get.side_effect = [response(dict(features=[])), response(dict(features=[data]))]
        rows = addresses.lookup(34.1, -118.33)
        self.assertEqual(rows[0]['address'], '24 Oak St, Los Angeles, CA 90028')
        self.assertEqual(get.call_args.args[0], addresses._LA)

    def test_embedded_arcgis_error_uses_osm_house_candidates(self, get):
        attrs = dict(osm_id=27, osm_type='W', countrycode='US', housenumber='101',
                     street='Oak Street', city='Boston', state='Massachusetts', postcode='02110')
        geom = dict(type='Point', coordinates=[LNG, LAT])
        houses = [dict(geometry=geom, properties=dict(attrs, **changes)) for changes in
                  ({}, {'countrycode': 'CA'}, {'postcode': None}, {'osm_type': 'X'})]
        get.side_effect = [response(dict(error=dict(code=500))), response(dict(features=houses))]
        with self.assertLogs('addresses', 'WARNING'):
            rows = addresses.lookup(LAT, LNG)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows.partial)
        self.assertEqual(rows[0]['address'], '101 Oak Street, Boston, MA 02110')
        self.assertEqual(rows[0]['source_url'], 'https://www.openstreetmap.org/way/27')
        self.assertEqual(get.call_args.kwargs['params']['radius'], .1)

    def test_all_sources_unavailable(self, get):
        get.side_effect = [requests.Timeout(), ValueError('non-JSON')]
        with self.assertLogs('addresses', 'WARNING'):
            rows = addresses.lookup(LAT, LNG)
        self.assertEqual(rows, [])
        self.assertTrue(rows.partial)

    def test_clean_empty_and_flags_do_not_leak_across_lookups(self, get):
        empty = response(dict(features=[]))
        get.side_effect = [requests.Timeout(), empty, empty, empty]
        with self.assertLogs('addresses', 'WARNING'):
            first = addresses.lookup(LAT, LNG)
        second = addresses.lookup(LAT, LNG)
        self.assertEqual(first, second)
        self.assertTrue(first.partial)
        self.assertFalse(second.partial)

    def test_photon_limit_before_deduplication(self, get):
        attrs = dict(osm_id=27, osm_type='W', countrycode='US', housenumber='101',
                     street='Oak Street', city='Boston', state='Massachusetts', postcode='02110')
        house = dict(properties=attrs, geometry=dict(type='Point', coordinates=[LNG, LAT]))
        get.side_effect = [response(dict(features=[])), response(dict(features=[house]*50))]
        with self.assertLogs('addresses', 'WARNING'):
            rows = addresses.lookup(LAT, LNG)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows.partial)

    def test_datasf_limit_before_filtering(self, get):
        record = dict(latitude='37.77631', longitude='-122.4327', address_number='78',
                      street_full_street_name='OAK ST', zip_code='94117')
        get.side_effect = [response(dict(features=[])), response([record] + [None]*999)]
        with self.assertLogs('addresses', 'WARNING'):
            rows = addresses.lookup(37.7763, -122.4327)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows.partial)


class RankTests(unittest.TestCase):
    def test_heading_wrap_and_no_heading(self):
        north = dict(address='North', lat=LAT+.0002, lng=LNG, distance=96, complete=True)
        south = dict(address='South', lat=LAT-.0001, lng=LNG, distance=60, complete=True)
        rows = [south, north, None, dict(south, complete=False), dict(north, lat='invalid')]
        for heading in (359, 0, 360, '1'):
            self.assertEqual(addresses.rank(rows, LAT, LNG, heading), [north, south])
        for heading in (180, None, 'bad', float('nan'), -1):
            self.assertEqual(addresses.rank(rows, LAT, LNG, heading), [south, north])
        self.assertEqual(north['distance'], 96)

    def test_uses_photo_location_and_prioritises_distinct_points(self):
        rows = [dict(address=str(i), lat=LAT+.00001*i, lng=LNG, distance=i, complete=True)
                for i in range(13)]
        rows.append(dict(rows[-1], address='13'))
        ranked = addresses.rank(rows, rows[-1]['lat'], LNG)
        self.assertEqual([r['address'] for r in ranked], [str(i) for i in range(12, 2, -1)])
        self.assertEqual(addresses.rank([], LAT, LNG), [])


if __name__ == '__main__':
    unittest.main()
