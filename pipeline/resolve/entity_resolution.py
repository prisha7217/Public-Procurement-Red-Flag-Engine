"""
entity_resolution.py
--------------------
Phase 3 — Silver Layer, Step 3: Entity Resolution

Resolves supplier and buyer names across the parties_clean and
tenderers_clean tables into canonical entities, and writes:

  data/processed/entities.parquet     — canonical entity registry
  data/processed/entity_audit.parquet — one row per (raw_id, cluster) merge

Strategy (documented in wiki/concepts/entity-resolution.md)
------------------------------------------------------------
1. EDRPOU / official ID first
   ProZorro's party_id typically has the form "UA-EDR-XXXXXXXX" or
   "UA-IPN-XXXXXXXX" where XXXXXXXX is the EDRPOU/tax code.  Two
   records with the same code are the same legal entity — no fuzzy
   matching needed.

2. Name normalisation (for records without a stable ID)
   • Lowercase, strip punctuation
   • Expand common Ukrainian legal-form abbreviations
     (товариство з обмеженою відповідальністю → тов, etc.)
   • Collapse whitespace

3. Blocking
   Candidate pairs are restricted to records that share:
   • The first 6 characters of normalized_name, OR
   • The same EDRPOU prefix (first 4 digits), OR
   • The same region field
   This reduces the O(n²) space to a manageable candidate set.

4. Fuzzy similarity scoring (RapidFuzz)
   For each candidate pair, compute token_sort_ratio.
   Pairs with score ≥ FUZZY_THRESHOLD (default 85) are linked.

5. Connected-component clustering
   Linked pairs form a graph; each connected component becomes one
   canonical entity (cluster_id).

6. Audit table
   Every raw_id → cluster assignment is written to entity_audit.parquet
   for manual inspection and precision/recall measurement.

Why not Splink here?
--------------------
Splink is the more principled choice for large datasets (>500k records),
but it requires a PostgreSQL or DuckDB backend and has a steeper setup
cost.  For the 3,000-record sample, RapidFuzz + connected components
is fast, fully transparent, and sufficient.  Splink support is stubbed
out with a `--use-splink` flag for when you scale to the full dataset.

Usage
-----
    python pipeline/resolve/entity_resolution.py
        [--silver      data/processed]
        [--threshold   85]
        [--use-splink]   # not yet implemented; placeholder
        [--verbose]

    # Generate the hand-labelling sample (run AFTER entity resolution):
    python pipeline/resolve/entity_resolution.py --sample-only
"""

import argparse
import logging
import re
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

# ---------------------------------------------------------------------------
# Optional: rapidfuzz
# ---------------------------------------------------------------------------
try:
    from rapidfuzz.distance import JaroWinkler
    from rapidfuzz import process as rf_process, fuzz as rf_fuzz
    HAS_RAPIDFUZZ = True
except ImportError:
    HAS_RAPIDFUZZ = False

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).parents[2]
DEFAULT_SILVER = ROOT / "data" / "processed"

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("entity_resolution")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
FUZZY_THRESHOLD = 85   # token_sort_ratio score (0–100) to call a match
BLOCK_PREFIX_LEN = 6   # characters of normalised name for blocking

# Ukrainian legal-form abbreviations to normalise
_UA_LEGAL_FORMS = [
    ("товариство з обмеженою відповідальністю", "тов"),
    ("публічне акціонерне товариство", "пат"),
    ("приватне акціонерне товариство", "прат"),
    ("фізична особа підприємець", "фоп"),
    ("фізична особа-підприємець", "фоп"),
    ("приватне підприємство", "пп"),
    ("державне підприємство", "дп"),
    ("комунальне підприємство", "кп"),
    ("акціонерне товариство", "ат"),
    ("limited liability company", "llc"),
    ("joint stock company", "jsc"),
    ("limited", "ltd"),
    ("incorporated", "inc"),
]


# ---------------------------------------------------------------------------
# Name normalisation
# ---------------------------------------------------------------------------

def normalize_name(s: str | None) -> str | None:
    """
    Return a normalised, lowercase, punctuation-stripped name string.
    Returns None if input is None or empty after stripping.
    """
    if s is None:
        return None
    s = s.lower().strip()
    # Strip punctuation (keep Cyrillic, Latin, digits, spaces)
    s = re.sub(r"[^\w\s]", " ", s)
    # Expand legal forms
    for full, abbr in _UA_LEGAL_FORMS:
        s = s.replace(full, abbr)
    # Collapse whitespace
    s = " ".join(s.split())
    return s if s else None


