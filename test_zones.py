"""Synthetic snapshots only. No providers, credentials, or case material."""
from copy import deepcopy
import json
from math import degrees
from unittest import TestCase

from zones import summarize


def live(**updates):
    return dict(mode='live', lat=0, lng=0, frames=[], addresses=[], messages=[],
                stages=dict(imagery='done', addresses='done')) | updates


def point(lat=.0001, lng=0, **kwargs):
    return dict(lat=lat, lng=lng, **kwargs)


class ZonesTests(TestCase):
    def test_sample_and_invalid_centres_have_no_sectors(self):
        for state in (live(mode='sample'), live(lat=False), live(lng='NaN'),
                      live(lat=91), live(lng=181), {}):
            summary = summarize(state, [point()])
            self.assertFalse(summary['available'])
            self.assertEqual(summary['sectors'], [])
            self.assertEqual(set(summary['status'].values()), {'unknown'})

    def test_eight_compass_sectors_and_shared_viewpoints(self):
        positions = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
        frames = [point(y/10000, x/10000, heading=0, analysed=True, date='2024-02-29')
                  for i, (y, x) in enumerate(positions) for _ in range(i + 1)]
        result = summarize(live(frames=frames))
        self.assertTrue(result['available'])
        self.assertEqual(result['radius_m'], 100)
        for i, direction in enumerate(('N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW')):
            self.assertEqual(result['sectors'][i], dict(
                direction=direction, photos=i+1, analysed=i+1, addresses=0, shops=0,
                newest='2024-02-29'))

    def test_ignore_bad_dates_detections_and_business_panel(self):
        markers = [point(date=d, analysed=i == 2, detections=[{'status': 'confirmed'}])
                   for i, d in enumerate(('2025-02-29', '2024-12-01', '', None, '2023-01-01'))]
        state = live(frames=markers, businesses=[point(name='Private text')],
                     counts={'businesses': 45, 'analysed': 77})
        state['stages'].update(businesses='failed', detection='failed')
        state['messages'] = ['Business lookup unavailable.', 'Model unavailable.']
        before = deepcopy(state)
        result = summarize(state)
        self.assertEqual(state, before)
        self.assertNotIn('Private text', json.dumps(result, allow_nan=False))
        self.assertEqual(result['status'], dict(photos='ready', addresses='empty', shops='unknown'))
        self.assertEqual(result['sectors'][0]['analysed'], 1)
        self.assertEqual(result['sectors'][0]['newest'], '2024-12-01')
        self.assertTrue(all(s['shops'] == 0 for s in result['sectors']))

    def test_complete_addresses_only_and_independent_shops(self):
        state = live(addresses=[point(complete=True), point(complete=False),
                                point(), None, dict(complete=True)])
        result = summarize(state, [point(0, .0002, complete=False), point(0, -.0002)])
        self.assertEqual(result['sectors'][0]['addresses'], 1)
        self.assertEqual(result['sectors'][2]['shops'], 1)
        self.assertEqual(result['sectors'][6]['shops'], 1)
        self.assertEqual(result['unplaced'], dict(photos=0, addresses=1, shops=0))
        self.assertEqual(result['status'], dict(photos='empty', addresses='partial', shops='ready'))

    def test_invalid_origin_radius_and_unplaced_totals(self):
        edge = degrees(100 / 6371009)
        bad = [point(0, 0), point(edge*1.0001), point('nan'), point(True), point(lng=190),
               dict(lat=0), None, point(float('inf')), dict(source='Public upload')]
        result = summarize(live(frames=bad+[point(edge)]), bad)
        self.assertEqual(result['unplaced'], dict(photos=len(bad), addresses=0, shops=len(bad)))
        self.assertEqual(result['sectors'][0]['photos'], 1)
        self.assertEqual(result['status']['photos'], 'partial')
        self.assertEqual(result['status']['shops'], 'partial')

    def test_high_latitude_and_date_line(self):
        result = summarize(live(lat=60, lng=179.9999, frames=[point('60', '-179.999')]))
        self.assertEqual(result['sectors'][2]['photos'], 1)

    def test_empty_vs_outage_and_partial_imagery(self):
        state = live(stages=dict(imagery='failed', addresses='failed'),
                     messages=['No usable views returned. This does not rule out cameras.'])
        self.assertEqual(summarize(state, [])['status'],
                         dict(photos='empty', addresses='unavailable', shops='empty'))
        state['messages'].append('KartaView was unavailable for this search.')
        self.assertEqual(summarize(state)['status']['photos'], 'unavailable')
        state['frames'] = [point()]
        state['stages']['imagery'] = 'done'
        self.assertEqual(summarize(state)['status']['photos'], 'partial')

    def test_partial_addresses_are_never_reported_as_complete_or_clean_empty(self):
        state = live(addresses_partial=True, addresses=[point(complete=True)])
        self.assertEqual(summarize(state)['status']['addresses'], 'partial')
        state.update(addresses=[], messages=['No address candidates returned.'])
        self.assertEqual(summarize(state)['status']['addresses'], 'unavailable')

    def test_loading_and_unknown(self):
        state = live(stages=dict(imagery='running', addresses='pending', shops='loading'),
                     frames=[point()])
        self.assertEqual(set(summarize(state)['status'].values()), {'loading'})
        self.assertEqual(set(summarize(live(stages={}))['status'].values()), {'unknown'})

    def test_messages_can_signal_failures_independent_of_stage(self):
        state = live(messages=['Wikimedia Commons was unavailable for this search.',
                               'Address lookup unavailable. Check the address independently.',
                               'Independent business search unavailable or incomplete.'])
        self.assertEqual(set(summarize(state)['status'].values()), {'unavailable'})
        self.assertEqual(summarize(live(stages={'open_business': 'failed'}), [])['status']['shops'],
                         'unavailable')
