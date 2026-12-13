"""로그인하지 않은 공개 내 지도에서 핀 데이터와 실제 아이콘을 각각 대조한다."""
import argparse
import base64
import hashlib
import re
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from pausanias_eridanos import ROOT
from pausanias_mymaps import BLOG, ICONS, read_layers

MAP_PAGE = ROOT / "_pages/pausanias-place-map.html"
MAP_ID = re.search(r'data-map-id="([^"]+)"', MAP_PAGE.read_text(encoding="utf-8"))[1]
MAPS = "https://www.google.com/maps/d/"


def check_data(kml, layers):
    """공개 KML은 메타데이터 검증에만 사용한다."""
    folders = ET.fromstring(kml).findall(".//{*}Folder")
    if [f.findtext("{*}name") for f in folders] != list(layers):
        raise ValueError("공개 KML의 권 이름 또는 순서 불일치")
    total = 0
    for folder, (volume, pins) in zip(folders, layers.items()):
        markers = folder.findall("{*}Placemark")
        if [m.findtext("{*}name") for m in markers] != list(pins):
            raise ValueError(f"{volume} 핀 이름, 개수 또는 순서 불일치")
        for marker, (name, p) in zip(markers, pins.items()):
            lon, lat, *_ = marker.findtext("{*}Point/{*}coordinates").split(",")
            if not (abs(float(lat) - float(p["lat"])) < 1e-6 and abs(float(lon) - float(p["lon"])) < 1e-6):
                raise ValueError(f"{volume} {name} 좌표 불일치")
            fields = {e.get("name"): e.findtext("{*}value") for e in marker.findall(".//{*}Data")}
            desc = fields.get("설명", "")
            status = re.search(r"^좌표 성격 +(.+)$", desc, re.M)
            if not status or status[1] != p["status"] or p.get("note", "") not in desc:
                raise ValueError(f"{volume} {name} 위치 확실성 또는 주석 불일치")
            text = "\n".join(fields.values())
            if not set(p["links"]).issubset(text.splitlines()):
                raise ValueError(f"{volume} {name} 출처 누락")
            refs = re.findall(re.escape(BLOG) + r"#book-(\d+)-chapter-(\d+)-section-(\d+)", text)
            if Counter(".".join(r) for r in refs) != Counter(p["sections"]):
                raise ValueError(f"{volume} {name} 본문 연결 불일치")
            total += len(refs)
    return total


def check_icons(rendered, layers):
    """같은 권 안에서 색이 뒤바뀌면 총계가 같아도 실패해야 한다."""
    if [title for title, _ in rendered] != list(layers):
        raise ValueError("공개 뷰어의 권 이름 또는 순서 불일치")
    totals = Counter()
    errors = []
    for volume, markers in rendered:
        pins = layers[volume]
        if len(markers) != len(pins):
            raise ValueError(f"{volume} 핀 개수 불일치 ({len(markers)}/{len(pins)})")
        for (actual, digest), (name, p) in zip(markers, pins.items()):
            if not actual or " ".join(actual.split()) != " ".join(name.split()):
                raise ValueError(f"{volume} 핀 이름 또는 순서 불일치 ({actual}, {name})")
            status = p["status"]
            if digest != ICONS[status][1]:
                errors.append(f"{volume} {name} → {status} ({ICONS[status][0]})")
            totals[status] += 1
    if errors:
        raise ValueError(f"공개 핀 색상 불일치 {len(errors)}건\n" + "\n".join(errors[:12]))
    return totals


def viewer_icons(page):
    page.wait_for_function("""() => [...document.querySelectorAll('[role=checkbox]')]
        .some(e => e.parentElement.querySelector('div[index] img'))""")
    # data URI는 같은 아이콘이 수천 번 반복되므로 서로 다른 PNG만 전송한다.
    rows, sources = page.evaluate(r"""() => {
        const images = new Map();
        const layers = [...document.querySelectorAll('[role=checkbox]')]
            .map(e => e.parentElement).filter(e => /^제\d+권 /.test(e.innerText));
        const rows = layers.map(layer => [layer.innerText.split('\n')[0],
            [...layer.querySelectorAll('div[index]')].map(row => {
                const src = row.querySelector('img')?.src || '';
                if (!images.has(src)) images.set(src, images.size);
                return [row.querySelector('[data-tooltip]')?.dataset.tooltip, images.get(src)];
            })]);
        return [rows, [...images.keys()]];
    }""")
    digests = [hashlib.sha256(base64.b64decode(src.split(",", 1)[1], validate=True)).hexdigest()
               if src.startswith("data:image/png;base64,") else None for src in sources]
    return [(title, [(name, digests[i]) for name, i in pins]) for title, pins in rows]


def verify(screenshot=None, backup=None):
    from playwright.sync_api import sync_playwright

    layers = read_layers()
    query = f"mid={MAP_ID}&hl=ko&v={time.time_ns()}"
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(locale="ko-KR", viewport={"width": 1350, "height": 880})
        response = page.request.get(MAPS + "kml?forcekml=1&" + query)
        if not response.ok:
            raise RuntimeError(f"KML 다운로드 실패 (HTTP {response.status})")
        data = response.body()
        if backup:
            with backup.open("xb") as f:
                f.write(data)
        sections = check_data(data, layers)
        page.goto(MAPS + "viewer?ll=37.9784%2C23.7182&z=11&" + query, wait_until="domcontentloaded")
        icons = viewer_icons(page)
        if screenshot:
            page.locator(".gm-style").first.wait_for(state="visible")
            page.screenshot(path=str(screenshot))
        totals = check_icons(icons, layers)
        browser.close()
    print(f"공개 핀 {sum(totals.values())}개, 본문 링크 {sections}개 대조 완료", dict(totals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshot", type=Path, help="아테네 일대 공개 뷰어 화면 저장")
    parser.add_argument("--backup", type=Path, help="공개 KML 원본 저장 (기존 파일 덮어쓰기 금지)")
    args = parser.parse_args()
    verify(args.screenshot, args.backup)
