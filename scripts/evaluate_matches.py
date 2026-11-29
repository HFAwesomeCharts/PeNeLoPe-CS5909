# ============================================================
#
# evaluate_matches.py
#
# This file is part of the PeNeLoPe project
# created for my UVM CSYS 5909 NLP Fall 2026 final project
#
# Reads in matched files, compares them to gold labels,
# and outputs evaluation metrics as two csvs: overall 
# metrics and threshold sweep metrics
#
# Claude helped me create this script from my original 
# notebook (which did much the same thing)
#
# ============================================================

"""

Use

    python evaluate_matches.py \\
        --matched  path/to/matched_records.csv \\
        --gold     path/to/gold_labeled.csv \\
        --run-name boards_baseline_2024 \\
        --out-dir  results/

Example

    python evaluate_matches.py --matched "../data/matched_csvs/matched_board_members_2024_baseline.csv" --gold "../data/matched_board_members_2024_gold_labeled.csv" --run-name boards_baseline_2024 --out-dir "../data/match_evaluation_csvs" --threshold 0.85

Required columns

  matched CSV : target_row_id, candidate_row_id, overall_score
  gold CSV    : target_row_id, candidate_row_id, actual_match
                  (actual_match values: TRUE / FALSE / MAYBE — MAYBE rows are dropped)

Outputs (written to --out-dir)

  <run_name>_sweep.csv    — one row per threshold (0.50–1.00, step 0.01)
                            columns: run_name, threshold, precision, recall,
                                     f1, n_tp, n_fp, n_fn, n_tn
  <run_name>_summary.csv  — one row of aggregate / notable-point metrics
                            columns: run_name, n_gold_pairs, n_true_matches,
                                     n_false_matches, avg_precision,
                                     best_f1_threshold, best_f1,
                                     best_f1_precision, best_f1_recall,
                                     crossover_threshold, crossover_precision,
                                     crossover_recall, crossover_f1,
                                     three_way_threshold, three_way_precision,
                                     three_way_recall, three_way_f1

"""

import argparse
import os
import sys

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

# ---------------------------------------------------------------------------
# Core evaluation function (mirrors notebook logic exactly)
# ---------------------------------------------------------------------------

def evaluate(matched_df: pd.DataFrame,
             ground_truth: pd.DataFrame,
             threshold: float,
             score_col: str = "overall_score") -> dict:
    """
    Evaluate match results against ground truth at a single threshold.

    Returns a dict with scalar metrics (threshold, precision, recall, f1,
    n_tp, n_fp, n_fn, n_tn).
    """
    predicted = (
        matched_df[matched_df[score_col] >= threshold]
        [["target_row_id", "candidate_row_id", score_col]]
        .copy()
    )
    predicted["predicted_match"] = True

    eval_df = ground_truth.merge(
        predicted,
        on=["target_row_id", "candidate_row_id"],
        how="left",
    )
    eval_df["predicted_match"] = (
        np.where(eval_df["predicted_match"].isna(), False, eval_df["predicted_match"])
        .astype(bool)
    )

    n_tp = int(( eval_df["actual_match"] &  eval_df["predicted_match"]).sum())
    n_fp = int((~eval_df["actual_match"] &  eval_df["predicted_match"]).sum())
    n_fn = int(( eval_df["actual_match"] & ~eval_df["predicted_match"]).sum())
    n_tn = int((~eval_df["actual_match"] & ~eval_df["predicted_match"]).sum())

    precision = n_tp / (n_tp + n_fp) if (n_tp + n_fp) > 0 else 0.0
    recall    = n_tp / (n_tp + n_fn) if (n_tp + n_fn) > 0 else 0.0
    f1        = (2 * precision * recall / (precision + recall)
                 if (precision + recall) > 0 else 0.0)

    return {
        "threshold": threshold,
        "precision": round(precision, 4),
        "recall":    round(recall,    4),
        "f1":        round(f1,        4),
        "n_tp": n_tp,
        "n_fp": n_fp,
        "n_fn": n_fn,
        "n_tn": n_tn,
    }


# ---------------------------------------------------------------------------
# Data loading helpers
# ---------------------------------------------------------------------------

