from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from repeated_run_analysis import (
    POLICY_SPECS,
    list_complete_runs,
    load_policy_frame,
    parse_as_path_value,
    resolve_runs_root,
    stringify_as_path,
)


KEY_COLUMNS = ["router_name", "src_as", "dst_as", "dst_ip"]


def load_policy_route_frame(run_dir: Path, policy_key: str, directory_name: str) -> pd.DataFrame:
    frame = load_policy_frame(run_dir / directory_name).copy()
    missing = {"router_name", "src_as", "dst_as", "dst_ip", "as_path", "path_hops", "tcim"} - set(frame.columns)
    if missing:
        raise KeyError(
            f"Missing required columns in {run_dir / directory_name}: {', '.join(sorted(missing))}"
        )

    frame["as_path_tuple"] = frame["as_path"].apply(parse_as_path_value)
    frame["as_path_text"] = frame["as_path_tuple"].apply(stringify_as_path)

    keep_columns = KEY_COLUMNS + ["as_path_text", "path_hops", "tcim"]
    if "latency_avg" in frame.columns:
        keep_columns.append("latency_avg")

    frame = frame[keep_columns].copy()
    rename_map = {
        "as_path_text": f"as_path_{policy_key}",
        "path_hops": f"path_hops_{policy_key}",
        "tcim": f"tcim_{policy_key}",
    }
    if "latency_avg" in frame.columns:
        rename_map["latency_avg"] = f"latency_avg_{policy_key}"

    return frame.rename(columns=rename_map)


def build_run_comparison(run_dir: Path, run_index: int) -> pd.DataFrame:
    merged: pd.DataFrame | None = None

    for spec in POLICY_SPECS:
        policy_frame = load_policy_route_frame(run_dir, spec.key, spec.directory_name)
        if merged is None:
            merged = policy_frame
        else:
            merged = merged.merge(policy_frame, on=KEY_COLUMNS, how="inner")

    if merged is None:
        raise ValueError(f"Could not load policy outputs from {run_dir}")

    merged["run_name"] = run_dir.name
    merged["run_index"] = run_index

    path_columns = [f"as_path_{spec.key}" for spec in POLICY_SPECS]
    merged["distinct_path_count"] = merged[path_columns].apply(lambda row: len(set(row)), axis=1)
    merged["all_paths_distinct"] = merged["distinct_path_count"] == len(POLICY_SPECS)

    merged["pbcr_carbon_gain_vs_bgp"] = merged["tcim_bgp"] - merged["tcim_pbcr"]
    merged["pbcr_hop_advantage_vs_lcb"] = merged["path_hops_lcb"] - merged["path_hops_pbcr"]
    merged["pbcr_hop_advantage_total"] = merged["pbcr_hop_advantage_vs_lcb"]
    merged["pbcr_carbon_gap_vs_best_green"] = merged["tcim_pbcr"] - merged["tcim_lcb"]

    merged["pbcr_beats_bgp_on_carbon"] = merged["pbcr_carbon_gain_vs_bgp"] > 0
    merged["pbcr_beats_lcb_on_hops"] = merged["pbcr_hop_advantage_vs_lcb"] > 0
    merged["pbcr_good_tradeoff"] = (
        merged["pbcr_beats_bgp_on_carbon"] & merged["pbcr_beats_lcb_on_hops"]
    )

    # Higher is better for finding a clean PBCR-vs-others example.
    merged["presentability_score"] = (
        merged["all_paths_distinct"].astype(int) * 1000
        + merged["pbcr_good_tradeoff"].astype(int) * 500
        + merged["pbcr_hop_advantage_total"] * 100
        + merged["pbcr_carbon_gain_vs_bgp"] * 0.1
        - merged["pbcr_carbon_gap_vs_best_green"] * 0.1
    )

    return merged


def collect_candidates(runs_root: Path) -> pd.DataFrame:
    run_dirs, warnings = list_complete_runs(runs_root)
    if warnings:
        for warning in warnings:
            print(f"[warning] {warning}")
    if not run_dirs:
        raise FileNotFoundError(f"No completed policy runs found under {runs_root}")

    frames = [build_run_comparison(run_dir, idx) for idx, run_dir in enumerate(run_dirs, start=1)]
    combined = pd.concat(frames, ignore_index=True)
    combined = combined.sort_values(
        by=[
            "all_paths_distinct",
            "pbcr_good_tradeoff",
            "presentability_score",
            "pbcr_hop_advantage_total",
            "pbcr_carbon_gain_vs_bgp",
        ],
        ascending=[False, False, False, False, False],
    ).reset_index(drop=True)
    return combined


