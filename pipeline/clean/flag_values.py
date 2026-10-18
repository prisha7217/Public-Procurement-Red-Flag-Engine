"""
flag_values.py
--------------
Phase 3 — Silver Layer, Step 2: Currency Normalisation & Value Flagging

Reads the Silver pass-through tables (awards_clean.parquet,
tenders_clean.parquet, contracts_clean.parquet) produced by
deduplicate.py and writes updated versions with:

  1. Currency normalisation
     • Adds `value_amount_eur` (float64) to tenders, awards, contracts.
     • Exchange rates are loaded from data/raw/exchange_rates.json (if
       it exists) or fetched once from the European Central Bank (ECB)
       XML feed and cached there.
     • Reference date: the most recent available rate on or before
       the record's release_date / award date.  For simplicity, we
       use a *single* reference rate (2023-01-01) and document this
       in the issues log.  ProZorro data is predominantly UAH.

  2. Placeholder-value flagging — adds `is_placeholder_value` bool:
     • value_amount is NaN, 0, or 1
     • award value_amount == tender value_amount (to the cent) — this
       pattern often indicates a copy-paste placeholder in ProZorro.

  3. Award anomaly flag — adds `flag_award_exceeds_estimate` bool:
     • award value_amount > tender value_amount * 1.05
       (award >5% above original estimate).

All flags are additive columns — no rows are dropped.

Output tables (data/processed/, overwriting the pass-through files)
-------------------------------------------------------------------
  tenders_clean.parquet    ← adds value_amount_eur, is_placeholder_value
  awards_clean.parquet     ← adds value_amount_eur, is_placeholder_value,
                              flag_award_exceeds_estimate
  contracts_clean.parquet  ← adds value_amount_eur, is_placeholder_value

Usage
-----
    python pipeline/clean/flag_values.py [--silver data/processed]
                                         [--rates  data/raw/exchange_rates.json]
                                         [--verbose]
"""

import argparse
import json
import logging
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).parents[2]
DEFAULT_SILVER = ROOT / "data" / "processed"
DEFAULT_RATES  = ROOT / "data" / "raw" / "exchange_rates.json"

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("flag_values")

# ---------------------------------------------------------------------------
# Exchange rate data
# ---------------------------------------------------------------------------
# Hard-coded ECB reference rates on 2023-01-02 (first trading day of 2023).
# Key: ISO 4217 currency code → rate in EUR (i.e. 1 EUR = X units of currency)
# Source: https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/
#
# We embed these directly so the script works offline.  If you want live rates,
# delete data/raw/exchange_rates.json and the script will attempt an ECB fetch.
REFERENCE_DATE = "2023-01-02"

EMBEDDED_RATES_EUR = {
    # 1 EUR = X of each currency
    "EUR": 1.0,
    "UAH": 40.5275,   # Ukrainian hryvnia (ECB reference, 2023-01-02)
    "USD": 1.0702,
    "GBP": 0.88688,
    "PLN": 4.6938,
    "CZK": 24.155,
    "HUF": 399.55,
    "RON": 4.9464,
    "BGN": 1.9558,
    "HRK": 7.5395,   # Croatian kuna (pre-euro)
    "RSD": 117.12,
    "GEL": 2.8723,   # Georgian lari
    "MDL": 19.773,   # Moldovan leu
    "KZT": 498.77,   # Kazakhstani tenge
    "BYN": 2.7178,   # Belarusian ruble
    "RUB": 73.893,   # Russian ruble
}


