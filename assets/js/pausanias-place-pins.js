// 제5권 90번은 5.12.7에 잘못 연결됐던 아테네의 에리다노스강이다.
// 뒤따르는 지명의 기존 지도 URL과 지명 각주 번호를 유지한다.
export function numberedPlaces(book, places) {
  let number = 0;
  return places.filter((place) => place.lat !== '').map((place) => {
    // 절 연결이 사라진 핀의 번호는 새 장소에 재사용하지 않는다.
    number = place.pin ?? number + 1;
    if (Number(book) === 5 && number === 90) number += 1;
    return { ...place, number };
  });
}
