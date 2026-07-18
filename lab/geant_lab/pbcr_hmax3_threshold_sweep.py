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
    parse_gain_list,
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


HMAX3_RESULTS_DIR = RESULTS_DIR / "pbcr_hmax3_threshold_sweeps"
DEFAULT_GAIN_VALUES = [0.04, 0.05, 0.06, 0.07, 0.08, 0.09]
DEFAULT_HMAX = 3


def build_batch_name(user_supplied: str | None) -> str:
    if user_supplied:
        return user_supplied
    return datetime.now().strftime("pbcr_hmax3_thresholds_%Y-%m-%d_%H%M%S")


def format_subject_label(one_hop_gain: float, two_hop_gain: float, three_hop_gain: float) -> str:
    def compact(value: float) -> str:
        pct = value * 100.0
        if abs(pct - round(pct)) < 1e-9:
            return f"{int(round(pct))}"
        return f"{pct:g}".replace(".", "p")

    return (
        f"pbcr_h1_{compact(one_hop_gain)}"
        f"_h2_{compact(two_hop_gain)}"
        f"_h3_{compact(three_hop_gain)}"
    )


def parse_subject_label(label: str) -> tuple[float, float, float]:
    match = re.fullmatch(r"pbcr_h1_([^_]+)_h2_([^_]+)_h3_([^_]+)", label)
    if match is None:
        raise ValueError(f"Unrecognized PBCR h_max=3 threshold label: {label}")

    def expand(token: str) -> float:
        return float(token.replace("p", ".")) / 100.0

    return expand(match.group(1)), expand(match.group(2)), expand(match.group(3))


def build_threshold_triples(
    one_hop_gains: list[float],
    two_hop_gains: list[float],
    three_hop_gains: list[float],
    *,
    require_monotonic: bool,
) -> list[tuple[float, float, float]]:
    triples = [
        (one_hop_gain, two_hop_gain, three_hop_gain)
        for one_hop_gain in one_hop_gains
        for two_hop_gain in two_hop_gains
        for three_hop_gain in three_hop_gains
        if (not require_monotonic) or (one_hop_gain <= two_hop_gain <= three_hop_gain)
    ]
    if not triples:
        raise ValueError(
            "No valid (+1,+2,+3)-hop threshold combinations were produced."
        )
    return triples


def infer_threshold_triples(configs_dir: Path) -> list[tuple[float, float, float]]:
    triples: list[tuple[float, float, float]] = []
    for path in configs_dir.iterdir():
        if not path.is_dir():
            continue
        try:
            triples.append(parse_subject_label(path.name))
        except ValueError:
            continue

    if not triples:
        raise FileNotFoundError(
            f"No PBCR h_max=3 threshold configuration folders were found under {configs_dir}"
        )

    triples.sort()
    return triples


def build_summary_rows(
    *,
    baseline_summary: dict[str, float],
    threshold_triples: list[tuple[float, float, float]],
    configs_dir: Path,
) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for one_hop_gain, two_hop_gain, three_hop_gain in threshold_triples:
        config_key = format_subject_label(one_hop_gain, two_hop_gain, three_hop_gain)
        config_dir = configs_dir / config_key
        if not config_dir.exists():
            raise FileNotFoundError(
                "Missing configuration folder for thresholds "
                f"{format_pct(one_hop_gain)} / {format_pct(two_hop_gain)} / {format_pct(three_hop_gain)}: "
                f"{config_dir}"
            )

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

        latency_change_vs_bgp = summary["average_latency_avg"] - baseline_summary["average_latency_avg"]
        if baseline_summary["average_latency_avg"] == 0:
            latency_change_pct_vs_bgp = math.nan
        else:
            latency_change_pct_vs_bgp = (
                latency_change_vs_bgp / baseline_summary["average_latency_avg"]
            ) * 100.0

        rows.append(
            {
                "config_key": config_key,
                "threshold_label": (
                    f"{format_pct(one_hop_gain)} / "
                    f"{format_pct(two_hop_gain)} / "
                    f"{format_pct(three_hop_gain)}"
                ),
                "one_hop_gain": one_hop_gain,
                "two_hop_gain": two_hop_gain,
                "three_hop_gain": three_hop_gain,
                "one_hop_gain_pct": one_hop_gain * 100.0,
                "two_hop_gain_pct": two_hop_gain * 100.0,
                "three_hop_gain_pct": three_hop_gain * 100.0,
                "route_count": summary["route_count"],
                "total_tcim": summary["total_tcim"],
                "carbon_reduction_pct": carbon_reduction_pct,
                "average_path_hops": summary["average_path_hops"],
                "hop_increase_vs_bgp": hop_increase_vs_bgp,
                "hop_increase_pct_vs_bgp": hop_increase_pct_vs_bgp,
                "average_latency_avg": summary["average_latency_avg"],
                "latency_change_vs_bgp": latency_change_vs_bgp,
                "latency_change_pct_vs_bgp": latency_change_pct_vs_bgp,
            }
        )

    return pd.DataFrame(rows).sort_values(
        ["one_hop_gain", "two_hop_gain", "three_hop_gain"]
    ).reset_index(drop=True)


