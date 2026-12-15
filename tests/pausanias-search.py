"""Regression tests for the derived alias index; --baseline optionally compares all source fields."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "_scripts"))
from pausanias_search import AliasRules, BOOKS, SEARCH_FIELD, marked, normalize, regenerate


def without_index(p):
    return {key: value for key, value in p.items() if key != SEARCH_FIELD}


def main(baseline=None):
    stats, _ = regenerate(check=True)  # Every alias must be regenerated from current sources.
    # The search metadata must always be last (pin numbers may be reinserted).
    paths = [BOOKS / f"book-{n}.json" for n in range(1, 11)]
    assert all(list(p)[-1] == SEARCH_FIELD for path in paths
               for p in json.loads(path.read_text(encoding="utf-8")))
    assert stats["rows"] == 3470
    places = []
    for n in range(1, 11):
        path = BOOKS / f"book-{n}.json"
        items = json.loads(path.read_text(encoding="utf-8"))
        if baseline:
            original = json.loads((baseline / path.name).read_text(encoding="utf-8"))
            assert [without_index(p) for p in items] == [without_index(p) for p in original], path
        places += items
    assert all(isinstance(p[SEARCH_FIELD], list) for p in places)
    assert all(len({marked(v) for v in p[SEARCH_FIELD]}) == len(p[SEARCH_FIELD]) for p in places)
    # NFD/NFC, final sigma, breathing/accents, apostrophe, Hangul composition.
    assert normalize("Νικοπόλεως") == normalize("ΝΙΚΟΠΟΛΕΩΣ")
    assert normalize("ἐνθάδʼ") == normalize("ΕΝΘΑΔ'")
    assert normalize("아테네") == "아테네"
    assert marked("Ἱέρᾳ") != marked("Ἱερὰ")
    assert marked("Ἀθήνας") != marked("Ἀθηνᾶς")

    def records(source):
        return [p for p in places if p["links"][0] == source]

    athens = records("https://topostext.org/place/380237PAth")
    assert len(athens) == 10
    for place in athens:
        assert {"σφίσιν", "σφισιν", "πόλεως"} <= set(place["forms"])
        assert {"Ἀθηναίοις", "Ἀθῆναι", "Ἀθηνῶν", "Ἀθήνας"} <= set(place[SEARCH_FIELD])
        assert not {"σφίσιν", "σφισιν", "πόλεως"} & set(place[SEARCH_FIELD])
    assert sum(len(p["sections"]) for p in athens) == 458
    binder = records("https://topostext.org/binder/JB2460")
    assert len(binder) == 1 and binder[0]["sections"] == ["1.37.2"]
    assert binder[0]["label"] == "ἐνθάδʼ" and binder[0]["forms"] == ["ἐνθάδʼ", "τάφῳ"]
    assert binder[0][SEARCH_FIELD] == []
    assert all("Ἀθηνᾶς" not in p[SEARCH_FIELD] for p in records("https://topostext.org/binder/JB0513"))
    assert all("Ἐλαίᾳ" in p[SEARCH_FIELD] for p in records("https://topostext.org/place/389271UEla"))
    # An exception scoped to an identified geographical record must not make the
    # common noun search-eligible on another record.
    fake = {
        "label": "Other", "official": "Other", "modern": "",
        "links": ["https://example.com/other"], "forms": ["ἱερὰ", "Ἐλαίᾳ", "ἀκροπόλεως"],
        "sections": ["1.1.1"]
    }
    assert AliasRules().derive(fake) == ["Other"]
    print("PASS: regenerated aliases, scoped exceptions, source annotations", stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, help="Original book JSON directory")
    main(parser.parse_args().baseline)