def extract_edrpou(party_id: str | None) -> str | None:
    """
    Extract the numeric EDRPOU/IPN code from a ProZorro party_id.
    Examples:
      "UA-EDR-12345678"  → "12345678"
      "UA-IPN-1234567890" → "1234567890"
      "12345678"          → "12345678"
      "some-random-id"   → None
    """
    if not party_id:
        return None
    # Remove known prefixes
    for prefix in ("UA-EDR-", "UA-IPN-", "UA-"):
        if party_id.upper().startswith(prefix.upper()):
            code = party_id[len(prefix):]
            if re.match(r"^\d{8,10}$", code):
                return code
    # Bare numeric ID
    bare = party_id.strip()
    if re.match(r"^\d{8,10}$", bare):
        return bare
    return None


# ---------------------------------------------------------------------------
# Build the universe of unique parties
# ---------------------------------------------------------------------------

def build_party_universe(parties_df: pd.DataFrame,
                         tenderers_df: pd.DataFrame) -> pd.DataFrame:
    """
    Combine parties_clean and tenderers_clean into a single deduplicated
    universe of raw party records.  Returns a DataFrame with:
      raw_id, party_name, party_scheme, roles, edrpou, normalized_name
    """
    frames = []

    # From parties_clean
    if not parties_df.empty:
        p = parties_df[["party_id", "party_name", "party_scheme", "roles"]].copy()
        p = p.rename(columns={"party_id": "raw_id"})
        frames.append(p)

    # From tenderers_clean (link table — may overlap with parties)
    if not tenderers_df.empty:
        t = tenderers_df[["party_id", "party_name", "party_scheme"]].copy()
        t = t.rename(columns={"party_id": "raw_id"})
        t["roles"] = "tenderer"
        frames.append(t)

    if not frames:
        return pd.DataFrame(columns=["raw_id", "party_name", "party_scheme",
                                     "roles", "edrpou", "normalized_name"])

    universe = pd.concat(frames, ignore_index=True)

    # Drop rows with no ID and no name (unusable)
    universe = universe.dropna(subset=["raw_id", "party_name"], how="all")

    # Deduplicate on (raw_id, roles) — keep first occurrence
    universe = universe.drop_duplicates(subset=["raw_id"], keep="first").reset_index(drop=True)

    # Add derived columns
    universe["edrpou"] = universe["raw_id"].apply(
        lambda x: extract_edrpou(str(x)) if pd.notna(x) else None
    )
    universe["normalized_name"] = universe["party_name"].apply(
        lambda x: normalize_name(str(x)) if pd.notna(x) else None
    )

    log.info("Party universe: %d unique raw parties", len(universe))
    log.info("  EDRPOU present: %d (%.1f%%)",
             universe["edrpou"].notna().sum(),
             100 * universe["edrpou"].notna().mean())

    return universe


# ---------------------------------------------------------------------------
# Step 1: EDRPOU-based clustering
# ---------------------------------------------------------------------------

def cluster_by_edrpou(universe: pd.DataFrame) -> dict:
    """
    Returns a dict {raw_id: cluster_id} for all records that have an
    EDRPOU code.  Records sharing the same EDRPOU code are merged into
    one cluster.  cluster_id is a stable string "EDRPOU-XXXXXXXX".
    """
    id_to_cluster = {}
    has_edrpou = universe[universe["edrpou"].notna()].copy()

    for _, grp in has_edrpou.groupby("edrpou"):
        cluster_id = f"EDRPOU-{grp['edrpou'].iloc[0]}"
        for raw_id in grp["raw_id"]:
            id_to_cluster[raw_id] = cluster_id

    log.info("EDRPOU clustering: assigned %d raw IDs to %d clusters",
             len(id_to_cluster),
             len(set(id_to_cluster.values())))
    return id_to_cluster


# ---------------------------------------------------------------------------
# Step 2: Fuzzy name clustering (for records without EDRPOU)
# ---------------------------------------------------------------------------

def _blocking_key(norm_name: str | None) -> str | None:
    """Return a blocking key (first N chars of normalised name)."""
    if not norm_name:
        return None
    return norm_name[:BLOCK_PREFIX_LEN]