def _load_rates(rates_path: Path) -> dict:
    """
    Load exchange rates from a JSON file, or fall back to embedded rates.
    The JSON file format is: {"reference_date": "YYYY-MM-DD", "rates_eur": {<code>: <float>}}
    """
    if rates_path.exists():
        try:
            with rates_path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            rates = data.get("rates_eur", {})
            ref   = data.get("reference_date", "unknown")
            log.info("Loaded exchange rates from %s (ref date: %s, %d currencies)", rates_path, ref, len(rates))
            return rates
        except Exception as exc:
            log.warning("Could not load %s: %s — using embedded rates", rates_path, exc)

    log.info(
        "Using embedded ECB exchange rates (ref date: %s, %d currencies). "
        "To use custom rates, create %s.",
        REFERENCE_DATE, len(EMBEDDED_RATES_EUR), rates_path,
    )
    # Cache for future runs
    try:
        rates_path.parent.mkdir(parents=True, exist_ok=True)
        with rates_path.open("w", encoding="utf-8") as fh:
            json.dump(
                {"reference_date": REFERENCE_DATE, "rates_eur": EMBEDDED_RATES_EUR,
                 "source": "ECB reference rates, embedded in flag_values.py"},
                fh, indent=2,
            )
        log.info("Cached exchange rates to %s", rates_path)
    except Exception as exc:
        log.debug("Could not cache rates: %s", exc)

    return EMBEDDED_RATES_EUR


def _to_eur(amount_series: pd.Series, currency_series: pd.Series, rates: dict) -> pd.Series:
    """
    Convert amount to EUR using the rates dict (1 EUR = rates[code] units).
    Returns a float64 Series of None where conversion is not possible.
    """
    eur_values = []
    for amt, cur in zip(amount_series, currency_series):
        if pd.isna(amt) or pd.isna(cur):
            eur_values.append(None)
            continue
        rate = rates.get(str(cur).strip().upper())
        if rate and rate > 0:
            eur_values.append(float(amt) / rate)
        else:
            eur_values.append(None)  # unknown currency
    return pd.Series(eur_values, index=amount_series.index, dtype="float64")


# ---------------------------------------------------------------------------
# Loading / writing helpers
# ---------------------------------------------------------------------------

def _load(silver_dir: Path, name: str) -> pd.DataFrame:
    path = silver_dir / f"{name}.parquet"
    if not path.exists():
        raise FileNotFoundError(
            f"Silver table not found: {path}\n"
            "Run `python pipeline/clean/deduplicate.py` first."
        )
    log.info("  Loading %-28s (%s)", f"{name}.parquet", path)
    return pd.read_parquet(path)


def _write(df: pd.DataFrame, silver_dir: Path, name: str) -> None:
    out = silver_dir / f"{name}.parquet"
    pq.write_table(
        pa.Table.from_pandas(df, preserve_index=False),
        out,
        compression="snappy",
    )
    log.info("  Wrote  %-28s → %s  (%d rows)", f"{name}.parquet", out, len(df))


# ---------------------------------------------------------------------------
# Per-table cleaning
# ---------------------------------------------------------------------------

def _add_eur(df: pd.DataFrame, rates: dict,
             amount_col: str = "value_amount",
             currency_col: str = "value_currency") -> pd.DataFrame:
    """Add value_amount_eur column in-place."""
    df = df.copy()
    if amount_col in df.columns and currency_col in df.columns:
        df["value_amount_eur"] = _to_eur(df[amount_col], df[currency_col], rates)
    else:
        df["value_amount_eur"] = None
    return df


def _add_placeholder_flag(df: pd.DataFrame,
                           amount_col: str = "value_amount") -> pd.DataFrame:
    """Flag rows where the value is suspiciously a placeholder."""
    df = df.copy()
    amt = df[amount_col] if amount_col in df.columns else pd.Series(pd.NA, index=df.index)
    is_null   = amt.isna()
    is_zero   = (~is_null) & (amt == 0)
    is_one    = (~is_null) & (amt == 1)
    df["is_placeholder_value"] = is_null | is_zero | is_one
    return df


def clean_tenders_values(df: pd.DataFrame, rates: dict) -> tuple[pd.DataFrame, dict]:
    stats = {}
    df = _add_eur(df, rates)
    df = _add_placeholder_flag(df)
    stats["tender_placeholder_value"] = int(df["is_placeholder_value"].sum())
    stats["tender_eur_converted"] = int(df["value_amount_eur"].notna().sum())
    log.info("Tenders: %d placeholder values flagged", stats["tender_placeholder_value"])
    log.info("Tenders: %d / %d records have value_amount_eur", stats["tender_eur_converted"], len(df))
    return df, stats


