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
# Tuple: (display_label, candidate_dotpaths, threshold, is_hard_requirement)
# dotpath uses '[]' to indicate iteration over a list.
# Supports standard OCDS release wrappers (e.g. tender.xxx, buyer.xxx)
# and raw publisher exports like ProZorro (where tender fields are at root,
# buyer is procuringEntity, and bidder count comes from numberOfTenderers or bids).
# ---------------------------------------------------------------------------
FIELDS = [
    # Field label                       candidate dot-paths                                                                                                    threshold  hard?
    ("tender.numberOfTenderers",        ["tender.numberOfTenderers", "numberOfTenderers", "numberOfBids", "tender.bids[]", "tender.bids", "bids[]", "bids"], 50,        True),
    ("tender.tenderPeriod.startDate",   ["tender.tenderPeriod.startDate", "tenderPeriod.startDate"],                                                           60,        False),
    ("tender.tenderPeriod.endDate",     ["tender.tenderPeriod.endDate", "tenderPeriod.endDate"],                                                               60,        False),
    ("tender.procurementMethod",        ["tender.procurementMethod", "procurementMethod"],                                         80,        False),
    ("tender.value.amount",             ["tender.value.amount", "value.amount"],                                                  70,        False),
    ("awards[].value.amount",           ["awards[].value.amount", "tender.awards[].value.amount"],                                60,        False),
    ("buyer.id",                        ["buyer.id", "buyer.identifier.id", "procuringEntity.identifier.id", "procuringEntity.id"], 90,     False),
    ("buyer.name",                      ["buyer.name", "procuringEntity.name"],                                                   80,        False),
    ("awards[].suppliers[].id",         ["awards[].suppliers[].id", "awards[].suppliers[].identifier.id", "tender.awards[].suppliers[].id", "tender.awards[].suppliers[].identifier.id"], 70, False),
    ("awards[].suppliers[].name",       ["awards[].suppliers[].name", "tender.awards[].suppliers[].name"],                        70,        False),
    ("tender.status",                   ["tender.status", "status"],                                                              90,        False),
    ("awards[].status",                 ["awards[].status", "tender.awards[].status"],                                            60,        False),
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


def field_present(record: dict, candidate_paths: list[str] | str) -> bool:
    """Check if any candidate path resolves to a valid value in the record."""
    if isinstance(candidate_paths, str):
        candidate_paths = [candidate_paths]
    return any(extract_value(record, path) for path in candidate_paths)


# ---------------------------------------------------------------------------
# Main audit logic
# ---------------------------------------------------------------------------

# Procurement methods/types that are genuinely competitive (bidders are solicited).
COMPETITIVE_METHODS = {
    "open", "selective", "aboveThresholdUA", "aboveThresholdEU",
    "aboveThresholdUA.defense", "esco", "competitiveDialogue",
    "competitiveDialogue.stage2", "priceQuotation",
    "belowThreshold", "simplifiedProcurement",
}

# Methods/types that are strictly non-competitive (direct award, negotiated sole source)
NON_COMPETITIVE_METHODS = {
    "direct", "limited", "reporting", "negotiation", "negotiation.quick",
}

COMPETITION_SPECIFIC_FIELDS = {
    "tender.numberOfTenderers",
    "tender.tenderPeriod.startDate",
    "tender.tenderPeriod.endDate",
}


def is_competitive(record: dict) -> bool:
    """
    Return True if a record represents a competitive procurement procedure.
    Competitive procedures are those where competition/bids were solicited
    from the market (e.g. open tenders, competitive dialogues, simplified procurement).

    Direct reports (reporting-only notices), negotiated procedures, and tenders
    cancelled before bidding are excluded because bidder counts and tender
    periods are structurally absent there.
    """
    method = (
        record.get("procurementMethod")
        or record.get("tender", {}).get("procurementMethod", "")
    )
    method_type = (
        record.get("procurementMethodType")
        or record.get("tender", {}).get("procurementMethodType", "")
    )
    status = (
        record.get("status")
        or record.get("tender", {}).get("status", "")
    )
    has_bids = bool(
        record.get("bids") or record.get("tender", {}).get("bids")
    )

    # Exclude non-competitive procedures (direct reporting, single-source negotiations)
    if method in NON_COMPETITIVE_METHODS or method_type in NON_COMPETITIVE_METHODS:
        return False

    # Exclude tenders cancelled before any bids were submitted
    if status == "cancelled" and not has_bids:
        return False

    return (
        method in COMPETITIVE_METHODS
        or method_type in COMPETITIVE_METHODS
        or has_bids
    )


def audit_file(input_path: Path) -> tuple[dict, int, dict, int]:
    """
    Read JSONL, count field presence per record.

    Returns:
        counts_all       — field counts across ALL records
        total            — total records
        counts_comp      — field counts restricted to competitive procedures
        total_comp       — number of competitive procedure records
    """
    counts_all: dict[str, int] = defaultdict(int)
    counts_comp: dict[str, int] = defaultdict(int)
    total = 0
    total_comp = 0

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
            competitive = is_competitive(record)
            if competitive:
                total_comp += 1

            for label, candidate_paths, _threshold, _hard in FIELDS:
                present = field_present(record, candidate_paths)
                if present:
                    counts_all[label] += 1
                if competitive and present:
                    counts_comp[label] += 1

    return dict(counts_all), total, dict(counts_comp), total_comp


def make_table(
    counts_all: dict,
    total: int,
    counts_comp: dict,
    total_comp: int,
) -> tuple[list[str], bool]:
    """
    Build a Markdown table showing overall % and competitive-only % side by side.
    The hard-fail verdict for numberOfTenderers uses the competitive-only rate.
    Returns (lines, any_hard_fail).
    """
    lines: list[str] = []
    any_hard_fail = False

    header = (
        "| Field | All % | Comp. only % | Threshold | Hard? | Status |\n"
        "|-------|-------|-------------|-----------|-------|--------|\n"
    )
    lines.append(header)

    for label, _paths, threshold, is_hard in FIELDS:
        count_all = counts_all.get(label, 0)
        count_comp = counts_comp.get(label, 0)

        pct_all = round(100 * count_all / total, 1) if total > 0 else 0.0
        pct_comp = round(100 * count_comp / total_comp, 1) if total_comp > 0 else 0.0

        # Competition- and tender-specific fields are evaluated on competitive procedures only,
        # because non-competitive direct contracts structurally do not have tender periods or bids.
        eval_pct = pct_comp if (is_hard or label in COMPETITION_SPECIFIC_FIELDS) else pct_all
        passed = eval_pct >= threshold

        status_icon = "✅ PASS" if passed else ("❌ FAIL (HARD)" if is_hard else "⚠️ WARN")
        hard_label = "**YES**" if is_hard else "no"

        if is_hard and not passed:
            any_hard_fail = True

        row = (
            f"| `{label}` "
            f"| **{pct_all}%** "
            f"| **{pct_comp}%** "
            f"| ≥{threshold}% "
            f"| {hard_label} "
            f"| {status_icon} |\n"
        )
        lines.append(row)

    return lines, any_hard_fail


def print_report(
    counts_all: dict,
    total: int,
    counts_comp: dict,
    total_comp: int,
    input_path: Path,
    output_md: Path,
):
    """Print to stdout and write Markdown report."""
    bar = "=" * 65

    print(f"\n{bar}")
    print(f"  OCDS Field Completeness Audit")
    print(f"  Source:   {input_path.name}")
    print(f"  Records:  {total:,} total  |  {total_comp:,} competitive procedures")
    print(f"  Note: 'Comp. only %' evaluates hard requirements and tender-specific fields.")
    print(f"        Non-competitive records (direct contracts, reporting) structurally")
    print(f"        cannot have tender periods or tenderers and are excluded from that denominator.")
    print(f"{bar}\n")

    table_lines, any_hard_fail = make_table(counts_all, total, counts_comp, total_comp)

    # Print plain table to console
    for line in table_lines:
        print(line, end="")

    print()

    # Volume check
    volume_ok = total >= 50_000
    volume_icon = "✅" if volume_ok else "⚠️"
    print(f"  {volume_icon}  Record volume: {total:,}  (minimum for peer groups: 50,000)")
    print(f"  ℹ️   Competitive procedures: {total_comp:,}  ({round(100*total_comp/total,1) if total else 0}% of total)")
    print()

    # Summary verdict
    if any_hard_fail:
        print("  ❌  HARD REQUIREMENT FAILED — DROP THIS PUBLISHER.")
        print("     `tender.numberOfTenderers` is below 50% even among competitive procedures.")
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
        f"**Competitive procedures:** {total_comp:,} ({round(100*total_comp/total,1) if total else 0}% of total)  \n"
        f"**Generated:** see fetch log  \n\n"
        f"> **Note:** `Comp. only %` excludes direct contracts, reporting-only notices and unbid cancellations "
        f"that structurally cannot have tender periods or `numberOfTenderers`. Hard requirements and tender-specific fields are evaluated against this column.\n\n"
        f"## Field Completeness\n\n"
        + "".join(table_lines) +
        f"\n## Volume Check\n\n"
        f"| Metric | Value | Minimum | Status |\n"
        f"|--------|-------|---------|--------|\n"
        f"| Total records | {total:,} | 50,000 | {'✅' if volume_ok else '⚠️'} |\n"
        f"| Competitive procedures | {total_comp:,} | — | — |\n\n"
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

    counts_all, total, counts_comp, total_comp = audit_file(args.input)

    if total == 0:
        print("[ERROR] No records found in file.", file=sys.stderr)
        sys.exit(1)

    print_report(counts_all, total, counts_comp, total_comp, args.input, output_md)

    # Exit 1 if hard requirements failed (useful for CI / Makefile)
    _, any_hard_fail = make_table(counts_all, total, counts_comp, total_comp)
    sys.exit(1 if any_hard_fail else 0)


if __name__ == "__main__":
    main()
