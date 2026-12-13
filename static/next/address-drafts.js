// Review notes live only in this tab. Never write them into a case snapshot.
import { addressMatch } from './address-match.js';

const byStore = new WeakMap();

export function draftsFor(store) {
  if (byStore.has(store)) return byStore.get(store);
  const drafts = new Map();
  let run = store.state?.id;
  byStore.set(store, drafts);
  // Stay subscribed while another view is open, including during a new search.
  store.on(what => {
    if (what !== 'state') return;
    if (run !== store.state?.id || store.state?.mode !== 'live') drafts.clear();
    run = store.state?.id;
    if (!drafts.size) return;
    const pending = new Set(store.proposals().filter(p => p.status === 'pending').map(p => p.id));
    for (const id of drafts.keys()) if (!pending.has(id)) drafts.delete(id);
  });
  return drafts;
}

export function proposalAddress(state, proposal, draft) {
  if (proposal.status === 'confirmed') return { text: proposal.address, label: '' };
  if (proposal.status === 'rejected') return { text: 'Rejected proposal', label: '' };
  if (state.mode !== 'live') return { text: 'Practice photo', label: '' };
  const address = draft?.address?.trim();
  // A few search terms in the filter are not an address selection.
  if (address && (draft.selected || /,\s*[A-Za-z]{2}\s+\d{5}(?:-\d{4})?$/.test(address))) {
    return { text: address, label: 'Unverified' };
  }
  const match = !draft?.edited && addressMatch(state, proposal.frame, proposal);
  if (match) return { text: match.address, label: 'Suggested' };
  return { text: 'Check building address', label: '' };
}

function publicRecord(row) {
  return row?.complete === true && typeof row.address === 'string' && row.address.trim() &&
    (row.distance == null || (Number.isFinite(row.distance) && row.distance >= 0 && row.distance <= 100));
}

// Use the same per-photo ranking as Viewfinder, once per distinct frame.
// Never write decisions or replace something the reviewer has already touched.
export async function reviewAll(store, active = () => true) {
  const run = store.state?.id;
  const current = () => active() && run && store.state?.id === run && store.state.mode === 'live';
  if (!current()) return 0;
  const drafts = draftsFor(store);
  const untouched = p => {
    const draft = drafts.get(p.id);
    // Do not replace a grounded number match with a proximity guess.
    return p.status === 'pending' && !draft?.edited && !draft?.address && !draft?.proof &&
      !addressMatch(store.state, p.frame, p);
  };
  const pending = store.proposals().filter(untouched);
  const frames = new Set(pending.map(p => p.frame.id)).values();
  const ranked = new Map();
  async function worker() {
    for (const id of frames) {
      if (!current()) return;
      try {
        const result = await store.api('addresses?' + new URLSearchParams({ run_id: run, frame_id: id }));
        if (Array.isArray(result?.addresses)) ranked.set(id, result.addresses.filter(publicRecord));
      } catch { /* Keep this frame unassigned if the ranking was unavailable. */ }
    }
  }
  await Promise.all([worker(), worker(), worker()]);
  if (!current()) return 0;
  const available = new Set((store.state.addresses || []).filter(publicRecord).map(row => row.address));
  const currentIds = new Set(store.proposals().filter(untouched).map(p => p.id));
  let added = 0;
  for (const p of pending) {
    const row = ranked.get(p.frame.id)?.find(r => available.has(r.address));
    if (!row || !currentIds.has(p.id)) continue;
    drafts.set(p.id, { address: row.address, selected: true, ranked: true, proof: '' });
    added++;
  }
  return added;
}

export function pendingLeads(store) {
  if (store.state?.mode !== 'live') return [];
  const drafts = draftsFor(store);
  const rows = new Map((store.state.addresses || []).filter(publicRecord).map(row => [row.address, row]));
  const leads = [];
  for (const p of store.proposals()) {
    const draft = drafts.get(p.id);
    if (p.status !== 'pending' || !draft?.selected) continue;
    const row = rows.get(draft.address);
    if (row) leads.push({ address: row.address, source: row.source || '', source_url: row.source_url || '',
      detectionId: p.id, frameId: p.frame.id });
  }
  return leads;
}
