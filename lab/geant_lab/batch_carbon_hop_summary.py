from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from repeated_run_analysis import (
    POLICY_SPECS,
    list_complete_runs,
    resolve_runs_root,
    summarize_run,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Summarize a repeated-run batch by summing total TCIM across runs and "
            "reporting carbon reduction plus hop increase versus BGP."
        )
    )
    parser.add_argument(
        "runs_root",
        help=(
            "Path to the repeated-run batch folder, for example "
            "results/N_runs/batch_pbcr_h3_perhop7_30"
        ),
    )
    parser.add_argument(
        "--output-dir",
        help=(
            "Directory for the generated CSV/Markdown summary. "
            "Defaults to <batch>/analysis/."
        ),
    )
    parser.add_argument(
        "--decimals",
        type=int,
        default=4,
        help="Number of decimal places in the printed and saved summary table.",
    )
    return parser.parse_args()


def build_summary_table(run_summary_df: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        run_summary_df.groupby(["policy_key", "policy_label"], dropna=False)
        .agg(
            runs_used=("run_index", "count"),
            total_tcim_across_runs=("total_tcim", "sum"),
            average_path_hops=("average_path_hops", "mean"),
            average_baseline_path_hops=("baseline_average_path_hops", "mean"),
        )
        .reset_index()
    )

    policy_order = {spec.key: index for index, spec in enumerate(POLICY_SPECS)}
    grouped["policy_order"] = grouped["policy_key"].map(policy_order)
    grouped = grouped.sort_values("policy_order").drop(columns="policy_order")

    bgp_tcim_total = float(
        grouped.loc[grouped["policy_key"] == "bgp", "total_tcim_across_runs"].iloc[0]
    )
    bgp_average_hops = float(
        grouped.loc[grouped["policy_key"] == "bgp", "average_path_hops"].iloc[0]
    )

    grouped["carbon_reduction_vs_bgp_pct"] = grouped["total_tcim_across_runs"].apply(
        lambda value: 0.0
        if bgp_tcim_total == 0
        else ((bgp_tcim_total - float(value)) / bgp_tcim_total) * 100.0
    )
    grouped["hop_increase_vs_bgp_hops"] = grouped["average_path_hops"] - bgp_average_hops
    grouped["hop_increase_vs_bgp_pct"] = grouped["hop_increase_vs_bgp_hops"].apply(
        lambda value: 0.0
        if bgp_average_hops == 0
        else (float(value) / bgp_average_hops) * 100.0
    )

    grouped = grouped.rename(
        columns={
            "policy_label": "Policy",
            "runs_used": "Runs Used",
            "total_tcim_across_runs": "Total TCIM Across Runs",
            "average_path_hops": "Average Path Hops",
            "carbon_reduction_vs_bgp_pct": "Carbon Reduction vs BGP (%)",
            "hop_increase_vs_bgp_pct": "Hop Increase vs BGP (%)",
            "hop_increase_vs_bgp_hops": "Hop Increase vs BGP (hops)",
        }
    )

    return grouped[
        [
            "Policy",
            "Runs Used",
            "Total TCIM Across Runs",
            "Carbon Reduction vs BGP (%)",
            "Average Path Hops",
            "Hop Increase vs BGP (%)",
            "Hop Increase vs BGP (hops)",
        ]
    ]


def write_markdown(summary_df: pd.DataFrame, output_path: Path, decimals: int) -> None:
    lines = [
        "# Batch Carbon and Hop Summary",
        "",
        "- Total TCIM is summed across all runs in the batch.",
        "- Hop increase is computed from the batch-average path hops relative to BGP.",
        "",
        "| Policy | Runs Used | Total TCIM Across Runs | Carbon Reduction vs BGP (%) | Average Path Hops | Hop Increase vs BGP (%) | Hop Increase vs BGP (hops) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for _, row in summary_df.iterrows():
        lines.append(
            "| "
            + f"{row['Policy']} | "
            + f"{int(row['Runs Used'])} | "
            + f"{row['Total TCIM Across Runs']:.{decimals}f} | "
            + f"{row['Carbon Reduction vs BGP (%)']:.{decimals}f} | "
            + f"{row['Average Path Hops']:.{decimals}f} | "
            + f"{row['Hop Increase vs BGP (%)']:.{decimals}f} | "
            + f"{row['Hop Increase vs BGP (hops)']:.{decimals}f} |"
        )

    output_path.write_text("\n".join(lines) + "\n")


def main() -> None:
    args = parse_args()
    runs_root = resolve_runs_root(args.runs_root)
    if not runs_root.exists():
        raise FileNotFoundError(f"Batch folder does not exist: {runs_root}")

    output_dir = (
        Path(args.output_dir).expanduser().resolve()
        if args.output_dir
        else runs_root / "analysis"
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    run_dirs, warnings = list_complete_runs(runs_root)
    if not run_dirs:
        raise FileNotFoundError(f"No complete runs were found under {runs_root}")

    run_rows: list[dict[str, object]] = []
    for run_index, run_dir in enumerate(run_dirs, start=1):
        run_rows.extend(summarize_run(run_dir, run_index))

    run_summary_df = pd.DataFrame(run_rows)
    summary_df = build_summary_table(run_summary_df).round(args.decimals)

    csv_path = output_dir / "batch_carbon_hop_summary.csv"
    md_path = output_dir / "batch_carbon_hop_summary.md"
    summary_df.to_csv(csv_path, index=False)
    write_markdown(summary_df, md_path, args.decimals)

    if warnings:
        print("Warnings:")
        for warning in warnings:
            print(f"- {warning}")
        print()

    print(summary_df.to_string(index=False))
    print()
    print(f"Wrote: {csv_path}")
    print(f"Wrote: {md_path}")


if __name__ == "__main__":
    main()
