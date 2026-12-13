// Print a private, read-only snapshot of the bulk selection. Never call the review API.
const normalize = value => typeof value === 'string' ? value.trim().replace(/\s+/g,' ') : '';
const canonical = address => normalize(address).replace(/\s*,\s*/g,', ').toLowerCase();
const restricted = /google(?:maps|usercontent|apis)?\b|goo\.gl\b|gstatic\.com|street\s*view/i;
const contact = /@|(?:^|\D)(?:\+?1[ .-]?)?\(?[2-9]\d{2}\)?[ .-]?\d{3}[ .-]?\d{4}(?!\d)/;
function safeURL(raw) {
  try {
    if (typeof raw !== 'string' || /[\s\\<>"@]/.test(raw)) return '';
    const url = new URL(raw);
    const decoded = decodeURIComponent(raw);
    if (url.protocol !== 'https:' || url.username || url.password || restricted.test(decoded) ||
        /[@\x00-\x1f]/.test(decoded) || contact.test(decodeURIComponent(url.search + url.hash))) return '';
    return url.href;
  } catch { return ''; }
}

function groupLeads(state, leads) {
  const groups = new Map();
  if (state?.mode !== 'live' || !state.id || !Array.isArray(state.frames) || !Array.isArray(leads)) return groups;
  const frames = new Map(state.frames.map((frame,i) => [frame.id, {frame, number:i+1}]));
  const seen = new Map();
  for (const lead of leads) {
    const hit = frames.get(lead?.frameId);
    if (!hit || !lead.detectionId) continue;
    const {frame, number} = hit;
    const mark = frame.detections?.find(d => d.id === lead.detectionId);
    if (mark?.status !== 'pending') continue;
    const address = normalize(lead.address), source = normalize(lead.source);
    if (!address || address.length > 220 || contact.test(address) ||
        restricted.test([address, source, lead.source_url, frame.source, frame.source_url].join(' '))) continue;
    const key = canonical(address);
    const pair = JSON.stringify([frame.id, mark.id]);
    if (seen.has(pair)) {
      // Conflicting selections need a fresh review in Atlas.
      if (seen.get(pair) !== key) return new Map();
      continue;
    }
    seen.set(pair, key);
    if (!groups.has(key)) groups.set(key, {address, records:new Map(), photos:new Map()});
    const group = groups.get(key);
    const url = safeURL(lead.source_url);
    const label = source && !contact.test(source) ? source : 'Address record';
    group.records.set(url || label, {label, url});
    if (!group.photos.has(frame.id)) group.photos.set(frame.id,{frame,number,marks:[]});
    group.photos.get(frame.id).marks.push(mark);
  }
  return groups;
}

const style = `
@page{margin:14mm}
*{box-sizing:border-box}
body{margin:0;background:#efeee8;color:#191b19;font:15px/1.45 system-ui,sans-serif;overflow-wrap:anywhere}
main{max-width:850px;margin:24px auto;background:white;padding:36px}
header,section{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap}
header{background:#181916;color:white;padding:14px 18px;font-size:21px;letter-spacing:-.04em}
button{background:#ffb44a;color:#17110a;border:none;border-radius:6px;cursor:pointer;padding:10px 16px;font:600 14px system-ui}
h1,h2,p{margin:0}h1{margin:22px 0 6px;letter-spacing:-.04em;font-size:30px}
h2{font-size:19px;letter-spacing:-.025em;line-height:1.3;flex:1 1 260px}
small{font:600 11px/1.4 monospace;letter-spacing:.07em;text-transform:uppercase;color:#844609;background:#fff0d6;padding:4px 7px}
article{border-top:1px solid #cfd0c9;margin-top:20px;padding-top:16px;break-inside:avoid}
p,footer{color:#51544e}article p,footer{font-size:13px;margin-top:6px}
a{color:#82410c;text-underline-offset:2px}
figure{margin:10px 0 0;padding:10px 14px;background:#f7f6f1;break-inside:avoid}
figcaption{font-weight:600;font-size:14px}
footer{border-top:1px solid #cfd0c9;padding-top:12px;margin-top:20px}
@media(max-width:600px){main{padding:16px;margin:0}h1{font-size:25px}}
@media print{body,main{margin:0;padding:0;background:white}body{font-size:10pt}button{display:none}
header{background:white;color:black;padding:0}h1{font-size:18pt;margin:3mm 0 1mm}h2{font-size:12pt}
article{margin-top:4mm;padding-top:3mm}small{color:black;border:1px solid #888}
figure{border-left:2px solid #999;padding:1mm 3mm;margin-top:2mm}article p,footer{font-size:9pt}}
`;

export function openLeadSheet(state, leads) {
  const groups = groupLeads(state, leads);
  if (!groups.size) return false;
  const tab = window.open('', '_blank');
  if (!tab) return false;
  tab.opener = null;
  const doc = tab.document;
  doc.documentElement.lang = 'en';
  doc.title = 'Sightline · Unverified address leads';
  function add(parent, tag, text) {
    const elem = doc.createElement(tag);
    if (text) elem.textContent = text;
    parent.append(elem);
    return elem;
  }
  function link(parent, text, url) {
    if (!url) return add(parent,'span',text);
    const a = add(parent,'a',text);
    a.href = url;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
  }
  const meta = add(doc.head,'meta');
  meta.name = 'viewport';
  meta.content = 'width=device-width, initial-scale=1';
  add(doc.head,'style',style);
  const main = add(doc.body,'main');
  const header = add(main,'header');
  add(header,'b','Sightline');
  add(header,'button','Print / Save PDF').onclick = () => tab.print();
  add(main,'h1','Unverified address leads');
  add(main,'p','Review all keeps your selected addresses and fills unassigned proposals from ranked public records. Photo-number matches remain in Atlas for approval. Check the original photo for a visible camera and independently verify the building address.');
  add(main,'p','A nearby address may belong to another building. Repeated proposals may show the same fixture.');
  for (const group of groups.values()) {
    const article = add(main,'article');
    const title = add(article,'section');
    add(title,'h2',group.address);
    add(title,'small','Unverified');
    for (const {label,url} of group.records.values()) {
      const record = add(article,'p','Address source · ');
      link(record,label,url);
      if (/OpenStreetMap/.test(label)) {
        record.append(' · ');
        link(record,'ODbL','https://www.openstreetmap.org/copyright');
      }
    }
    for (const {frame,number,marks} of group.photos.values()) {
      const figure = add(article,'figure');
      const line = add(figure,'figcaption','Photo ' + number + ' · ');
      link(line,normalize(frame.source) || 'Photo source',safeURL(frame.source_url));
      line.append(' · ' + (/^\d{4}-\d\d-\d\d$/.test(frame.date) ? frame.date : 'Date unknown'));
      for (const mark of marks) {
        const row = add(figure,'p','Pending proposal · ');
        link(row,'Inspect in Atlas',location.origin + location.pathname + '#evidence/' + encodeURIComponent(mark.id));
        const box = mark.box;
        if (Array.isArray(box) && box.length === 4 && box.every(Number.isInteger))
          row.append(' · Pixel box [' + box.join(', ') + ']');
      }
    }
  }
  add(main,'footer','Private working sheet · Links to proposals require the current case. Pixel boxes use left, top, right and bottom coordinates. No camera, ownership, field of view or recording is verified here.');
  return true;
}
