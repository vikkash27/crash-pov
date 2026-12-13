import test from 'node:test';
import assert from 'node:assert/strict';
import { draftsFor, pendingLeads, proposalAddress, reviewAll } from './static/next/address-drafts.js';
import { store } from './static/next/store.js';

const address = '123 Fixture St, Example, MA 02110';

function fixture(id = 'one', status = 'pending') {
  const det = { id: 'proposal', status, address: status === 'confirmed' ? address : '' };
  return {
    id, mode: 'live', running: false, auto_review: { state: 'complete' },
    frames: [{ id: 'photo', source: 'KartaView', width: 500, height: 300, detections: [det] }],
    addresses: [{ address, complete: true, source: 'Public record', distance: 22 }],
    checks: { drafts: { photo: { address, box: [15, 40, 80, 70] } } }
  };
}

test('review draft follows only its proposal across view changes and state refreshes', () => {
  store.set(fixture());
  const drafts = draftsFor(store);
  drafts.set('proposal', { selected: true, address, proof: 'Check the entrance' });
  store.select({ detection: 'other' });
  assert.equal(drafts.get('other'), undefined);
  store.set(fixture());
  const current = draftsFor(store).get('proposal');
  assert.equal(current.proof, 'Check the entrance');
  assert.deepEqual(proposalAddress(store.state, store.proposals()[0], current),
    { text: address, label: 'Unverified' });
  assert.equal(store.proposals()[0].address, '');
  assert.equal(store.proposals()[0].status, 'pending');
  store.set(fixture('another'));
  assert.equal(drafts.size, 0);
});

test('a decision, reopening or removal cannot restore a prior selection', () => {
  const drafts = draftsFor(store);
  for (const status of ['rejected', 'confirmed']) {
    store.set(fixture());
    drafts.set('proposal', { selected: true, address, proof: 'Test note' });
    store.set(fixture('one', status));
    assert.equal(drafts.size, 0);
    assert.equal(proposalAddress(store.state, store.proposals()[0]).label, '');
    store.set(fixture());
    assert.equal(drafts.size, 0);
  }
  drafts.set('proposal', { address });
  store.set({ ...fixture(), frames: [] });
  assert.equal(drafts.size, 0);
});

test('only a unique eligible OCR match supplies a suggestion', () => {
  store.set(fixture());
  const p = store.proposals()[0];
  assert.deepEqual(proposalAddress(store.state, p), { text: address, label: 'Suggested' });
  const fallback = { text: 'Check building address', label: '' };
  assert.deepEqual(proposalAddress(store.state, p, { address: '123', edited: true }), fallback);
  assert.deepEqual(proposalAddress(store.state, p, { address: '', edited: true }), fallback);
  store.set({ ...fixture(), addresses_partial: true });
  assert.deepEqual(proposalAddress(store.state, p), fallback);
  store.set({ ...fixture(), checks: {} });
  assert.deepEqual(proposalAddress(store.state, p), fallback);
  assert.deepEqual(proposalAddress(store.state, p, { address, edited: true }),
    { text: address, label: 'Unverified' });
});

test('explicit review ranks once per photo, keeps edits and never changes decisions', async t => {
  const state = fixture('bulk');
  const other = { ...state.addresses[0], address: address.replace('123', '405') };
  state.addresses.push(other);
  const items = state.frames[0].detections;
  items.push({ id: 'second', status: 'pending' }, { id: 'third', status: 'pending' },
    { id: 'no', status: 'rejected' }, { id: 'yes', status: 'confirmed', address });
  store.set(state);
  const before = structuredClone(state);
  const drafts = draftsFor(store);
  drafts.set('second', { selected: true, address, proof: 'Existing note', edited: true });
  const api = t.mock.method(store, 'api', async (route, body) => {
    assert.equal(body, undefined);
    assert.equal(route, 'addresses?run_id=bulk&frame_id=photo');
    return { addresses: [{ ...other, complete: false }, other, state.addresses[0]] };
  });
  assert.equal(drafts.has('proposal'), false);
  assert.equal(api.mock.callCount(), 0);
  assert.equal(await reviewAll(store), 2);
  assert.equal(await reviewAll(store), 0);
  assert.equal(api.mock.callCount(), 1);
  assert.equal(drafts.get('second').proof, 'Existing note');
  assert.equal(drafts.get('proposal').address, other.address);
  assert.equal(drafts.get('proposal').proof, '');
  assert.equal(drafts.get('proposal').seen, undefined);
  assert.deepEqual(pendingLeads(store).map(l => l.address), [other.address, address, other.address]);
  assert.deepEqual(store.state, before);
});

test('stale results and failed ranking never fill a proposal', async t => {
  store.set(fixture('previous'));
  const api = t.mock.method(store, 'api', async () => ({ addresses: store.state.addresses }));
  const started = reviewAll(store);
  store.set(fixture('different'));
  assert.equal(await started, 0);
  api.mock.mockImplementation(async () => { throw Error('Offline'); });
  assert.equal(await reviewAll(store), 0);
  assert.deepEqual(pendingLeads(store), []);
});

test('batch ranking cannot override an existing photo-number match', async t => {
  const state = fixture('strong');
  store.set(state);
  const api = t.mock.method(store, 'api', async () => ({addresses: state.addresses}));
  assert.equal(await reviewAll(store), 0);
  assert.equal(api.mock.callCount(), 0);
  assert.deepEqual(pendingLeads(store), []);
  assert.equal(proposalAddress(state, store.proposals()[0]).label, 'Suggested');
});
