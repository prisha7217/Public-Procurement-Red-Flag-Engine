"""
Public Procurement Red-Flag Engine
Master End-to-End Pipeline Runner
---------------------------------
Executes all data transformation, entity resolution, indicator scoring,
and machine learning modeling stages sequentially on data/raw/.

Usage:
    python pipeline/run_pipeline.py
"""

from __future__ import annotations
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PIPELINE_STAGES = [
    # Bronze Layer
    ("Bronze: Flatten Nested OCDS JSON", [sys.executable, "pipeline/parse/flatten.py"]),
    # Silver Layer
    ("Silver: Deduplication & Date Validation", [sys.executable, "pipeline/clean/deduplicate.py"]),
    ("Silver: Value Flagging & EUR Conversion", [sys.executable, "pipeline/clean/flag_values.py"]),
    ("Silver: Entity Resolution & Registry Clustering", [sys.executable, "pipeline/resolve/entity_resolution.py"]),
    # Gold Layer
    ("Gold: Peer Group Partitioning & Fallback", [sys.executable, "pipeline/indicators/peer_groups.py"]),
    ("Gold: Compute Core Risk Indicators", [sys.executable, "pipeline/indicators/compute_indicators.py"]),
    ("Gold: Peer-Group Percentile Normalisation", [sys.executable, "pipeline/indicators/normalize.py"]),
    ("Gold: Fazekas Composite Scoring & Risk Tiers", [sys.executable, "pipeline/indicators/composite_score.py"]),
    ("Gold: Chetty/Kleven Threshold Bunching Counterfactual", [sys.executable, "pipeline/indicators/threshold_bunching.py"]),
    # Machine Learning & Explainability
    ("ML: Construct 21-Feature Matrix", [sys.executable, "pipeline/models/features.py"]),
    ("ML: Isolation Forest + LOF Anomaly Ensemble", [sys.executable, "pipeline/models/anomaly.py"]),
    ("ML: LightGBM Surrogate & TreeExplainer SHAP", [sys.executable, "pipeline/models/explain.py"]),
    ("Validation: Label-Free Validation Suite", [sys.executable, "pipeline/models/validate.py"]),
    # Phase 6 — Competition-Expectation Model
    ("Phase 6: Competition-Expectation Model (LightGBM)", [sys.executable, "pipeline/models/competition.py"]),
]


def run_stage(name: str, cmd: list[str]) -> bool:
    print(f"\n{'='*70}")
    print(f"  RUNNING STAGE: {name}")
    print(f"{'='*70}")
    t0 = time.time()
    res = subprocess.run(cmd, cwd=str(ROOT))
    elapsed = time.time() - t0
    if res.returncode != 0:
        print(f"\n[ERROR] Stage '{name}' failed with return code {res.returncode}.", file=sys.stderr)
        return False
    print(f"  [SUCCESS] Completed in {elapsed:.2f}s")
    return True


def main():
    print(f"\n{'#'*70}")
    print(f"  PUBLIC PROCUREMENT RED-FLAG ENGINE — END-TO-END BATCH EXECUTION")
    print(f"  Project Root: {ROOT}")
    print(f"{'#'*70}\n")

    t_start = time.time()
    for idx, (name, cmd) in enumerate(PIPELINE_STAGES, 1):
        print(f"[{idx}/{len(PIPELINE_STAGES)}] {name}...")
        ok = run_stage(name, cmd)
        if not ok:
            print(f"\n[FATAL] Pipeline aborted at stage: {name}", file=sys.stderr)
            sys.exit(1)

    total_time = time.time() - t_start
    print(f"\n\n{'#'*70}")
    print(f"  ALL 14 PIPELINE STAGES COMPLETED SUCCESSFULLY!")
    print(f"  Total Batch Runtime: {total_time:.2f} seconds ({total_time/60:.1f} minutes)")
    print(f"  All Gold tables and ML artifacts are updated in data/gold/.")
    print(f"  Launch or refresh dashboard via: streamlit run app/Home.py")
    print(f"{'#'*70}\n")


if __name__ == "__main__":
    main()
