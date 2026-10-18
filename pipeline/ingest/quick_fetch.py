"""
quick_fetch.py
--------------
Downloads a sample of OCDS-compliant procurement releases from the Ukraine
ProZorro public API and saves them as JSON Lines to data/raw/.

Usage:
    python pipeline/ingest/quick_fetch.py [--limit 1000] [--year 2021]

The ProZorro public API is OCDS-compliant (v2.5).
API docs: https://public.procurement.ua/api/2.5/

Output:
    data/raw/prozorro_sample_<year>.jsonl   (one OCDS release JSON per line)
    data/raw/prozorro_fetch_log.json        (run metadata: url, count, timestamp)
"""

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

import requests

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
BASE_URL = "https://public.procurement.ua/api/2.5/tenders"
PAGE_SIZE = 100           # max supported by the API
REQUEST_TIMEOUT = 30      # seconds
SLEEP_BETWEEN_REQUESTS = 0.3  # be polite to the API

# Date range for peacetime data (avoid wartime disruption 2022+)
YEAR_DATE_RANGES = {
    2020: ("2020-01-01T00:00:00+00:00", "2020-12-31T23:59:59+00:00"),
    2021: ("2021-01-01T00:00:00+00:00", "2021-12-31T23:59:59+00:00"),
    2019: ("2019-01-01T00:00:00+00:00", "2019-12-31T23:59:59+00:00"),
}

RAW_DIR = Path(__file__).parents[2] / "data" / "raw"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({
        "Accept": "application/json",
        "User-Agent": "procurement-redflag-research/1.0 (MSc portfolio project)",
    })
    return session


def fetch_tender_list(session: requests.Session, year: int, limit: int) -> list[str]:
    """Fetch a list of tender IDs modified within the target year."""
    start_date, end_date = YEAR_DATE_RANGES[year]
    ids: list[str] = []
    offset = None

    print(f"  Fetching tender list for {year} (target: {limit} records)...")

    while len(ids) < limit:
        params: dict = {
            "limit": min(PAGE_SIZE, limit - len(ids)),
            "opt_fields": "id,dateModified,status",
            "dateModified": start_date,
        }
        if offset:
            params["offset"] = offset

        try:
            resp = session.get(BASE_URL, params=params, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
        except requests.RequestException as exc:
            print(f"  [ERROR] List page fetch failed: {exc}", file=sys.stderr)
            break

        data = resp.json()
        items = data.get("items", [])
        if not items:
            break

        # Filter to the target year by dateModified
        for item in items:
            date_str = item.get("dateModified", "")
            if date_str[:4] == str(year):
                ids.append(item["id"])

        next_page = data.get("next_page")
        if not next_page:
            break
        offset = next_page.get("offset")
        print(f"    Collected {len(ids)}/{limit} IDs...", end="\r")
        time.sleep(SLEEP_BETWEEN_REQUESTS)

    print(f"\n  Found {len(ids)} tender IDs for {year}.")
    return ids[:limit]


def fetch_tender_detail(session: requests.Session, tender_id: str) -> dict | None:
    """Fetch full OCDS release for a single tender."""
    url = f"{BASE_URL}/{tender_id}"
    try:
        resp = session.get(url, timeout=REQUEST_TIMEOUT)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json().get("data", {})
    except requests.RequestException as exc:
        print(f"  [WARN] Could not fetch {tender_id}: {exc}", file=sys.stderr)
        return None


def iter_releases(session: requests.Session, ids: list[str]) -> Iterator[dict]:
    """Yield full tender detail records, logging progress."""
    total = len(ids)
    for idx, tid in enumerate(ids, 1):
        record = fetch_tender_detail(session, tid)
        if record:
            yield record
        if idx % 50 == 0 or idx == total:
            print(f"  Downloaded {idx}/{total} records...", end="\r")
        time.sleep(SLEEP_BETWEEN_REQUESTS)
    print()  # newline after progress


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Fetch a sample of Ukraine ProZorro OCDS data."
    )
    parser.add_argument(
        "--limit", type=int, default=1000,
        help="Number of tenders to download (default: 1000)"
    )
    parser.add_argument(
        "--year", type=int, default=2021, choices=list(YEAR_DATE_RANGES),
        help="Year to sample from (default: 2021, peacetime)"
    )
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    output_path = RAW_DIR / f"prozorro_sample_{args.year}.jsonl"
    log_path = RAW_DIR / "prozorro_fetch_log.json"

    print(f"\n{'='*60}")
    print(f"  ProZorro Quick Fetch — Ukraine OCDS Sample")
    print(f"  Year: {args.year}  |  Target records: {args.limit}")
    print(f"  Output: {output_path}")
    print(f"{'='*60}\n")

    session = get_session()

    # Phase 1: Get tender IDs
    ids = fetch_tender_list(session, year=args.year, limit=args.limit)
    if not ids:
        print("\n[FATAL] No tender IDs retrieved. Check network/API.", file=sys.stderr)
        sys.exit(1)

    # Phase 2: Download full releases and stream to JSONL
    count = 0
    failed = 0
    with open(output_path, "w", encoding="utf-8") as fh:
        for release in iter_releases(session, ids):
            fh.write(json.dumps(release, ensure_ascii=False) + "\n")
            count += 1

    # Phase 3: Write fetch log
    log = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source": BASE_URL,
        "year": args.year,
        "requested": args.limit,
        "downloaded": count,
        "failed": len(ids) - count,
        "output_file": str(output_path.name),
    }
    with open(log_path, "w", encoding="utf-8") as lf:
        json.dump(log, lf, indent=2)

    print(f"\n{'='*60}")
    print(f"  Done! {count} releases saved to {output_path.name}")
    print(f"  Failed:  {len(ids) - count}")
    print(f"  Log:     {log_path.name}")
    print(f"\n  Next step: python pipeline/ingest/audit_fields.py")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
