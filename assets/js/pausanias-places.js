(() => {
  const index = document.querySelector('#pausanias-places');
  const book = index.querySelector('#place-book');
  const query = index.querySelector('#place-query');
  const state = index.querySelector('#place-state');
  const count = index.querySelector('#place-count');
  const rows = index.querySelector('#place-rows');
  const pagination = index.querySelector('#place-pagination');
  const pageLabel = index.querySelector('#place-page');
  const previous = index.querySelector('#place-prev');
  const next = index.querySelector('#place-next');
  const cache = new Map();
  const pageSize = 40;
  let page = 1;
  let load = 0;

  const normalize = (value) => value.trim().toLowerCase().normalize('NFD').replace(/\p{M}/gu, '');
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

  function renderRow(place, sections) {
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
    if (sections.length > 4) {
      passages.append(element('summary', `${sections[0]} 외 ${sections.length - 1}절`));
    }
    sections.forEach((section, position) => {
      const [volume, chapter, paragraph] = section.split('.');
      if (position > 0) passages.append(' · ');
      passages.append(link(section, `${index.dataset.post}#book-${volume}-chapter-${chapter}-section-${paragraph}`));
    });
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

  async function render() {
    const request = ++load;
    const volume = book.value;
    const term = normalize(query.value);
    const coordinateFilter = state.value;
    rows.replaceChildren();
    pagination.hidden = true;
    count.textContent = '지명 자료를 불러오는 중';
    try {
      if (!cache.has(volume)) {
        const response = await fetch(`${index.dataset.base}book-${volume}.json`);
        if (!response.ok) throw new Error(response.statusText);
        cache.set(volume, await response.json());
      }
    } catch {
      if (request === load) count.textContent = '지명 자료를 불러오지 못했다. 위의 전체 CSV에서 확인할 수 있다.';
      return;
    }
    if (request !== load) return;

    const sectionQuery = /^\d+\.\d+(?:\.\d+)?$/.test(term);
    const matches = [];
    for (const place of cache.get(volume)) {
      const mapped = place.lat !== '';
      if (coordinateFilter && mapped !== (coordinateFilter === 'mapped')) continue;
      const sections = place.sections.filter((section) => section.startsWith(`${volume}.`));
      if (sectionQuery) {
        if (!sections.some((section) => section === term || section.startsWith(`${term}.`))) continue;
      } else if (term && !normalize([place.label, place.official, place.modern, ...place.forms].join(' ')).includes(term)) {
        continue;
      }
      matches.push([place, sections]);
    }
    const pages = Math.ceil(matches.length / pageSize);
    count.textContent = matches.length ? `${matches.length}개 항목` : '검색 결과가 없다.';
    if (!matches.length) return;
    const start = (page - 1) * pageSize;
    rows.replaceChildren(...matches.slice(start, start + pageSize).map(([place, sections]) => renderRow(place, sections)));
    pagination.hidden = pages <= 1;
    pageLabel.textContent = `${page} / ${pages}`;
    previous.disabled = page === 1;
    next.disabled = page === pages;
  }

  for (const control of [book, state, query]) {
    control.addEventListener(control === query ? 'input' : 'change', () => {
      if (control === query) {
        const section = /^(10|[1-9])\.\d+(?:\.\d+)?$/.exec(query.value.trim());
        if (section) book.value = section[1];
      }
      page = 1;
      render();
    });
  }
  previous.addEventListener('click', () => { page -= 1; render(); });
  next.addEventListener('click', () => { page += 1; render(); });
  render();
})();
