from __future__ import annotations

import argparse
import math
import re
import sys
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

from run_all_policies import (
    BASE_DIR,
    RESULTS_DIR,
    build_shared_candidate_snapshot,
    ensure_router_inventory,
    existing_subject_files,
    move_new_subject_files,
    reset_lab,
    run_cmd,
)


SWEEP_RESULTS_DIR = RESULTS_DIR / "pbcr_threshold_sweeps"
NUMERIC_COLUMNS = ["latency_avg", "candidate_paths", "path_hops", "tcim"]
DEFAULT_ONE_HOP_GAINS = [0.01, 0.03, 0.05, 0.07, 0.10]
DEFAULT_TWO_HOP_GAINS = [0.05, 0.10, 0.15, 0.20, 0.25]
DEFAULT_CONFIG = (0.05, 0.15)


def parse_gain_token(token: str) -> float:
    value = token.strip()
    if not value:
        raise ValueError("Empty gain token.")

    if value.endswith("%"):
        return float(value[:-1]) / 100.0

    return float(value)


def parse_gain_list(raw_value: str, *, fallback: list[float]) -> list[float]:
    if not raw_value.strip():
        return fallback[:]

    values = [parse_gain_token(part) for part in raw_value.split(",")]
    normalized = sorted(set(values))
    return normalized


def build_batch_name(user_supplied: str | None) -> str:
    if user_supplied:
        return user_supplied
    return datetime.now().strftime("pbcr_sweep_%Y-%m-%d_%H%M%S")


def resolve_batch_root(raw_path: str | Path, *, parent_dir: Path) -> Path:
    path = Path(raw_path).expanduser()
    candidates: list[Path] = []
    if path.is_absolute():
        candidates.append(path)
    else:
        candidates.append((BASE_DIR / path).resolve())
        candidates.append((parent_dir / path).resolve())

    seen: set[Path] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        if candidate.exists():
            return candidate

    return candidates[0]


def format_pct(value: float) -> str:
    percentage = value * 100.0
    rounded = round(percentage, 2)
    if abs(rounded - round(rounded)) < 1e-9:
        return f"{int(round(rounded))}%"
    return f"{rounded:g}%"


def format_subject_label(one_hop_gain: float, two_hop_gain: float) -> str:
    def compact(value: float) -> str:
        pct = value * 100.0
        if abs(pct - round(pct)) < 1e-9:
            return f"{int(round(pct))}"
        return f"{pct:g}".replace(".", "p")

    return f"pbcr_h1_{compact(one_hop_gain)}_h2_{compact(two_hop_gain)}"


def parse_subject_label(label: str) -> tuple[float, float]:
    match = re.fullmatch(r"pbcr_h1_([^_]+)_h2_([^_]+)", label)
    if match is None:
        raise ValueError(f"Unrecognized PBCR threshold label: {label}")

    def expand(token: str) -> float:
        return float(token.replace("p", ".")) / 100.0

    return expand(match.group(1)), expand(match.group(2))


def build_threshold_pairs(
    one_hop_gains: list[float],
    two_hop_gains: list[float],
) -> list[tuple[float, float]]:
    pairs = [
        (one_hop_gain, two_hop_gain)
        for one_hop_gain in one_hop_gains
        for two_hop_gain in two_hop_gains
        if two_hop_gain >= one_hop_gain
    ]
    if not pairs:
        raise ValueError(
            "No valid threshold pairs were produced. "
            "Ensure the two-hop gains are greater than or equal to the one-hop gains."
        )
    return pairs


def load_snapshot_frame(snapshot_dir: Path) -> pd.DataFrame:
    files = sorted(snapshot_dir.glob("*.csv"))
    if not files:
        raise FileNotFoundError(f"No CSV files found in {snapshot_dir}")

    frames = [pd.read_csv(path) for path in files]
    frame = pd.concat(frames, ignore_index=True).copy()

    if "dst_as" in frame.columns:
        frame = frame[frame["dst_as"].fillna("").astype(str) != "Local"].copy()

    for column in NUMERIC_COLUMNS:
        if column in frame.columns:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")

    return frame


