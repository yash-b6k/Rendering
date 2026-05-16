"""Scrape SHL Individual Test Solutions catalog into data/catalog.json.

Run before deployment:
    python scripts/scrape_shl_catalog.py

The assignment requires only Individual Test Solutions. The SHL catalog commonly exposes
that view through type=1 plus paginated start offsets. The scraper also follows every
/product-catalog/view/ link it discovers and extracts only catalog facts used by the app.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE = "https://www.shl.com"
LIST_URLS = [
    "https://www.shl.com/solutions/products/product-catalog/?type=1&start={start}",
    "https://www.shl.com/solutions/products/productcatalog/?type=1&start={start}",
]
HEADERS = {
    "User-Agent": "Mozilla/5.0 SHL-assessment-recommender/1.0 (+candidate take-home)",
    "Accept-Language": "en-US,en;q=0.9",
}
OUT = Path(__file__).resolve().parents[1] / "data" / "catalog.json"


def get(url: str) -> str:
    resp = requests.get(url, headers=HEADERS, timeout=25)
    resp.raise_for_status()
    return resp.text


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip(" ,\n\t")


def discover_product_links(max_pages: int = 120) -> list[str]:
    links: list[str] = []
    seen = set()
    empty_rounds = 0
    for start in range(0, max_pages * 12, 12):
        before = len(seen)
        for pattern in LIST_URLS:
            url = pattern.format(start=start)
            try:
                html = get(url)
            except Exception:
                continue
            soup = BeautifulSoup(html, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a["href"]
                if "/solutions/products/product-catalog/view/" in href or "/solutions/products/productcatalog/view/" in href:
                    full = urljoin(BASE, href.split("?")[0])
                    if full not in seen:
                        seen.add(full)
                        links.append(full)
        if len(seen) == before:
            empty_rounds += 1
        else:
            empty_rounds = 0
        if start >= 24 and empty_rounds >= 3:
            break
        time.sleep(0.15)
    return links


def value_after_heading(soup: BeautifulSoup, heading: str) -> str:
    # SHL pages use headings like #### Description followed by text.
    text = soup.get_text("\n")
    pattern = rf"{re.escape(heading)}\s*\n+(.*?)(?:\n\s*(?:Description|Job levels|Languages|Assessment length|Downloads|Remote Testing|Test Type)\s*\n|\Z)"
    m = re.search(pattern, text, flags=re.I | re.S)
    return clean(m.group(1)) if m else ""


def parse_duration(text: str) -> int | None:
    m = re.search(r"(\d+)\s*(?:minutes|min)", text, flags=re.I)
    return int(m.group(1)) if m else None


def parse_detail(url: str) -> dict | None:
    try:
        html = get(url)
    except Exception as e:
        print(f"WARN detail failed {url}: {e}")
        return None
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    name = clean(h1.get_text(" ") if h1 else "")
    if not name:
        return None
    full_text = soup.get_text("\n")
    description = value_after_heading(soup, "Description")
    job_levels_raw = value_after_heading(soup, "Job levels")
    languages_raw = value_after_heading(soup, "Languages")
    length_raw = value_after_heading(soup, "Assessment length")
    tt = ""
    m = re.search(r"Test Type:\s*([A-Z])", full_text)
    if m:
        tt = m.group(1).upper()
    item = {
        "name": name,
        "url": url,
        "description": description,
        "job_levels": [clean(x) for x in job_levels_raw.split(",") if clean(x)],
        "languages": [clean(x) for x in languages_raw.split(",") if clean(x)],
        "duration_minutes": parse_duration(length_raw),
        "test_type": tt,
    }
    return item


def main() -> None:
    links = discover_product_links()
    if not links:
        raise SystemExit("No product links discovered. Check network access or SHL catalog URL.")
    print(f"Discovered {len(links)} product links")
    items = []
    seen_urls = set()
    for i, link in enumerate(links, 1):
        item = parse_detail(link)
        if item and item["url"] not in seen_urls:
            seen_urls.add(item["url"])
            items.append(item)
        if i % 25 == 0:
            print(f"Parsed {i}/{len(links)}")
        time.sleep(0.10)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"items": items}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {len(items)} items to {OUT}")


if __name__ == "__main__":
    main()
