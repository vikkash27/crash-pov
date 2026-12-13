import test from 'node:test';
import assert from 'node:assert/strict';
import { addressMatch } from './static/next/address-match.js';

function fixture() {
  const det = { id: 'candidate', status: 'pending', box: [20, 30, 40, 55] };
  const frame = { id: 'photo', source: 'KartaView', url: '/fixture.jpg',
    width: 640, height: 480, detections: [det] };
  const row = { address: '123 Fixture St, Example, MA 02110', complete: true, distance: 22,
    source: 'US DOT National Address Database', source_url: 'https://services.arcgis.com/fixture' };
  const draft = { address: row.address, source_url: row.source_url, property_status: '',
    box: [90, 150, 130, 175] };
  const checks = { drafts: { [frame.id]: draft }, grounding: {}, opinions: {} };
  const state = { id: 'run', mode: 'live', running: false, auto_review: { state: 'complete' },
    addresses: [row], addresses_partial: false, checks };
  return { checks, det, match: () => addressMatch(state, frame, det) };
}

test('a new local conflict invalidates an eligible address even with a positive visual opinion', () => {
  const { checks, det, match } = fixture();
  checks.opinions[det.id] = { verdict: 'camera_like' };
  assert.equal(match().number, '123');
  checks.grounding[det.id] = { verdict: 'conflict' };
  assert.equal(match(), null);
  assert.equal(det.status, 'pending');
});

test('a visual conflict blocks quick approval even when the local check agrees', () => {
  const { checks, det, match } = fixture();
  checks.grounding[det.id] = { verdict: 'supported' };
  assert.ok(match());
  checks.opinions[det.id] = { verdict: 'other_fixture' };
  assert.equal(match(), null);
});

test('conflicts are scoped to one proposal and the local check is optional', () => {
  const { checks, match } = fixture();
  checks.grounding.other = { verdict: 'conflict' };
  assert.ok(match());
  delete checks.grounding;
  assert.ok(match());
});