def summarize_snapshot(snapshot_dir: Path) -> dict[str, float]:
    frame = load_snapshot_frame(snapshot_dir)

    tcim_values = frame["tcim"].dropna()
    path_hops_values = frame["path_hops"].dropna()
    latency_values = frame["latency_avg"].dropna()

    return {
        "route_count": int(tcim_values.shape[0]),
        "total_tcim": float(tcim_values.sum()),
        "average_path_hops": float(path_hops_values.mean()) if not path_hops_values.empty else math.nan,
        "average_latency_avg": float(latency_values.mean()) if not latency_values.empty else math.nan,
    }


def run_snapshot_for_subject(subject: str, destination: Path) -> None:
    before_files = existing_subject_files(subject)
    run_cmd([sys.executable, str(BASE_DIR / "snapshot_main.py"), subject])
    move_new_subject_files(subject, destination, before_files)


def run_pbcr_configuration(
    *,
    candidate_snapshot_path: Path,
    one_hop_gain: float,
    two_hop_gain: float,
    three_hop_gain: float | None,
    per_hop_gain: float | None,
    max_extra_hops: int | None,
    hop_regret_weight: float | None,
    policy_wait: int,
    destination: Path,
) -> None:
    subject = format_subject_label(one_hop_gain, two_hop_gain)
    cmd = [
        sys.executable,
        str(BASE_DIR / "pbcr_cfg_main.py"),
        "--candidate-snapshot",
        str(candidate_snapshot_path),
    ]
    if per_hop_gain is not None:
        cmd.extend(["--per-hop-gain", str(per_hop_gain)])
    else:
        cmd.extend(
            [
                "--one-hop-gain",
                str(one_hop_gain),
                "--two-hop-gain",
                str(two_hop_gain),
            ]
        )
        if three_hop_gain is not None:
            cmd.extend(["--three-hop-gain", str(three_hop_gain)])
    if max_extra_hops is not None:
        cmd.extend(["--max-extra-hops", str(max_extra_hops)])
    if hop_regret_weight is not None:
        cmd.extend(["--hop-regret-weight", str(hop_regret_weight)])

    run_cmd(cmd)
    print(
        "Waiting "
        f"{policy_wait}s for PBCR convergence with "
        f"{format_pct(one_hop_gain)} / {format_pct(two_hop_gain)} thresholds..."
    )
    time.sleep(policy_wait)
    run_snapshot_for_subject(subject, destination)


