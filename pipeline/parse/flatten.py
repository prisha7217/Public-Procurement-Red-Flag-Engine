"""
flatten.py
----------
Phase 2 — Bronze Layer

Reads every OCDS release from data/raw/prozorro_sample_2021.jsonl and
produces six normalised, relational Parquet tables in data/interim/:

    tenders.parquet     — one row per ocid (latest release wins)
    awards.parquet      — one row per award (multiple per ocid)
    tenderers.parquet   — link table: ocid → party_id (bidders)
    parties.parquet     — all named parties with their roles
    contracts.parquet   — one row per contract
    releases.parquet    — one row per raw release (provenance)

Design principles
-----------------
* ALL records are written to Bronze (no filtering for competitive-only).
  Filtering happens at the Silver / indicator layer so no data is lost.
* The schema handles both strict OCDS releases (with a `releases[]` wrapper)
  and the flat ProZorro export format (where tender fields sit at root level).
* Idempotent: re-running overwrites the existing Parquet files.
* Extraction is defensive — missing/null fields produce NaN, not crashes.

Usage
-----
    python pipeline/parse/flatten.py [--input data/raw/prozorro_sample_2021.jsonl]
                                     [--output-dir data/interim]
                                     [--verbose]
"""

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any, Optional

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).parents[2]
DEFAULT_INPUT = ROOT / "data" / "raw" / "prozorro_sample_2021.jsonl"
DEFAULT_OUTPUT = ROOT / "data" / "interim"

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("flatten")


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------

def _get(obj: Any, *keys, default=None):
    """Safe nested get. Accepts both dict keys and list-index ints."""
    for k in keys:
        if obj is None:
            return default
        if isinstance(k, int):
            if isinstance(obj, list) and 0 <= k < len(obj):
                obj = obj[k]
            else:
                return default
        elif isinstance(obj, dict):
            obj = obj.get(k)
        else:
            return default
    return obj if obj is not None else default


def _safe_str(val) -> Optional[str]:
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None


def _safe_float(val) -> Optional[float]:
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _safe_int(val) -> Optional[int]:
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _safe_date(val) -> Optional[str]:
    """Return the raw ISO-8601 string as-is; pandas will parse later."""
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None


# ---------------------------------------------------------------------------
# Per-record extraction
# ---------------------------------------------------------------------------

def _extract_ocid(record: dict) -> Optional[str]:
    """
    Extract contracting process identifier (ocid).
    Supports:
      - record['ocid'] (standard OCDS)
      - record['tenderID'] (ProZorro native export, e.g. 'UA-2021-06-01-000012-a')
      - record['tender']['tenderID']
      - record['id'] (fallback UUID)
    """
    if not isinstance(record, dict):
        return None
    val = (
        _get(record, "ocid")
        or _get(record, "tenderID")
        or _get(record, "tender", "tenderID")
        or _get(record, "id")
    )
    return _safe_str(val)


def _extract_release_row(record: dict, line_no: int) -> dict:
    """One row for the releases provenance table."""
    ocid = _extract_ocid(record)
    release_id = _safe_str(
        _get(record, "id") or _get(record, "release", "id")
    )
    date = _safe_date(_get(record, "date") or _get(record, "release", "date"))
    language = _safe_str(
        _get(record, "language") or _get(record, "release", "language")
    )
    tag = _get(record, "tag") or _get(record, "release", "tag")
    if isinstance(tag, list):
        tag = ",".join(str(t) for t in tag)
    else:
        tag = _safe_str(tag)

    return {
        "ocid": ocid,
        "release_id": release_id,
        "date": date,
        "tag": tag,
        "language": language,
        "source_line": line_no,
    }