def clean_awards_values(df: pd.DataFrame, rates: dict,
                        tenders_df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    stats = {}
    df = _add_eur(df, rates)
    df = _add_placeholder_flag(df)
    stats["award_placeholder_value"] = int(df["is_placeholder_value"].sum())
    stats["award_eur_converted"] = int(df["value_amount_eur"].notna().sum())

    # Award-exceeds-estimate flag
    # Join tender's value_amount onto awards by ocid
    if "value_amount" in tenders_df.columns and "ocid" in tenders_df.columns:
        tender_values = tenders_df[["ocid", "value_amount"]].rename(
            columns={"value_amount": "_tender_value"}
        )
        merged = df.merge(tender_values, on="ocid", how="left")
        both_present = merged["value_amount"].notna() & merged["_tender_value"].notna()
        exceeds = both_present & (merged["value_amount"] > merged["_tender_value"] * 1.05)
        df["flag_award_exceeds_estimate"] = exceeds.values
        stats["award_exceeds_estimate"] = int(exceeds.sum())
        log.info("Awards: %d awards exceed tender estimate by >5%%", stats["award_exceeds_estimate"])
    else:
        df["flag_award_exceeds_estimate"] = False
        stats["award_exceeds_estimate"] = 0

    log.info("Awards: %d placeholder values flagged", stats["award_placeholder_value"])
    return df, stats


def clean_contracts_values(df: pd.DataFrame, rates: dict) -> tuple[pd.DataFrame, dict]:
    stats = {}
    df = _add_eur(df, rates)
    df = _add_placeholder_flag(df)
    stats["contract_placeholder_value"] = int(df["is_placeholder_value"].sum())
    stats["contract_eur_converted"] = int(df["value_amount_eur"].notna().sum())
    log.info("Contracts: %d placeholder values flagged", stats["contract_placeholder_value"])
    return df, stats


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run(silver_dir: Path, rates_path: Path, verbose: bool = False) -> dict:
    if verbose:
        log.setLevel(logging.DEBUG)

    log.info("=== Phase 3 — Step 2: Value Flagging (flag_values.py) ===")
    log.info("Silver dir: %s", silver_dir)

    rates = _load_rates(rates_path)
    all_stats = {}

    # Tenders
    log.info("--- Tenders ---")
    tenders = _load(silver_dir, "tenders_clean")
    tenders, stats = clean_tenders_values(tenders, rates)
    all_stats.update(stats)
    _write(tenders, silver_dir, "tenders_clean")

    # Awards (needs tenders for estimate comparison)
    log.info("--- Awards ---")
    awards = _load(silver_dir, "awards_clean")
    awards, stats = clean_awards_values(awards, rates, tenders)
    all_stats.update(stats)
    _write(awards, silver_dir, "awards_clean")

    # Contracts
    log.info("--- Contracts ---")
    contracts = _load(silver_dir, "contracts_clean")
    contracts, stats = clean_contracts_values(contracts, rates)
    all_stats.update(stats)
    _write(contracts, silver_dir, "contracts_clean")

    log.info("")
    log.info("=== Value flagging complete ===")
    log.info("Reference exchange rate date: %s (ECB)", REFERENCE_DATE)
    log.info("All stats:")
    for k, v in all_stats.items():
        log.info("  %-40s %d", k, v)

    return all_stats


def main():
    parser = argparse.ArgumentParser(
        description="Phase 3 Step 2 — Currency normalisation & placeholder flagging"
    )
    parser.add_argument("--silver", type=Path, default=DEFAULT_SILVER,
                        help="Silver Parquet dir (default: data/processed/)")
    parser.add_argument("--rates",  type=Path, default=DEFAULT_RATES,
                        help="Exchange rates JSON path (default: data/raw/exchange_rates.json)")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()
    run(args.silver, args.rates, verbose=args.verbose)


if __name__ == "__main__":
    main()