def plot_tradeoff_scatter(
    summary_df: pd.DataFrame,
    *,
    x_column: str,
    x_label: str,
    output_path: Path,
    title: str | None,
    x_as_percent: bool = False,
    show_bgp_baseline: bool = True,
    y_limits: tuple[float, float] | None = None,
    axis_label_size: int = 15,
    tick_label_size: int = 14,
    annotation_size: int = 12,
) -> Path:
    def build_annotation_positions(frame: pd.DataFrame) -> dict[int, dict[str, object]]:
        indexed_points = [
            (index, float(row[x_column]), float(row["carbon_reduction_pct"]))
            for index, row in frame.iterrows()
        ]
        if not indexed_points:
            return {}

        x_values = [point[1] for point in indexed_points]
        y_values = [point[2] for point in indexed_points]
        x_range = max(x_values) - min(x_values)
        x_threshold = max(x_range * 0.14, 0.45)
        y_threshold = 0.35

        indexed_points.sort(key=lambda point: point[1])
        clusters: list[list[tuple[int, float, float]]] = []
        current_cluster: list[tuple[int, float, float]] = []
        previous_x: float | None = None
        previous_y: float | None = None

        for point in indexed_points:
            _, x_value, y_value = point
            if (
                current_cluster
                and previous_x is not None
                and previous_y is not None
                and (
                    abs(x_value - previous_x) > x_threshold
                    or abs(y_value - previous_y) > y_threshold
                )
            ):
                clusters.append(current_cluster)
                current_cluster = []

            current_cluster.append(point)
            previous_x = x_value
            previous_y = y_value

        if current_cluster:
            clusters.append(current_cluster)

        styles: dict[int, dict[str, object]] = {}
        max_x = max(x_values)
        min_x = min(x_values)
        for cluster in clusters:
            cluster_mean_x = sum(point[1] for point in cluster) / len(cluster)
            use_left_side = cluster_mean_x >= (min_x + 0.72 * max(x_range, 1.0))
            use_right_side = cluster_mean_x <= (min_x + 0.28 * max(x_range, 1.0))
            if use_left_side:
                base_styles = [
                    {"xytext": (-16, 20), "ha": "right"},
                    {"xytext": (-16, -28), "ha": "right"},
                    {"xytext": (-16, 40), "ha": "right"},
                    {"xytext": (-16, -48), "ha": "right"},
                ]
            elif use_right_side:
                base_styles = [
                    {"xytext": (16, 20), "ha": "left"},
                    {"xytext": (16, -28), "ha": "left"},
                    {"xytext": (16, 40), "ha": "left"},
                    {"xytext": (16, -48), "ha": "left"},
                ]
            else:
                base_styles = [
                    {"xytext": (-16, 20), "ha": "right"},
                    {"xytext": (16, -28), "ha": "left"},
                    {"xytext": (-16, 40), "ha": "right"},
                    {"xytext": (16, -48), "ha": "left"},
                ]

            for cluster_index, (row_index, _, _) in enumerate(cluster):
                style = base_styles[min(cluster_index, len(base_styles) - 1)]
                styles[row_index] = {
                    "xytext": style["xytext"],
                    "ha": style["ha"],
                    "va": "center",
                }

        return styles

    figure, axis = plt.subplots(figsize=(9, 6.5))

    axis.axvline(0, color="#8B8B8B", linestyle=":", linewidth=1.0, alpha=0.7)
    axis.axhline(0, color="#8B8B8B", linestyle=":", linewidth=1.0, alpha=0.7)

    if show_bgp_baseline:
        axis.scatter(
            0,
            0,
            s=120,
            color="#6E6E6E",
            edgecolor="black",
            linewidth=0.5,
            zorder=3,
        )
        axis.annotate(
            "BGP baseline",
            (0, 0),
            textcoords="offset points",
            xytext=(7, 6),
            ha="left",
            fontsize=annotation_size,
            fontweight="bold",
        )

    annotation_positions = build_annotation_positions(summary_df)

    for row_index, row in summary_df.iterrows():
        marker = "*" if bool(row["is_default"]) else "o"
        size = 170 if bool(row["is_default"]) else 95
        x_value = float(row[x_column])
        y_value = float(row["carbon_reduction_pct"])
        axis.scatter(
            x_value,
            y_value,
            s=size,
            marker=marker,
            color="#C65D00",
            edgecolor="black",
            linewidth=0.5,
            zorder=3,
        )
        annotation_style = annotation_positions.get(
            row_index,
            {"xytext": (8, 8), "ha": "left", "va": "bottom"},
        )
        axis.annotate(
            row["threshold_label"],
            (x_value, y_value),
            textcoords="offset points",
            xytext=annotation_style["xytext"],
            ha=annotation_style["ha"],
            va=annotation_style["va"],
            fontsize=annotation_size,
            fontweight="bold",
            arrowprops={
                "arrowstyle": "-",
                "color": "#444444",
                "lw": 1.3,
                "shrinkA": 4,
                "shrinkB": 6,
            },
            bbox={
                "boxstyle": "round,pad=0.15",
                "facecolor": "white",
                "edgecolor": "none",
                "alpha": 0.85,
            },
        )

    if title:
        axis.set_title(title, fontsize=axis_label_size + 2, fontweight="bold")
    axis.set_xlabel(x_label, fontsize=axis_label_size, fontweight="bold")
    axis.set_ylabel("Carbon reduction (%)", fontsize=axis_label_size, fontweight="bold")
    if x_as_percent:
        axis.xaxis.set_major_formatter(PercentFormatter())
    axis.yaxis.set_major_formatter(PercentFormatter())
    if y_limits is not None:
        axis.set_ylim(*y_limits)
    axis.tick_params(axis="both", labelsize=tick_label_size)
    for tick_label in axis.get_xticklabels() + axis.get_yticklabels():
        tick_label.set_fontweight("bold")
    axis.grid(alpha=0.25)
    figure.tight_layout()
    figure.savefig(output_path, format="pdf")
    plt.close(figure)
    return output_path