def _extract_tender_row(record: dict) -> dict:
    """
    One row for the tenders table.
    Handles both strict OCDS (record.tender.*) and ProZorro flat export
    (where tender fields may live at the record root).
    """
    ocid = _extract_ocid(record)

    # tender block — may be at root or nested
    t = _get(record, "tender") or record  # ProZorro: no 'tender' wrapper

    def tget(*keys, default=None):
        return _get(t, *keys, default=default)

    # Buyer / procuring entity
    buyer = _get(record, "buyer") or _get(record, "procuringEntity") or {}
    buyer_id = _safe_str(
        _get(buyer, "id")
        or _get(buyer, "identifier", "id")
    )
    buyer_name = _safe_str(_get(buyer, "name"))
    buyer_scheme = _safe_str(
        _get(buyer, "identifier", "scheme")
    )

    # Tender period
    tp = tget("tenderPeriod") or {}
    start_date = _safe_date(_get(tp, "startDate"))
    end_date = _safe_date(_get(tp, "endDate"))

    # Value
    val_block = tget("value") or {}
    value_amount = _safe_float(_get(val_block, "amount"))
    value_currency = _safe_str(_get(val_block, "currency"))

    # Number of tenderers — try multiple field locations
    n_tenderers = (
        _safe_int(tget("numberOfTenderers"))
        or _safe_int(_get(record, "numberOfTenderers"))
        or _safe_int(_get(record, "numberOfBids"))
    )
    # Fallback: count bids list
    if n_tenderers is None:
        bids_list = tget("bids") or _get(record, "bids")
        if isinstance(bids_list, list):
            n_tenderers = len(bids_list)
        elif isinstance(bids_list, dict):
            detail = _get(bids_list, "details")
            if isinstance(detail, list):
                n_tenderers = len(detail)
    # Fallback: if awards exist, tender had at least the awardee
    if n_tenderers is None:
        aw = _get(record, "awards") or tget("awards")
        if isinstance(aw, list) and len(aw) > 0:
            n_tenderers = max(1, len(aw))

    # Classification (CPV)
    items = tget("items") or []
    cpv_id = None
    cpv_desc = None
    if items:
        first_item = items[0] if isinstance(items, list) else None
        if first_item:
            cls = _get(first_item, "classification") or {}
            cpv_id = _safe_str(_get(cls, "id"))
            cpv_desc = _safe_str(_get(cls, "description"))

    return {
        "ocid": ocid,
        "release_date": _safe_date(_get(record, "date")),
        "title": _safe_str(tget("title") or _get(record, "title")),
        "description": _safe_str(tget("description")),
        "status": _safe_str(tget("status") or _get(record, "status")),
        "procurement_method": _safe_str(
            tget("procurementMethod") or _get(record, "procurementMethod")
        ),
        "procurement_method_details": _safe_str(
            tget("procurementMethodDetails")
            or _get(record, "procurementMethodDetails")
        ),
        "value_amount": value_amount,
        "value_currency": value_currency,
        "tender_period_start": start_date,
        "tender_period_end": end_date,
        "number_of_tenderers": n_tenderers,
        "buyer_id": buyer_id,
        "buyer_name": buyer_name,
        "buyer_scheme": buyer_scheme,
        "cpv_id": cpv_id,
        "cpv_description": cpv_desc,
        "main_procurement_category": _safe_str(
            tget("mainProcurementCategory")
            or _get(record, "mainProcurementCategory")
        ),
    }


def _extract_awards(record: dict) -> list:
    """One row per award entry."""
    ocid = _extract_ocid(record)
    awards = _get(record, "awards") or _get(record, "tender", "awards") or []
    rows = []
    for award in awards:
        if not isinstance(award, dict):
            continue
        val_block = _get(award, "value") or {}
        # Suppliers
        suppliers = _get(award, "suppliers") or []
        supplier_ids = [
            _safe_str(_get(s, "id") or _get(s, "identifier", "id"))
            for s in suppliers
            if isinstance(s, dict)
        ]
        supplier_names = [
            _safe_str(_get(s, "name"))
            for s in suppliers
            if isinstance(s, dict)
        ]
        rows.append(
            {
                "ocid": ocid,
                "award_id": _safe_str(_get(award, "id")),
                "status": _safe_str(_get(award, "status")),
                "date": _safe_date(_get(award, "date")),
                "value_amount": _safe_float(_get(val_block, "amount")),
                "value_currency": _safe_str(_get(val_block, "currency")),
                "supplier_ids": "|".join(s for s in supplier_ids if s),
                "supplier_names": "|".join(s for s in supplier_names if s),
                "supplier_count": len(suppliers),
                "description": _safe_str(_get(award, "description")),
            }
        )
    return rows


