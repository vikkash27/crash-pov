// Offline sketch defaults. Directions are travel headings, never source bearings.
(function () {
  'use strict';

  const compass = 'NESW';
  const rotate = (dir, steps) => compass[(compass.indexOf(dir) + steps + 4) % 4];
  const actor = /\b(?:i|we|my (?:car|vehicle)|our (?:car|vehicle)|(?:car|vehicle|driver|unit)\s*#?\s*(?:a|b|1|2|one|two)|(?:a|an|the|another|first|second|other|the other|the second) (?:car|vehicle|driver|truck|suv|van)|(?:car|truck|vehicle)(?= (?:was|came|coming|crossed|from))|they|he|she|b)\b/g;
  const cardinal = /\b(north|east|south|west|[nesw])(?:[ -]?bound|wards?)?\b/g;
  const relative = /\b(?:from|on|out of) (?:my |our |the )?(left|right)(?:[ -]hand)?\b/g;
  const diagonal = /\b(?:north|south)[ -]?(?:east|west)|\b[ns][ew](?:bound)?\b/;
  const speed = /([+-]?\d+(?:\.\d+)?)\s*(?:-\s*)?(mph|mi\s*\/\s*h|miles? (?:per|an) hour|kph|kmph|km\s*\/\s*h|(?:km|kilomet(?:er|re)s?) (?:per|an) hour)\b/g;
  const uncertain = /\b(?:not|never|unsure|unknown|possibly|maybe|either|uncertain|might|can't|couldn't|don't know)\b/;

  function splitActors(text) {
    const parts = { a: '', b: '' };
    let who = 'a', start = 0;
    for (const m of text.matchAll(actor)) {
      if (/^(?:the|a) /.test(m[0]) && /\b(?:driving|in) $/.test(text.slice(0, m.index))) continue;
      parts[who] += ' ' + text.slice(start, m.index);
      const firstCar = !start && /^(?:a|the) /.test(m[0]) && /\b(?:another|second) (?:car|vehicle|driver|truck)\b/.test(text);
      who = firstCar || /^(?:i|we|my |our |first )|(?:car|vehicle|driver|unit)\s*#?\s*(?:a|1|one)$/.test(m[0]) ? 'a' : 'b';
      start = m.index + m[0].length;
    }
    parts[who] += ' ' + text.slice(start);
    // Compact descriptions such as "northbound 25 mph, eastbound 18 mph".
    if (!parts.b.trim()) {
      const pair = parts.a.split(/[,;\n]|\.(?!\d)|\b(?:and|while|versus|vs)\b/).filter(s => s.trim());
      if (pair.length === 2 && pair.every(s => s.match(speed) && s.match(cardinal))) {
        [parts.a, parts.b] = pair;
      }
    }
    return parts;
  }

  function heading(part, reference) {
    if (uncertain.test(part) || diagonal.test(part) ||
        /\bor (?:from )?(?:the )?(?:north|south|east|west|left|right|[nesw]\b)/.test(part)) return;
    const dirs = new Set();
    for (const m of part.matchAll(cardinal)) {
      const before = part.slice(0, m.index);
      const after = part.slice(m.index + m[0].length);
      if (/\b(?:on|along|at|onto) (?:the )?$/.test(before) &&
          !/bound|ward/.test(m[0])) continue;
      if (/^ (?:street|st|road|rd|ave|avenue|blvd|lane|ln)\b/.test(after)) continue;
      const direction = m[1][0].toUpperCase();
      const source = /\b(?:from|out of) (?:the |my |due )?$/.test(before) ||
        /^[ -]to[ -](?:the )?(?:north|south|east|west|[nesw]\b)/.test(after);
      dirs.add(source
        ? rotate(direction, 2) : direction);
    }
    for (const m of part.matchAll(relative)) {
      if (reference) dirs.add(rotate(reference, m[1] === 'left' ? 1 : -1));
    }
    if (dirs.size === 1) return [...dirs][0];
  }

  function parseCrossing(input) {
    const text = String(input ?? '').toLowerCase().replace(/[’‘]/g, "'")
      .replace(/[–—−]/g, '-').replace(/[ \t]+/g, ' ')
      .replace(/\b(left|right)[ -]to[ -](?:left|right)\b/g, 'from $1');
    const { a, b } = splitActors(text);
    const notes = [];
    const missing = new Set();
    let aDir = heading(a);
    let bDir = heading(b, aDir || 'N');
    if (!aDir && b.match(relative)) missing.add('bDir');
    if (diagonal.test(text) || /\b(?:turn\w*|merge\w*|merging|u-turn|roundabout|curv\w*|rear[ -]?end\w*|head[ -]?on|same (?:direction|lane)|opposite direction|parallel|overtak\w*|parked|stationary|stopped|revers\w*)\b/.test(text)) {
      notes.push('Only straight, perpendicular travel is supported. Check both paths.');
    }
    if (/\b(?:hit|struck|colli\w*|crash\w*|impact\w*|t[ -]?bon\w*|sideswip\w*)\b/.test(text)) {
      notes.push('The illustration does not reconstruct the impact.');
    }
    if (aDir && bDir && (aDir === bDir || rotate(aDir, 2) === bDir)) {
      bDir = undefined;
      notes.push('The stated paths are not perpendicular. B has a placeholder direction.');
    }
    if (!aDir) {
      missing.add('aDir');
      aDir = bDir === 'N' || bDir === 'S' ? 'E' : 'N';
    }
    if (!bDir) {
      missing.add('bDir');
      bDir = aDir === 'E' || aDir === 'W' ? 'N' : 'E';
    }

    function mph(part, field, fallback) {
      const matches = [...part.matchAll(speed)];
      if (matches.length !== 1 || uncertain.test(part) ||
          /\d\s*(?:-|to|or|and)\s*\d/.test(part)) {
        missing.add(field);
        return fallback;
      }
      const [, raw, unit] = matches[0];
      const value = Number(raw) / (unit.startsWith('k') ? 1.609344 : 1);
      if (value < 1 || value > 60) {
        missing.add(field);
        notes.push(field[0].toUpperCase() + ' speed adjusted to the 1–60 mph range.');
      }
      return Math.max(1, Math.min(60, Math.round(value)));
    }

    const aMph = mph(a, 'aMph', 25);
    const bMph = mph(b, 'bMph', 18);
    const assumed = ['aDir', 'bDir', 'aMph', 'bMph'].filter(k => missing.has(k));
    return { aDir, bDir, aMph, bMph, assumed, warning: notes.join(' ') };
  }

  if (typeof window !== 'undefined') window.parseCrossing = parseCrossing;
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = parseCrossing;
    module.exports.parseCrossing = parseCrossing;
  }
})();
