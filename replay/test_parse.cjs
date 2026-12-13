'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const parse = require('./parse.js');

test('browser script and Node export produce identical results', () => {
  const browser = { window: {} };
  vm.runInNewContext(fs.readFileSync(require.resolve('./parse.js'), 'utf8'), browser);
  const text = 'I was driving northbound at 25 mph. A car came from my left at 18 mph.';
  const expected = { aDir: 'N', bDir: 'E', aMph: 25, bMph: 18, assumed: [], warning: '' };
  assert.deepEqual(parse(text), expected);
  assert.deepEqual(JSON.parse(JSON.stringify(browser.window.parseCrossing(text))), expected);
  assert.equal(parse.parseCrossing, parse);
});

test('missing or uncertain details stay visibly assumed', () => {
  assert.deepEqual(parse(''), {
    aDir: 'N', bDir: 'E', aMph: 25, bMph: 18,
    assumed: ['aDir', 'bDir', 'aMph', 'bMph'], warning: ''
  });
  assert.deepEqual(parse('I drove north at 20-35 mph. Another driver was maybe travelling east.').assumed,
    ['bDir', 'aMph', 'bMph']);
  assert.deepEqual(parse('I was driving south at 30. They came from my right.').assumed, ['aMph', 'bMph']);
  assert.deepEqual(parse('I drove east at 20 mph. A car came from the north or south at 18 mph.').assumed,
    ['bDir']);
  const uncertain = parse('A car crossed from right to left.');
  assert.equal(uncertain.bDir, 'W');
  assert.deepEqual(uncertain.assumed, ['aDir', 'bDir', 'aMph', 'bMph']);
});

test('left and right refer to the first vehicle in all four orientations', () => {
  for (const [name, left, right] of [
    ['north', 'E', 'W'], ['east', 'S', 'N'], ['south', 'W', 'E'], ['west', 'N', 'S']
  ]) {
    for (const [side, expected] of [['left', left], ['right', right]]) {
      const out = parse('I was going ' + name + ' at 28mph when another vehicle came from my ' + side + ' at 12 mph.');
      assert.equal(out.aDir, name[0].toUpperCase());
      assert.equal(out.bDir, expected);
      assert.deepEqual(out.assumed, []);
    }
  }
});

test('source bearings are inverted, headings are not, and sentence order is independent', () => {
  const src = parse('Vehicle B came from the east at 12 mph. I was coming from the south at 16 mph.');
  assert.deepEqual(src, { aDir: 'N', bDir: 'W', aMph: 16, bMph: 12, assumed: [], warning: '' });
  const fine = parse('Car A: south-bound at 20 mph on East Avenue. Car B: eastbound 33mph.');
  assert.deepEqual(fine, { aDir: 'S', bDir: 'E', aMph: 20, bMph: 33, assumed: [], warning: '' });
  assert.equal(parse('I went south at 20mph, B traveled west to east at 25mph').bDir, 'E');
});

test('supports short descriptions and explicit speed units', () => {
  const expected = { aDir: 'W', bDir: 'S', aMph: 25, bMph: 19, assumed: [], warning: '' };
  for (const text of [
    'Westbound at 40 km/h, southbound at 30 kph.',
    'I was travelling west at 40 kilometres per hour. They came from the north at 19 miles an hour.',
    'Car 1 headed W at 24.8 mph. Car 2 came from N at 30 kmph.',
    'A car drove west at 25 mph. Another car traveled south at 19 mph.'
  ]) assert.deepEqual(parse(text), expected);
});

test('speed clamping names each affected vehicle', () => {
  const out = parse('I drove east at 120 km/h. They were going north at 0 mph.');
  assert.equal(out.aMph, 60);
  assert.equal(out.bMph, 1);
  assert.match(out.warning, /A speed.*1–60/);
  assert.match(out.warning, /B speed.*1–60/);
  assert.deepEqual(out.assumed, ['aMph', 'bMph']);
});

test('non-crossing, turning, impact and diagonal cases warn', () => {
  const out = parse('I drove east at 28 mph. Another car drove west and hit me at 35 mph.');
  assert.match(out.warning, /impact/);
  assert.match(out.warning, /not perpendicular/);
  assert.equal(out.aDir, 'E');
  assert.equal(out.bDir, 'N');
  assert.deepEqual(out.assumed, ['bDir']);
  for (const text of ['I turned right.', 'A rear-end crash.', 'I was driving north-east.', 'I was stopped.']) {
    assert.match(parse(text).warning, /perpendicular/);
  }
});

test('fallback headings are perpendicular even with only one explicit direction', () => {
  for (const a of ['', 'N', 'S', 'E', 'W']) {
    for (const b of ['', 'N', 'S', 'E', 'W']) {
      const out = parse('Car A: ' + a + '. Car B: ' + b + '.');
      assert.notEqual('NS'.includes(out.aDir), 'NS'.includes(out.bDir));
      if (a) assert.equal(out.aDir, a);
      if (!a && b) assert.equal(out.bDir, b);
    }
  }
});

