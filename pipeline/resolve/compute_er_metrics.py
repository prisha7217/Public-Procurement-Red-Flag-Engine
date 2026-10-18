"""
compute_er_metrics.py
---------------------
Phase 3 — Entity Resolution Quality Measurement

After you have hand-labelled data/processed/er_labelling_sample.csv,
run this script to compute precision, recall, and F1.

Usage
-----
    python pipeline/resolve/compute_er_metrics.py
        [--sample data/processed/er_labelling_sample.csv]
        [--output docs/validation.md]  # appends results to the file
"""

import argparse
import logging
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parents[2]
DEFAULT_SAMPLE = ROOT / "data" / "processed" / "er_labelling_sample.csv"
DEFAULT_OUTPUT = ROOT / "docs" / "validation.md"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("er_metrics")


def compute_metrics(sample_df: pd.DataFrame) -> dict:
    """
    Compute precision, recall, F1 from the labelled sample.

    The sample has:
      pair_type : "positive" (we linked them) or "negative" (we didn't)
      label     : 1 = truly same entity, 0 = truly different entity

    Precision = TP / (TP + FP)
      TP: positive pair, label=1  (correct link)
      FP: positive pair, label=0  (wrong link — false merge)

    Recall = TP / (TP + FN)
      TP: positive pair, label=1
      FN: negative pair, label=1  (we missed a real match)

    Specificity is not our main concern — some false negatives (missed
    merges) are expected and tolerable; false merges (false positives)
    are more damaging to concentration metrics.
    """
    required = {"pair_type", "label"}
    missing = required - set(sample_df.columns)
    if missing:
        raise ValueError(f"Sample CSV is missing columns: {missing}")

    # Drop unlabelled rows
    labelled = sample_df[sample_df["label"].notna() & (sample_df["label"] != "")].copy()
    labelled["label"] = labelled["label"].astype(int)

    n_total   = len(sample_df)
    n_labelled = len(labelled)

    positive = labelled[labelled["pair_type"] == "positive"]
    negative = labelled[labelled["pair_type"] == "negative"]

    tp = int((positive["label"] == 1).sum())
    fp = int((positive["label"] == 0).sum())
    fn = int((negative["label"] == 1).sum())
    tn = int((negative["label"] == 0).sum())

    precision = tp / (tp + fp) if (tp + fp) > 0 else float("nan")
    recall    = tp / (tp + fn) if (tp + fn) > 0 else float("nan")
    f1 = (2 * precision * recall / (precision + recall)
          if (precision + recall) > 0 else float("nan"))

    results = {
        "n_sample_total":   n_total,
        "n_labelled":       n_labelled,
        "n_positive_pairs": len(positive),
        "n_negative_pairs": len(negative),
        "TP": tp, "FP": fp, "FN": fn, "TN": tn,
        "precision": precision,
        "recall":    recall,
        "f1":        f1,
    }
    return results


def main():
    parser = argparse.ArgumentParser(
        description="Compute ER precision / recall from labelled sample"
    )
    parser.add_argument("--sample", type=Path, default=DEFAULT_SAMPLE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    if not args.sample.exists():
        log.error("Sample file not found: %s", args.sample)
        log.error("Run entity_resolution.py first, then label the CSV.")
        raise SystemExit(1)

    sample_df = pd.read_csv(args.sample, encoding="utf-8-sig")
    log.info("Loaded %d pairs from %s", len(sample_df), args.sample)

    results = compute_metrics(sample_df)

    # Print
    log.info("")
    log.info("=== Entity Resolution Quality Metrics ===")
    log.info("  Pairs in sample:  %d (%d labelled)", results["n_sample_total"], results["n_labelled"])
    log.info("  Positive pairs:   %d  (TP=%d, FP=%d)", results["n_positive_pairs"], results["TP"], results["FP"])
    log.info("  Negative pairs:   %d  (FN=%d, TN=%d)", results["n_negative_pairs"], results["FN"], results["TN"])
    log.info("")
    log.info("  Precision: %.3f  (of linked pairs, %% truly same entity)", results["precision"])
    log.info("  Recall:    %.3f  (of true matches, %% we found)", results["recall"])
    log.info("  F1:        %.3f", results["f1"])

    # Append to docs/validation.md
    if args.output.exists():
        content = args.output.read_text(encoding="utf-8")
        updated = content.replace(
            "| Hand-labeled sample size | — | Target: 300–500 candidate pairs |",
            f"| Hand-labeled sample size | {results['n_labelled']} | {results['n_positive_pairs']} positive, {results['n_negative_pairs']} negative |",
        ).replace(
            "| Precision | — | TP / (TP + FP) on linked pairs |",
            f"| Precision | {results['precision']:.3f} | TP={results['TP']}, FP={results['FP']} |",
        ).replace(
            "| Recall | — | TP / (TP + FN) on linked pairs |",
            f"| Recall | {results['recall']:.3f} | FN={results['FN']} |",
        ).replace(
            "| F1 | — | Harmonic mean |",
            f"| F1 | {results['f1']:.3f} | |",
        )
        args.output.write_text(updated, encoding="utf-8")
        log.info("Updated %s with results.", args.output)
    else:
        log.warning("docs/validation.md not found — results printed to console only.")


if __name__ == "__main__":
    main()
