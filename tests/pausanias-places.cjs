const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

class Node {
  value = '';
  children = [];
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  insertCell() { const cell = new Node(); this.append(cell); return cell; }
  addEventListener(type, fn) { this[type] = fn; }
  get childElementCount() { return this.children.length; }
  scrollIntoView() {}
}

const base = 'assets/documents/pausanias-places/';
const files = fs.readdirSync(base).filter(file => /^book-\d+\.json$/.test(file));
assert.equal(files.length, 10);
const books = Array.from({ length: 10 }, (_, i) => JSON.parse(fs.readFileSync(base + 'book-' + (i + 1) + '.json')));
const data = books.flat();
const controls = {};
const get = id => controls[id] ??= new Node();
const root = {
  dataset: { base, post: '/' },
  querySelector: selector => get(selector.slice('#place-'.length))
};
const book = get('book');
const query = get('query');
const state = get('state');
book.value = '1';

let pendingInput;
let release;
const slowBook = new Promise(resolve => { release = resolve; });
const calls = [];
vm.runInNewContext(fs.readFileSync('assets/js/pausanias-places.js', 'utf8'), {
  document: { querySelector: () => root, createElement: () => new Node() },
  URL,
  setTimeout(fn) { pendingInput = fn; return fn; },
  clearTimeout() { pendingInput = undefined; },
  fetch: async path => {
    const n = Number(path.match(/book-(\d+)\.json$/)[1]);
    calls.push(n);
    if (n === 2) await slowBook;
    if (n === 3 && calls.filter(i => i === 3).length === 1) return { ok: false };
    return { ok: true, json: () => books[n - 1] };
  }
});

const tick = () => new Promise(resolve => setImmediate(resolve));
const count = () => parseInt(get('count').textContent, 10);
const rows = () => get('rows').children;
const name = row => row.children[0].children[0].textContent;
const passages = row => row.children[1].children[0];
const links = element => element.children.filter(child => child.href);
const athensMatches = p => [p.label, p.official, p.modern, ...p.forms].some(s => s.includes('아테네'));
async function select(control, value) {
  control.value = value;
  control.change();
  await tick();
}
async function search(term) {
  query.value = term;
  query.input({});
  await pendingInput();
}

(async () => {
  await tick();
  assert.deepEqual(calls, [1]);
  assert.equal(count(), books[0].length);
  assert.equal(rows().length, 40);
  query.compositionstart();
  query.value = '아';
  query.input({ isComposing: true });
  assert.equal(pendingInput, undefined);
  query.value = '아테네';
  query.compositionend();
  await pendingInput();
  assert.equal(count(), books[0].filter(athensMatches).length);

  // Book 2 is still pending when the first combined request fails on book 3.
  await select(book, 'all');
  assert.match(get('count').textContent, /재시도/);
  assert.equal(get('retry').hidden, false);
  assert.equal(rows().length, 0);
  get('retry').click();
  await select(book, '1');
  const firstBookResults = rows();
  release();
  await tick();
  assert.equal(rows(), firstBookResults);
  await select(book, 'all');
  assert.equal(get('retry').hidden, true);
  assert.deepEqual(calls, [1, 2, 3, 3, 4, 5, 6, 7, 8, 9, 10]);

  const rawMatches = data.filter(athensMatches);
  const places = [...new Set(rawMatches.map(p => p.official))];
  assert.deepEqual(rows().map(row => row.children[0].children[2].textContent).sort(), places.sort());
  assert.equal(count(), places.length);
  const details = passages(rows().find(row => name(row) === '아테네'));
  assert.equal(links(details).length, 0);
  for (const open of [true, false, true]) {
    details.open = open;
    details.toggle();
  }
  const sections = links(details).map(link => link.textContent);
  const expected = data.filter(p => p.official === 'Athens (Attica)').flatMap(p => p.sections);
  assert.equal(sections.length, 459);
  assert.equal(new Set(sections.map(s => s.split('.')[0])).size, 10);
  assert.deepEqual(sections, [...new Set(expected)].sort((a, b) => a.localeCompare(b, 'en', { numeric: true })));
  for (const link of links(details)) {
    const [b, c, s] = link.textContent.split('.');
    assert.equal(link.href, '/#book-' + b + '-chapter-' + c + '-section-' + s);
  }
  console.log(data.length, 'rows, 아테네:', rawMatches.length, 'rows,', places.length, 'matches,', sections.length, 'sections');

  for (const [term, n] of [['Athens', 91], ['ATHENS', 91], ['Ἀθηναίοις', 1], ['Αθηναιοις', 1],
    ['1.1', 59], ['1.1.1', 13], ['10.2.2', 8]]) {
    await search(term);
    assert.equal(count(), n, term);
    assert.equal(book.value, 'all');
  }
  await search('Orchomenos (Arkadia)');
  assert.equal(count(), 2);
  const uncertain = rows().find(row => row.children[2].children.some(s => typeof s === 'string' && s.includes('확정하기 어렵다')));
  assert.deepEqual(links(passages(uncertain)).map(link => link.textContent), ['4.27.9']);
  await search('Ionian Sea (Greece/Italy)');
  assert.deepEqual(rows().map(name).sort(), ['이오니아만', '이오니아해']);
  assert.equal(links(passages(rows().find(row => name(row) === '이오니아만')))[0].textContent, '6.14.13');
  await search('Triballi');
  assert.deepEqual(rows().map(row => row.children[2].children[0].textContent).sort(), ['검토 필요', '위치 미상']);
  assert.deepEqual(rows().map(row => links(row.children[2])[0].textContent).sort(), ['pleiades.stoa.org', 'topostext.org']);

  await search('없는지명-xyz');
  assert.equal(rows().length, 0);
  assert.equal(get('pagination').hidden, true);
  await search('');
  assert.equal(count(), 1828);
  await get('next').click();
  assert.equal(get('page').textContent, '2 / 46');
  for (const [value, n] of [['mapped', 1586], ['unmapped', 242], ['', 1828]]) {
    await select(state, value);
    assert.equal(count(), n);
    assert.match(get('page').textContent, /^1 \/ /);
  }
  for (let page = 2; page <= 46; page++) await get('next').click();
  assert.equal(rows().length, 28);
  assert.equal(get('next').disabled, true);
  await get('prev').click();
  assert.equal(get('page').textContent, '45 / 46');
  await select(book, '1');
  await search('10.2.2');
  assert.equal(book.value, '10');
  assert.equal(count(), 8);
  assert.equal(calls.length, 11);
  console.log('PASS');
})();
