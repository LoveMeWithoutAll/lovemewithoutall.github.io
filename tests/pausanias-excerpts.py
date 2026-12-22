"""지명 발췌문이 지금 번역문과 맞는지, 본문을 고치면 다시 뽑히는지 검사한다."""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "_scripts"))

from pausanias_eridanos import DOCS, POST
from pausanias_places import excerpt, passages, plain, refresh_excerpt

FILLER = "아득한 옛날부터 사람들이 길을 따라 걸었다. " * 6


class Excerpts(unittest.TestCase):
    def place(self, quote, **fields):
        return {"label": "레프레오스", "forms": ["레프레우스"], "excerpt": ["5.5.3", quote], **fields}

    def test_corrected_text_is_quoted_again_around_the_name(self):
        text = {"5.5.3": FILLER + "레프레오스는 트리필리아의 도시다. " + FILLER}
        place = self.place("…레프레우스는 트리필리아의 마을이다. …")
        refresh_excerpt(place, text)
        section, quote = place["excerpt"]
        self.assertEqual(section, "5.5.3")
        self.assertIn("레프레오스는 트리필리아의 도시다.", quote)
        self.assertIn(quote.strip("…"), plain(text["5.5.3"]))

    def test_matching_excerpt_is_left_alone(self):
        # 이름이 앞에 또 나와도 사람이 고른 자리를 옮기지 않는다.
        text = {"5.5.3": "레프레오스라는 이름의 유래다. " + FILLER + "레프레오스에는 성소가 있다."}
        place = self.place("…레프레오스에는 성소가 있다.")
        refresh_excerpt(place, text)
        self.assertEqual(place["excerpt"], ["5.5.3", "…레프레오스에는 성소가 있다."])

    def test_alias_locates_a_passage_that_does_not_use_the_label(self):
        text = {"5.5.3": FILLER + "주민들은 레프레우스가 도시를 세웠다고 한다."}
        place = self.place("…옛 번역문…")
        refresh_excerpt(place, text)
        self.assertIn("레프레우스가 도시를 세웠다고 한다.", place["excerpt"][1])

    def test_passage_without_the_name_is_quoted_from_its_start(self):
        text = {"5.5.3": "이 도시에는 볼 만한 것이 없다. " + FILLER}
        place = self.place("…옛 번역문…")
        refresh_excerpt(place, text)
        self.assertTrue(place["excerpt"][1].startswith("이 도시에는 볼 만한 것이 없다."))

    def test_place_without_an_excerpt_stays_without_one(self):
        place = {"label": "레프레오스", "forms": []}
        refresh_excerpt(place, {"5.5.3": "레프레오스"})
        self.assertNotIn("excerpt", place)

    def test_running_the_script_follows_an_edit_to_the_translation(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / "_scripts", root / "_scripts", ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copytree(DOCS / "pausanias-places", root / "assets/documents/pausanias-places")
            shutil.copy(DOCS / "pausanias-places.csv", root / "assets/documents")
            data = root / "assets/documents/pausanias-places/book-5.json"
            post = POST.read_text(encoding="utf-8")
            place = next(p for p in json.loads(data.read_text(encoding="utf-8"))
                         if p.get("excerpt") and post.count(p["excerpt"][1].strip("…")) == 1)
            quote = place["excerpt"][1].strip("…")
            (root / "_posts").mkdir()
            (root / "_posts" / POST.name).write_text(
                post.replace(quote, quote[:60] + " 고친 말 " + quote[60:]), encoding="utf-8")
            subprocess.run([sys.executable, root / "_scripts/pausanias_places.py"], check=True, capture_output=True)
            after = next(p for p in json.loads(data.read_text(encoding="utf-8")) if p["links"] == place["links"])
            self.assertIn("고친 말", after["excerpt"][1])

    def test_published_excerpts_match_the_translation(self):
        text = {section: plain(body) for section, body in passages().items()}
        stale = []
        for book in range(1, 11):
            for place in json.loads((DOCS / f"pausanias-places/book-{book}.json").read_text(encoding="utf-8")):
                if place.get("excerpt"):
                    section, quote = place["excerpt"]
                    if quote.strip("…") not in text[section]:
                        stale.append(f"{section} {place['label']}")
        self.assertEqual(stale, [], f"본문과 어긋난 발췌문 {len(stale)}건: "
                         "python3 _scripts/pausanias_places.py 를 다시 실행하세요.")

    def test_excerpt_drops_place_link_markup(self):
        quote = excerpt("1.37.3", "케피소스강", '[케피소스강](#geo-kephisos){: data-place="케피소스강(아테네)"}을 건넌다.')
        self.assertEqual(quote, ["1.37.3", "케피소스강을 건넌다."])


if __name__ == "__main__":
    unittest.main()
