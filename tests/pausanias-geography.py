"""지명 교정 후 python3 tests/pausanias-geography.py 로 전 권을 대조한다."""
import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "assets/documents"
post = (ROOT / "_posts/2026-11-29-pausanias-description-of-greece.md").read_text(encoding="utf-8")
parts = re.split(r"(?m)^\*\*\[([\d.]+)\]\*\*\{:[^}]+\}", post.split("## 판본과 번역 주")[0])
body = dict(zip(parts[1::2], parts[2::2]))
assert len(body) == 3170
with (DOCS / "pausanias-places.csv").open(encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))
assert len({row["자료 ID"] for row in rows}) == len(rows)


def reference(name, lat, lon, section, status):
    assert section in body, section
    assert (lat == "") == (lon == "")
    if lat != "":
        assert -90 <= float(lat) <= 90 and -180 <= float(lon) <= 180
    return name, float(lat or 0), float(lon or 0), section, status if lat != "" else None


source = Counter()
for row in rows:
    sections = row["등장 절"].split(", ")
    assert len(sections) == len(set(sections))
    if row["한국어 대조 절"]:
        assert set(row["한국어 대조 절"].split(", ")) <= set(sections)
    for section in sections:
        # 제4권의 삭제 독법은 다른 권의 오르코메노스보다 비정이 불확실하다.
        status = "추정" if (row["자료 ID"], section) == ("tt:377223POrc", "4.27.9") else row["지도 상태"]
        source[reference(row["지명 사전 이름"], row["위도"], row["경도"], section, status)] += 1

published = Counter()
inline = Counter()
places = []
for book in range(1, 11):
    data = json.loads((DOCS / f"pausanias-places/book-{book}.json").read_text(encoding="utf-8"))
    places.extend(data)
    for place in data:
        sections = place["sections"]
        assert sections and len(sections) == len(set(sections))
        assert set(place.get("inlineSections", [])) <= set(sections)
        if place.get("excerpt"):
            assert place["excerpt"][0] in sections
        for s in sections:
            assert s.startswith(f"{book}.")
            published[reference(place["official"], place["lat"], place["lon"], s, place["status"])] += 1
        for s in place.get("inlineSections", []):
            assert place["lat"] != ""
            inline[s, place["label"]] += 1
assert source == published, (source - published, published - source)
for s, text in body.items():
    for label in re.findall(r'data-place="([^"]+)"', text):
        assert inline[s, label] == 1, (s, label)
    for target in re.findall(r'\]\(#(geo-[\w-]+)\)', text):
        assert post.count("{: #" + target + " }") == 1, target


def targets(section, name):
    return [p["label"] for p in places if section in p["sections"] and p["label"].startswith(name)]


assert targets("5.7.6", "이다산") == ["이다산(크레타)"]
assert targets("6.4.3", "메세네") == ["메세네(시켈리아)·잔클레"]
assert targets("7.2.3", "오르코메노스") == ["오르코메노스(보이오티아)"]
assert targets("1.38.5", "케피소스") == ["케피소스강(아테네)", "케피소스강(엘레우시스)"]
assert targets("9.24.2", "아테네") == ["아테네(보이오티아)"]
assert targets("9.24.2", "엘레우시스") == ["엘레우시스(보이오티아)"]
assert len(targets("8.38.10", "아켈로오스")) == 3
assert len(targets("4.2.3", "오이칼리아")) == 3
for s, name in [("1.19.5", "에리다노스강"), ("4.26.3", "메세네"), ("8.27.4", "테이소아"),
                ("9.36.6", "오르코메노스"), ("7.4.10", "파니오니온")]:
    assert len(set(targets(s, name))) == 2
for s, name in [("1.44.3", "리비아"), ("2.1.1", "마라톤"), ("2.1.1", "시키온"),
                ("2.5.2", "아이기나"), ("2.16.1", "아르고스"), ("9.37.1", "오르코메노스(보이오티아)"),
                ("10.17.3", "키레네")]:
    assert not inline[s, name]
for s, word in [("2.6.5", "시키온"), ("4.1.2", "메세네"), ("8.3.3", "오르코메노스"), ("8.4.5", "클레이토르")]:
    assert word in body[s].split(f"[{word}]")[0] and f"[{word}]" in body[s]
assert all(p["status"] == "추정" and p["note"] for p in places if p["label"].startswith("파니오니온"))
assert all(p["label"] != "사람" for p in places)
print(f"{len(rows)} places, {len(places)} book records, {sum(published.values())} references OK")