def plot_metric_heatmap(
    summary_df: pd.DataFrame,
    *,
    metric_column: str,
    title: str,
    colorbar_label: str,
    output_path: Path,
    value_format: str,
) -> Path:
    pivot = summary_df.pivot(
        index="one_hop_gain_pct",
        columns="two_hop_gain_pct",
        values=metric_column,
    ).sort_index().sort_index(axis=1)

    figure, axis = plt.subplots(figsize=(8.5, 6.5))
    image = axis.imshow(pivot.values, cmap="YlGnBu", aspect="auto")

    axis.set_xticks(range(len(pivot.columns)))
    axis.set_xticklabels([f"{value:g}%" for value in pivot.columns])
    axis.set_yticks(range(len(pivot.index)))
    axis.set_yticklabels([f"{value:g}%" for value in pivot.index])
    axis.set_xlabel("Two-hop carbon-gain threshold")
    axis.set_ylabel("One-hop carbon-gain threshold")
    axis.set_title(title)

    for row_index, one_hop_value in enumerate(pivot.index):
        for col_index, two_hop_value in enumerate(pivot.columns):
            value = pivot.loc[one_hop_value, two_hop_value]
            if pd.isna(value):
                label = "-"
            else:
                label = format(value, value_format)
            axis.text(
                col_index,
                row_index,
                label,
                ha="center",
                va="center",
                fontsize=8,
                color="black",
            )

    colorbar = figure.colorbar(image, ax=axis)
    colorbar.set_label(colorbar_label)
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
        ["carbon_reduction_pct", "hop_increase_pct_vs_bgp", "latency_increase_pct_vs_bgp"],
        ascending=[False, True, True],
    ).iloc[0]
    best_hop = summary_df.sort_values(
        ["hop_increase_pct_vs_bgp", "latency_increase_pct_vs_bgp", "carbon_reduction_pct"],
        ascending=[True, True, False],
    ).iloc[0]
    default_rows = summary_df[summary_df["is_default"]]
    default_row = default_rows.iloc[0] if not default_rows.empty else None

    lines = [
        "# PBCR Threshold Sweep",
        "",
        "- Goal: compare PBCR carbon-gain thresholds for one extra hop and two extra hops.",
        f"- Baseline total TCIM: {baseline_summary['total_tcim']:.0f}",
        f"- Baseline average path hops: {baseline_summary['average_path_hops']:.4f}",
        f"- Baseline average latency: {baseline_summary['average_latency_avg']:.4f}",
        "",
        "## Best Carbon Reduction",
        "",
        f"- Thresholds: {best_carbon['threshold_label']}",
        f"- Carbon reduction vs BGP: {best_carbon['carbon_reduction_pct']:.4f}%",
        f"- Hop increase vs BGP: {best_carbon['hop_increase_pct_vs_bgp']:.4f}% "
        f"({best_carbon['hop_increase_vs_bgp']:.4f} hops)",
        f"- Latency increase vs BGP: {best_carbon['latency_increase_pct_vs_bgp']:.4f}% "
        f"({best_carbon['latency_increase_vs_bgp']:.4f})",
        "",
        "## Lowest Hop Penalty",
        "",
        f"- Thresholds: {best_hop['threshold_label']}",
        f"- Carbon reduction vs BGP: {best_hop['carbon_reduction_pct']:.4f}%",
        f"- Hop increase vs BGP: {best_hop['hop_increase_pct_vs_bgp']:.4f}% "
        f"({best_hop['hop_increase_vs_bgp']:.4f} hops)",
        f"- Latency increase vs BGP: {best_hop['latency_increase_pct_vs_bgp']:.4f}% "
        f"({best_hop['latency_increase_vs_bgp']:.4f})",
    ]

    if default_row is not None:
        lines.extend(
            [
                "",
                "## Current Default (5% / 15%)",
                "",
                f"- Carbon reduction vs BGP: {default_row['carbon_reduction_pct']:.4f}%",
                f"- Hop increase vs BGP: {default_row['hop_increase_pct_vs_bgp']:.4f}% "
                f"({default_row['hop_increase_vs_bgp']:.4f} hops)",
                f"- Latency increase vs BGP: {default_row['latency_increase_pct_vs_bgp']:.4f}% "
                f"({default_row['latency_increase_vs_bgp']:.4f})",
            ]
        )

    lines.extend(
        [
            "",
            "## Sweep Summary",
            "",
            "| Thresholds | Carbon Reduction vs BGP (%) | Hop Increase vs BGP (%) | Hop Increase vs BGP (hops) | Latency Increase vs BGP (%) | Latency Increase vs BGP | Total TCIM |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )

    for _, row in summary_df.iterrows():
        lines.append(
            "| "
            + f"{row['threshold_label']} | "
            + f"{row['carbon_reduction_pct']:.4f} | "
            + f"{row['hop_increase_pct_vs_bgp']:.4f} | "
            + f"{row['hop_increase_vs_bgp']:.4f} | "
            + f"{row['latency_increase_pct_vs_bgp']:.4f} | "
            + f"{row['latency_increase_vs_bgp']:.4f} | "
            + f"{row['total_tcim']:.0f} |"
        )

    output_path.write_text("\n".join(lines) + "\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run PBCR with multiple one-hop/two-hop carbon-gain thresholds and compare the results."
        )
    )
    parser.add_argument(
        "--batch-name",
        help="Folder name under results/pbcr_threshold_sweeps/. Defaults to a timestamped name.",
    )
    parser.add_argument(
        "--one-hop-gains",
        default=",".join(str(value) for value in DEFAULT_ONE_HOP_GAINS),
        help=(
            "Comma-separated list of one-hop carbon-gain thresholds. "
            "Use decimals like 0.05 or percentages like 5%%."
        ),
    )
    parser.add_argument(
        "--two-hop-gains",
        default=",".join(str(value) for value in DEFAULT_TWO_HOP_GAINS),
        help=(
            "Comma-separated list of two-hop carbon-gain thresholds. "
            "Use decimals like 0.15 or percentages like 15%%."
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
        default=str(SWEEP_RESULTS_DIR),
        help="Directory where the sweep batch should be created.",
    )
    parser.add_argument(
        "--max-extra-hops",
        type=int,
        help="Optional override for PBCR's maximum extra-hop budget.",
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
    threshold_pairs: list[tuple[float, float]],
    configs_dir: Path,
) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for one_hop_gain, two_hop_gain in threshold_pairs:
        config_key = format_subject_label(one_hop_gain, two_hop_gain)
        config_dir = configs_dir / config_key
        if not config_dir.exists():
            raise FileNotFoundError(
                f"Missing configuration folder for thresholds {format_pct(one_hop_gain)} / "
                f"{format_pct(two_hop_gain)}: {config_dir}"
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
        latency_increase_vs_bgp = (
            summary["average_latency_avg"] - baseline_summary["average_latency_avg"]
        )
        if baseline_summary["average_latency_avg"] == 0:
            latency_increase_pct_vs_bgp = math.nan
        else:
            latency_increase_pct_vs_bgp = (
                latency_increase_vs_bgp / baseline_summary["average_latency_avg"]
            ) * 100.0

        rows.append(
            {
                "config_key": config_key,
                "threshold_label": f"{format_pct(one_hop_gain)} / {format_pct(two_hop_gain)}",
                "one_hop_gain": one_hop_gain,
                "two_hop_gain": two_hop_gain,
                "one_hop_gain_pct": one_hop_gain * 100.0,
                "two_hop_gain_pct": two_hop_gain * 100.0,
                "route_count": summary["route_count"],
                "total_tcim": summary["total_tcim"],
                "carbon_reduction_pct": carbon_reduction_pct,
                "average_path_hops": summary["average_path_hops"],
                "hop_increase_vs_bgp": hop_increase_vs_bgp,
                "hop_increase_pct_vs_bgp": hop_increase_pct_vs_bgp,
                "average_latency_avg": summary["average_latency_avg"],
                "latency_increase_vs_bgp": latency_increase_vs_bgp,
                "latency_increase_pct_vs_bgp": latency_increase_pct_vs_bgp,
                "is_default": (
                    abs(one_hop_gain - DEFAULT_CONFIG[0]) < 1e-12
                    and abs(two_hop_gain - DEFAULT_CONFIG[1]) < 1e-12
                ),
            }
        )

    return pd.DataFrame(rows).sort_values(
        ["one_hop_gain", "two_hop_gain"]
    ).reset_index(drop=True)


def infer_threshold_pairs(configs_dir: Path) -> list[tuple[float, float]]:
    pairs: list[tuple[float, float]] = []
    for path in configs_dir.iterdir():
        if not path.is_dir():
            continue
        try:
            pairs.append(parse_subject_label(path.name))
        except ValueError:
            continue

    if not pairs:
        raise FileNotFoundError(f"No PBCR threshold configuration folders were found under {configs_dir}")

    pairs.sort()
    return pairs


def write_analysis_outputs(
    *,
    batch_root: Path,
    baseline_summary: dict[str, float],
    summary_df: pd.DataFrame,
) -> None:
    analysis_dir = batch_root / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)

    summary_path = analysis_dir / "pbcr_threshold_sweep_summary.csv"
    report_path = analysis_dir / "pbcr_threshold_sweep_report.md"
    carbon_hop_plot_path = analysis_dir / "pbcr_threshold_carbon_vs_hop_tradeoff.pdf"
    carbon_latency_plot_path = analysis_dir / "pbcr_threshold_carbon_vs_latency_tradeoff.pdf"
    carbon_heatmap_path = analysis_dir / "pbcr_threshold_carbon_reduction_heatmap.pdf"
    hop_heatmap_path = analysis_dir / "pbcr_threshold_hop_increase_heatmap.pdf"
    latency_heatmap_path = analysis_dir / "pbcr_threshold_latency_increase_heatmap.pdf"

    summary_df.to_csv(summary_path, index=False)
    write_report(
        output_path=report_path,
        baseline_summary=baseline_summary,
        summary_df=summary_df,
    )
    plot_tradeoff_scatter(
        summary_df,
        x_column="hop_increase_pct_vs_bgp",
        x_label="Average hop increase vs traditional BGP (%)",
        output_path=carbon_hop_plot_path,
        title="PBCR Threshold Sweep: Carbon Reduction vs Hop Increase",
        x_as_percent=True,
    )
    plot_tradeoff_scatter(
        summary_df,
        x_column="latency_increase_pct_vs_bgp",
        x_label="Average latency increase vs traditional BGP (%)",
        output_path=carbon_latency_plot_path,
        title="PBCR Threshold Sweep: Carbon Reduction vs Latency Increase",
        x_as_percent=True,
    )
    plot_metric_heatmap(
        summary_df,
        metric_column="carbon_reduction_pct",
        title="PBCR Threshold Sweep: Carbon Reduction Heatmap",
        colorbar_label="Carbon reduction vs BGP (%)",
        output_path=carbon_heatmap_path,
        value_format=".2f",
    )
    plot_metric_heatmap(
        summary_df,
        metric_column="hop_increase_pct_vs_bgp",
        title="PBCR Threshold Sweep: Hop Increase Heatmap",
        colorbar_label="Hop increase vs BGP (%)",
        output_path=hop_heatmap_path,
        value_format=".2f",
    )
    plot_metric_heatmap(
        summary_df,
        metric_column="latency_increase_pct_vs_bgp",
        title="PBCR Threshold Sweep: Latency Increase Heatmap",
        colorbar_label="Latency increase vs BGP (%)",
        output_path=latency_heatmap_path,
        value_format=".2f",
    )

    print(f"Summary CSV: {summary_path}")
    print(f"Report: {report_path}")
    print(f"Carbon vs hop plot: {carbon_hop_plot_path}")
    print(f"Carbon vs latency plot: {carbon_latency_plot_path}")
    print(f"Carbon heatmap: {carbon_heatmap_path}")
    print(f"Hop heatmap: {hop_heatmap_path}")
    print(f"Latency heatmap: {latency_heatmap_path}")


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
        threshold_pairs = infer_threshold_pairs(configs_dir)
        summary_df = build_summary_rows(
            baseline_summary=baseline_summary,
            threshold_pairs=threshold_pairs,
            configs_dir=configs_dir,
        )

        print(f"Re-analyzing existing PBCR threshold sweep batch: {batch_root}")
        print(
            "Threshold pairs found: "
            + ", ".join(f"{format_pct(one)} / {format_pct(two)}" for one, two in threshold_pairs)
        )
        write_analysis_outputs(
            batch_root=batch_root,
            baseline_summary=baseline_summary,
            summary_df=summary_df,
        )
        print("\nPBCR threshold sweep analysis refresh complete.")
        return

    one_hop_gains = parse_gain_list(args.one_hop_gains, fallback=DEFAULT_ONE_HOP_GAINS)
    two_hop_gains = parse_gain_list(args.two_hop_gains, fallback=DEFAULT_TWO_HOP_GAINS)
    threshold_pairs = build_threshold_pairs(one_hop_gains, two_hop_gains)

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

    print(f"Writing PBCR threshold sweep batch to: {batch_root}")
    print(
        "Threshold pairs: "
        + ", ".join(f"{format_pct(one)} / {format_pct(two)}" for one, two in threshold_pairs)
    )

    ensure_router_inventory()

    print("\n=== Baseline BGP ===")
    reset_lab(show_info=True)
    print(f"Waiting {args.baseline_wait}s for baseline convergence...")
    time.sleep(args.baseline_wait)
    build_shared_candidate_snapshot(candidate_snapshot_path)
    run_snapshot_for_subject("baseline", baseline_dir)
    baseline_summary = summarize_snapshot(baseline_dir)

    for one_hop_gain, two_hop_gain in threshold_pairs:
        config_key = format_subject_label(one_hop_gain, two_hop_gain)
        config_dir = configs_dir / config_key
        config_dir.mkdir(parents=True, exist_ok=True)

        print(
            "\n=== PBCR threshold test: "
            f"{format_pct(one_hop_gain)} for one extra hop, "
            f"{format_pct(two_hop_gain)} for two extra hops ==="
        )
        reset_lab(show_info=False)
        print(f"Waiting {args.baseline_wait}s for clean baseline convergence...")
        time.sleep(args.baseline_wait)
        run_pbcr_configuration(
            candidate_snapshot_path=candidate_snapshot_path,
            one_hop_gain=one_hop_gain,
            two_hop_gain=two_hop_gain,
            three_hop_gain=None,
            per_hop_gain=None,
            max_extra_hops=args.max_extra_hops,
            hop_regret_weight=args.hop_regret_weight,
            policy_wait=args.policy_wait,
            destination=config_dir,
        )

    summary_df = build_summary_rows(
        baseline_summary=baseline_summary,
        threshold_pairs=threshold_pairs,
        configs_dir=configs_dir,
    )
    write_analysis_outputs(
        batch_root=batch_root,
        baseline_summary=baseline_summary,
        summary_df=summary_df,
    )

    print("\nPBCR threshold sweep complete.")


if __name__ == "__main__":
    main()