def describe_best_example(row: pd.Series) -> str:
    return (
        f"Run `{row['run_name']}` route `{row['dst_ip']}` from AS `{row['src_as']}` to AS `{row['dst_as']}` "
        f"on router `{row['router_name']}` is a strong PBCR example. "
        f"BGP chose `{row['as_path_bgp']}` (TCIM {row['tcim_bgp']:.0f}, hops {row['path_hops_bgp']:.0f}), "
        f"LCB chose `{row['as_path_lcb']}` (TCIM {row['tcim_lcb']:.0f}, hops {row['path_hops_lcb']:.0f}), "
        f"and PBCR chose `{row['as_path_pbcr']}` (TCIM {row['tcim_pbcr']:.0f}, hops {row['path_hops_pbcr']:.0f}). "
        f"That means PBCR saves {row['pbcr_carbon_gain_vs_bgp']:.0f} TCIM units versus BGP while using "
        f"{row['pbcr_hop_advantage_vs_lcb']:.0f} fewer hops than LCB."
    )


def write_outputs(output_dir: Path, candidates: pd.DataFrame, top_n: int) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)

    top_candidates = candidates.head(top_n).copy()
    csv_path = output_dir / "pbcr_distinct_route_candidates.csv"
    top_candidates.to_csv(csv_path, index=False)

    if candidates.empty:
        markdown = "# PBCR Distinct-Route Example\n\nNo route candidates were found.\n"
    else:
        best = candidates.iloc[0]
        markdown = "\n".join(
            [
                "# PBCR Distinct-Route Example",
                "",
                describe_best_example(best),
                "",
                "## Top Candidate Metrics",
                "",
                f"- `all_paths_distinct`: {bool(best['all_paths_distinct'])}",
                f"- `pbcr_good_tradeoff`: {bool(best['pbcr_good_tradeoff'])}",
                f"- `pbcr_carbon_gain_vs_bgp`: {best['pbcr_carbon_gain_vs_bgp']:.0f}",
                f"- `pbcr_hop_advantage_vs_lcb`: {best['pbcr_hop_advantage_vs_lcb']:.0f}",
                f"- `pbcr_carbon_gap_vs_best_green`: {best['pbcr_carbon_gap_vs_best_green']:.0f}",
                "",
                "## Files",
                "",
                f"- Full candidate table: `{csv_path.name}`",
            ]
        )

    md_path = output_dir / "pbcr_distinct_route_example.md"
    md_path.write_text(markdown)
    return csv_path, md_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Find route-level examples where the policies choose different paths and PBCR has a strong trade-off story."
    )
    parser.add_argument("runs_root", help="Batch root or run root containing baseline_run/gps_run/pbcr_run")
    parser.add_argument("--top", type=int, default=10, help="Number of top candidate rows to save (default: 10)")
    parser.add_argument(
        "--output-dir",
        help="Optional output directory. Defaults to <runs_root>/analysis/route_examples",
    )
    args = parser.parse_args()

    runs_root = resolve_runs_root(args.runs_root)
    candidates = collect_candidates(runs_root)

    strict_candidates = candidates[
        candidates["all_paths_distinct"] & candidates["pbcr_good_tradeoff"]
    ].copy()
    if strict_candidates.empty:
        strict_candidates = candidates[candidates["all_paths_distinct"]].copy()
    if strict_candidates.empty:
        strict_candidates = candidates.copy()

    output_dir = (
        Path(args.output_dir).expanduser().resolve()
        if args.output_dir
        else (runs_root / "analysis" / "route_examples")
    )
    csv_path, md_path = write_outputs(output_dir, strict_candidates, args.top)

    if strict_candidates.empty:
        print("No route candidates found.")
        return

    best = strict_candidates.iloc[0]
    print(describe_best_example(best))
    print(f"\nWrote: {csv_path}")
    print(f"Wrote: {md_path}")


if __name__ == "__main__":
    main()
