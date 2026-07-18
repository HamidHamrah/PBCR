from __future__ import annotations

import argparse
import math
import re
import time
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.ticker import PercentFormatter
import pandas as pd

TIMES_NEW_ROMAN_FONT_PATHS = (
    "/usr/share/fonts/truetype/msttcorefonts/Times_New_Roman.ttf",
    "/usr/share/fonts/truetype/msttcorefonts/Times_New_Roman_Bold.ttf",
    "/usr/share/fonts/truetype/msttcorefonts/Times_New_Roman_Italic.ttf",
    "/usr/share/fonts/truetype/msttcorefonts/Times_New_Roman_Bold_Italic.ttf",
    "/usr/share/fonts/truetype/msttcorefonts/times.ttf",
    "/usr/share/fonts/truetype/msttcorefonts/timesbd.ttf",
    "/usr/share/fonts/truetype/msttcorefonts/timesi.ttf",
    "/usr/share/fonts/truetype/msttcorefonts/timesbi.ttf",
    "/Library/Fonts/Times New Roman.ttf",
    "/Library/Fonts/Times New Roman Bold.ttf",
    "/Library/Fonts/Times New Roman Italic.ttf",
    "/Library/Fonts/Times New Roman Bold Italic.ttf",
    "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
    "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf",
    "/System/Library/Fonts/Supplemental/Times New Roman Italic.ttf",
    "/System/Library/Fonts/Supplemental/Times New Roman Bold Italic.ttf",
)


def configure_plot_fonts() -> None:
    for font_path in TIMES_NEW_ROMAN_FONT_PATHS:
        path = Path(font_path)
        if not path.exists():
            continue
        try:
            font_manager.fontManager.addfont(str(path))
        except RuntimeError:
            continue

    available_font_names = {font.name for font in font_manager.fontManager.ttflist}
    if "Times New Roman" in available_font_names:
        plt.rcParams.update(
            {
                "pdf.fonttype": 42,
                "ps.fonttype": 42,
                "font.family": ["Times New Roman"],
                "font.serif": ["Times New Roman"],
                "mathtext.fontset": "custom",
                "mathtext.rm": "Times New Roman",
                "mathtext.it": "Times New Roman:italic",
                "mathtext.bf": "Times New Roman:bold",
            }
        )
    else:
        plt.rcParams.update(
            {
                "pdf.fonttype": 42,
                "ps.fonttype": 42,
                "font.family": ["STIXGeneral"],
                "font.serif": ["STIXGeneral", "Times", "DejaVu Serif"],
                "mathtext.fontset": "stix",
            }
        )


configure_plot_fonts()

from pbcr_threshold_sweep import (
    format_pct,
    plot_tradeoff_scatter,
    resolve_batch_root,
    run_pbcr_configuration,
    run_snapshot_for_subject,
    summarize_snapshot,
)
from run_all_policies import (
    BASE_DIR,
    RESULTS_DIR,
    build_shared_candidate_snapshot,
    ensure_router_inventory,
    reset_lab,
)


HMAX_RESULTS_DIR = RESULTS_DIR / "pbcr_hmax_sweeps"
DEFAULT_HMAX_VALUES = [2, 3, 4, 5, 6]
DEFAULT_PER_HOP_GAIN = 0.07
DEFAULT_HMAX = 3


def parse_hmax_list(raw_value: str) -> list[int]:
    values = []
    for part in raw_value.split(","):
        token = part.strip()
        if not token:
            continue
        value = int(token)
        if value < 0:
            raise ValueError("h_max values must be non-negative integers.")
        values.append(value)
    normalized = sorted(set(values))
    if not normalized:
        raise ValueError("At least one h_max value must be provided.")
    return normalized


def build_batch_name(user_supplied: str | None) -> str:
    if user_supplied:
        return user_supplied
    return datetime.now().strftime("pbcr_hmax_sweep_%Y-%m-%d_%H%M%S")


def format_subject_label(h_max: int) -> str:
    return f"pbcr_hmax_{h_max}"


def parse_subject_label(label: str) -> int:
    match = re.fullmatch(r"pbcr_hmax_(\d+)", label)
    if match is None:
        raise ValueError(f"Unrecognized PBCR h_max label: {label}")
    return int(match.group(1))