def plot_metric_cube(
    summary_df: pd.DataFrame,
    *,
    metric_column: str,
    title: str | None,
    colorbar_label: str,
    output_path: Path,
) -> Path:
    figure = plt.figure(figsize=(9.0, 7.0))
    axis = figure.add_subplot(111, projection="3d")

    scatter = axis.scatter(
        summary_df["one_hop_gain_pct"],
        summary_df["two_hop_gain_pct"],
        summary_df["three_hop_gain_pct"],
        c=summary_df[metric_column],
        cmap="YlGnBu",
        s=110,
        edgecolors="black",
        linewidths=0.4,
    )

    best_row = summary_df.sort_values(
        by=[metric_column, "hop_increase_pct_vs_bgp", "latency_change_pct_vs_bgp"],
        ascending=[False, True, True],
    ).iloc[0]
    axis.scatter(
        [best_row["one_hop_gain_pct"]],
        [best_row["two_hop_gain_pct"]],
        [best_row["three_hop_gain_pct"]],
        color="#E76F00",
        marker="*",
        s=420,
        edgecolors="black",
        linewidths=1.0,
        zorder=5,
        depthshade=False,
    )
    axis.text(
        float(best_row["one_hop_gain_pct"]) + 0.08,
        float(best_row["two_hop_gain_pct"]) + 0.08,
        float(best_row["three_hop_gain_pct"]) + 0.08,
        best_row["threshold_label"],
        fontsize=11,
        fontweight="bold",
        bbox={
            "boxstyle": "round,pad=0.18",
            "facecolor": "white",
            "edgecolor": "none",
            "alpha": 0.85,
        },
    )

    if title:
        axis.set_title(title, fontsize=16, fontweight="bold")
    axis.set_xlabel("+1 hop threshold (%)", fontsize=15, fontweight="bold", labelpad=12)
    axis.set_ylabel("+2 hop threshold (%)", fontsize=15, fontweight="bold", labelpad=12)
    axis.set_zlabel("+3 hop threshold (%)", fontsize=15, fontweight="bold", labelpad=12)
    axis.set_xticks(sorted(summary_df["one_hop_gain_pct"].unique()))
    axis.set_yticks(sorted(summary_df["two_hop_gain_pct"].unique()))
    axis.set_zticks(sorted(summary_df["three_hop_gain_pct"].unique()))
    axis.tick_params(axis="x", labelsize=14, pad=2)
    axis.tick_params(axis="y", labelsize=14, pad=2)
    axis.tick_params(axis="z", labelsize=14, pad=2)
    for tick_label in axis.get_xticklabels() + axis.get_yticklabels() + axis.get_zticklabels():
        tick_label.set_fontweight("bold")

    colorbar = figure.colorbar(scatter, ax=axis, pad=0.08, shrink=0.8)
    colorbar.set_label(colorbar_label, fontsize=15, fontweight="bold")
    colorbar.ax.tick_params(labelsize=14)
    for tick_label in colorbar.ax.get_yticklabels():
        tick_label.set_fontweight("bold")
    figure.tight_layout()
    figure.savefig(output_path, format="pdf")
    plt.close(figure)
    return output_path