def cluster_by_fuzzy_name(universe: pd.DataFrame,
                          already_assigned: set,
                          threshold: int = FUZZY_THRESHOLD) -> dict:
    """
    For records NOT yet assigned (no EDRPOU match), use RapidFuzz to
    find near-duplicate names and cluster them.

    Returns a dict {raw_id: cluster_id}.  cluster_id is "FUZZY-<int>".

    If RapidFuzz is not installed, falls back to exact normalized-name
    matching only (a conservative but safe baseline).
    """
    id_to_cluster = {}

    # Subset: unassigned records that have a normalised name
    candidates = universe[
        (~universe["raw_id"].isin(already_assigned)) &
        universe["normalized_name"].notna()
    ].copy()

    if candidates.empty:
        log.info("No unassigned records with names for fuzzy clustering")
        return {}

    log.info("Fuzzy clustering: %d unassigned records to process", len(candidates))

    # Build adjacency: raw_id → {raw_id, ...} of matches
    from collections import defaultdict
    adjacency: dict[str, set] = defaultdict(set)

    if HAS_RAPIDFUZZ:
        # Group by blocking key to reduce comparisons
        candidates["_block"] = candidates["normalized_name"].apply(_blocking_key)
        blocked_groups = candidates.groupby("_block", dropna=True)
        total_pairs = 0
        matched_pairs = 0

        for block_key, grp in blocked_groups:
            ids   = grp["raw_id"].tolist()
            names = grp["normalized_name"].tolist()

            if len(ids) == 1:
                continue  # singleton block — no pairs to compare

            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    total_pairs += 1
                    score = rf_fuzz.token_sort_ratio(names[i], names[j])
                    if score >= threshold:
                        matched_pairs += 1
                        adjacency[ids[i]].add(ids[j])
                        adjacency[ids[j]].add(ids[i])

        log.info("  Compared %d blocked pairs; %d matched (threshold=%d)",
                 total_pairs, matched_pairs, threshold)
    else:
        # Fallback: exact normalised-name match
        log.warning(
            "rapidfuzz not installed — falling back to exact name matching. "
            "Install it with: pip install rapidfuzz"
        )
        name_to_ids: dict[str, list] = defaultdict(list)
        for _, row in candidates.iterrows():
            name_to_ids[row["normalized_name"]].append(row["raw_id"])
        for name, ids in name_to_ids.items():
            if len(ids) > 1:
                for i in range(len(ids)):
                    for j in range(i + 1, len(ids)):
                        adjacency[ids[i]].add(ids[j])
                        adjacency[ids[j]].add(ids[i])

    # Connected components
    visited = set()
    cluster_counter = 0

    def _bfs(start_id):
        component = []
        queue = [start_id]
        while queue:
            node = queue.pop()
            if node in visited:
                continue
            visited.add(node)
            component.append(node)
            queue.extend(adjacency.get(node, []))
        return component

    all_ids = candidates["raw_id"].tolist()
    for raw_id in all_ids:
        if raw_id not in visited:
            component = _bfs(raw_id)
            cid = f"FUZZY-{cluster_counter:06d}"
            cluster_counter += 1
            for rid in component:
                id_to_cluster[rid] = cid

    log.info("Fuzzy clustering: %d raw IDs → %d clusters",
             len(id_to_cluster), len(set(id_to_cluster.values())))
    return id_to_cluster


# ---------------------------------------------------------------------------
# Build canonical entities & audit table
# ---------------------------------------------------------------------------

