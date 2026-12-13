"""외부 접속 없이 전체 내 지도 내보내기와 색상 오류 검출을 검사한다."""
import base64
import csv
import hashlib
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "_scripts"))

from pausanias_map_check import check_data, check_icons
from pausanias_map_repair import plan, repair
from pausanias_mymaps import BLOG, ICONS, export_maps, layer, read_layers

EXPECTED = {"자료 확인": "blu", "대표점": "ltblu", "추정": "ylw"}


class PinColors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layers = read_layers()

    def test_export(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            export_maps(out, self.layers)
            with ZipFile(out / "pausanias.kmz") as archive:
                folders = ET.fromstring(archive.read("doc.kml")).findall(".//{*}Folder")
            self.assertEqual([f.findtext("{*}name") for f in folders], list(self.layers))
            for book, (volume, pins) in enumerate(self.layers.items(), 1):
                doc = ET.parse(out / f"book-{book}.kml").find("{*}Document")
                self.assertEqual(doc.findtext("{*}name"), volume)
                markers = doc.findall("{*}Placemark")
                self.assertEqual([m.findtext("{*}name") for m in markers], list(pins))
                self.assertEqual([ET.tostring(m) for m in markers],
                                 [ET.tostring(m) for m in folders[book - 1].findall("{*}Placemark")])
                with (out / f"merge-{book}.csv").open(encoding="utf-8", newline="") as f:
                    rows = list(csv.reader(f))
                key, *columns = rows[0]
                self.assertEqual(key, f"업로드 대조 제{book}권")
                self.assertEqual(len(rows) - 1, len(pins))
                for marker, (name, place), row in zip(markers, pins.items(), rows[1:]):
                    icon = EXPECTED[place["status"]]
                    self.assertEqual(marker.findtext("{*}Style/{*}IconStyle/{*}Icon/{*}href"),
                                     f"https://maps.google.com/mapfiles/kml/paddle/{icon}-circle.png", name)
                    coords = marker.findtext("{*}Point/{*}coordinates")
                    self.assertEqual(coords, f'{place["lon"]},{place["lat"]},0')
                    fields = {f.get("name"): f.findtext("{*}value") for f in marker.findall(".//{*}Data")}
                    self.assertEqual(fields[key], name)
                    fields["설명"] = marker.findtext("{*}description")
                    self.assertEqual(row, [name] + [fields.get(k, "") for k in columns])
                    self.assertLessEqual(max(map(len, row)), 3500)
                    self.assertIn("좌표 성격  " + place["status"], fields["설명"])
                    self.assertIn(place.get("note", ""), fields["설명"])
                    text = "\n".join(row[1:])
                    refs = re.findall(re.escape(BLOG) + r"#book-(\d+)-chapter-(\d+)-section-(\d+)", text)
                    self.assertEqual([".".join(r) for r in refs], place["sections"])
                    self.assertTrue(set(place["links"]).issubset(text.splitlines()))

    def test_status_change(self):
        place = dict(next(iter(self.layers["제1권 아티카"].values())))
        with TemporaryDirectory() as tmp:
            for status, color in EXPECTED.items():
                place["status"] = status
                export_maps(tmp, {"제1권 아티카": layer(1, [place])})
                icon = ET.parse(Path(tmp) / "book-1.kml").findtext(".//{*}Icon/{*}href")
                self.assertTrue(icon.endswith(f"/{color}-circle.png"))
        for status in ("검토 필요", "위치 미상", "별도 점 없음"):
            self.assertFalse(layer(1, [dict(place, status=status, lat="", lon="")]))
        for bad in ({"status": "확인중"}, {"lat": ""}, {"lat": "", "lon": ""}, {"status": "위치 미상"}):
            with self.assertRaises(ValueError):
                layer(1, [dict(place, **bad)])

    def test_per_pin_check(self):
        self.assertEqual(set(ICONS), set(EXPECTED))
        self.assertEqual(len({digest for _, digest in ICONS.values()}), 3)
        pins = {"핀 " + s: {"status": s} for s in EXPECTED}
        rows = [(name, ICONS[p["status"]][1]) for name, p in pins.items()]
        layers = {"제1권": pins}
        self.assertEqual(check_icons([("제1권", rows)], layers), Counter(EXPECTED.keys()))
        swapped = [(rows[0][0], rows[1][1]), (rows[1][0], rows[0][1]), rows[2]]
        for bad in (swapped, rows[:-1], rows[::-1], [(name, None) for name in pins],
                    [(name, rows[0][1]) for name in pins]):
            with self.assertRaises(ValueError):
                check_icons([("제1권", bad)], layers)

    def test_published_data(self):
        place = {"lat": 37.9, "lon": 23.7, "status": "대표점", "note": "주석",
                 "links": ["https://example.com"], "sections": ["1.2.3"]}
        expected = {"제1권": {"가": place}}
        xml = f"""<kml><Folder><name>제1권</name><Placemark>
            <name>가</name><Point><coordinates>23.7,37.9,0</coordinates></Point>
            <ExtendedData><Data name="설명"><value>좌표 성격  대표점
주석
https://example.com</value></Data>
            <Data name="한국어 본문 (계속 2)"><value>{BLOG}#book-1-chapter-2-section-3</value></Data>
            </ExtendedData></Placemark></Folder></kml>"""
        self.assertEqual(check_data(xml, expected), 1)
        for token in ("주석", "대표점", "https://example.com", "#book-1", "23.7"):
            with self.assertRaises(ValueError):
                check_data(xml.replace(token, ""), expected)

    def test_repair_only_changes_wrong_icons(self):
        codes = ["1899-0288D1", "iVBORw0KGgo="]
        digest = hashlib.sha256(base64.b64decode(codes[1])).hexdigest()
        layers = {"제1권": {"가": {"status": "추정"}, "나": {"status": "추정"}}}
        markers = [["가", "ID1", 1], ["나", "ID2", 0]]
        snapshot = [[("제1권", markers)], codes]
        with patch.dict(ICONS, {"추정": ("ylw", digest)}):
            changes, _, palette = plan(layers, snapshot)
            self.assertEqual(changes, [["ID2", "나", 0, "추정"]])
            self.assertEqual(palette["추정"], codes[1])
            with self.assertRaisesRegex(ValueError, "ylw-circle.png"):
                repair(changes, codes, {})
            markers[1][2] = 1
            self.assertFalse(plan(layers, snapshot)[0])
            markers.reverse()
            with self.assertRaises(ValueError):
                plan(layers, snapshot)


if __name__ == "__main__":
    unittest.main()