def write_report(
    *,
    output_path: Path,
    baseline_summary: dict[str, float],
    summary_df: pd.DataFrame,
) -> None:
    best_carbon = summary_df.sort_values(
        ["carbon_reduction_pct", "hop_increase_pct_vs_bgp", "latency_change_pct_vs_bgp"],
        ascending=[False, True, True],
    ).iloc[0]
    best_hop = summary_df.sort_values(
        ["hop_increase_pct_vs_bgp", "latency_change_pct_vs_bgp", "carbon_reduction_pct"],
        ascending=[True, True, False],
    ).iloc[0]
    best_latency = summary_df.sort_values(
        ["latency_change_pct_vs_bgp", "hop_increase_pct_vs_bgp", "carbon_reduction_pct"],
        ascending=[True, True, False],
    ).iloc[0]

    lines = [
        "# PBCR h_max=3 Threshold Combination Sweep",
        "",
        "- Goal: compare PBCR with `h_max = 3` across independent carbon-gain thresholds for +1, +2, and +3 extra hops.",
        "- Sweep space: threshold combinations from 4% through 9% for each extra-hop count.",
        f"- Baseline total TCIM: {baseline_summary['total_tcim']:.0f}",
        f"- Baseline average path hops: {baseline_summary['average_path_hops']:.4f}",
        f"- Baseline average latency: {baseline_summary['average_latency_avg']:.4f}",
        "",
        "## Best Carbon Reduction",
        "",
        f"- Thresholds (+1 / +2 / +3 hops): {best_carbon['threshold_label']}",
        f"- Carbon reduction vs BGP: {best_carbon['carbon_reduction_pct']:.4f}%",
        f"- Hop increase vs BGP: {best_carbon['hop_increase_pct_vs_bgp']:.4f}% "
        f"({best_carbon['hop_increase_vs_bgp']:.4f} hops)",
        f"- Latency change vs BGP: {best_carbon['latency_change_pct_vs_bgp']:.4f}% "
        f"({best_carbon['latency_change_vs_bgp']:.4f})",
        "",
        "## Lowest Hop Penalty",
        "",
        f"- Thresholds (+1 / +2 / +3 hops): {best_hop['threshold_label']}",
        f"- Carbon reduction vs BGP: {best_hop['carbon_reduction_pct']:.4f}%",
        f"- Hop increase vs BGP: {best_hop['hop_increase_pct_vs_bgp']:.4f}% "
        f"({best_hop['hop_increase_vs_bgp']:.4f} hops)",
        f"- Latency change vs BGP: {best_hop['latency_change_pct_vs_bgp']:.4f}% "
        f"({best_hop['latency_change_vs_bgp']:.4f})",
        "",
        "## Lowest Latency Penalty",
        "",
        f"- Thresholds (+1 / +2 / +3 hops): {best_latency['threshold_label']}",
        f"- Carbon reduction vs BGP: {best_latency['carbon_reduction_pct']:.4f}%",
        f"- Hop increase vs BGP: {best_latency['hop_increase_pct_vs_bgp']:.4f}% "
        f"({best_latency['hop_increase_vs_bgp']:.4f} hops)",
        f"- Latency change vs BGP: {best_latency['latency_change_pct_vs_bgp']:.4f}% "
        f"({best_latency['latency_change_vs_bgp']:.4f})",
        "",
        "## Sweep Summary",
        "",
        "| Thresholds (+1/+2/+3) | Carbon Reduction vs BGP (%) | Hop Increase vs BGP (%) | Hop Increase vs BGP (hops) | Latency Change vs BGP (%) | Latency Change vs BGP | Total TCIM |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for _, row in summary_df.iterrows():
        lines.append(
            "| "
            + f"{row['threshold_label']} | "
            + f"{row['carbon_reduction_pct']:.4f} | "
            + f"{row['hop_increase_pct_vs_bgp']:.4f} | "
            + f"{row['hop_increase_vs_bgp']:.4f} | "
            + f"{row['latency_change_pct_vs_bgp']:.4f} | "
            + f"{row['latency_change_vs_bgp']:.4f} | "
            + f"{row['total_tcim']:.0f} |"
        )

    output_path.write_text("\n".join(lines) + "\n")


def write_analysis_outputs(
    *,
    batch_root: Path,
    baseline_summary: dict[str, float],
    summary_df: pd.DataFrame,
) -> None:
    analysis_dir = batch_root / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)

    summary_path = analysis_dir / "pbcr_hmax3_threshold_sweep_summary.csv"
    report_path = analysis_dir / "pbcr_hmax3_threshold_sweep_report.md"
    carbon_cube_path = analysis_dir / "pbcr_hmax3_carbon_reduction_cube.pdf"
    hop_cube_path = analysis_dir / "pbcr_hmax3_hop_increase_cube.pdf"
    latency_cube_path = analysis_dir / "pbcr_hmax3_latency_change_cube.pdf"

    summary_df.to_csv(summary_path, index=False)
    write_report(output_path=report_path, baseline_summary=baseline_summary, summary_df=summary_df)
    plot_metric_cube(
        summary_df,
        metric_column="carbon_reduction_pct",
        title=None,
        colorbar_label="Carbon reduction vs BGP (%)",
        output_path=carbon_cube_path,
    )
    plot_metric_cube(
        summary_df,
        metric_column="hop_increase_pct_vs_bgp",
        title=None,
        colorbar_label="Hop increase vs BGP (%)",
        output_path=hop_cube_path,
    )
    plot_metric_cube(
        summary_df,
        metric_column="latency_change_pct_vs_bgp",
        title=None,
        colorbar_label="Latency change vs BGP (%)",
        output_path=latency_cube_path,
    )

    print(f"Summary CSV: {summary_path}")
    print(f"Report: {report_path}")
    print(f"Carbon cube: {carbon_cube_path}")
    print(f"Hop cube: {hop_cube_path}")
    print(f"Latency cube: {latency_cube_path}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run PBCR with h_max=3 and sweep independent carbon-gain thresholds for +1, +2, and +3 extra hops."
        )
    )
    parser.add_argument(
        "--batch-name",
        help="Folder name under results/pbcr_hmax3_threshold_sweeps/. Defaults to a timestamped name.",
    )
    parser.add_argument(
        "--one-hop-gains",
        default=",".join(str(value) for value in DEFAULT_GAIN_VALUES),
        help="Comma-separated list of +1 hop carbon-gain thresholds. Use 4%%..9%% style or decimals.",
    )
    parser.add_argument(
        "--two-hop-gains",
        default=",".join(str(value) for value in DEFAULT_GAIN_VALUES),
        help="Comma-separated list of +2 hop carbon-gain thresholds. Use 4%%..9%% style or decimals.",
    )
    parser.add_argument(
        "--three-hop-gains",
        default=",".join(str(value) for value in DEFAULT_GAIN_VALUES),
        help="Comma-separated list of +3 hop carbon-gain thresholds. Use 4%%..9%% style or decimals.",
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
        default=str(HMAX3_RESULTS_DIR),
        help="Directory where the sweep batch should be created.",
    )
    parser.add_argument(
        "--hop-regret-weight",
        type=float,
        help="Optional override for PBCR's hop-regret weight.",
    )
    parser.add_argument(
        "--allow-non-monotonic",
        action="store_true",
        help="Allow combinations where the +2 or +3 thresholds are lower than smaller-hop thresholds.",
    )
    parser.add_argument(
        "--analyze-only",
        action="store_true",
        help="Do not rerun the experiments. Recompute the summary/report/plots from an existing sweep batch.",
    )
    return parser.parse_args()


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
        threshold_triples = infer_threshold_triples(configs_dir)
        summary_df = build_summary_rows(
            baseline_summary=baseline_summary,
            threshold_triples=threshold_triples,
            configs_dir=configs_dir,
        )

        print(f"Re-analyzing existing PBCR h_max=3 threshold sweep batch: {batch_root}")
        write_analysis_outputs(
            batch_root=batch_root,
            baseline_summary=baseline_summary,
            summary_df=summary_df,
        )
        print("\nPBCR h_max=3 threshold sweep analysis refresh complete.")
        return

    one_hop_gains = parse_gain_list(args.one_hop_gains, fallback=DEFAULT_GAIN_VALUES)
    two_hop_gains = parse_gain_list(args.two_hop_gains, fallback=DEFAULT_GAIN_VALUES)
    three_hop_gains = parse_gain_list(args.three_hop_gains, fallback=DEFAULT_GAIN_VALUES)
    threshold_triples = build_threshold_triples(
        one_hop_gains,
        two_hop_gains,
        three_hop_gains,
        require_monotonic=not args.allow_non_monotonic,
    )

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

    print(f"Writing PBCR h_max=3 threshold sweep batch to: {batch_root}")
    print(
        f"Threshold combinations to test: {len(threshold_triples)} "
        f"(h_max fixed at {DEFAULT_HMAX})"
    )

    ensure_router_inventory()

    print("\n=== Baseline BGP ===")
    reset_lab(show_info=True)
    print(f"Waiting {args.baseline_wait}s for baseline convergence...")
    time.sleep(args.baseline_wait)
    build_shared_candidate_snapshot(candidate_snapshot_path)
    run_snapshot_for_subject("baseline", baseline_dir)
    baseline_summary = summarize_snapshot(baseline_dir)

    for one_hop_gain, two_hop_gain, three_hop_gain in threshold_triples:
        config_key = format_subject_label(one_hop_gain, two_hop_gain, three_hop_gain)
        config_dir = configs_dir / config_key
        config_dir.mkdir(parents=True, exist_ok=True)

        print(
            "\n=== PBCR h_max=3 threshold test: "
            f"{format_pct(one_hop_gain)} / {format_pct(two_hop_gain)} / {format_pct(three_hop_gain)} ==="
        )
        reset_lab(show_info=False)
        print(f"Waiting {args.baseline_wait}s for clean baseline convergence...")
        time.sleep(args.baseline_wait)
        run_pbcr_configuration(
            candidate_snapshot_path=candidate_snapshot_path,
            one_hop_gain=one_hop_gain,
            two_hop_gain=two_hop_gain,
            three_hop_gain=three_hop_gain,
            per_hop_gain=None,
            max_extra_hops=DEFAULT_HMAX,
            hop_regret_weight=args.hop_regret_weight,
            policy_wait=args.policy_wait,
            destination=config_dir,
        )

    summary_df = build_summary_rows(
        baseline_summary=baseline_summary,
        threshold_triples=threshold_triples,
        configs_dir=configs_dir,
    )
    write_analysis_outputs(
        batch_root=batch_root,
        baseline_summary=baseline_summary,
        summary_df=summary_df,
    )

    print("\nPBCR h_max=3 threshold sweep complete.")


if __name__ == "__main__":
    main()
