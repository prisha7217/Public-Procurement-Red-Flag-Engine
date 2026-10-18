"""
audit_fields.py
---------------
Reads an OCDS JSON Lines file (from data/raw/) and computes field completeness
percentages for all indicator-critical fields.

Usage:
    python pipeline/ingest/audit_fields.py [--input data/raw/prozorro_sample_2021.jsonl]

Outputs:
    - A human-readable completeness table to stdout
    - data/raw/field_audit_report.md  — same table in Markdown (paste into wiki)
    - Exit code 1 if any HARD REQUIREMENT fields are below threshold

Hard requirement:
    tender.numberOfTenderers >= 50%  — if this fails, drop the publisher.

All other fields are reported as warnings.
"""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

# ---------------------------------------------------------------------------
# Field Definitions
# Tuple: (display_label, dotpath, threshold, is_hard_requirement)
# dotpath uses '[]' to indicate iteration over a list.
# ---------------------------------------------------------------------------
FIELDS = [
    # Field label                       dot-path                                threshold  hard?
    ("tender.numberOfTenderers",        "tender.numberOfTenderers",             50,        True),
    ("tender.tenderPeriod.startDate",   "tender.tenderPeriod.startDate",        60,        False),
    ("tender.tenderPeriod.endDate",     "tender.tenderPeriod.endDate",          60,        False),
    ("tender.procurementMethod",        "tender.procurementMethod",             80,        False),
    ("tender.value.amount",             "tender.value.amount",                  70,        False),
    ("awards[].value.amount",           "awards[].value.amount",                60,        False),
    ("buyer.id",                        "buyer.id",                             90,        False),
    ("buyer.name",                      "buyer.name",                           80,        False),
    ("awards[].suppliers[].id",         "awards[].suppliers[].id",              70,        False),
    ("awards[].suppliers[].name",       "awards[].suppliers[].name",            70,        False),
    ("tender.status",                   "tender.status",                        90,        False),
    ("awards[].status",                 "awards[].status",                      60,        False),
]

RAW_DIR = Path(__file__).parents[2] / "data" / "raw"
DEFAULT_INPUT = RAW_DIR / "prozorro_sample_2021.jsonl"


# ---------------------------------------------------------------------------
# Field Extraction
# ---------------------------------------------------------------------------

def extract_value(record: dict, dotpath: str) -> bool:
    """
    Return True if the field at `dotpath` has at least one non-null,
    non-empty value anywhere in the record.

    Supports list traversal with '[]' notation.
    e.g. "awards[].suppliers[].id" iterates over all awards → suppliers → checks id.
    """
    parts = dotpath.split(".")
    return _traverse(record, parts)


def _traverse(node, parts: list[str]) -> bool:
    if not parts:
        # We've arrived — check the node is a non-null, non-empty value
        if node is None:
            return False
        if isinstance(node, str) and node.strip() == "":
            return False
        if isinstance(node, (list, dict)) and len(node) == 0:
            return False
        return True

    key = parts[0]
    rest = parts[1:]

    if key.endswith("[]"):
        # List traversal
        list_key = key[:-2]
        if not isinstance(node, dict):
            return False
        items = node.get(list_key)
        if not items or not isinstance(items, list):
            return False
        # Return True if ANY item in the list has the value
        return any(_traverse(item, rest) for item in items)
    else:
        if not isinstance(node, dict):
            return False
        child = node.get(key)
        return _traverse(child, rest)


# ---------------------------------------------------------------------------
# Main audit logic
# ---------------------------------------------------------------------------

