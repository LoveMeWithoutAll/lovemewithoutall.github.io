// pausanias_map_repair.py가 --apply를 지정했을 때만 열린 편집 탭에서 실행한다.
function setPinColors(batch, codes, palette) {
  const progress = document.documentElement.dataset;
  if (progress.pausaniasColors === 'running') return 'busy';
  const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
  const saved = () => ![...document.querySelectorAll('[aria-label*="저장"]')].some(el =>
    el.offsetWidth && /저장 중|저장할 수 없음/.test(el.getAttribute('aria-label')));
  const icon = row => row?.querySelector('[iconcode]')?.getAttribute('iconcode');
  function press(el) {
    if (!el?.offsetWidth) throw new Error('아이콘 메뉴를 열 수 없습니다.');
    for (const type of ['mouseover', 'mousedown', 'mouseup']) {
      el.dispatchEvent(new MouseEvent(type, {bubbles: true, cancelable: true, view: window}));
    }
  }
  async function apply() {
    if (!saved()) throw new Error('저장 중인 변경 사항을 확인하세요.');
    for (const [id, title, previous, status] of batch) {
      const current = () => document.querySelector('[fl_id="' + id + '"]');
      const row = current();
      if (!row || (row.innerText || row.textContent) !== title || icon(row) !== codes[previous]) {
        throw new Error(title + ' 핀이 바뀌었습니다.');
      }
      row.scrollIntoView({block: 'center'});
      row.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
      // 다른 핀의 메뉴에 적용되지 않도록 대상 행의 스타일 선택 상태를 확인한다.
      press(row.querySelector('.un1lmc-pbTTYe-ibnC6b-DyVDA'));
      if (!row.firstElementChild.classList.contains('eCT9zd-QQhtn')) {
        throw new Error(title + ' 스타일 메뉴를 확인하세요.');
      }
      const button = [...document.querySelectorAll('#stylepopup-othericons [iconcode]')]
        .find(el => el.getAttribute('iconcode') === palette[status]);
      if (!button) throw new Error(status + ' 맞춤 아이콘이 목록에 없습니다.');
      press(button);
      for (let i = 0; i < 40 && icon(current()) !== palette[status]; i++) await pause(50);
      if (icon(current()) !== palette[status]) throw new Error(title + ' 색상 적용 실패');
      await pause(60);
    }
    await pause(1000);
    for (let i = 0; i < 60 && !saved(); i++) await pause(500);
    if (!saved()) throw new Error('저장 상태를 확인하세요.');
  }
  progress.pausaniasColors = 'running';
  apply().then(() => { progress.pausaniasColors = 'done'; })
    .catch(error => { progress.pausaniasColors = String(error); });
  return 'started';
}
