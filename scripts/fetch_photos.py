"""Build the food-photo dataset from Wikimedia Commons.

No team photos exist, so this pulls openly licensed images per dish, records the source
page and licence for every file, and writes the folder-per-class layout the training
script expects.

    python scripts/fetch_photos.py --per-dish 12

Output
    data/food_photos/<dish_id>/*.jpg
    data/food_photos/manifest.csv   (dish_id, filename, source_page, licence, artist, width, height)

Reality check this script bakes in: Commons search returns a handful of genuinely
on-topic photos per dish and a long tail of junk (maps, posters, portraits of people
named after the dish). Filters here drop the obvious junk, but the counts stay small and
uneven - that is the dataset we have, and the evaluation says so.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://commons.wikimedia.org/w/api.php"
UA = "HealthyLifeAI/0.1 (graduation project; contact: student) python-urllib"

# Search terms per catalog dish. Several terms per dish because Commons titles are
# inconsistent (koshari / kushari / koshary).
QUERIES: dict[str, list[str]] = {
    "koshari": ["koshari", "kushari egyptian food", "koshary"],
    "ful_medames": ["ful medames", "foul medames", "fava beans egyptian breakfast"],
    "taameya": ["taameya", "falafel egyptian", "falafel plate"],
    "hawawshi": ["hawawshi", "egyptian meat pie bread"],
    "fattah": ["fattah egyptian food", "fattah rice meat"],
    "molokhia": ["molokhia", "molokheya egyptian"],
    "mahshi_kousa": ["mahshi kousa", "stuffed zucchini rice"],
    "bamia": ["bamia okra stew", "okra stew tomato"],
    "macarona_bechamel": ["macarona bechamel", "bechamel pasta bake"],
    "shakshuka": ["shakshuka", "shakshouka eggs tomato"],
    "kunafa": ["kunafa", "knafeh", "kunafeh"],
    "basbousa": ["basbousa", "basbousa semolina cake"],
    "umm_ali": ["umm ali egyptian dessert", "om ali dessert"],
    "mahalabia": ["mahalabia", "muhallebi", "rice pudding bowl"],
    "feteer": ["feteer meshaltet", "feteer egyptian pastry"],
    "baladi_bread": ["baladi bread", "egyptian flatbread", "aish baladi"],
    "waraq_enab": ["stuffed vine leaves", "dolma vine leaves"],
    "kebda": ["kebda egyptian", "fried beef liver dish", "liver sandwich"],
    "besara": ["besara", "bissara fava soup"],
    "lentil_soup": ["lentil soup bowl", "shorbat adas"],
    "white_rice": ["cooked white rice plate", "steamed rice bowl"],
    "grilled_chicken": ["grilled chicken breast", "grilled chicken plate"],
    "kofta": ["kofta kebab", "grilled minced meat skewers"],
    "grilled_fish": ["grilled fish plate", "grilled tilapia"],
    "shawarma": ["chicken shawarma", "shawarma sandwich"],
    "pizza": ["margherita pizza", "pizza on plate"],
    "burger": ["hamburger", "cheeseburger"],
    "fries": ["french fries", "french fries portion"],
    "green_salad": ["green salad bowl", "vegetable salad plate"],
    "yogurt": ["plain yogurt bowl", "yogurt cup"],
    "eggs": ["boiled eggs", "hard boiled eggs plate"],
    "white_cheese": ["white cheese feta", "feta cheese plate"],
    "fruit_salad": ["fruit salad bowl"],
    "banana": ["banana fruit", "bananas"],
    "dates": ["dates fruit", "medjool dates"],
    "nuts": ["mixed nuts", "nuts bowl"],
    "soft_drink": ["cola can", "soft drink glass cola"],
    "tea_sugar": ["glass of tea", "tea with sugar glass"],
    "pasta": ["cooked pasta plate", "pasta on plate"],
}

JUNK = re.compile(
    r"logo|map|diagram|poster|chart|icon|drawing|illustration|coat of arms|stamp|"
    r"portrait|person|people|man |woman |sign|label|packag|menu|banknote|book",
    re.I,
)


def api(params: dict, attempts: int = 5) -> dict:
    """One API call, with backoff. Commons rate-limits hard (HTTP 429) if you hammer it."""

    query = urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
    delay = 2.0
    for attempt in range(attempts):
        request = urllib.request.Request(f"{API}?{query}", headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            if error.code == 429 and attempt < attempts - 1:
                print(f"  rate limited, waiting {delay:.0f}s", file=sys.stderr)
                time.sleep(delay)
                delay *= 2
                continue
            raise
    raise RuntimeError("unreachable")


def search(term: str, limit: int = 40) -> list[dict]:
    try:
        data = api(
            {
                "action": "query",
                "generator": "search",
                "gsrsearch": f"filetype:bitmap {term}",
                "gsrnamespace": "6",
                "gsrlimit": str(limit),
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
                "iiurlwidth": "320",
            }
        )
    except Exception as error:  # network hiccup: skip this term, keep going
        print(f"  ! search failed for {term}: {error}", file=sys.stderr)
        return []
    pages = data.get("query", {}).get("pages", []) or []
    out = []
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        if info.get("mime") not in {"image/jpeg", "image/png"}:
            continue
        if int(info.get("width") or 0) < 500:
            continue
        title = page.get("title", "")
        if JUNK.search(title):
            continue
        meta = info.get("extmetadata") or {}
        out.append(
            {
                "title": title,
                "url": info.get("thumburl") or info.get("url"),
                "page": info.get("descriptionurl") or "",
                "licence": (meta.get("LicenseShortName") or {}).get("value", ""),
                "artist": re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value", "")).strip()[:80],
                "width": info.get("width"),
                "height": info.get("height"),
            }
        )
    return out


def download(url: str, path: Path, attempts: int = 4) -> bool:
    delay = 3.0
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(request, timeout=45) as response:
                data = response.read()
            if len(data) < 8000:
                return False
            path.write_bytes(data)
            return True
        except urllib.error.HTTPError as error:
            if error.code == 429 and attempt < attempts - 1:
                time.sleep(delay)
                delay *= 2
                continue
            print(f"  ! download failed: {error}", file=sys.stderr)
            return False
        except Exception as error:
            print(f"  ! download failed: {error}", file=sys.stderr)
            return False
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="data/food_photos")
    parser.add_argument("--per-dish", type=int, default=12)
    args = parser.parse_args()

    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)
    manifest_path = root / "manifest.csv"
    rows: list[dict] = []
    seen_hashes: set[str] = set()

    def _existing(dish_id: str) -> int:
        return len(list((root / dish_id).glob("*.jpg")))

    for dish_id, terms in sorted(QUERIES.items(), key=lambda item: _existing(item[0])):
        folder = root / dish_id
        folder.mkdir(exist_ok=True)
        have = len(list(folder.glob("*.jpg")))
        if have >= args.per_dish:
            print(f"{dish_id:20s} already has {have}, skipping")
            continue
        collected = 0
        for term in terms:
            if collected + have >= args.per_dish:
                break
            for item in search(term):
                if collected + have >= args.per_dish:
                    break
                url = item["url"]
                if not url:
                    continue
                digest = hashlib.sha1(url.encode()).hexdigest()[:16]
                if digest in seen_hashes:
                    continue
                filename = f"{digest}.jpg"
                target = folder / filename
                if target.exists():
                    continue
                if not download(url, target):
                    continue
                seen_hashes.add(digest)
                rows.append(
                    {
                        "dish_id": dish_id,
                        "filename": f"{dish_id}/{filename}",
                        "source_page": item["page"],
                        "licence": item["licence"],
                        "artist": item["artist"],
                        "width": item["width"],
                        "height": item["height"],
                        "search_term": term,
                    }
                )
                collected += 1
                time.sleep(2.2)
            time.sleep(1.0)
        print(f"{dish_id:20s} +{collected} (total {have + collected})")

    if rows:
        with manifest_path.open("a", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
            if manifest_path.stat().st_size == 0:
                writer.writeheader()
            writer.writerows(rows)
    total = sum(1 for _ in root.glob("*/*.jpg"))
    print(f"\n{total} images across {len(list(root.glob('*/')))} dish folders")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