def plot_metric_curve(
    summary_df: pd.DataFrame,
    *,
    metric_column: str,
    ylabel: str,
    title: str,
    output_path: Path,
    y_as_percent: bool = False,
) -> Path:
    ordered_df = summary_df.sort_values("h_max")

    figure, axis = plt.subplots(figsize=(8.5, 5.8))
    axis.plot(
        ordered_df["h_max"],
        ordered_df[metric_column],
        marker="o",
        linewidth=2,
        color="#0B6E4F",
    )

    default_row = ordered_df[ordered_df["is_default"]]
    if not default_row.empty:
        axis.scatter(
            default_row["h_max"],
            default_row[metric_column],
            s=170,
            marker="*",
            color="#C65D00",
            edgecolor="black",
            linewidth=0.6,
            zorder=3,
            label=f"Current default h_max = {DEFAULT_HMAX}",
        )
        axis.legend(loc="best")

    axis.set_title(title)
    axis.set_xlabel("Maximum extra-hop budget (h_max)")
    axis.set_ylabel(ylabel)
    axis.set_xticks(ordered_df["h_max"])
    if y_as_percent:
        axis.yaxis.set_major_formatter(PercentFormatter())
    axis.grid(alpha=0.25)
    figure.tight_layout()
    figure.savefig(output_path, format="pdf")
    plt.close(figure)
    return output_path


def write_report(
    *,
    output_path: Path,
    baseline_summary: dict[str, float],
    summary_df: pd.DataFrame,
    per_hop_gain: float,
) -> None:
    best_carbon = summary_df.sort_values(
        ["carbon_reduction_pct", "hop_increase_pct_vs_bgp", "latency_change_pct_vs_bgp"],
        ascending=[False, True, True],
    ).iloc[0]
    best_hop = summary_df.sort_values(
        ["hop_increase_pct_vs_bgp", "latency_change_pct_vs_bgp", "carbon_reduction_pct"],
        ascending=[True, True, False],
    ).iloc[0]
    default_row = summary_df[summary_df["is_default"]].iloc[0]

    lines = [
        "# PBCR h_max Sweep",
        "",
        "- Goal: compare PBCR across different maximum extra-hop budgets (`h_max`).",
        f"- Carbon-gain rule: each extra hop must buy at least {format_pct(per_hop_gain)} more carbon reduction than the shortest-hop path.",
        f"- Baseline total TCIM: {baseline_summary['total_tcim']:.0f}",
        f"- Baseline average path hops: {baseline_summary['average_path_hops']:.4f}",
        f"- Baseline average latency: {baseline_summary['average_latency_avg']:.4f}",
        "",
        "## Best Carbon Reduction",
        "",
        f"- h_max: {int(best_carbon['h_max'])}",
        f"- Carbon reduction vs BGP: {best_carbon['carbon_reduction_pct']:.4f}%",
        f"- Hop increase vs BGP: {best_carbon['hop_increase_pct_vs_bgp']:.4f}% "
        f"({best_carbon['hop_increase_vs_bgp']:.4f} hops)",
        f"- Latency change vs BGP: {best_carbon['latency_change_pct_vs_bgp']:.4f}% "
        f"({best_carbon['latency_change_vs_bgp']:.4f})",
        "",
        "## Lowest Hop Penalty",
        "",
        f"- h_max: {int(best_hop['h_max'])}",
        f"- Carbon reduction vs BGP: {best_hop['carbon_reduction_pct']:.4f}%",
        f"- Hop increase vs BGP: {best_hop['hop_increase_pct_vs_bgp']:.4f}% "
        f"({best_hop['hop_increase_vs_bgp']:.4f} hops)",
        f"- Latency change vs BGP: {best_hop['latency_change_pct_vs_bgp']:.4f}% "
        f"({best_hop['latency_change_vs_bgp']:.4f})",
        "",
        f"## Current Default (h_max = {DEFAULT_HMAX})",
        "",
        f"- Carbon reduction vs BGP: {default_row['carbon_reduction_pct']:.4f}%",
        f"- Hop increase vs BGP: {default_row['hop_increase_pct_vs_bgp']:.4f}% "
        f"({default_row['hop_increase_vs_bgp']:.4f} hops)",
        f"- Latency change vs BGP: {default_row['latency_change_pct_vs_bgp']:.4f}% "
        f"({default_row['latency_change_vs_bgp']:.4f})",
        "",
        "## Sweep Summary",
        "",
        "| h_max | Carbon Reduction vs BGP (%) | Hop Increase vs BGP (%) | Hop Increase vs BGP (hops) | Latency Change vs BGP (%) | Latency Change vs BGP | Total TCIM |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for _, row in summary_df.sort_values("h_max").iterrows():
        lines.append(
            "| "
            + f"{int(row['h_max'])} | "
            + f"{row['carbon_reduction_pct']:.4f} | "
            + f"{row['hop_increase_pct_vs_bgp']:.4f} | "
            + f"{row['hop_increase_vs_bgp']:.4f} | "
            + f"{row['latency_change_pct_vs_bgp']:.4f} | "
            + f"{row['latency_change_vs_bgp']:.4f} | "
            + f"{row['total_tcim']:.0f} |"
        )

    output_path.write_text("\n".join(lines) + "\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run PBCR with different h_max values under a generalized per-hop carbon-gain rule."
        )
    )
    parser.add_argument(
        "--batch-name",
        help="Folder name under results/pbcr_hmax_sweeps/. Defaults to a timestamped name.",
    )
    parser.add_argument(
        "--h-max-values",
        default=",".join(str(value) for value in DEFAULT_HMAX_VALUES),
        help="Comma-separated list of h_max values to test. Example: 2,3,4,5,6",
    )
    parser.add_argument(
        "--per-hop-gain",
        type=float,
        default=DEFAULT_PER_HOP_GAIN,
        help=(
            "Carbon-gain ratio required per extra hop. "
            "Example: 0.07 means +3 hops requires at least 21%% carbon reduction."
        ),
    )
    parser.add_argument(
        "--baseline-wait",
        type=int,
        default=120,
        help="Seconds to wait after each clean lab start before collecting or applying policies.",
    )
    parser.add_argument(
        "--policy-wait",
        type=int,
        default=90,
        help="Seconds to wait after applying each PBCR configuration before snapshotting.",
    )
    parser.add_argument(
        "--parent-dir",
        default=str(HMAX_RESULTS_DIR),
        help="Directory where the sweep batch should be created.",
    )
    parser.add_argument(
        "--hop-regret-weight",
        type=float,
        help="Optional override for PBCR's hop-regret weight.",
    )
    parser.add_argument(
        "--analyze-only",
        action="store_true",
        help="Do not rerun the experiments. Recompute the summary/report/plots from an existing sweep batch.",
    )
    return parser.parse_args()


