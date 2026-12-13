"""교정된 권별 JSON에서 Google 내 지도용 핀과 설명을 만든다."""
import csv
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from pausanias_eridanos import DOCS, POST

BLOG = "https://lovemewithoutall.github.io/history/pausanias-description-of-greece/"
PERIEGESIS = "https://periegesis.abm.uu.se/en/map_periegesis.php?b="
VOLUMES = ("아티카", "코린티아", "라코니아", "메세니아", "엘리스 I", "엘리스 II",
           "아카이아", "아르카디아", "보이오티아", "포키스")
# 원래 사용한 맞춤 아이콘과 실제 공개 뷰어에서 확인한 PNG의 SHA-256.
# Google이 내보낸 KML은 맞춤 아이콘을 모두 같은 빨간 styleUrl로 표시한다.
ICONS = {
    "자료 확인": ("blu", "dfed29857f3519dc39689d9162355a4d5094f8fcf30dcd52365ae86a4b2c574d"),
    "대표점": ("ltblu", "b8a5d1efa3ab2bb2ba6fbdcf5f407729af5f2e15a3de43c829dc8cf6cdadad67"),
    "추정": ("ylw", "a5c81ff933459afccb4a94bfad188fe17ef4b527e6672f50dd02ce2fdce522c3"),
}
UNMAPPED = {"별도 점 없음", "위치 미상", "검토 필요"}


def icon_url(status):
    return f"https://maps.google.com/mapfiles/kml/paddle/{ICONS[status][0]}-circle.png"


def mapped(place):
    status, lat, lon = place["status"], place["lat"], place["lon"]
    if status in UNMAPPED and lat == lon == "":
        return False
    if (status not in ICONS or lat == "" or lon == "" or
            not (-90 <= float(lat) <= 90 and -180 <= float(lon) <= 180)):
        raise ValueError(f'{place["label"]} 지도 상태·좌표 확인 필요 ({status}, {lat}, {lon})')
    return True


# 과거에는 동명이었던 지명도 이미 공개한 레이어의 병합 키를 유지한다.
QUALIFIED = {
    4: {"382219RAch"}, 5: {"380233PMeg"}, 6: {"380233PMeg"},
    7: {"380233PMeg", "379230HKen", "373224UIas", "381224PHyp"}, 10: {"388224RTra"},
}


def layer(book, places):
    pins = [p for p in places if mapped(p)]
    counts = Counter(p["label"] for p in pins)
    result = {}
    for p in pins:
        title = p["label"]
        source = p["links"][0].rsplit("/", 1)[-1]
        if (counts[title] > 1 and source != "377223LMai") or source in QUALIFIED.get(book, ()):
            qualifier = p["official"] if p["official"] != title else p["modern"]
            title += " · " + (qualifier or source)
        if p["status"] == "추정":
            if source == "450120WEri":
                title += " · 포강(전통적 비정, 논쟁적)"
            elif "후보" not in title or "후보지" in title:
                title += " (추정)"
        if title in result:
            title += f" ({source})"
        if title in result:
            raise ValueError(f"제{book}권 병합 키 중복 {title}")
        result[title] = p
    return result


def read_layers():
    layers = {}
    for book, volume in enumerate(VOLUMES, 1):
        path = DOCS / f"pausanias-places/book-{book}.json"
        layers[f"제{book}권 {volume}"] = layer(book, json.loads(path.read_text(encoding="utf-8")))
    return layers


def annotations():
    post = POST.read_text(encoding="utf-8")
    notes = {name: target for target, name in re.findall(
        r'\]\(#(geo-[\w-]+|eridanos)\)\{: data-place="([^"]+)"', post)}
    # 메세니아는 지역명, 창건자 주석은 인명이다.
    notes = {k: v for k, v in notes.items() if k != "메세니아" and v != "geo-founders"}
    notes.update({"파니오니온(동쪽 후보지)": "geo-panionion", "파니오니온(오토마티크 테페)": "geo-panionion",
                  "오이칼리아(메세니아)": "geo-oichalia"})
    return notes


