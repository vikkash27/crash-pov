// Only the server's unambiguous public-address draft can qualify. A nearby
// address, the photographer's GPS point or a listing never qualifies on its own.
export function addressMatch(state, frame, det) {
  if (!state || state.mode !== 'live' || state.addresses_partial || state.running ||
      !['complete','disabled','unavailable'].includes(state.auto_review?.state) ||
      !frame?.id || !det?.id || det.status !== 'pending' ||
      !['KartaView','Wikimedia Commons'].includes(frame.source) ||
      frame.detections?.length !== 1 || frame.detections[0].id !== det.id) return null;
  const draft = state.checks?.drafts?.[frame.id];
  if (!draft?.address || !['','street_match',undefined].includes(draft.property_status) ||
      state.checks.grounding?.[det.id]?.verdict === 'conflict' ||
      state.checks.opinions?.[det.id]?.verdict === 'other_fixture') return null;
  const rows = state.addresses?.filter(r => r.address === draft.address);
  if (rows?.length !== 1) return null;
  const row = rows[0], box = draft.box;
  if (row.complete !== true || !row.source || !Number.isFinite(row.distance) ||
      row.distance < 0 || row.distance > 100 || (row.source_url || '') !== (draft.source_url || '') ||
      !Array.isArray(box) || box.length !== 4 || !box.every(Number.isInteger) ||
      box[0] < 0 || box[1] < 0 || box[2] > frame.width || box[3] > frame.height ||
      box[0] >= box[2] || box[1] >= box[3]) return null;
  const number = /^([1-9]\d{1,4})\s/.exec(row.address)?.[1];
  if (!number) return null;
  return {
    address: row.address, source: row.source, url: row.source_url, number, box,
    proof: 'Building number ' + number + ' matches a unique public address record. Reviewer verified the camera and number are on the same premises.',
    key: JSON.stringify([state.id,frame.id,frame.url,det.id,det.box,row.address,row.source,row.source_url,box])
  };
}