def build_summary_rows(
    *,
    baseline_summary: dict[str, float],
    h_max_values: list[int],
    configs_dir: Path,
) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for h_max in h_max_values:
        config_dir = configs_dir / format_subject_label(h_max)
        if not config_dir.exists():
            raise FileNotFoundError(f"Missing configuration folder for h_max={h_max}: {config_dir}")

        summary = summarize_snapshot(config_dir)

        if baseline_summary["total_tcim"] == 0:
            carbon_reduction_pct = math.nan
        else:
            carbon_reduction_pct = (
                (baseline_summary["total_tcim"] - summary["total_tcim"])
                / baseline_summary["total_tcim"]
            ) * 100.0

        hop_increase_vs_bgp = summary["average_path_hops"] - baseline_summary["average_path_hops"]
        if baseline_summary["average_path_hops"] == 0:
            hop_increase_pct_vs_bgp = math.nan
        else:
            hop_increase_pct_vs_bgp = (
                hop_increase_vs_bgp / baseline_summary["average_path_hops"]
            ) * 100.0

        latency_change_vs_bgp = (
            summary["average_latency_avg"] - baseline_summary["average_latency_avg"]
        )
        if baseline_summary["average_latency_avg"] == 0:
            latency_change_pct_vs_bgp = math.nan
        else:
            latency_change_pct_vs_bgp = (
                latency_change_vs_bgp / baseline_summary["average_latency_avg"]
            ) * 100.0

        rows.append(
            {
                "config_key": format_subject_label(h_max),
                "threshold_label": f"h_max = {h_max}",
                "h_max": h_max,
                "route_count": summary["route_count"],
                "total_tcim": summary["total_tcim"],
                "carbon_reduction_pct": carbon_reduction_pct,
                "average_path_hops": summary["average_path_hops"],
                "hop_increase_vs_bgp": hop_increase_vs_bgp,
                "hop_increase_pct_vs_bgp": hop_increase_pct_vs_bgp,
                "average_latency_avg": summary["average_latency_avg"],
                "latency_change_vs_bgp": latency_change_vs_bgp,
                "latency_change_pct_vs_bgp": latency_change_pct_vs_bgp,
                "is_default": h_max == DEFAULT_HMAX,
            }
        )

    return pd.DataFrame(rows).sort_values("h_max").reset_index(drop=True)