def _extract_tenderers(record: dict) -> list:
    """Link table: ocid → each tenderer (bidder) id/name."""
    ocid = _extract_ocid(record)
    t = _get(record, "tender") or record
    tenderers = _get(t, "tenderers") or _get(record, "tenderers") or []
    rows = []
    seen = set()

    def add_tenderer(pid, pname, scheme):
        if pid and (ocid, pid) not in seen:
            seen.add((ocid, pid))
            rows.append({
                "ocid": ocid,
                "party_id": pid,
                "party_name": pname,
                "party_scheme": scheme,
            })

    for party in tenderers:
        if not isinstance(party, dict):
            continue
        pid = _safe_str(_get(party, "id") or _get(party, "identifier", "id"))
        pname = _safe_str(_get(party, "name"))
        scheme = _safe_str(_get(party, "identifier", "scheme"))
        add_tenderer(pid, pname, scheme)

    # Bids list (bids[].tenderers[])
    bids = _get(t, "bids") or _get(record, "bids") or []
    if isinstance(bids, dict):
        bids = _get(bids, "details") or []
    if isinstance(bids, list):
        for b in bids:
            if not isinstance(b, dict):
                continue
            b_tenderers = _get(b, "tenderers") or []
            if isinstance(b_tenderers, list):
                for party in b_tenderers:
                    if not isinstance(party, dict):
                        continue
                    pid = _safe_str(_get(party, "id") or _get(party, "identifier", "id"))
                    pname = _safe_str(_get(party, "name"))
                    scheme = _safe_str(_get(party, "identifier", "scheme"))
                    add_tenderer(pid, pname, scheme)

    # Fallback to award suppliers if no explicit tenderers/bids
    if not rows:
        awards = _get(record, "awards") or _get(t, "awards") or []
        for award in awards:
            if not isinstance(award, dict):
                continue
            for s in _get(award, "suppliers") or []:
                if not isinstance(s, dict):
                    continue
                pid = _safe_str(_get(s, "id") or _get(s, "identifier", "id"))
                pname = _safe_str(_get(s, "name"))
                scheme = _safe_str(_get(s, "identifier", "scheme"))
                add_tenderer(pid, pname, scheme)

    return rows


def _extract_parties(record: dict) -> list:
    """All parties[] with their roles."""
    ocid = _extract_ocid(record)
    parties = _get(record, "parties") or []
    rows = []
    seen = set()

    def add_party(pid, pname, scheme, roles, country=None, region=None):
        if not pid and not pname:
            return
        key = (ocid, pid or pname, roles)
        if key not in seen:
            seen.add(key)
            rows.append({
                "ocid": ocid,
                "party_id": pid or pname,
                "party_name": pname,
                "party_scheme": scheme,
                "roles": roles,
                "country": country,
                "region": region,
            })

    # 1. Direct parties array
    for party in parties:
        if not isinstance(party, dict):
            continue
        pid = _safe_str(_get(party, "id") or _get(party, "identifier", "id"))
        pname = _safe_str(_get(party, "name"))
        scheme = _safe_str(_get(party, "identifier", "scheme"))
        roles = _get(party, "roles") or []
        roles_str = "|".join(str(r) for r in roles) if isinstance(roles, list) else _safe_str(roles) or "other"
        addr = _get(party, "address") or {}
        add_party(pid, pname, scheme, roles_str, _safe_str(_get(addr, "countryName")), _safe_str(_get(addr, "region")))

    # 2. Procuring entity / buyer
    pe = _get(record, "procuringEntity") or _get(record, "buyer") or _get(record, "tender", "procuringEntity")
    if isinstance(pe, dict):
        pid = _safe_str(_get(pe, "id") or _get(pe, "identifier", "id"))
        pname = _safe_str(_get(pe, "name"))
        scheme = _safe_str(_get(pe, "identifier", "scheme"))
        addr = _get(pe, "address") or {}
        add_party(pid, pname, scheme, "buyer", _safe_str(_get(addr, "countryName")), _safe_str(_get(addr, "region")))

    # 3. Suppliers from awards
    awards = _get(record, "awards") or _get(record, "tender", "awards") or []
    for award in awards:
        if not isinstance(award, dict):
            continue
        for s in _get(award, "suppliers") or []:
            if not isinstance(s, dict):
                continue
            pid = _safe_str(_get(s, "id") or _get(s, "identifier", "id"))
            pname = _safe_str(_get(s, "name"))
            scheme = _safe_str(_get(s, "identifier", "scheme"))
            addr = _get(s, "address") or {}
            add_party(pid, pname, scheme, "supplier", _safe_str(_get(addr, "countryName")), _safe_str(_get(addr, "region")))

    # 4. Tenderers from bids
    t = _get(record, "tender") or record
    bids = _get(t, "bids") or _get(record, "bids") or []
    if isinstance(bids, dict):
        bids = _get(bids, "details") or []
    if isinstance(bids, list):
        for b in bids:
            if not isinstance(b, dict):
                continue
            for party in _get(b, "tenderers") or []:
                if not isinstance(party, dict):
                    continue
                pid = _safe_str(_get(party, "id") or _get(party, "identifier", "id"))
                pname = _safe_str(_get(party, "name"))
                scheme = _safe_str(_get(party, "identifier", "scheme"))
                addr = _get(party, "address") or {}
                add_party(pid, pname, scheme, "tenderer", _safe_str(_get(addr, "countryName")), _safe_str(_get(addr, "region")))

    return rows