def load_matched(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    for col in ("target_row_id", "candidate_row_id", "overall_score"):
        if col not in df.columns:
            sys.exit(f"ERROR: '{col}' column not found in matched file: {path}")
    # Normalise score from 0-100 → 0-1 if needed
    if df["overall_score"].max() > 1.0:
        print("  overall_score looks like 0–100 range; normalising to 0–1.")
        df["overall_score"] = df["overall_score"] / 100.0
    return df


def load_gold(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    for col in ("target_row_id", "candidate_row_id", "actual_match"):
        if col not in df.columns:
            sys.exit(f"ERROR: '{col}' column not found in gold file: {path}")

    n_before = len(df)
    df["actual_match"] = (
        df["actual_match"]
        .astype(str)
        .str.strip()
        .str.upper()
        .map({"TRUE": True, "FALSE": False})   # MAYBE → NaN
    )
    df = df.dropna(subset=["actual_match"])
    df["actual_match"] = df["actual_match"].astype(bool)
    n_dropped = n_before - len(df)
    if n_dropped:
        print(f"  Dropped {n_dropped} MAYBE/unrecognised rows from gold file.")
    return df[["target_row_id", "candidate_row_id", "actual_match"]]


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Evaluate matched records against gold labels; output CSV metrics."
    )
    parser.add_argument("--matched",   required=True,
                        help="Path to matched-records CSV")
    parser.add_argument("--gold",      required=True,
                        help="Path to gold-labeled CSV")
    parser.add_argument("--run-name",  required=True,
                        help="Identifier for this run (used in output file names "
                             "and as a column in the CSVs)")
    parser.add_argument("--out-dir",   default=".",
                        help="Directory for output CSV files (default: current dir)")
    parser.add_argument("--threshold-min",  type=float, default=0.50,
                        help="Start of threshold sweep (default: 0.50)")
    parser.add_argument("--threshold-max",  type=float, default=1.00,
                        help="End of threshold sweep, inclusive (default: 1.00)")
    parser.add_argument("--threshold-step", type=float, default=0.01,
                        help="Step size for threshold sweep (default: 0.01)")
    parser.add_argument("--threshold", type=float, default=None,
                        help="Optional fixed threshold for a dedicated stats block "
                             "in the summary (e.g. 0.80). If omitted, no fixed-"
                             "threshold block is added.")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    run = args.run_name

    # --- Load data ---
    print(f"\n[{run}] Loading matched file:  {args.matched}")
    matched = load_matched(args.matched)
    print(f"  {len(matched):,} rows")

    print(f"[{run}] Loading gold file:     {args.gold}")
    ground_truth = load_gold(args.gold)
    n_true  = ground_truth["actual_match"].sum()
    n_false = (~ground_truth["actual_match"]).sum()
    print(f"  {len(ground_truth):,} labeled pairs  "
          f"({n_true:,} true matches, {n_false:,} false matches)")

    # --- Threshold sweep ---
    thresholds = np.arange(
        args.threshold_min,
        args.threshold_max + args.threshold_step / 2,  # inclusive upper bound
        args.threshold_step,
    )
    thresholds = [round(t, 4) for t in thresholds]

    print(f"\n[{run}] Sweeping {len(thresholds)} thresholds "
          f"({thresholds[0]} → {thresholds[-1]}, step {args.threshold_step}) …")

    sweep_rows = []
    for t in thresholds:
        r = evaluate(matched, ground_truth, threshold=t)
        sweep_rows.append({"run_name": run, **r})

    sweep_df = pd.DataFrame(sweep_rows)

    # --- Notable threshold points ---
    best_f1_row = sweep_df.loc[sweep_df["f1"].idxmax()]

    sweep_df["pr_diff"] = (sweep_df["precision"] - sweep_df["recall"]).abs()
    crossover_row = sweep_df.loc[sweep_df["pr_diff"].idxmin()]

    sweep_df["three_way_spread"] = (
        sweep_df[["precision", "recall", "f1"]].max(axis=1)
        - sweep_df[["precision", "recall", "f1"]].min(axis=1)
    )
    three_way_row = sweep_df.loc[sweep_df["three_way_spread"].idxmin()]

    # --- Average precision (sklearn PR curve) ---
    pr_df = ground_truth.merge(
        matched[["target_row_id", "candidate_row_id", "overall_score"]],
        on=["target_row_id", "candidate_row_id"],
        how="left",
    )
    pr_df["overall_score"] = pr_df["overall_score"].fillna(0.0)
    ap = average_precision_score(pr_df["actual_match"], pr_df["overall_score"])

    # --- Summary row ---
    summary = {
        "run_name":              run,
        "n_gold_pairs":          len(ground_truth),
        "n_true_matches":        int(n_true),
        "n_false_matches":       int(n_false),
        "avg_precision":         round(ap, 4),
        "best_f1_threshold":     best_f1_row["threshold"],
        "best_f1":               best_f1_row["f1"],
        "best_f1_precision":     best_f1_row["precision"],
        "best_f1_recall":        best_f1_row["recall"],
        "crossover_threshold":   crossover_row["threshold"],
        "crossover_precision":   crossover_row["precision"],
        "crossover_recall":      crossover_row["recall"],
        "crossover_f1":          crossover_row["f1"],
        "three_way_threshold":   three_way_row["threshold"],
        "three_way_precision":   three_way_row["precision"],
        "three_way_recall":      three_way_row["recall"],
        "three_way_f1":          three_way_row["f1"],
    }

    # --- Optional fixed-threshold block ---
    if args.threshold is not None:
        ft = round(args.threshold, 4)
        # If ft falls within the sweep, pull from there to avoid recomputing;
        # otherwise evaluate fresh (handles out-of-sweep values).
        sweep_match = sweep_df[sweep_df["threshold"] == ft]
        if not sweep_match.empty:
            fr = sweep_match.iloc[0]
        else:
            fr = pd.Series(evaluate(matched, ground_truth, threshold=ft))
        summary.update({
            "fixed_threshold":  ft,
            "fixed_precision":  fr["precision"],
            "fixed_recall":     fr["recall"],
            "fixed_f1":         fr["f1"],
            "fixed_n_tp":       int(fr["n_tp"]),
            "fixed_n_fp":       int(fr["n_fp"]),
            "fixed_n_fn":       int(fr["n_fn"]),
            "fixed_n_tn":       int(fr["n_tn"]),
        })

    summary_df = pd.DataFrame([summary])

    # --- Drop internal helper columns before saving sweep ---
    sweep_out = sweep_df.drop(columns=["pr_diff", "three_way_spread"], errors="ignore")

    # --- Write outputs ---
    sweep_path   = os.path.join(args.out_dir, f"{run}_sweep.csv")
    summary_path = os.path.join(args.out_dir, f"{run}_summary.csv")

    sweep_out.to_csv(sweep_path,   index=False)
    summary_df.to_csv(summary_path, index=False)

    print(f"\n[{run}] Results written:")
    print(f"  Sweep:   {sweep_path}")
    print(f"  Summary: {summary_path}")

    # --- Console summary ---
    print(f"\n{'='*50}")
    print(f"RUN: {run}")
    print(f"{'='*50}")
    print(f"  Average Precision (AP):  {ap:.4f}")
    print(f"  Best F1:  {best_f1_row['f1']}  "
          f"@ threshold {best_f1_row['threshold']}  "
          f"(P={best_f1_row['precision']}, R={best_f1_row['recall']})")
    print(f"  P/R crossover:  threshold {crossover_row['threshold']}  "
          f"(P={crossover_row['precision']}, R={crossover_row['recall']}, "
          f"F1={crossover_row['f1']})")
    print(f"  3-way closest:  threshold {three_way_row['threshold']}  "
          f"(P={three_way_row['precision']}, R={three_way_row['recall']}, "
          f"F1={three_way_row['f1']})")
    if args.threshold is not None:
        ft = round(args.threshold, 4)
        print(f"  Fixed threshold {ft}:  "
              f"P={summary['fixed_precision']}  "
              f"R={summary['fixed_recall']}  "
              f"F1={summary['fixed_f1']}  "
              f"(TP={summary['fixed_n_tp']}, FP={summary['fixed_n_fp']}, "
              f"FN={summary['fixed_n_fn']}, TN={summary['fixed_n_tn']})")
    print()


if __name__ == "__main__":
    main()