def infer_hmax_values(configs_dir: Path) -> list[int]:
    values: list[int] = []
    for path in configs_dir.iterdir():
        if not path.is_dir():
            continue
        try:
            values.append(parse_subject_label(path.name))
        except ValueError:
            continue

    if not values:
        raise FileNotFoundError(f"No PBCR h_max configuration folders were found under {configs_dir}")

    return sorted(set(values))


def write_analysis_outputs(
    *,
    batch_root: Path,
    baseline_summary: dict[str, float],
    summary_df: pd.DataFrame,
    per_hop_gain: float,
) -> None:
    analysis_dir = batch_root / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)

    summary_path = analysis_dir / "pbcr_hmax_sweep_summary.csv"
    report_path = analysis_dir / "pbcr_hmax_sweep_report.md"
    carbon_hop_plot_path = analysis_dir / "pbcr_hmax_carbon_vs_hop_tradeoff.pdf"
    carbon_latency_plot_path = analysis_dir / "pbcr_hmax_carbon_vs_latency_tradeoff.pdf"
    carbon_curve_path = analysis_dir / "pbcr_hmax_carbon_reduction_curve.pdf"
    hop_curve_path = analysis_dir / "pbcr_hmax_hop_increase_curve.pdf"
    latency_curve_path = analysis_dir / "pbcr_hmax_latency_change_curve.pdf"

    summary_df.to_csv(summary_path, index=False)
    write_report(
        output_path=report_path,
        baseline_summary=baseline_summary,
        summary_df=summary_df,
        per_hop_gain=per_hop_gain,
    )
    plot_tradeoff_scatter(
        summary_df,
        x_column="hop_increase_pct_vs_bgp",
        x_label="Average hop increase (%)",
        output_path=carbon_hop_plot_path,
        title=None,
        x_as_percent=True,
        show_bgp_baseline=False,
        y_limits=(15, 25),
        axis_label_size=16,
        tick_label_size=15,
        annotation_size=13,
    )
    plot_tradeoff_scatter(
        summary_df,
        x_column="latency_change_pct_vs_bgp",
        x_label="Average latency change (%)",
        output_path=carbon_latency_plot_path,
        title=None,
        x_as_percent=True,
        show_bgp_baseline=False,
        y_limits=(15, 25),
        axis_label_size=16,
        tick_label_size=15,
        annotation_size=13,
    )
    plot_metric_curve(
        summary_df,
        metric_column="carbon_reduction_pct",
        ylabel="Carbon reduction vs BGP (%)",
        title="PBCR h_max Sweep: Carbon Reduction by h_max",
        output_path=carbon_curve_path,
        y_as_percent=True,
    )
    plot_metric_curve(
        summary_df,
        metric_column="hop_increase_pct_vs_bgp",
        ylabel="Hop increase vs BGP (%)",
        title="PBCR h_max Sweep: Hop Increase by h_max",
        output_path=hop_curve_path,
        y_as_percent=True,
    )
    plot_metric_curve(
        summary_df,
        metric_column="latency_change_pct_vs_bgp",
        ylabel="Latency change vs BGP (%)",
        title="PBCR h_max Sweep: Latency Change by h_max",
        output_path=latency_curve_path,
        y_as_percent=True,
    )

    print(f"Summary CSV: {summary_path}")
    print(f"Report: {report_path}")
    print(f"Carbon vs hop plot: {carbon_hop_plot_path}")
    print(f"Carbon vs latency plot: {carbon_latency_plot_path}")
    print(f"Carbon reduction curve: {carbon_curve_path}")
    print(f"Hop increase curve: {hop_curve_path}")
    print(f"Latency change curve: {latency_curve_path}")