def _extract_contracts(record: dict) -> list:
    """One row per contract."""
    ocid = _extract_ocid(record)
    contracts = _get(record, "contracts") or []
    rows = []
    for contract in contracts:
        if not isinstance(contract, dict):
            continue
        val_block = _get(contract, "value") or {}
        impl = _get(contract, "implementation") or {}
        rows.append(
            {
                "ocid": ocid,
                "contract_id": _safe_str(_get(contract, "id")),
                "award_id": _safe_str(_get(contract, "awardID")),
                "status": _safe_str(_get(contract, "status")),
                "date_signed": _safe_date(_get(contract, "dateSigned")),
                "period_start": _safe_date(
                    _get(contract, "period", "startDate")
                ),
                "period_end": _safe_date(_get(contract, "period", "endDate")),
                "value_amount": _safe_float(_get(val_block, "amount")),
                "value_currency": _safe_str(_get(val_block, "currency")),
                "final_value_amount": _safe_float(
                    _get(impl, "finalValue", "amount")
                ),
                "transactions_count": len(
                    _get(impl, "transactions") or []
                ),
            }
        )
    return rows


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def run(input_path: Path, output_dir: Path, verbose: bool = False) -> dict:
    if verbose:
        log.setLevel(logging.DEBUG)

    output_dir.mkdir(parents=True, exist_ok=True)

    # Accumulators
    releases_rows = []
    tenders_rows = []
    awards_rows = []
    tenderers_rows = []
    parties_rows = []
    contracts_rows = []

    parse_errors = 0
    total = 0

    log.info("Reading %s ...", input_path)

    with input_path.open("r", encoding="utf-8") as fh:
        for line_no, raw_line in enumerate(fh, start=1):
            raw_line = raw_line.strip()
            if not raw_line:
                continue

            try:
                record = json.loads(raw_line)
            except json.JSONDecodeError as exc:
                log.warning("Line %d: JSON parse error — %s", line_no, exc)
                parse_errors += 1
                continue

            # Handle OCDS record-package wrapper
            if "records" in record:
                inner_records = record["records"]
            elif "releases" in record and "ocid" not in record:
                inner_records = record["releases"]
            else:
                inner_records = [record]

            for rec in inner_records:
                if not isinstance(rec, dict):
                    continue
                total += 1
                releases_rows.append(_extract_release_row(rec, line_no))
                tenders_rows.append(_extract_tender_row(rec))
                awards_rows.extend(_extract_awards(rec))
                tenderers_rows.extend(_extract_tenderers(rec))
                parties_rows.extend(_extract_parties(rec))
                contracts_rows.extend(_extract_contracts(rec))

    log.info("Parsed %d records (%d JSON errors)", total, parse_errors)

    # ------------------------------------------------------------------
    # Build DataFrames
    # ------------------------------------------------------------------
    log.info("Building DataFrames ...")

    releases_df = pd.DataFrame(releases_rows)
    tenders_df = pd.DataFrame(tenders_rows)
    awards_df = pd.DataFrame(awards_rows) if awards_rows else pd.DataFrame(
        columns=[
            "ocid", "award_id", "status", "date", "value_amount",
            "value_currency", "supplier_ids", "supplier_names",
            "supplier_count", "description"
        ]
    )
    tenderers_df = pd.DataFrame(tenderers_rows) if tenderers_rows else pd.DataFrame(
        columns=["ocid", "party_id", "party_name", "party_scheme"]
    )
    parties_df = pd.DataFrame(parties_rows) if parties_rows else pd.DataFrame(
        columns=["ocid", "party_id", "party_name", "party_scheme", "roles", "country", "region"]
    )
    contracts_df = pd.DataFrame(contracts_rows) if contracts_rows else pd.DataFrame(
        columns=[
            "ocid", "contract_id", "award_id", "status", "date_signed",
            "period_start", "period_end", "value_amount", "value_currency",
            "final_value_amount", "transactions_count"
        ]
    )

    # ------------------------------------------------------------------
    # Deduplicate tenders: keep the latest release per ocid
    # ------------------------------------------------------------------
    if not tenders_df.empty and "ocid" in tenders_df.columns:
        tenders_df["release_date_dt"] = pd.to_datetime(
            tenders_df["release_date"], errors="coerce", utc=True
        )
        tenders_df = (
            tenders_df
            .sort_values("release_date_dt", ascending=False, na_position="last")
            .drop_duplicates(subset=["ocid"], keep="first")
            .drop(columns=["release_date_dt"])
            .reset_index(drop=True)
        )
        log.info("tenders_df: %d unique ocids after dedup", len(tenders_df))

    # ------------------------------------------------------------------
    # Parse date columns to datetime for Parquet type safety
    # ------------------------------------------------------------------
    def parse_dates(df: pd.DataFrame, cols: list) -> pd.DataFrame:
        for col in cols:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors="coerce", utc=True)
        return df

    releases_df = parse_dates(releases_df, ["date"])
    tenders_df = parse_dates(tenders_df, ["release_date", "tender_period_start", "tender_period_end"])
    awards_df = parse_dates(awards_df, ["date"])
    contracts_df = parse_dates(contracts_df, ["date_signed", "period_start", "period_end"])

    # ------------------------------------------------------------------
    # Write Parquet
    # ------------------------------------------------------------------
    tables = {
        "releases": releases_df,
        "tenders": tenders_df,
        "awards": awards_df,
        "tenderers": tenderers_df,
        "parties": parties_df,
        "contracts": contracts_df,
    }

    counts = {}
    for name, df in tables.items():
        out_path = output_dir / f"{name}.parquet"
        table = pa.Table.from_pandas(df, preserve_index=False)
        pq.write_table(table, out_path, compression="snappy")
        counts[name] = len(df)
        log.info("  OK %-15s -> %s  (%d rows)", name, out_path.name, len(df))

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    log.info("")
    log.info("=== Bronze layer complete ===")
    log.info("Input:  %s", input_path)
    log.info("Output: %s", output_dir)
    log.info("Parse errors: %d", parse_errors)
    for name, n in counts.items():
        log.info("  %-15s %d rows", f"{name}.parquet", n)

    return counts


def main():
    parser = argparse.ArgumentParser(
        description="Flatten OCDS JSONL -> Bronze Parquet tables"
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
        help="Path to input .jsonl file (default: data/raw/prozorro_sample_2021.jsonl)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Directory to write Parquet files (default: data/interim/)",
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Enable debug logging"
    )
    args = parser.parse_args()

    if not args.input.exists():
        log.error("Input file not found: %s", args.input)
        sys.exit(1)

    counts = run(args.input, args.output_dir, verbose=args.verbose)

    # Fail loudly if core tables are empty
    if counts.get("tenders", 0) == 0:
        log.error("tenders.parquet is empty — something went wrong.")
        sys.exit(1)

    log.info("Done.")


if __name__ == "__main__":
    main()
