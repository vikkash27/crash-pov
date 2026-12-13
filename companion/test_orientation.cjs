// Public-link orientation only. No provider requests or browser credentials.
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const {readFileSync} = require('node:fs');

function inspect(id, extra = '') {
  const anchor = {};
  const picker = {
    querySelector(selector) {
      if (selector === 'a') return anchor;
      return {value:selector.includes('fov') ? '90' : '0',setAttribute() {}};
    },
    addEventListener() {},
  };
  const root = {replaceChildren() {},firstElementChild:picker};
  const window = {};
  const document = {getElementById:()=>root};
  vm.runInNewContext(readFileSync(require.resolve('./orientation.js'), 'utf8'), {window, document, URL});
  const query = new URLSearchParams({api:1, map_action:'pano', viewpoint:'0,0', pano:id});
  const url = 'https://www.google.com/maps/@?' + query + extra;
  window.renderOrientation('0,0', {status:'available', url}, 'synthetic');
  return anchor.href;
}

test('orientation preserves the entire panorama ID and excludes unrelated parameters', () => {
  for (const id of ['short_Id-0', 'A_b-123'.repeat(5)+'.', 'x'.repeat(255)+'.']) {
    const url = new URL(inspect(id, '&extra=omit'));
    assert.equal(url.origin, 'https://www.google.com');
    assert.deepEqual(url.searchParams.getAll('pano'), [id]);
    assert.equal(url.searchParams.has('extra'), false);
    assert.equal(url.searchParams.get('heading'), '0');
  }
});

test('invalid and duplicated panorama tokens cannot produce an orientation link', () => {
  for (const id of ['', '.', '..', '.abc', 'abc..', 'a&key=b', 'a/b', 'a.\n', 'x'.repeat(256)+'.']) {
    assert.equal(inspect(id), undefined);
  }
  assert.equal(inspect('abc.', '&pano=other'), undefined);
});
