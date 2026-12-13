import { numberedPlaces } from './pausanias-place-pins.js?v=2';

(() => {
  const script = document.getElementById('pausanias-place-links');
  const article = script.closest('.page__content');
  const chapters = new Map();
  const passages = new Map();
  const footnotes = new Map();
  const nameSuffix = '(?:인들|인|군|산|강|섬|만)?(?:에서부터|에서|에게서|에게|으로부터|으로|에는|이며|이고|이다|이자|에도|에서의|까지|부터|보다|과|와|의|에|은|는|을|를|이|가|나|도|로)?';
  const noteHash = /^#pausanias-place-note-(\d+)-(\d+)$/;
  const isAppleMobile = /iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const overviewLink = article.querySelector('#pausanias-open-overview');
  if (isAppleMobile && overviewLink) {
    overviewLink.href = '#pausanias-map-overview';
    overviewLink.textContent = '전체 지도 보기';
    overviewLink.removeAttribute('target');
  }
  let chapter;
  let passage;

  for (const block of article.children) {
    if (block.matches('h2, h3')) {
      const parts = /^book-(\d+)-chapter-(\d+)$/.exec(block.id);
      chapter = parts ? parts.slice(1).join('.') : undefined;
      passage = undefined;
      if (chapter) chapters.set(chapter, block);
    }
    if (!chapter || !block.matches('p, blockquote, ul, ol')) continue;
    const marker = block.querySelector(':scope > strong:first-child');
    const section = /^\[(\d+\.\d+\.\d+)\]$/.exec(marker?.textContent ?? '')?.[1];
    if (section?.startsWith(chapter + '.')) {
      passage = [];
      passages.set(section, passage);
    }
    if (passage) passage.push(block);
  }

  function element(tag, text = '') {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  }

  function link(text, href) {
    const anchor = element('a', text);
    anchor.href = href;
    return anchor;
  }

  function mapLink(place, label = place.display) {
    const anchor = element('a', label);
    anchor.target = '_blank';
    anchor.rel = 'noopener';
    if (isAppleMobile || place.annotation || (place.status === '추정' && place.note)) {
      const params = new URLSearchParams({ book: place.book, pin: place.number });
      anchor.href = `${script.dataset.pinView}?${params}`;
      anchor.title = `${place.display} · ${place.status} · 지명 정보와 내 지도 보기 (새 탭)`;
      return anchor;
    }
    const coordinates = `${place.lat},${place.lon}`;
    const params = new URLSearchParams({ mid: script.dataset.mapId, ll: coordinates, z: '19' });
    anchor.href = `https://www.google.com/maps/d/viewer?${params}`;
    anchor.title = `${place.display} · ${place.status} · 공개 구글 내 지도에서 열기 (새 탭)`;
    return anchor;
  }

  function noteReference(place) {
    const sup = element('sup');
    const reference = link(`[${place.number}]`, '#' + place.noteId);
    reference.setAttribute('role', 'doc-noteref');
    reference.setAttribute('aria-label', `지명 각주 ${place.number}`);
    sup.append(reference);
    return sup;
  }

  function mapEntry(place) {
    const item = element('li');
    const qualifiers = [place.status];
    if (place.match === '표기 후보' || place.match === '대조 필요') qualifiers.push(place.match);
    item.append(mapLink(place), ` (${qualifiers.join(' · ')})`);
    return item;
  }

  function reveal(hash) {
    const book = noteHash.exec(hash)?.[1];
    const notes = footnotes.get(book);
    if (!notes) return;
    notes.populate();
    notes.details.open = true;
  }

  function detailsList(title, makeList) {
    const details = element('details');
    details.append(element('summary', title));
    function populate() {
      if (!details.querySelector('ul, ol')) details.append(makeList());
    }
    details.addEventListener('toggle', () => { if (details.open) populate(); });
    return { details, populate };
  }

  function wrapPlaces(blocks, places) {
    const remaining = new Set(places);
    // 동명 지명은 번역자가 지정한 대상을 먼저 연결하고 원래 주석 링크는 권말에 둔다.
    for (const block of blocks) {
      for (const mention of block.querySelectorAll('a[data-place]')) {
        const place = places.find(candidate => candidate.label === mention.dataset.place);
        if (!place) continue;
        place.annotation = mention.hash;
        mention.replaceWith(mapLink(place, mention.textContent), noteReference(place));
        remaining.delete(place);
      }
    }
    // 같은 표기로 여러 장소가 남으면 임의로 마지막 장소를 택하지 않는다.
    const forms = new Map();
    for (const place of remaining) {
      const name = place.inlineName || place.label;
      forms.set(name, forms.has(name) ? null : place);
    }
    for (const [name, place] of forms) if (!place) forms.delete(name);
    if (!forms.size) return;
    const names = [...forms.keys()].sort((a, b) => b.length - a.length);
    const alternatives = names.map((name) => name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|');
    const pattern = new RegExp(`(?<![가-힣])(?:${alternatives})(?=${nameSuffix}(?:$|[^가-힣]))`, 'g');
    for (const block of blocks) {
      const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT, {
        acceptNode: (node) => node.parentElement.closest('a, code, script, sup') ?
          NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
      });
      const nodes = [];
      while (walker.nextNode()) nodes.push(walker.currentNode);
      for (const node of nodes) {
        const fragment = document.createDocumentFragment();
        let end = 0;
        for (const match of node.data.matchAll(pattern)) {
          const place = forms.get(match[0]);
          if (!place) continue;
          fragment.append(node.data.slice(end, match.index), mapLink(place, match[0]), noteReference(place));
          end = match.index + match[0].length;
          forms.delete(match[0]);
        }
        if (end) {
          fragment.append(node.data.slice(end));
          node.replaceWith(fragment);
        }
        if (!forms.size) return;
      }
    }
  }

  async function addBook(book) {
    const response = await fetch(`${script.dataset.places}book-${book}.json`);
    if (!response.ok) throw new Error(`제${book}권 지명 자료 HTTP ${response.status}`);
    const places = numberedPlaces(book, await response.json());
    const duplicates = new Set();
    const names = new Set();
    for (const place of places) {
      if (names.has(place.label)) duplicates.add(place.label);
      names.add(place.label);
    }
    const byChapter = new Map();
    const byPassage = new Map();
    places.forEach((place) => {
      place.book = book;
      place.noteId = `pausanias-place-note-${book}-${place.number}`;
      place.display = duplicates.has(place.label) && place.official && place.official !== place.label ?
        `${place.label} · ${place.official}` : place.label;
      place.chapters = [...new Set(place.sections.map((section) => section.split('.').slice(0, 2).join('.')))];
      for (const key of place.chapters) {
        if (!byChapter.has(key)) byChapter.set(key, []);
        byChapter.get(key).push(place);
      }
      for (const section of place.inlineSections ?? []) {
        if (!byPassage.has(section)) byPassage.set(section, []);
        byPassage.get(section).push(place);
      }
    });
    for (const [key, fromChapter] of byChapter) {
      const { details } = detailsList(`구글 지도 지명 (${fromChapter.length})`, () => {
        const list = element('ul');
        for (const place of fromChapter) {
          const item = mapEntry(place);
          item.append(' ', noteReference(place));
          list.append(item);
        }
        return list;
      });
      details.className = 'pausanias-chapter-places';
      chapters.get(key)?.after(details);
    }
    for (const [section, fromPassage] of byPassage) {
      const blocks = passages.get(section);
      if (blocks) wrapPlaces(blocks, fromPassage);
    }
    const notes = detailsList(`제${book}권 지명 각주 (${places.length})`, () => {
      const list = element('ol');
      for (const place of places) {
        const item = mapEntry(place);
        item.id = place.noteId;
        item.value = place.number;
        if (place.modern) item.append(` · ${place.modern}`);
        if (place.note) item.append(' · ', place.note);
        if (place.annotation) item.append(' · ', link('상세 주석', place.annotation));
        const back = element('small');
        back.append(' · 본문 ');
        place.chapters.forEach((key, index) => {
          if (index) back.append(', ');
          back.append(link(`제${key.split('.')[1]}장`, '#' + chapters.get(key).id));
        });
        item.append(back);
        list.append(item);
      }
      return list;
    });
    notes.details.id = `pausanias-book-${book}-notes`;
    const group = element('section');
    group.setAttribute('aria-label', `제${book}권 지명 각주`);
    group.append(notes.details);
    const boundary = document.getElementById(book === 10 ? 'edition-notes' : `book-${book + 1}`);
    const nextVolume = boundary?.parentElement?.tagName === 'P' ? boundary.parentElement : boundary;
    if (nextVolume) nextVolume.before(group);
    footnotes.set(String(book), notes);
    if (noteHash.exec(location.hash)?.[1] === String(book)) {
      reveal(location.hash);
      document.getElementById(location.hash.slice(1))?.scrollIntoView();
    }
  }

  article.addEventListener('click', (event) => {
    const reference = event.target.closest('a[role="doc-noteref"]');
    if (reference) reveal(reference.hash);
  });
  window.addEventListener('hashchange', () => reveal(location.hash));
  for (let book = 1; book <= 10; book += 1) {
    addBook(book).catch(console.error);
  }
})();
