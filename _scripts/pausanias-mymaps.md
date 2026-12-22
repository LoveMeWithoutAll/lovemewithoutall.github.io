# 『그리스 여행기』 지명과 Google 내 지도 갱신

공개 지도는 [기존 전 10권 지도](https://www.google.com/maps/d/viewer?mid=1GSIMw2XYH48kqcCd6bEPgmvS9Wn-IXc)를 계속 사용한다. 블로그 배포와 Google 내 지도 편집은 별도 작업이다.

## 핀 색상 기준

권별 JSON의 `status`로 핀을 정한다. 같은 지명도 권에 따라 판정이 다를 수 있다. 예를 들어 4.27.9의 아르카디아 오르코메노스는 ‘추정’이다. 판정과 맞춤 아이콘의 대응은 [pausanias_mymaps.py](pausanias_mymaps.py)의 `ICONS`에서 관리한다.

| 위치 확실성 | 맞춤 아이콘 | 확인 예시 |
|---|---|---|
| 자료 확인 | [파란색](https://maps.google.com/mapfiles/kml/paddle/blu-circle.png) | 제1권 수니온 곶 |
| 대표점 | [하늘색](https://maps.google.com/mapfiles/kml/paddle/ltblu-circle.png) | 제1권 아테네의 에리다노스강 |
| 추정 | [노란색](https://maps.google.com/mapfiles/kml/paddle/ylw-circle.png) | 제1·5·8권 켈트 지방의 에리다노스강 |

‘위치 미상’, ‘검토 필요’, ‘별도 점 없음’은 좌표 없이 지명 대조표에만 둔다. 알 수 없는 상태나 한쪽만 있는 좌표는 생성 단계에서 오류로 처리한다.

## 1. 수정 전 확인

저장소 루트에서 실행한다. 로컬 생성과 회귀 테스트에는 Python 3.10 이상과 Node.js를 쓴다. 공개 지도 확인에는 Playwright가 필요하다.

```sh
work=$(mktemp -d)
python3 -m venv "$work/venv"
source "$work/venv/bin/activate"
python -m pip install playwright==1.66.0
python -m playwright install --only-shell chromium
python _scripts/pausanias_map_check.py --backup "$work/before.kml" --screenshot "$work/before.png"
```

기존 버전의 권별 JSON으로 수정 전 파일도 만들어 두면 변경할 권과 열을 비교하기 쉽다.

```sh
python _scripts/pausanias_places.py --map-dir "$work/before"
```

## 2. 지명 교정과 생성

[지명 교정표](pausanias-place-edits.json)는 자료 ID를 키로 쓴다. 에리다노스강은 [전용 교정 코드](pausanias_eridanos.py)에서 먼저 처리한다. 교정 후 CSV와 권별 JSON의 차이를 검토한다.

```sh
python _scripts/pausanias_places.py --map-dir "$work/after"
python tests/pausanias-geography.py
python tests/pausanias-excerpts.py
python tests/pausanias-mymaps.py
node tests/pausanias-places.cjs
git diff --stat -- assets/documents/pausanias-places.csv assets/documents/pausanias-places
```

`--map-dir`을 생략하면 기존처럼 지명 자료만 교정한다. 지도 출력물은 저장소 밖에 보관한다.

번역문을 고쳤을 때도 이 스크립트를 다시 실행한다. 권별 JSON의 발췌문 가운데 지금 본문과 맞지 않는 것만 다시 뽑으며, 맞는 발췌문은 그대로 둔다. 실행하지 않고 커밋하면 `pausanias-excerpts.py`와 GitHub Actions의 재생성 비교에서 실패한다.

- `pausanias.kmz`는 권별 폴더와 개별 맞춤 아이콘 URL을 담은 전권 사본이다.
- `book-N.kml`은 해당 권에 가져올 핀과 좌표, 설명, 아이콘을 담는다.
- `merge-N.csv`는 설명의 줄바꿈 및 긴 본문 링크를 유지하는 병합용 파일이다. 이 CSV만으로 좌표나 색상을 갱신할 수 없다.

## 3. 기존 공개 지도 갱신

1. 설명만 바뀌었다면 해당 권의 **레이어 옵션 → 다시 가져오기 및 병합 → 일치하는 항목 병합**에서 `merge-N.csv`를 선택한다. 양쪽 키를 모두 `업로드 대조 제N권`으로 지정한다. 새 파일과 기존 레이어의 키가 일치하는지 확인한다.
   - 병합한 레이어는 맨 뒤로 간다. 권 순서를 되돌리려면 바뀐 권 가운데 가장 앞 권부터 제10권까지, 바뀌지 않은 권도 빠뜨리지 않고 차례로 병합한다. 제7권만 바뀌었다면 제7·8·9·10권을 병합한다. 핀 이름·좌표·아이콘과 레이어 안의 핀 순서는 바뀌지 않는다. 편집 화면은 새로 고쳐야 새 순서를 보여 준다.
   - CSV의 빈 칸은 지도에 있던 값을 지우고, CSV에 없는 열은 지도에 그대로 남는다. 설명이 짧아져 ‘한국어 본문 (계속 n)’ 열이 줄었다면 남은 옛 열 때문에 본문 링크가 중복될 수 있다. 그 열을 빈 칸으로 CSV에 더해 병합하면 지워진다.
2. 핀 이름 몇 개만 바뀌었다면 편집 화면에서 해당 핀의 **수정**을 열어 이름과 `업로드 대조 제N권` 값을 새 이름으로 함께 고친다. 레이어를 교체하지 않으므로 아이콘과 순서가 유지된다. 병합 키인 두 번째 값을 빠뜨리면 다음 병합에서 그 핀이 일치하지 않는다.
3. 좌표·핀 구성이 바뀌었거나 바꿀 이름이 많다면 해당 권의 `book-N.kml`을 적용한 뒤 같은 버전의 `merge-N.csv`로 설명을 병합한다. 병합할 때 주의할 점은 1번과 같다. 한 권씩 저장을 확인한다. 교체 후 레이어 순서가 바뀌면 제1권부터 제10권까지 다시 정렬한다.
4. **모든 항목 교체** 과정에서 Google이 맞춤 아이콘을 기본 파란 핀으로 바꾼 사례가 있다. 반대로 정상적인 맞춤 아이콘도 Google이 내보낸 KML에서는 모두 같은 빨간색으로 보일 수 있다. 색상은 공개 뷰어의 실제 PNG로 판정한다.

## 4. 색상 복구가 필요한 경우

먼저 공개 화면을 검사한다. Google의 저장과 공개 반영 사이에 지연이 있으면 잠시 뒤 다시 실행한다.

```sh
python _scripts/pausanias_map_check.py --screenshot "$work/after.png"
```

색상만 다르면 macOS Google Chrome에서 한국어 지도 편집 탭을 하나 열고 개별 스타일을 사용한다. 아래 도구는 Chrome의 Apple 이벤트를 통한 JavaScript 실행 권한이 있는 환경에서 동작한다. 기본 실행은 읽기 전용이다.

```sh
python _scripts/pausanias_map_repair.py
```

필요한 맞춤 아이콘이 하나도 남아 있지 않으면 해당 판정의 대표 핀 한 곳에서 **스타일 → 아이콘 더보기 → 맞춤 아이콘 → 이미지 URL**로 위 표의 해당 URL을 등록한다. 누락된 색상마다 한 번씩 진행한다. 이름이나 순서가 다르면 먼저 레이어와 자료를 대조한다.

```sh
python _scripts/pausanias_map_repair.py --apply
python _scripts/pausanias_map_check.py --screenshot "$work/verified.png"
```

`--apply`는 전 권의 핀 이름과 순서를 확인한 뒤 색상이 다른 핀만 기존 맞춤 아이콘으로 교체한다. 실행 중에는 편집 탭을 그대로 둔다. 중단된 경우 저장 상태를 확인하고 조회부터 다시 실행한다. Google이 편집 화면 구성이나 PNG 인코딩을 변경한 경우 실제 화면과 원래 아이콘을 비교한 뒤 선택자나 해시를 갱신한다.

## 5. 완료 기준

공개 검사에서 레이어 순서, 핀별 이름·좌표·위치 확실성·주석·출처·본문 링크와 실제 아이콘이 모두 일치해야 한다. 저장한 화면과 표의 세 예시도 눈으로 확인한다. 핀 수는 교정 결과에서 계산한다.

[GitHub Actions](../.github/workflows/pausanias-maps.yml)는 관련 파일 변경 시 재생성 결과와 회귀 테스트를 검사한다. 공개 지도까지 갱신한 뒤 **Pausanias map checks → Run workflow**를 실행하면 비로그인 공개 검사도 수행한다. 이 워크플로는 Google 지도에 쓰지 않는다.