def main() -> None:
    args = parse_args()
    parent_dir = Path(args.parent_dir).expanduser()
    if not parent_dir.is_absolute():
        parent_dir = (BASE_DIR / parent_dir).resolve()

    if args.analyze_only:
        if not args.batch_name:
            raise ValueError("--analyze-only requires --batch-name pointing to an existing sweep batch.")
        batch_root = resolve_batch_root(args.batch_name, parent_dir=parent_dir)
        if not batch_root.exists():
            raise FileNotFoundError(f"Sweep batch not found: {batch_root}")
        baseline_dir = batch_root / "baseline_run"
        configs_dir = batch_root / "configs"
        if not baseline_dir.exists() or not configs_dir.exists():
            raise FileNotFoundError(
                f"Expected baseline_run/ and configs/ inside {batch_root}, but one or both are missing."
            )

        baseline_summary = summarize_snapshot(baseline_dir)
        h_max_values = infer_hmax_values(configs_dir)
        summary_df = build_summary_rows(
            baseline_summary=baseline_summary,
            h_max_values=h_max_values,
            configs_dir=configs_dir,
        )

        print(f"Re-analyzing existing PBCR h_max sweep batch: {batch_root}")
        print("h_max values found: " + ", ".join(str(value) for value in h_max_values))
        write_analysis_outputs(
            batch_root=batch_root,
            baseline_summary=baseline_summary,
            summary_df=summary_df,
            per_hop_gain=args.per_hop_gain,
        )
        print("\nPBCR h_max sweep analysis refresh complete.")
        return

    h_max_values = parse_hmax_list(args.h_max_values)
    batch_name = build_batch_name(args.batch_name)
    batch_root = parent_dir / batch_name
    if batch_root.exists():
        raise FileExistsError(f"Batch folder already exists: {batch_root}")

    analysis_dir = batch_root / "analysis"
    configs_dir = batch_root / "configs"
    baseline_dir = batch_root / "baseline_run"
    candidate_snapshot_path = batch_root / "shared_candidate_snapshot.json"

    baseline_dir.mkdir(parents=True, exist_ok=False)
    configs_dir.mkdir(parents=True, exist_ok=True)
    analysis_dir.mkdir(parents=True, exist_ok=True)

    print(f"Writing PBCR h_max sweep batch to: {batch_root}")
    print("h_max values: " + ", ".join(str(value) for value in h_max_values))
    print(
        "Per-hop carbon-gain rule: each extra hop must buy at least "
        f"{format_pct(args.per_hop_gain)} carbon reduction."
    )

    ensure_router_inventory()

    print("\n=== Baseline BGP ===")
    reset_lab(show_info=True)
    print(f"Waiting {args.baseline_wait}s for baseline convergence...")
    time.sleep(args.baseline_wait)
    build_shared_candidate_snapshot(candidate_snapshot_path)
    run_snapshot_for_subject("baseline", baseline_dir)
    baseline_summary = summarize_snapshot(baseline_dir)

    for h_max in h_max_values:
        config_dir = configs_dir / format_subject_label(h_max)
        config_dir.mkdir(parents=True, exist_ok=True)

        print(f"\n=== PBCR h_max test: {h_max} extra hops ===")
        reset_lab(show_info=False)
        print(f"Waiting {args.baseline_wait}s for clean baseline convergence...")
        time.sleep(args.baseline_wait)
        run_pbcr_configuration(
            candidate_snapshot_path=candidate_snapshot_path,
            one_hop_gain=0.0,
            two_hop_gain=0.0,
            three_hop_gain=None,
            per_hop_gain=args.per_hop_gain,
            max_extra_hops=h_max,
            hop_regret_weight=args.hop_regret_weight,
            policy_wait=args.policy_wait,
            destination=config_dir,
        )

    summary_df = build_summary_rows(
        baseline_summary=baseline_summary,
        h_max_values=h_max_values,
        configs_dir=configs_dir,
    )
    write_analysis_outputs(
        batch_root=batch_root,
        baseline_summary=baseline_summary,
        summary_df=summary_df,
        per_hop_gain=args.per_hop_gain,
    )

    print("\nPBCR h_max sweep complete.")


if __name__ == "__main__":
    main()