def audit_file(input_path: Path) -> tuple[dict, int]:
    """
    Read JSONL, count field presence per record.
    Returns (counts dict, total_records).
    """
    counts: dict[str, int] = defaultdict(int)
    total = 0

    with open(input_path, encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                print(f"  [WARN] Skipping line {line_no}: {exc}", file=sys.stderr)
                continue

            total += 1
            for label, dotpath, _threshold, _hard in FIELDS:
                if extract_value(record, dotpath):
                    counts[label] += 1

    return dict(counts), total


def make_table(counts: dict, total: int) -> tuple[list[str], bool]:
    """
    Build a Markdown table and return (lines, any_hard_fail).
    """
    lines: list[str] = []
    any_hard_fail = False

    header = (
        "| Field | Present | % | Threshold | Hard? | Status |\n"
        "|-------|---------|---|-----------|-------|--------|\n"
    )
    lines.append(header)

    for label, _dotpath, threshold, is_hard in FIELDS:
        count = counts.get(label, 0)
        pct = round(100 * count / total, 1) if total > 0 else 0.0
        passed = pct >= threshold

        status_icon = "✅ PASS" if passed else ("❌ FAIL (HARD)" if is_hard else "⚠️ WARN")
        hard_label = "**YES**" if is_hard else "no"

        if is_hard and not passed:
            any_hard_fail = True

        row = (
            f"| `{label}` "
            f"| {count:,} "
            f"| **{pct}%** "
            f"| ≥{threshold}% "
            f"| {hard_label} "
            f"| {status_icon} |\n"
        )
        lines.append(row)

    return lines, any_hard_fail


def print_report(counts: dict, total: int, input_path: Path, output_md: Path):
    """Print to stdout and write Markdown report."""
    bar = "=" * 65

    print(f"\n{bar}")
    print(f"  OCDS Field Completeness Audit")
    print(f"  Source:  {input_path.name}")
    print(f"  Records: {total:,}")
    print(f"{bar}\n")

    table_lines, any_hard_fail = make_table(counts, total)

    # Print plain table to console
    for line in table_lines:
        print(line, end="")

    print()

    # Volume check
    volume_ok = total >= 50_000
    volume_icon = "✅" if volume_ok else "⚠️"
    print(f"  {volume_icon}  Record volume: {total:,}  (minimum for peer groups: 50,000)")
    print()

    # Summary verdict
    if any_hard_fail:
        print("  ❌  HARD REQUIREMENT FAILED — DROP THIS PUBLISHER.")
        print("     `tender.numberOfTenderers` is below 50%.")
        print("     Cannot build the single-bidder indicator. Pick a different publisher.\n")
    else:
        print("  ✅  All hard requirements passed.")
        if not volume_ok:
            print("  ⚠️   Volume is below 50,000 — check if full bulk export available.")
        print("  → Proceed to Step 2: Bronze → Silver schema parsing.\n")

    print(f"{bar}\n")

    # Write Markdown report
    md_content = (
        f"# OCDS Field Completeness Audit\n\n"
        f"**Source:** `{input_path.name}`  \n"
        f"**Total records:** {total:,}  \n"
        f"**Generated:** see fetch log  \n\n"
        f"## Field Completeness\n\n"
        + "".join(table_lines) +
        f"\n## Volume Check\n\n"
        f"| Metric | Value | Minimum | Status |\n"
        f"|--------|-------|---------|--------|\n"
        f"| Total records | {total:,} | 50,000 | {'✅' if volume_ok else '⚠️'} |\n\n"
        f"## Verdict\n\n"
        + ("❌ **HARD REQUIREMENT FAILED** — drop this publisher.\n"
           if any_hard_fail else
           "✅ **All hard requirements passed.** Proceed to Step 2.\n")
    )

    with open(output_md, "w", encoding="utf-8") as fh:
        fh.write(md_content)

    print(f"  Markdown report written to: {output_md.name}")
    print(f"  Copy into wiki/questions/publisher-selection-audit.md\n")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Audit OCDS field completeness for publisher selection."
    )
    parser.add_argument(
        "--input", type=Path, default=DEFAULT_INPUT,
        help=f"Path to JSONL input file (default: {DEFAULT_INPUT})"
    )
    args = parser.parse_args()

    if not args.input.exists():
        print(
            f"\n[ERROR] Input file not found: {args.input}\n"
            f"  Run quick_fetch.py first:\n"
            f"    python pipeline/ingest/quick_fetch.py\n",
            file=sys.stderr,
        )
        sys.exit(1)

    output_md = args.input.parent / "field_audit_report.md"

    counts, total = audit_file(args.input)

    if total == 0:
        print("[ERROR] No records found in file.", file=sys.stderr)
        sys.exit(1)

    print_report(counts, total, args.input, output_md)

    # Exit 1 if hard requirements failed (useful for CI / Makefile)
    _, any_hard_fail = make_table(counts, total)
    sys.exit(1 if any_hard_fail else 0)


if __name__ == "__main__":
    main()