def description(p, notes):
    sections = p["sections"]
    summary = ", ".join(sections[:24])
    if len(sections) > 24:
        summary += f" 외 {len(sections) - 24}절"
    lines = ["등장 절  " + summary, "좌표 성격  " + p["status"]]
    if p["official"] and p["official"] != p["label"]:
        lines.append("고대 지명 자료  " + p["official"])
    if p["modern"]:
        lines.append("현지명·위치  " + p["modern"])
    if p["match"] in ("표기 후보", "대조 필요", "한국어 설명"):
        lines.append("한국어 표기  " + p["match"])
    if p.get("note"):
        lines.extend(["", p["note"]])
    elif p.get("excerpt"):
        section, quote = p["excerpt"]
        lines.extend(["", f"{section} 본문  {quote}"])
    if p["label"] in notes:
        lines.append("지명 주석  " + BLOG + "#" + notes[p["label"]])
    # 긴 링크 목록은 기존 지도와 같은 '한국어 본문 (계속 n)' 열로 나눈다.
    footer = "\n\n원문 주석  " + PERIEGESIS + sections[0] + "\n좌표·식별 출처\n" + "\n".join(p["links"])
    fields = ["\n".join(lines) + "\n\n한국어 본문"]
    for section in sections:
        b, c, v = section.split(".")
        link = f"{section}  {BLOG}#book-{b}-chapter-{c}-section-{v}"
        if len(fields[-1]) + len(link) + 1 + (len(footer) if len(fields) == 1 else 0) > 3500:
            fields.append(link)
        else:
            fields[-1] += "\n" + link
    fields[0] += footer
    if max(map(len, fields)) > 3500:
        raise ValueError(f'{p["label"]} 지도 설명 길이 확인 필요')
    return fields


def document(name):
    root = ET.Element("kml", xmlns="http://www.opengis.net/kml/2.2")
    doc = ET.SubElement(root, "Document")
    ET.SubElement(doc, "name").text = name
    return root, doc


def export_maps(directory, layers):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    notes = annotations()
    atlas, doc = document("파우사니아스 『그리스 여행기』 · 전 10권 지명 지도")
    for book, (volume, pins) in enumerate(layers.items(), 1):
        root, group = document(volume)
        key = f"업로드 대조 제{book}권"
        parts = {name: description(p, notes) for name, p in pins.items()}
        width = max(map(len, parts.values()), default=1)
        columns = ["설명"] + [f"한국어 본문 (계속 {i})" for i in range(2, width + 1)]
        with (directory / f"merge-{book}.csv").open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow([key, *columns])
            for name, p in pins.items():
                fields = parts[name]
                writer.writerow([name, *fields] + [""] * (width - len(fields)))
                pin = ET.SubElement(group, "Placemark")
                ET.SubElement(pin, "name").text = name
                ET.SubElement(pin, "description").text = fields[0]
                style = ET.SubElement(ET.SubElement(pin, "Style"), "IconStyle")
                ET.SubElement(ET.SubElement(style, "Icon"), "href").text = icon_url(p["status"])
                extra = ET.SubElement(pin, "ExtendedData")
                for column, value in [(key, name), *zip(columns[1:], fields[1:])]:
                    ET.SubElement(ET.SubElement(extra, "Data", name=column), "value").text = value
                ET.SubElement(ET.SubElement(pin, "Point"), "coordinates").text = f'{p["lon"]},{p["lat"]},0'
        ET.ElementTree(root).write(directory / f"book-{book}.kml", encoding="utf-8", xml_declaration=True)
        ET.SubElement(doc, "Folder").extend(group)
    with ZipFile(directory / "pausanias.kmz", "w") as archive:
        archive.writestr(ZipInfo("doc.kml"), ET.tostring(atlas, encoding="utf-8", xml_declaration=True),
                         compress_type=ZIP_DEFLATED)
    print(directory, dict(Counter(p["status"] for pins in layers.values() for p in pins.values())))
