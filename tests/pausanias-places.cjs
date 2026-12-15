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
    const n = Number(path.match(/book-(\d+)\.json\?v=4$/)[1]);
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
  assert.equal(sections.length, 458);
  assert.ok(!sections.includes('9.24.2'));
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
  // Geographical name search must not treat ordinary tokens or indirect
  // references as aliases. Includes Greek accentless and decomposed input.
  for (const term of ['πόλεως', 'ΠΟΛΕΩΣ', 'πολεως', 'ἔνθα', 'ενθα', 'ΕΝΘΑ',
    'σφίσιν', 'σφισιν', 'σφίσι', 'ἐνταῦθα', 'ἐνθάδʼ', "ἐνθάδ'",
    'ἱερόν', 'ναός', 'πόλιν', 'αὐτοῦ', 'ταύτῃ', 'ὄρους',
    'Περικλέους', 'Μιλησίοις πρὸ τῆς πόλεως', 'Ἀθηνᾶς']) {
    await search(term);
    assert.equal(rows().length, 0, term);
    assert.equal(get('count').textContent, '검색 결과가 없다.', term);
    assert.equal(get('pagination').hidden, true, term);
  }
  for (const [term, names] of [
    ['Νικοπόλεως', ['니코폴리스']], ['ΝΙΚΟΠΟΛΕΩΣ', ['니코폴리스']],
    ['ἀκροπόλεως', ['아테네 아크로폴리스']], ['Ἀκρόπολις', ['아테네 아크로폴리스']],
    ['Ἀθήνας', ['아테네']], ['Ἀθῆναι', ['아테네']], ['ΑΘΗΝΑΙ', ['아테네']],
    ['Αθηναίοις', ['아테네']], ['Ἀθηναίοις'.normalize('NFD'), ['아테네']],
    ['Μεγάλης μέν γε πόλεως', ['메갈로폴리스']], ['Μεγάλης πόλεως', ['메갈로폴리스']],
    ['Μιλησίοις', ['밀레토스']], ['Μίλητος', ['밀레토스']],
    ['Ἐλαίᾳ', ['엘라이아']], ['Πεδίον', ['Pedion']],
    ['Ἱέρᾳ', ['히에라']], ['Ἱερὰ', ['스파이리아']], ['ιερα', ['스파이리아', '히에라']],
    ['Ἠριδανός', ['에리다노스강(아테네)', '에리다노스강(켈트 지방)']],
    ['Κήπους', ['χωρίον']]
  ]) {
    await search(term);
    assert.deepEqual(rows().map(name).sort(), names.sort(), term);
    assert.equal(count(), names.length, term);
  }
  // Indirect records still exist and are reachable by their section.
  await search('1.37.2');
  assert.ok(rows().some(row => name(row) === 'ἐνθάδʼ'));
  assert.ok(rows().some(row => name(row) === 'ἱερὸν'));
  await select(book, '1');
  await search('ἔνθα');
  assert.equal(rows().length, 0);
  await search('ἀκροπόλεως');
  assert.deepEqual(rows().map(name), ['아테네 아크로폴리스']);
  await select(book, 'all');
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

  for (const [term, names] of [
    ['메세네', ['메세네(메세니아)', '메세네(시켈리아)·잔클레']],
    ['에리다노스강', ['에리다노스강(아테네)', '에리다노스강(켈트 지방)']],
    ['케피소스강', ['케피소스강(아테네)', '케피소스강(엘레우시스)', '케피소스강(보이오티아·포키스)', '케피소스강(아르고스)']],
    ['아켈로오스강', ['아켈로오스강(아이톨리아)', '아켈로오스강(리카이온산)', '아켈로오스강(시필로스산)']]
  ]) {
    await search(term);
    assert.deepEqual(rows().map(name).sort(), names.sort());
  }
  const pins = fs.readFileSync('assets/js/pausanias-place-pins.js', 'utf8');
  const { numberedPlaces } = await import('data:text/javascript,' + encodeURIComponent(pins));
  const byPin = books.map((entries, i) => {
    const numbered = numberedPlaces(i + 1, entries);
    const index = new Map(numbered.map(p => [p.number, p]));
    assert.equal(index.size, numbered.length);
    return index;
  });
  assert.equal(byPin[4].get(222).label, '이다산(크레타)');
  assert.equal(byPin[5].get(143).label, '메세네(시켈리아)·잔클레');
  assert.equal(byPin[6].get(51).label, '오르코메노스(보이오티아)');
  assert.equal(byPin[0].get(442).label, '케피소스강(엘레우시스)');
  assert.equal(byPin[0].has(441), false);
  assert.equal(byPin[4].has(90), false);
  assert.equal(byPin[7].get(420).label, '브리간테스족(브리타니아)');
  await search('없는지명-xyz');
  assert.equal(rows().length, 0);
  assert.equal(get('pagination').hidden, true);
  await search('');
  assert.equal(count(), 1824);
  await get('next').click();
  assert.equal(get('page').textContent, '2 / 46');
  for (const [value, n] of [['mapped', 1577], ['unmapped', 247], ['', 1824]]) {
    await select(state, value);
    assert.equal(count(), n);
    assert.match(get('page').textContent, /^1 \/ /);
  }
  for (let page = 2; page <= 46; page++) await get('next').click();
  assert.equal(rows().length, 24);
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
