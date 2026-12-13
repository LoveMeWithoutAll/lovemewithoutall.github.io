import { numberedPlaces } from './pausanias-place-pins.js?v=2';

(() => {
  const root = document.getElementById('pausanias-place-map');
  const find = (name) => document.getElementById(`pin-${name}`);
  const query = new URLSearchParams(window.location.search);
  const book = query.get('book') ?? '';
  const pin = query.get('pin') ?? '';
  const volumes = ['아티카', '코린티아', '라코니아', '메세니아', '엘리스 I',
    '엘리스 II', '아카이아', '아르카디아', '보이오티아', '포키스'];

  function link(text, href) {
    const anchor = document.createElement('a');
    anchor.textContent = text;
    anchor.href = href;
    return anchor;
  }

  function setOptional(field, text) {
    const node = find(field);
    node.textContent = text;
    node.hidden = !text;
  }

  function sectionUrl(section) {
    const [volume, chapter, paragraph] = section.split('.');
    return `${root.dataset.post}#book-${volume}-chapter-${chapter}-section-${paragraph}`;
  }

  function renderPlace(place) {
    document.title = `${place.label} · 파우사니아스 지명 지도`;
    find('title').textContent = place.label;
    find('book').textContent = `제${book}권 ${volumes[Number(book) - 1]}`;
    const uncertainty = ['표기 후보', '대조 필요'].includes(place.match) ? place.match : '';
    find('status').textContent = [place.status, uncertainty].filter(Boolean).join(' · ');
    const locations = [...new Set([place.official, place.modern])].filter((text) => text && text !== place.label);
    setOptional('location', locations.join(' · '));
    setOptional('description', place.note || '');
    const [excerptSection, excerptText] = place.excerpt ?? [];
    if (excerptSection && excerptText) {
      const excerptLink = find('excerpt-link');
      excerptLink.href = sectionUrl(excerptSection);
      excerptLink.textContent = `본문 ${excerptSection}`;
      find('excerpt-text').textContent = excerptText;
      find('excerpt').hidden = false;
    }
    find('back').href = `${root.dataset.post}#pausanias-place-note-${book}-${pin}`;

    const sectionLinks = find('sections');
    place.sections.forEach((section, index) => {
      if (index > 0) sectionLinks.append(' · ');
      sectionLinks.append(link(section, sectionUrl(section)));
    });
    find('sections-title').textContent = `등장하는 절 (${place.sections.length})`;
    if (place.sections.length > 8) sectionLinks.parentElement.open = false;

    const sources = find('sources');
    const firstSection = place.sections[0];
    if (firstSection) {
      const params = new URLSearchParams({ b: firstSection });
      sources.append(link('원문 주석', `https://periegesis.abm.uu.se/en/map_periegesis.php?${params}`));
      sources.hidden = false;
    }
    for (const url of place.links) {
      if (!url.startsWith('https://')) continue;
      sources.append(sources.hidden ? '' : ' · ', link(new URL(url).hostname.replace(/^www\./, ''), url));
      sources.hidden = false;
    }

    const coordinates = `${place.lat},${place.lon}`;
    const params = new URLSearchParams({
      mid: root.dataset.mapId,
      ll: coordinates,
      z: place.status === '대표점' ? '11' : '15',
    });
    const map = find('frame');
    map.title = `${place.label} 위치 · 공개 구글 내 지도`;
    const search = new URLSearchParams({ api: '1', query: coordinates });
    find('open-map').href = `https://www.google.com/maps/search/?${search}`;
    find('view').hidden = false;
    map.src = `https://www.google.com/maps/d/embed?${params}`;
    find('loading').hidden = true;
  }

  async function openPlace() {
    if (!/^(?:[1-9]|10)$/.test(book) || !/^[1-9]\d{0,2}$/.test(pin)) {
      find('loading').textContent = '본문이나 지명 각주에서 장소를 선택하면 지도와 설명을 볼 수 있습니다.';
      return;
    }
    try {
      const response = await fetch(`${root.dataset.places}book-${book}.json`);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const place = numberedPlaces(book, await response.json()).find((item) => item.number === Number(pin));
      if (!place) {
        find('loading').textContent = '이 주소에 해당하는 지명을 찾을 수 없습니다.';
        return;
      }
      renderPlace(place);
    } catch {
      find('loading').textContent = '지명 자료를 불러오지 못했습니다. 잠시 후 다시 열어 주세요.';
    }
  }

  openPlace();
})();
