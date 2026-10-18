"""
quick_fetch.py
--------------
Downloads a sample of OCDS-compliant procurement releases from the Ukraine
ProZorro public API with high-throughput concurrent fetching and saves them
as JSON Lines to data/raw/.

Usage:
    python pipeline/ingest/quick_fetch.py [--limit 10000] [--year 2021] [--workers 8]

The ProZorro public API is OCDS-compliant (v2.5).
API docs: https://public.procurement.ua/api/2.5/

Output:
    data/raw/prozorro_sample_<year>.jsonl   (one OCDS release JSON per line)
    data/raw/prozorro_fetch_log.json        (run metadata: url, count, timestamp)
"""

from __future__ import annotations
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
BASE_URL = "https://public-api.prozorro.gov.ua/api/2.5/tenders"
PAGE_SIZE = 100           # max supported by the API
REQUEST_TIMEOUT = 30      # seconds

# Peacetime mid-year date ranges to avoid year-end midnight automated expiration batch
YEAR_DATE_RANGES = {
    2021: ("2021-06-01T00:00:00+00:00", "2021-06-30T23:59:59+00:00"),
    2020: ("2020-06-01T00:00:00+00:00", "2020-06-30T23:59:59+00:00"),
    2019: ("2019-06-01T00:00:00+00:00", "2019-06-30T23:59:59+00:00"),
}

RAW_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "raw"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_session(pool_size: int = 16) -> requests.Session:
    """Create requests session with connection pooling and automatic retries."""
    session = requests.Session()
    session.headers.update({
        "Accept": "application/json",
        "User-Agent": "procurement-redflag-research/1.0 (MSc portfolio project)",
    })
    
    retry_strategy = Retry(
        total=3,
        backoff_factor=0.5,
        status_forcelist=[429, 500, 502, 503, 504],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(
        max_retries=retry_strategy,
        pool_connections=pool_size,
        pool_maxsize=pool_size,
    )
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def fetch_tender_list(session: requests.Session, year: int, limit: int) -> list[str]:
    """Fetch a list of tender IDs modified within or starting from the target year."""
    date_range = YEAR_DATE_RANGES.get(year)
    if date_range:
        dt = datetime.fromisoformat(date_range[0])
    else:
        dt = datetime(year, 6, 1, tzinfo=timezone.utc)
    offset = f"{dt.timestamp():.6f}"
    ids: list[str] = []

    print(f"Fetching tender IDs for {year} (target: {limit:,} records, offset: {offset} [{dt.date()}])...")

    while len(ids) < limit:
        params: dict = {
            "limit": min(PAGE_SIZE, limit - len(ids)),
            "offset": offset,
        }

        try:
            resp = session.get(BASE_URL, params=params, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
        except requests.RequestException as exc:
            print(f"[ERROR] List page fetch failed: {exc}", file=sys.stderr)
            break

        data = resp.json()
        items = data.get("data", []) or data.get("items", [])
        if not items:
            break

        for item in items:
            ids.append(item["id"])
            if len(ids) >= limit:
                break

        next_page = data.get("next_page")
        if not next_page:
            break
        offset = next_page.get("offset")
        print(f"Collected {len(ids):,}/{limit:,} IDs...", end="\r")
        time.sleep(0.1)

    print(f"\nCollected total {len(ids):,} tender IDs.")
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
        return None


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Fetch a sample of Ukraine ProZorro OCDS data with concurrent streaming."
    )
    parser.add_argument(
        "--limit", type=int, default=10000,
        help="Number of tenders to download (default: 10000)"
    )
    parser.add_argument(
        "--year", type=int, default=2021, choices=list(YEAR_DATE_RANGES),
        help="Year to sample from (default: 2021, peacetime)"
    )
    parser.add_argument(
        "--workers", type=int, default=8,
        help="Concurrent download workers (default: 8)"
    )
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    output_path = RAW_DIR / f"prozorro_sample_{args.year}.jsonl"
    log_path = RAW_DIR / "prozorro_fetch_log.json"

    print(f"\n{'='*65}")
    print(f"  ProZorro OCDS Fetcher (Parallel Engine)")
    print(f"  Year: {args.year} | Target: {args.limit:,} | Workers: {args.workers}")
    print(f"  Output: {output_path}")
    print(f"{'='*65}\n")

    session = get_session(pool_size=args.workers * 2)

    # Phase 1: Retrieve list of IDs
    t0 = time.time()
    ids = fetch_tender_list(session, year=args.year, limit=args.limit)
    if not ids:
        print("[FATAL] No tender IDs retrieved. Check network/API connection.", file=sys.stderr)
        sys.exit(1)

    # Phase 2: Parallel download
    print(f"\nStarting parallel download across {args.workers} workers...")
    count = 0
    failed = 0
    start_time = time.time()

    with open(output_path, "w", encoding="utf-8") as fh:
        with ThreadPoolExecutor(max_workers=args.workers) as executor:
            future_to_id = {executor.submit(fetch_tender_detail, session, tid): tid for tid in ids}

            for future in as_completed(future_to_id):
                record = future.result()
                if record:
                    fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                    count += 1
                else:
                    failed += 1

                total_done = count + failed
                if total_done % 100 == 0 or total_done == len(ids):
                    elapsed = time.time() - start_time
                    rate = total_done / elapsed if elapsed > 0 else 0
                    eta = (len(ids) - total_done) / rate if rate > 0 else 0
                    print(
                        f"  Downloaded: {count:,}/{len(ids):,} ({total_done/len(ids)*100:.1f}%) | "
                        f"Speed: {rate:.1f} rec/s | ETA: {eta/60:.1f} min",
                        end="\r",
                    )

    elapsed_total = time.time() - t0
    print(f"\n\n{'='*65}")
    print(f"  Ingestion Complete!")
    print(f"  Successfully saved: {count:,} records in {elapsed_total/60:.1f} minutes")
    print(f"  Failed / 404s:      {failed:,}")
    print(f"  File size:          {output_path.stat().st_size / 1e6:.1f} MB")
    print(f"{'='*65}\n")

    # Phase 3: Write fetch log
    log = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source": BASE_URL,
        "year": args.year,
        "requested": args.limit,
        "downloaded": count,
        "failed": failed,
        "elapsed_seconds": round(elapsed_total, 1),
        "workers": args.workers,
        "output_file": str(output_path.name),
    }
    with open(log_path, "w", encoding="utf-8") as lf:
        json.dump(log, lf, indent=2)


if __name__ == "__main__":
    main()
