"""Derive search aliases without editing the geographical/annotation records."""
import argparse
import csv
import json
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = Path(__file__).with_name("pausanias-search-rules.json")
BOOKS = ROOT / "assets/documents/pausanias-places"
SEARCH_FIELD = "searchAliases"
# Keep in sync with normalize() in assets/js/pausanias-places.js.
APOSTROPHES = str.maketrans({"’": "'", "ʼ": "'", "‘": "'", "᾽": "'"})


def marked(value):
    value = unicodedata.normalize("NFD", value.strip().lower())
    # An acute accent can surface as a grave in connected speech.
    return " ".join(value.replace("ς", "σ").replace("\u0300", "\u0301").translate(APOSTROPHES).split())


def normalize(value):
    value = "".join(c for c in marked(value) if not unicodedata.category(c).startswith("M"))
    return unicodedata.normalize("NFC", value)


def source_key(place):
    return (place["links"][0] if place["links"] else "", place["official"])


def candidates(place):
    for field in ("label", "official", "modern", "forms"):
        values = place[field] if field == "forms" else [place[field]]
        for value in values:
            if normalize(value):
                yield field, value


class AliasRules:
    def __init__(self, file=RULES):
        rules = json.loads(Path(file).read_text(encoding="utf-8"))
        if rules["version"] != 1:
            raise ValueError("Unsupported search rules")
        self.excluded = {}
        for reason, values in rules["groups"].items():
            for value in values:
                self.excluded.setdefault(normalize(value), reason)
        self.overrides = {}
        self.used = set()
        self.seen_keys = set()
        for item in rules["overrides"]:
            key = item["source"], item["official"]
            if key in self.overrides:
                raise ValueError(f"Duplicate override: {key}")
            allow = {marked(x) for x in item.get("allow", [])}
            exclude = {marked(x) for x in item.get("exclude", [])}
            add = item.get("add", [])
            if allow & exclude or not {normalize(x) for x in allow} <= self.excluded.keys() or exclude & {marked(x) for x in add}:
                raise ValueError(f"Inconsistent override: {key}")
            self.overrides[key] = (allow, exclude, add, item["reason"])

    def derive(self, place, audit=None):
        key = source_key(place)
        allow, exclude, add, detail = self.overrides.get(key, (set(), set(), [], ""))
        self.seen_keys.add(key)
        aliases = {}
        for field, value in candidates(place):
            form = normalize(value)
            exact = marked(value)
            if exact in allow:
                reason = None
                self.used.add((key, exact))
                decision = "allow_homograph"
            elif exact in exclude:
                reason = "source_specific_indirect"
                self.used.add((key, exact))
                decision = "exclude"
            else:
                reason = self.excluded.get(form)
                decision = "exclude" if reason else "candidate"
            if reason is None:
                aliases.setdefault(marked(value), value)
            if audit is not None and decision != "candidate":
                audit.append({
                    "source": key[0], "official": key[1], "label": place["label"],
                    "field": field, "raw_form": value, "normalized": form,
                    "decision": decision, "reason": reason or "named_homograph",
                    "detail": detail if exact in allow or exact in exclude else "",
                    "sections": ", ".join(place["sections"]),
                })
        for value in add:
            form = normalize(value)
            aliases.setdefault(marked(value), value)
            if audit is not None:
                audit.append({
                    "source": key[0], "official": key[1], "label": place["label"],
                    "field": "searchAliases", "raw_form": value, "normalized": form,
                    "decision": "add_alias", "reason": "editorial_search_alias",
                    "detail": detail, "sections": ", ".join(place["sections"]),
                })
        return list(aliases.values())

    def validate_overrides(self):
        expected = {(key, form) for key, (allow, exclude, _, _) in self.overrides.items()
                    for form in allow | exclude}
        if absent := self.overrides.keys() - self.seen_keys:
            raise ValueError(f"Missing search override sources: {sorted(absent)}")
        if missing := expected - self.used:
            raise ValueError(f"Unapplied search overrides: {sorted(missing)}")


def regenerate(book_dir=BOOKS, rules_path=RULES, audit_path=None, check=False):
    rules = AliasRules(rules_path)
    audit = []
    outputs = []
    stats = Counter()
    for book in range(1, 11):
        path = book_dir / f"book-{book}.json"
        places = json.loads(path.read_text(encoding="utf-8"))
        for place in places:
            derived = rules.derive(place, audit)
            if check and place.get(SEARCH_FIELD) != derived:
                raise ValueError(f"Stale aliases: {book}: {place['label']}")
            place.pop(SEARCH_FIELD, None)
            place[SEARCH_FIELD] = derived
            stats["rows"] += 1
            stats["aliases"] += len(derived)
            stats["no_alias_rows"] += not derived
        outputs.append((path, json.dumps(places, ensure_ascii=False, separators=(",", ":")) + "\n"))
    rules.validate_overrides()
    if not check:
        for path, value in outputs:
            if path.read_bytes() != value.encode("utf-8"):
                path.write_text(value, encoding="utf-8")
    if audit_path:
        with Path(audit_path).open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(audit[0]) if audit else [
                "source", "official", "label", "field", "raw_form", "normalized",
                "decision", "reason", "detail", "sections"])
            writer.writeheader()
            writer.writerows(audit)
    return stats, Counter(row["decision"] for row in audit)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--book-dir", type=Path, default=BOOKS)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    print(*regenerate(args.book_dir, audit_path=args.audit, check=args.check))
