from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from repeated_run_analysis import analyze_runs
from run_all_policies import RUNS_DIR, execute_policy_suite


def build_batch_name(user_supplied: str | None) -> str:
    if user_supplied:
        return user_supplied
    return datetime.now().strftime("batch_%Y-%m-%d_%H%M%S")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Repeat the full GEANT policy experiment until the cumulative average carbon reduction stabilizes."
        )
    )
    parser.add_argument(
        "--batch-name",
        help=(
            "Folder name under results/N_runs/ that will contain run_001, run_002, ... "
            "Defaults to a timestamped batch name."
        ),
    )
    parser.add_argument(
        "--max-runs",
        type=int,
        default=10,
        help="Maximum number of full 4-policy experiment runs to collect.",
    )
    parser.add_argument(
        "--min-runs",
        type=int,
        default=5,
        help="Do not stop for convergence before this many runs are available.",
    )
    parser.add_argument(
        "--baseline-wait",
        type=int,
        default=120,
        help="Seconds to wait after a clean lab start before taking the baseline snapshot.",
    )
    parser.add_argument(
        "--policy-wait",
        type=int,
        default=90,
        help="Seconds to wait after applying each policy before snapshotting.",
    )
    parser.add_argument(
        "--change-threshold",
        type=float,
        default=0.01,
        help="Maximum allowed relative change between cumulative average carbon reductions at n-1 and n.",
    )
    parser.add_argument(
        "--cv-threshold",
        type=float,
        default=0.05,
        help="Maximum allowed cumulative coefficient of variation.",
    )
    parser.add_argument(
        "--patience",
        type=int,
        default=1,
        help="Require this many consecutive stable points from the chosen n onward.",
    )
    parser.add_argument(
        "--pbcr-max-extra-hops",
        type=int,
        help="Optional PBCR override for h_max.",
    )
    parser.add_argument(
        "--pbcr-one-hop-gain",
        type=float,
        help="Optional PBCR override for the +1-hop carbon-gain threshold.",
    )
    parser.add_argument(
        "--pbcr-two-hop-gain",
        type=float,
        help="Optional PBCR override for the +2-hop carbon-gain threshold.",
    )
    parser.add_argument(
        "--pbcr-per-hop-gain",
        type=float,
        help="Optional generalized PBCR rule: required carbon gain per extra hop.",
    )
    parser.add_argument(
        "--pbcr-hop-regret-weight",
        type=float,
        help="Optional PBCR override for the hop-regret weight.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    batch_name = build_batch_name(args.batch_name)
    batch_root = RUNS_DIR / batch_name

    if batch_root.exists():
        raise FileExistsError(
            f"Batch folder already exists: {batch_root}. Choose a different --batch-name."
        )

    batch_root.mkdir(parents=True, exist_ok=False)
    print(f"Writing repeated-run experiment batch to: {batch_root}")
    batch_config = {
        "max_runs": args.max_runs,
        "min_runs": args.min_runs,
        "baseline_wait": args.baseline_wait,
        "policy_wait": args.policy_wait,
        "change_threshold": args.change_threshold,
        "cv_threshold": args.cv_threshold,
        "patience": args.patience,
        "pbcr_max_extra_hops": args.pbcr_max_extra_hops,
        "pbcr_one_hop_gain": args.pbcr_one_hop_gain,
        "pbcr_two_hop_gain": args.pbcr_two_hop_gain,
        "pbcr_per_hop_gain": args.pbcr_per_hop_gain,
        "pbcr_hop_regret_weight": args.pbcr_hop_regret_weight,
    }
    (batch_root / "batch_config.json").write_text(json.dumps(batch_config, indent=2) + "\n")

    final_result = None
    converged = False

    for run_index in range(1, args.max_runs + 1):
        run_name = f"run_{run_index:03d}"
        print(f"\n=== Collecting {run_name} ===")
        execute_policy_suite(
            run_name=run_name,
            baseline_wait=args.baseline_wait,
            policy_wait=args.policy_wait,
            parent_dir=batch_root,
            pbcr_max_extra_hops=args.pbcr_max_extra_hops,
            pbcr_one_hop_gain=args.pbcr_one_hop_gain,
            pbcr_two_hop_gain=args.pbcr_two_hop_gain,
            pbcr_per_hop_gain=args.pbcr_per_hop_gain,
            pbcr_hop_regret_weight=args.pbcr_hop_regret_weight,
        )

        final_result = analyze_runs(
            batch_root,
            output_dir=batch_root / "analysis",
            min_runs=args.min_runs,
            change_threshold=args.change_threshold,
            cv_threshold=args.cv_threshold,
            patience=args.patience,
        )

        if final_result.recommended_n is None:
            print(
                "Convergence of the cumulative average carbon reduction not reached yet. "
                f"Collected {final_result.total_runs} run(s); need more data."
            )
            continue

        print(
            "Current convergence point: "
            f"n = {final_result.recommended_n} "
            f"(after analyzing {final_result.total_runs} run(s))."
        )

        if final_result.total_runs >= max(args.min_runs, final_result.recommended_n):
            converged = True
            print(
                "Stopping early because the cumulative averages have stabilized "
                f"under the configured thresholds at n = {final_result.recommended_n}."
            )
            break

    if final_result is None:
        raise RuntimeError("No runs were executed.")

    if not converged:
        print(
            "Reached the maximum run budget without satisfying the convergence criteria. "
            f"Collected {final_result.total_runs} run(s)."
        )

    print(f"Analysis outputs: {final_result.output_dir}")
    print(f"Summary report: {final_result.report_path}")


if __name__ == "__main__":
    main()
