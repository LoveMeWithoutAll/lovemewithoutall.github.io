"""CSV·권별 JSON을 내보낸 뒤 python3 _scripts/pausanias_places.py 실행.

--map-dir 경로를 지정하면 교정 결과로 내 지도 파일도 생성한다.
공개 지도 갱신과 색상 검증은 _scripts/pausanias-mymaps.md 참조.

교정표의 키는 지명 사전의 자료 ID다. omit/add는 절과 지명의 관계를,
noInline/inline은 본문에 붙일 링크를 교정한다. 동명어의 각 출현 위치는
번역문에서 data-place로 지정한다. 기존 핀을 삭제해도 뒤의 번호는 유지한다.
"""
import argparse
import csv
import io
import json
import re
from pathlib import Path

from pausanias_eridanos import DOCS, POST, ROOT, update as update_eridanos
from pausanias_mymaps import BLOG, PERIEGESIS, VOLUMES, export_maps, layer
from pausanias_search import AliasRules, SEARCH_FIELD

EDITS = Path(__file__).with_name("pausanias-place-edits.json")
WORK = "https://topostext.org/work/213#"


def order(s):
    return tuple(map(int, s.split(".")))


def revise(sections, edit):
    return sorted((set(sections) - set(edit.get("omit", []))) | set(edit.get("add", [])), key=order)


def unique(items):
    return list(dict.fromkeys(items))


def fields(row, edit):
    first = row["등장 절"].split(", ")[0]
    b, c, n = first.split(".")
    row["한국어 본문"] = f"{BLOG}#book-{b}-chapter-{c}-section-{n}"
    row["절 주석"] = PERIEGESIS + first
    for key, field in (("label", "지도 표기"), ("status", "지도 상태"),
                       ("modern", "현대 위치·현지명"), ("note", "본문 맥락·좌표 근거")):
        if key in edit:
            row[field] = edit[key]
    if "label" in edit:
        row["한국어 표기"] = row["지도 표기"]
    if edit.get("inline") or edit.get("create"):
        row["표기 근거"] = "표기 대조"
    if row["지도 상태"] == "위치 미상":
        row["위도"] = row["경도"] = ""
    urls = row["좌표·식별 출처"].split()
    urls = [WORK + first if u.startswith(WORK) and u[len(WORK):] in edit.get("omit", []) else u for u in urls]
    row["좌표·식별 출처"] = " ".join(unique(urls + edit.get("sources", [])))


def update_csv(rows, edits):
    changed = {}
    for key, edit in edits.items():
        if key not in rows:
            if "create" not in edit:
                # A previous pass may have removed the last reference.
                if edit.get("omit") and not edit.get("add"):
                    continue
                raise ValueError(f"자료 ID 누락: {key}")
            new = edit["create"]
            src = ("https://pleiades.stoa.org/places/" + key[3:] if key.startswith("pl:")
                   else WORK + edit["add"][0])
            rows[key] = {"자료 ID": key, "지명 사전 이름": new["official"],
                         "현대 위치·현지명": new["modern"], "장소 유형": new["kind"],
                         "위도": new["lat"], "경도": new["lon"], "좌표·식별 출처": src,
                         "등장 절": "", "한국어 대조 절": ""}
        row = rows[key]
        sections = revise(row["등장 절"].split(", ") if row["등장 절"] else [], edit)
        if not sections:
            del rows[key]
            continue
        row["등장 절"] = ", ".join(sections)
        matched = set(row["한국어 대조 절"].split(", ")) | set(edit.get("inline", []))
        if "create" in edit:
            matched.update(sections)
        row["한국어 대조 절"] = ", ".join(s for s in sections if s in matched)
        fields(row, edit)
        changed[key] = row
    return changed


def passages():
    body = POST.read_text(encoding="utf-8").split("## 판본과 번역 주")[0]
    parts = re.split(r"(?m)^\*\*\[([\d.]+)\]\*\*\{:[^}]+\}", body)
    return dict(zip(parts[1::2], parts[2::2]))


def plain(text):
    text = re.split(r"(?m)^##|^<div|^<a id=", text)[0]
    text = re.sub(r"\[[^\]]+\]\(https?://[^)]+\)", "", text)
    text = re.sub(r"\[([^]]+)\]\(#[^)]+\)(?:\{:[^}]+\})?", r"\1", text)
    return " ".join(text.replace("> ", "").split())


def excerpt(section, name, text):
    text = plain(text)
    start = max(0, text.find(name) - 42)
    return [section, ("…" if start else "") + text[start:start+120] + ("…" if len(text) > start+120 else "")]


def refresh_excerpt(place, text):
    """번역문을 고쳐 맞지 않게 된 발췌문만 다시 뽑는다."""
    if not place.get("excerpt"):
        return
    section, quote = place["excerpt"]
    body = plain(text[section])
    if quote.strip("…") in body:
        return
    names = [place["label"].split("(")[0], place.get("inlineName"), *place.get("forms", [])]
    name = next((n for n in names if n and n in body), "")
    place["excerpt"] = excerpt(section, name, text[section])


