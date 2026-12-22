"""에리다노스강 전용 교정. 전체 지명 교정은 python3 _scripts/pausanias_places.py 로 실행한다.

기존 CSV와 권별 JSON의 다른 항목과 순서를 유지한다. 본문에서 직접 지정한
동명 하천의 연결을 사용하므로 자동 표기 대조와 발췌 생성 뒤에 적용한다.
"""
import csv
import io
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "assets/documents"
POST = ROOT / "_posts/2026-11-29-pausanias-description-of-greece.md"
MENTION = re.compile(r'\[([^]]+)\]\(#eridanos\)\{: data-place="([^"]+)"\}')
RIVERS = {
    "tt:450120WEri": {
        "label": "에리다노스강(켈트 지방)",
        "modern": "이탈리아 포강(전통적 비정)",
        "status": "추정",
        "forms": ["Eridanos", "Eridanus", "Ἠριδανός", "Ἠριδανῷ", "Ἠριδανοῦ", "Po"],
        "sections": ["1.4.1", "1.19.5", "1.30.3", "5.12.7", "5.14.3", "8.25.13"],
        "note": "에리다노스강(Ἠριδανός)의 위치는 논쟁적이다. 지도에는 전통적인 비정에 따라 포강(Po, 라틴어 Padus)을 표시했다. 론강이나 북유럽의 미상 하천으로 보는 견해도 있다. 아테네의 동명 하천과 구별된다.",
        "sources": [
            "https://www.attalus.org/translate/pliny_hn37a.html#31",
            "https://doi.org/10.1093/acrefore/9780199381135.013.2486",
        ],
    },
    "tt:380237WEri": {
        "label": "에리다노스강(아테네)",
        "modern": "Eridanos",
        "status": "대표점",
        "forms": ["Eridanos", "Eridanus", "Ἠριδανός"],
        "sections": ["1.19.5"],
        "note": "아테네에서 일리소스강으로 흘러드는 에리다노스강(Ἠριδανός)이다. 1.19.5에서는 켈트 지방의 강과 이름이 같다고 한다.",
        "sources": [],
    },
}


def excerpts():
    result = {river["label"]: {} for river in RIVERS.values()}
    for line in POST.read_text(encoding="utf-8").splitlines():
        if match := re.match(r"^\*\*\[([\d.]+)\]", line):
            section = match[1]
        for name, label in MENTION.findall(line):
            text = MENTION.sub(r"\1", line)
            sentences = re.split(r"(?<=\.) ", text)
            start = next(i for i, s in enumerate(sentences) if name in s)
            # 1.19.5는 두 강을 비교한 다음 문장까지 싣는다.
            end = start + (2 if section == "1.19.5" else 1)
            result[label][section] = " ".join(sentences[start:end])
    for river in RIVERS.values():
        if list(result[river["label"]]) != river["sections"]:
            raise ValueError(f"본문의 지명 연결 확인 필요: {river['label']}")
    return result


def update():
    quotes = excerpts()
    path = DOCS / "pausanias-places.csv"
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    by_source = {}
    for row in rows:
        river = RIVERS.get(row["자료 ID"])
        if not river:
            continue
        # CSV의 자료 ID는 권별 JSON에 ToposText 링크로만 남아 있다.
        source = "https://topostext.org/place/" + row["자료 ID"].removeprefix("tt:")
        by_source[source] = river
        row["지도 표기"] = row["한국어 표기"] = river["label"]
        row["표기 근거"] = "표기 대조"
        row["현대 위치·현지명"] = river["modern"]
        row["지도 상태"] = river["status"]
        row["등장 절"] = row["한국어 대조 절"] = ", ".join(river["sections"])
        row["본문 맥락·좌표 근거"] = river["note"]
        sources = row["좌표·식별 출처"].split() + river["sources"]
        row["좌표·식별 출처"] = " ".join(dict.fromkeys(sources))

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    outputs = {path: "\ufeff" + buffer.getvalue()}
    for book in range(1, 11):
        path = DOCS / f"pausanias-places/book-{book}.json"
        places = []
        found = []
        removed = False
        for place in json.loads(path.read_text(encoding="utf-8")):
            river = next((by_source[url] for url in place["links"] if url in by_source), None)
            if river:
                sections = [s for s in river["sections"] if s.startswith(f"{book}.")]
                if not sections:
                    removed = True
                    continue
                label = river["label"]
                found.append(label)
                place.update(
                    ko=label, label=label, modern=river["modern"], status=river["status"],
                    match="표기 대조", forms=river["forms"], note=river["note"],
                    sections=sections, inlineSections=sections,
                    links=list(dict.fromkeys(place["links"] + river["sources"])),
                    excerpt=[sections[0], quotes[label][sections[0]]],
                )
            elif book == 1 and "https://topostext.org/place/380237WIli" in place["links"]:
                # 일리소스강의 기존 발췌도 두 강을 비교한 같은 문장이다.
                place["excerpt"] = ["1.19.5", quotes["에리다노스강(아테네)"]["1.19.5"]]
            places.append(place)
        expected = [label for label in quotes if any(s.startswith(f"{book}.") for s in quotes[label])]
        if sorted(found) != sorted(expected):
            raise ValueError(f"제{book}권 지명 자료 확인 필요: {found}")
        if found or removed:
            outputs[path] = json.dumps(places, ensure_ascii=False, separators=(",", ":")) + "\n"

    for path, text in outputs.items():
        if path.read_bytes() != text.encode("utf-8"):
            path.write_text(text, encoding="utf-8")
            print(path.relative_to(ROOT))


if __name__ == "__main__":
    update()