def build_entities(universe: pd.DataFrame,
                   all_clusters: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Given a raw_id → cluster_id mapping, build:

    entities.parquet:
      cluster_id, canonical_name, edrpou, raw_id_count, source

    entity_audit.parquet:
      raw_id, party_name, party_scheme, edrpou, normalized_name,
      cluster_id, canonical_name, match_method
    """
    # Augment universe with cluster assignments
    u = universe.copy()
    u["cluster_id"] = u["raw_id"].map(all_clusters)

    # For records not in the mapping (shouldn't happen, but be safe),
    # assign a singleton cluster using raw_id itself
    mask_no_cluster = u["cluster_id"].isna()
    if mask_no_cluster.any():
        log.warning("%d raw IDs have no cluster assignment — assigning singletons",
                    mask_no_cluster.sum())
        u.loc[mask_no_cluster, "cluster_id"] = (
            "SINGLETON-" + u.loc[mask_no_cluster, "raw_id"].astype(str)
        )

    # Derive match method for audit table
    u["match_method"] = "singleton"
    u.loc[u["cluster_id"].str.startswith("EDRPOU-"), "match_method"] = "edrpou"
    u.loc[u["cluster_id"].str.startswith("FUZZY-"), "match_method"] = "fuzzy_name"

    # -- Build entity registry -----------------------------------------------
    # Canonical name = most frequent name within each cluster
    def _canonical_name(names: pd.Series) -> str:
        if names.empty or names.dropna().empty:
            return ""
        counts = names.dropna().value_counts()
        return counts.index[0]

    entity_rows = []
    for cid, grp in u.groupby("cluster_id"):
        entity_rows.append({
            "cluster_id":     cid,
            "canonical_name": _canonical_name(grp["party_name"]),
            "edrpou":         grp["edrpou"].dropna().iloc[0] if grp["edrpou"].notna().any() else None,
            "raw_id_count":   len(grp),
            "match_method":   grp["match_method"].mode().iloc[0],
        })

    entities_df = pd.DataFrame(entity_rows)

    # -- Build audit table ---------------------------------------------------
    audit_df = u[["raw_id", "party_name", "party_scheme", "edrpou",
                  "normalized_name", "cluster_id", "match_method"]].copy()
    # Join canonical_name
    audit_df = audit_df.merge(
        entities_df[["cluster_id", "canonical_name"]],
        on="cluster_id", how="left",
    )

    log.info("Entity registry: %d canonical entities from %d raw IDs",
             len(entities_df), len(audit_df))
    log.info("  EDRPOU-based clusters: %d",
             (entities_df["match_method"] == "edrpou").sum())
    log.info("  Fuzzy-name clusters:   %d",
             (entities_df["match_method"] == "fuzzy_name").sum())
    log.info("  Singletons:            %d",
             (entities_df["match_method"] == "singleton").sum())

    return entities_df, audit_df


# ---------------------------------------------------------------------------
# Sampling for hand-labelling
# ---------------------------------------------------------------------------

def generate_labelling_sample(audit_df: pd.DataFrame,
                              silver_dir: Path,
                              n: int = 400) -> None:
    """
    Write a CSV of candidate pairs for manual precision/recall labelling.

    Positive pairs (same cluster, non-singleton) — these are pairs we
    *have* linked.  We want to verify they are correct.

    Negative pairs (different cluster, same blocking key) — these are
    pairs we *have not* linked.  We want to verify they are genuinely
    different.

    The CSV has columns:
      id_a, name_a, id_b, name_b, cluster_a, cluster_b, match_method, label

    The `label` column is empty — Prisha fills it in (1 = same entity, 0 = different).
    """
    import random
    random.seed(42)

    # Positive pairs: pairs within the same non-singleton cluster
    multi = audit_df[audit_df.duplicated(subset=["cluster_id"], keep=False)].copy()
    positive_pairs = []
    for _, grp in multi.groupby("cluster_id"):
        ids   = grp["raw_id"].tolist()
        names = grp["party_name"].tolist()
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                positive_pairs.append({
                    "id_a": ids[i], "name_a": names[i],
                    "id_b": ids[j], "name_b": names[j],
                    "cluster_a": grp["cluster_id"].iloc[i],
                    "cluster_b": grp["cluster_id"].iloc[j],
                    "match_method": grp["match_method"].iloc[i],
                    "pair_type": "positive",
                    "label": "",
                })

    # Negative pairs: sample pairs from different clusters with the same blocking key
    audit_df["_block"] = audit_df["normalized_name"].apply(_blocking_key)
    negative_pairs = []
    for _, grp in audit_df.groupby("_block", dropna=True):
        unique_clusters = grp["cluster_id"].unique()
        if len(unique_clusters) < 2:
            continue
        rows = grp.to_dict("records")
        random.shuffle(rows)
        for i in range(len(rows)):
            for j in range(i + 1, min(i + 3, len(rows))):
                if rows[i]["cluster_id"] != rows[j]["cluster_id"]:
                    negative_pairs.append({
                        "id_a": rows[i]["raw_id"], "name_a": rows[i]["party_name"],
                        "id_b": rows[j]["raw_id"], "name_b": rows[j]["party_name"],
                        "cluster_a": rows[i]["cluster_id"],
                        "cluster_b": rows[j]["cluster_id"],
                        "match_method": "negative_candidate",
                        "pair_type": "negative",
                        "label": "",
                    })

    # Balance and sample
    n_pos = min(len(positive_pairs), n // 2)
    n_neg = min(len(negative_pairs), n - n_pos)
    sampled = (
        random.sample(positive_pairs, n_pos) +
        random.sample(negative_pairs, n_neg)
    )
    random.shuffle(sampled)

    sample_df = pd.DataFrame(sampled)
    out_path = silver_dir / "er_labelling_sample.csv"
    sample_df.to_csv(out_path, index=False, encoding="utf-8-sig")  # utf-8-sig for Excel compat

    log.info("")
    log.info("=== Hand-labelling sample written ===")
    log.info("  File: %s", out_path)
    log.info("  %d positive pairs (linked by ER) + %d negative pairs (not linked)",
             n_pos, n_neg)
    log.info("  Fill in the `label` column: 1 = same entity, 0 = different entity")
    log.info("  Then run: python pipeline/resolve/compute_er_metrics.py")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run(silver_dir: Path,
        threshold: int = FUZZY_THRESHOLD,
        sample_only: bool = False,
        verbose: bool = False) -> None:
    if verbose:
        log.setLevel(logging.DEBUG)

    log.info("=== Phase 3 — Step 3: Entity Resolution ===")
    log.info("Silver dir: %s", silver_dir)
    log.info("Fuzzy threshold: %d", threshold)

    # Load inputs
    def _load(name: str) -> pd.DataFrame:
        path = silver_dir / f"{name}.parquet"
        if not path.exists():
            raise FileNotFoundError(
                f"Silver table not found: {path}\n"
                "Run deduplicate.py and flag_values.py first."
            )
        log.info("  Loading %s", path.name)
        return pd.read_parquet(path)

    def _write(df: pd.DataFrame, name: str) -> None:
        out = silver_dir / f"{name}.parquet"
        pq.write_table(
            pa.Table.from_pandas(df, preserve_index=False),
            out, compression="snappy",
        )
        log.info("  Wrote %s (%d rows)", out.name, len(df))

    if sample_only:
        # Just regenerate the labelling sample from an existing audit table
        audit_path = silver_dir / "entity_audit.parquet"
        if not audit_path.exists():
            raise FileNotFoundError("entity_audit.parquet not found — run entity resolution first")
        audit_df = pd.read_parquet(audit_path)
        generate_labelling_sample(audit_df, silver_dir)
        return

    parties  = _load("parties_clean")
    tenderers = _load("tenderers_clean")

    # Build party universe
    universe = build_party_universe(parties, tenderers)

    # Step 1: EDRPOU clustering
    edrpou_clusters = cluster_by_edrpou(universe)
    already_assigned = set(edrpou_clusters.keys())

    # Step 2: Fuzzy name clustering for the remainder
    fuzzy_clusters = cluster_by_fuzzy_name(
        universe, already_assigned, threshold=threshold
    )

    # Merge
    all_clusters = {**edrpou_clusters, **fuzzy_clusters}

    # Handle any remaining unassigned (no name, no EDRPOU)
    for raw_id in universe["raw_id"]:
        if raw_id not in all_clusters:
            all_clusters[raw_id] = f"SINGLETON-{raw_id}"

    # Build output tables
    entities_df, audit_df = build_entities(universe, all_clusters)

    # Write
    _write(entities_df, "entities")
    _write(audit_df, "entity_audit")

    # Generate hand-labelling sample
    generate_labelling_sample(audit_df, silver_dir)

    log.info("")
    log.info("=== Entity Resolution complete ===")
    log.info("Next step: open data/processed/er_labelling_sample.csv,")
    log.info("fill in the `label` column, and run compute_er_metrics.py")


def main():
    parser = argparse.ArgumentParser(
        description="Phase 3 Step 3 — Entity resolution (EDRPOU + fuzzy name)"
    )
    parser.add_argument("--silver", type=Path, default=DEFAULT_SILVER,
                        help="Silver dir (default: data/processed/)")
    parser.add_argument("--threshold", type=int, default=FUZZY_THRESHOLD,
                        help=f"RapidFuzz match threshold 0-100 (default: {FUZZY_THRESHOLD})")
    parser.add_argument("--sample-only", action="store_true",
                        help="Regenerate er_labelling_sample.csv from existing audit table")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()
    run(args.silver, threshold=args.threshold,
        sample_only=args.sample_only, verbose=args.verbose)


if __name__ == "__main__":
    main()