test('negated headings and speeds cannot become affirmative facts', () => {
  for (const phrase of ["I wasn't heading north at 35 mph", 'I wasn’t going west at 35 mph',
    'I did not drive east at 35 mph']) {
    const out = parse(phrase + '. A car came from my left at 10 mph.');
    assert.deepEqual(out.assumed, ['aDir', 'bDir', 'aMph']);
    assert.equal(out.bMph, 10);
  }
  const denied = parse("I drove east at 20 mph. The other car didn't come from the north at 40 mph.");
  assert.deepEqual(denied.assumed, ['bDir', 'bMph']);
  assert.equal(denied.aDir, 'E');
  assert.equal(denied.aMph, 20);
});

test('road limits and upper or lower bounds do not set a vehicle speed', () => {
  for (const phrase of ['along a 30 mph road', 'in a 30mph zone', 'at the 30 mph speed limit',
    'where the speed limit was 30 mph', 'at no more than 30 mph', 'at least 30mph',
    'under 50 km/h', 'at the posted limit of 50 kilometres per hour']) {
    const out = parse('I drove east ' + phrase + '. A car came from the north at 14 mph.');
    assert.deepEqual(out.assumed, ['aMph'], phrase);
    assert.equal(out.bMph, 14);
  }
  const explicit = parse('I was heading south doing 20 mph in a 30 mph zone. A van came from the west at 11 mph.');
  assert.equal(explicit.aMph, 20);
  assert.deepEqual(explicit.assumed, []);
});

test('position alone supplies no motion, and explicit crossing language still works', () => {
  const position = parse('I drove north at 25 mph. A car was on my right at 14 mph.');
  assert.deepEqual(position.assumed, ['bDir']);
  const moving = parse('I drove north at 25 mph. A car on my right was going east at 14 mph.');
  assert.equal(moving.bDir, 'E');
  assert.deepEqual(moving.assumed, []);
  const crossing = parse('I drove north at 25 mph. A car came from my right at 14 mph.');
  assert.equal(crossing.bDir, 'W');
  assert.deepEqual(crossing.assumed, []);
});

test('stationary descriptions trigger a warning and leave motion assumed', () => {
  for (const phrase of ['parked on my left', 'on my right waiting to pull out',
    'at a standstill', 'not moving', 'stopped facing west']) {
    const out = parse('I drove south at 20 mph. The other vehicle was ' + phrase + '.');
    assert.deepEqual(out.assumed, ['bDir', 'bMph'], phrase);
    assert.match(out.warning, /stationary/);
  }
});

test('possessive and contracted apostrophe-s cannot supply a south heading', () => {
  for (const phrase of ["The other car's speed was 24 mph", 'She’s driving at 24 mph']) {
    assert.deepEqual(parse('I was eastbound at 28 mph. ' + phrase).assumed, ['bDir']);
  }
  const out = parse("I was eastbound at 28 mph. She's heading north at 24 mph.");
  assert.deepEqual(out.assumed, []);
  assert.equal(out.bDir, 'N');
});

test('a non-right crossing cannot silently become an inferred right angle', () => {
  const text = 'I travelled north at 27 mph. A car came from my right at 17 mph ';
  for (const angle of ['at 45°', 'at a 45-degree angle', 'at 60 degrees', 'diagonally',
    'at an acute angle', 'at an angle', 'not at a right angle']) {
    const out = parse(text + angle);
    assert.ok(out.assumed.includes('bDir'), angle);
    assert.match(out.warning, /perpendicular/, angle);
  }
  assert.equal(parse(text + 'at 45°').bDir, 'W');
  for (const angle of ['at 90°', 'at a right angle', 'at an angle of 90 degrees']) {
    assert.deepEqual(parse(text + angle), {
      aDir: 'N', bDir: 'W', aMph: 27, bMph: 17, assumed: [], warning: ''
    });
  }
  assert.match(parse('I drove south. A car came from N.E.').warning, /perpendicular/);
});

test('a cardinal position does not reverse a moving vehicle or invent a heading', () => {
  const text = 'I travelled north at 27 mph. A car was ';
  for (const location of ['west of me', 'to my west', 'facing west', 'on the west side']) {
    assert.deepEqual(parse(text + location + ' at 17 mph.').assumed, ['bDir'], location);
  }
  for (const travel of ['west of me travelling east', 'coming from the west side']) {
    const out = parse(text + travel + ' at 17 mph.');
    assert.equal(out.bDir, 'E');
    assert.deepEqual(out.assumed, []);
  }
});

test('the other car starts a second actor without reassigning the first', () => {
  assert.deepEqual(parse('A car went east at 20 mph and the other car went north at 25 mph.'),
    {aDir: 'E', bDir: 'N', aMph: 20, bMph: 25, assumed: [], warning: ''});
  assert.equal(parse('The other vehicle came from my right at 15 mph. I drove east at 20 mph.').bDir, 'N');
});