def apply(place, row, edit, sections, text):
    old = place.get("label")
    place.update(ko=row["한국어 표기"], label=row["지도 표기"], official=row["지명 사전 이름"],
                 modern=row["현대 위치·현지명"], status=row["지도 상태"], match=row["표기 근거"],
                 sections=sections, links=row["좌표·식별 출처"].split())
    if "lat" not in place or not row["위도"]:
        place.update(lat=row["위도"], lon=row["경도"])
    if "note" in edit or "note" not in place:
        place["note"] = row["본문 맥락·좌표 근거"]
    if sections == ["4.27.9"] and row["자료 ID"] == "tt:377223POrc":
        place.update(status="추정", note="4.27.9의 삭제 독법에 이름이 나온다. 해당 오르코메노스의 위치는 확정하기 어렵다.")
    if "inlineName" in edit:
        place["inlineName"] = edit["inlineName"]
    aliases = place.get("forms", []) + edit.get("forms", [])
    if old and old != place["label"]:
        aliases.append(old)
    place["forms"] = [f for f in unique(aliases) if f not in edit.get("excludeForms", [])]
    inline = (set(place.get("inlineSections", [])) | set(edit.get("inline", []))) - set(edit.get("noInline", []))
    if place["lat"] != "" and (inline or "inlineSections" in place):
        place["inlineSections"] = [s for s in sections if s in inline]
    if place["lat"] == "":
        place.pop("inlineSections", None)
    quote = place.get("excerpt")
    if (quote and quote[0] not in sections) or not old or sections[0] in edit.get("add", []):
        place["excerpt"] = excerpt(sections[0], place["label"].split("(")[0], text[sections[0]])


def update(map_dir=None):
    update_eridanos()
    path = DOCS / "pausanias-places.csv"
    edits = json.loads(EDITS.read_text(encoding="utf-8"))
    text = passages()
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = {r["자료 ID"]: r for r in csv.DictReader(f)}
    # JSON identifies a source by its first gazetteer URL, not its translated label.
    sources = {r["좌표·식별 출처"].split()[0]: key for key, r in rows.items() if key in edits}
    changed = update_csv(rows, edits)
    for key, row in changed.items():
        sources[row["좌표·식별 출처"].split()[0]] = key
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=next(iter(rows.values())).keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows.values())
    outputs = {path: "\ufeff" + buf.getvalue()}

    layers = {}
    alias_rules = AliasRules()
    for book, volume in enumerate(VOLUMES, 1):
        file = DOCS / f"pausanias-places/book-{book}.json"
        original = json.loads(file.read_text(encoding="utf-8"))
        needed = {key: [s for s in row["등장 절"].split(", ") if s.startswith(f"{book}.")]
                  for key, row in changed.items()}
        result = []
        number = previous = 0
        for place in original:
            if place["lat"] != "":
                number = place.pop("pin", number + 1)
                if book == 5 and number == 90:
                    number += 1
            key = sources.get(place["links"][0]) if place["links"] else None
            if key:
                sections = needed.pop(key, [])
                if not sections:
                    continue
                apply(place, changed[key], edits[key], sections, text)
            if place["lat"] != "":
                if number != previous + 1 and not (book == 5 and previous == 89 and number == 91):
                    place["pin"] = number
                previous = number
            result.append(place)
        for key, sections in needed.items():
            if not sections:
                continue
            if not (edits[key].get("create") or set(sections) <= set(edits[key].get("add", []))):
                raise ValueError(f"제{book}권 자료 누락: {key}")
            place = {}
            apply(place, changed[key], edits[key], sections, text)
            if place["lat"] != "":
                number += 1
                if number != previous + 1:
                    place["pin"] = number
                previous = number
            result.append(place)
        for place in result:
            if not place["sections"] or not set(place["sections"]) <= text.keys():
                raise ValueError(place["label"])
            refresh_excerpt(place, text)
            # Rebuild derived aliases after all geographical edits, even for unchanged rows.
            # The previous pass may have appended pin after searchAliases.
            # Keep the derived key last for byte-for-byte deterministic output.
            place.pop(SEARCH_FIELD, None)
            place[SEARCH_FIELD] = alias_rules.derive(place)
        layers[f"제{book}권 {volume}"] = layer(book, result)
        outputs[file] = json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n"
    alias_rules.validate_overrides()
    if map_dir:
        export_maps(map_dir, layers)
    for file, data in outputs.items():
        if file.read_bytes() != data.encode():
            file.write_text(data, encoding="utf-8")
            print(file.relative_to(ROOT))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--map-dir", type=Path, help="권별 KML·설명 병합 CSV와 전권 KMZ 출력 경로")
    update(parser.parse_args().map_dir)
