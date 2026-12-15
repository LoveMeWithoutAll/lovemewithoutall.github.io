(() => {
  const index = document.querySelector('#pausanias-places');
  const book = index.querySelector('#place-book');
  const query = index.querySelector('#place-query');
  const state = index.querySelector('#place-state');
  const count = index.querySelector('#place-count');
  const retry = index.querySelector('#place-retry');
  const rows = index.querySelector('#place-rows');
  const pagination = index.querySelector('#place-pagination');
  const pageLabel = index.querySelector('#place-page');
  const previous = index.querySelector('#place-prev');
  const next = index.querySelector('#place-next');
  const cache = new Map();
  const sectionOrder = new Intl.Collator('en', { numeric: true });
  const pageSize = 40;
  const bookCount = 10;
  let page = 1;
  let load = 0;

  // Keep in sync with _scripts/pausanias_search.py. Preserve supplied
  // Greek diacritics for homographs; omitted marks remain optional.
  const marked = value => value.trim().toLowerCase().normalize('NFD')
    .replace(/ς/g, 'σ').replace(/\u0300/g, '\u0301')
    .replace(/[’ʼ‘᾽]/gu, "'").replace(/\s+/gu, ' ');
  const normalize = value => marked(value).replace(/\p{M}/gu, '').normalize('NFC');
  const greekQuery = value => /\p{Script=Greek}/u.test(value);
  const units = value => value.match(/\P{M}\p{M}*/gu) || [];
  const compatibleMarks = (candidate, requested) => {
    if (!/\p{M}/u.test(requested)) return true;
    const left = units(candidate);
    const right = units(requested);
    return left.length === right.length && right.every((unit, i) =>
      [...unit].slice(1).every(mark => left[i].includes(mark)));
  };
  const matchesName = (place, term, requested) => !term || (greekQuery(term)
    ? place.search.some(alias => alias.folded === term && compatibleMarks(alias.marked, requested))
    : place.search.some(alias => alias.folded.includes(term)));
  const element = (tag, text) => {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  };
  const link = (label, href) => {
    const anchor = element('a', label);
    anchor.href = href;
    return anchor;
  };

  function renderRow(place) {
    const { sections } = place;
    const row = document.createElement('tr');
    const name = row.insertCell();
    name.append(element('strong', place.label));
    if (place.official && place.official !== place.label) {
      name.append(document.createElement('br'), element('small', place.official));
    }
    if (place.match !== '표기 대조') {
      name.append(document.createElement('br'), element('small', place.match));
    }

    const context = row.insertCell();
    const passages = document.createElement(sections.length > 4 ? 'details' : 'div');
    function appendLinks() {
      sections.forEach((section, position) => {
        const [volume, chapter, paragraph] = section.split('.');
        if (position > 0) passages.append(' · ');
        passages.append(link(section, `${index.dataset.post}#book-${volume}-chapter-${chapter}-section-${paragraph}`));
      });
    }
    if (sections.length > 4) {
      const volumes = [...new Set(sections.map(s => s.split('.')[0]))];
      const scope = volumes.length === bookCount ? '전 10권' : `제${volumes.join('·')}권`;
      const summary = volumes.length > 1
        ? `${scope} · 총 ${sections.length}절`
        : `${sections[0]} 외 ${sections.length - 1}절`;
      passages.append(element('summary', summary));
      passages.addEventListener('toggle', () => {
        if (passages.open && passages.childElementCount === 1) appendLinks();
      });
    } else {
      appendLinks();
    }
    context.append(passages);
    context.append(link('원문 주석', `https://periegesis.abm.uu.se/en/map_periegesis.php?b=${sections[0]}`));
    if (place.excerpt) {
      const [section, excerpt] = place.excerpt;
      context.append(element('p', `[${section}] ${excerpt}`));
    }

    const evidence = row.insertCell();
    evidence.append(element('strong', place.status));
    if (place.modern) evidence.append(' · ', place.modern);
    if (place.lat !== '') {
      const coordinate = `${Number(place.lat)}, ${Number(place.lon)}`;
      evidence.append(document.createElement('br'), link(coordinate, `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(coordinate)}`));
    }
    if (place.note) evidence.append(document.createElement('br'), place.note);
    for (const source of place.links) {
      if (!source.startsWith('https://')) continue;
      const site = new URL(source).hostname.replace(/^www\./, '');
      evidence.append(document.createElement('br'), link(site, source));
    }
    return row;
  }

  function sortedSections(sections) {
    return [...new Set(sections)].sort(sectionOrder.compare);
  }

  function prepareBook(data, volume) {
    if (!Array.isArray(data) || !data.length) throw new Error(`Empty book ${volume}`);
    return data.map(place => {
      const sections = place.sections.filter(s => s.startsWith(volume + '.'));
      if (!sections.length) throw new Error(`Missing section in book ${volume}`);
      if (!Array.isArray(place.searchAliases) || place.searchAliases.some(s => typeof s !== 'string')) {
        throw new Error(`Missing search aliases in book ${volume}`);
      }
      return {
        ...place,
        sections: sortedSections(sections),
        search: [...new Set(place.searchAliases.map(marked).filter(Boolean))]
          .map(value => ({ marked: value, folded: normalize(value) }))
      };
    });
  }

  function loadBook(volume) {
    if (!cache.has(volume)) {
      const pending = fetch(`${index.dataset.base}book-${volume}.json?v=4`)
        .then(response => {
          if (!response.ok) throw new Error(response.statusText);
          return response.json();
        })
        .then(data => prepareBook(data, volume))
        .catch(error => {
          cache.delete(volume);
          throw error;
        });
      cache.set(volume, pending);
    }
    return cache.get(volume);
  }

  function combine(books) {
    const groups = new Map();
    // Only passage-specific fields may differ. Keep distinct sources and identifications.
    for (const entries of books) {
      for (const { sections, inlineSections, pin, excerpt, search, searchAliases, ...identity } of entries) {
        const key = JSON.stringify(Object.keys(identity).sort().map(field => [field, identity[field]]));
        if (!groups.has(key)) groups.set(key, { ...identity, search: [...search], sections: [] });
        const group = groups.get(key);
        group.sections.push(...sections);
        group.search = Array.from(new Map([...group.search, ...search]
          .map(alias => [alias.marked, alias])).values());
        if (!group.excerpt && excerpt) group.excerpt = excerpt;
      }
    }
    return Array.from(groups.values(), place => ({
      ...place, sections: sortedSections(place.sections)
    }));
  }

  let combined;
  async function loadAll() {
    const books = [];
    for (let n = 1; n <= bookCount; n += 3) {
      const batch = [];
      for (let i = n; i < n + 3 && i <= bookCount; i++) batch.push(loadBook(String(i)));
      books.push(...await Promise.all(batch));
    }
    return combine(books);
  }

  async function render() {
    const request = ++load;
    const volume = book.value;
    const term = normalize(query.value);
    const requested = marked(query.value);
    const coordinateFilter = state.value;
    let entries;
    retry.hidden = true;
    pagination.hidden = true;
    rows.replaceChildren();
    count.textContent = '지명 자료를 불러오는 중';
    try {
      if (volume === 'all') {
        if (!combined) combined = loadAll().catch(error => {
          combined = undefined;
          throw error;
        });
        entries = await combined;
      } else {
        entries = await loadBook(volume);
      }
    } catch {
      if (request === load) {
        count.textContent = '지명 자료를 불러오지 못했다. 잠시 후 재시도하거나 전체 CSV를 이용할 수 있다.';
        retry.hidden = false;
      }
      return;
    }
    if (request !== load) return;

    const sectionQuery = /^\d+\.\d+(?:\.\d+)?$/.test(term);
    const matches = entries.filter(place => {
      if (coordinateFilter && (place.lat !== '') !== (coordinateFilter === 'mapped')) return false;
      if (sectionQuery) return place.sections.some(s => s === term || s.startsWith(term + '.'));
      return matchesName(place, term, requested);
    });
    const pages = Math.ceil(matches.length / pageSize);
    count.textContent = matches.length ? `${matches.length}개 항목` : '검색 결과가 없다.';
    if (!matches.length) return;
    const start = (page - 1) * pageSize;
    rows.replaceChildren(...matches.slice(start, start + pageSize).map(renderRow));
    pagination.hidden = pages <= 1;
    pageLabel.textContent = `${page} / ${pages}`;
    previous.disabled = page === 1;
    next.disabled = page === pages;
  }

  let timer;
  let composing = false;
  function resetSearch() {
    clearTimeout(timer);
    ++load;
    page = 1;
    pagination.hidden = true;
    retry.hidden = true;
  }
  function search() {
    resetSearch();
    const section = /^(10|[1-9])\.\d+(?:\.\d+)?$/.exec(query.value.trim());
    if (section && book.value !== 'all') book.value = section[1];
    timer = setTimeout(render, 120);
  }
  query.addEventListener('compositionstart', () => {
    composing = true;
    resetSearch();
  });
  query.addEventListener('compositionend', () => {
    composing = false;
    search();
  });
  query.addEventListener('input', event => {
    if (!composing && !event.isComposing) search();
  });
  for (const control of [book, state]) {
    control.addEventListener('change', () => {
      resetSearch();
      render();
    });
  }
  retry.addEventListener('click', render);
  async function changePage(delta) {
    page += delta;
    await render();
    count.scrollIntoView({ block: 'start' });
  }
  previous.addEventListener('click', () => changePage(-1));
  next.addEventListener('click', () => changePage(1));
  render();
})();
