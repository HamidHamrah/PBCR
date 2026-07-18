from __future__ import annotations

import argparse
import ast
import math
import re
from dataclasses import dataclass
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


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_RUNS_ROOT = BASE_DIR / "results" / "N_runs"
NUMERIC_COLUMNS = ["latency_avg", "candidate_paths", "path_hops", "tcim"]


@dataclass(frozen=True)
class PolicySpec:
    key: str
    label: str
    directory_name: str
    color: str


POLICY_SPECS = (
    PolicySpec("bgp", "Traditional BGP", "baseline_run", "#6E6E6E"),
    PolicySpec("lcb", "Low-Carb BGP", "gps_run", "#1C8D4D"),
    PolicySpec("pbcr", "PBCR", "pbcr_run", "#C65D00"),
)
POLICY_BY_KEY = {spec.key: spec for spec in POLICY_SPECS}
TRACKED_POLICY_SPECS = tuple(spec for spec in POLICY_SPECS if spec.key != "bgp")


@dataclass
class AnalysisResult:
    runs_root: Path
    output_dir: Path
    total_runs: int
    selected_n: int
    recommended_n: int | None
    converged: bool
    run_summary_path: Path
    cumulative_summary_path: Path
    hop_increase_summary_path: Path
    policy_average_path: Path
    stability_summary_path: Path
    report_path: Path
    convergence_plot_path: Path
    hop_increase_plot_path: Path
    path_latency_tradeoff_plot_path: Path
    tradeoff_plot_path: Path
    change_plot_path: Path
    variability_plot_path: Path
    warnings: list[str]


def natural_sort_key(value: str) -> list[object]:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", value)]


def resolve_path(raw_path: str | Path) -> Path:
    path = Path(raw_path).expanduser()
    if path.is_absolute():
        return path
    return (BASE_DIR / path).resolve()


def resolve_runs_root(raw_path: str | Path) -> Path:
    path = Path(raw_path).expanduser()
    candidates: list[Path] = []

    if path.is_absolute():
        candidates.append(path)
    else:
        candidates.append((BASE_DIR / path).resolve())
        candidates.append((DEFAULT_RUNS_ROOT / path).resolve())
        if path.parts and path.parts[0] == "results":
            trimmed = Path(*path.parts[1:]) if len(path.parts) > 1 else Path()
            candidates.append((DEFAULT_RUNS_ROOT / trimmed).resolve())

    seen: set[Path] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        if candidate.exists():
            return candidate

    return candidates[0]


def apply_integer_run_ticks(axis: plt.Axes, run_counts: pd.Series | list[int]) -> None:
    ticks = sorted({int(value) for value in run_counts if pd.notna(value)})
    if not ticks:
        return
    axis.set_xticks(ticks)
    axis.set_xlim(min(ticks) - 0.1, max(ticks) + 0.1)


def load_policy_frame(policy_dir: Path) -> pd.DataFrame:
    files = sorted(policy_dir.glob("*.csv"))
    if not files:
        raise FileNotFoundError(f"No CSV files found in {policy_dir}")

    frames = [pd.read_csv(path) for path in files]
    frame = pd.concat(frames, ignore_index=True).copy()

    if "dst_as" in frame.columns:
        frame = frame[frame["dst_as"].fillna("").astype(str) != "Local"].copy()

    for column in NUMERIC_COLUMNS:
        if column in frame.columns:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")

    return frame


def parse_as_path_value(value: object) -> tuple[str, ...]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ()
    if isinstance(value, (list, tuple)):
        return tuple(str(part) for part in value)

    text = str(value).strip()
    if not text:
        return ()

    try:
        parsed = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        parsed = None

    if isinstance(parsed, (list, tuple)):
        return tuple(str(part) for part in parsed)

    cleaned = text.strip("[]")
    if not cleaned:
        return ()
    parts = [part.strip(" '\"") for part in cleaned.split(",")]
    normalized = [part for part in parts if part]
    if normalized:
        return tuple(normalized)
    return tuple(part for part in cleaned.split() if part)


def stringify_as_path(as_path: tuple[str, ...]) -> str:
    return " ".join(as_path)


def list_complete_runs(runs_root: Path) -> tuple[list[Path], list[str]]:
    warnings: list[str] = []

    if all((runs_root / spec.directory_name).is_dir() for spec in POLICY_SPECS):
        return [runs_root], warnings

    candidates = [
        path
        for path in runs_root.iterdir()
        if path.is_dir() and path.name != "analysis"
    ]
    candidates.sort(key=lambda path: natural_sort_key(path.name))

    complete_runs: list[Path] = []
    for run_dir in candidates:
        missing = []
        for spec in POLICY_SPECS:
            policy_dir = run_dir / spec.directory_name
            if not policy_dir.is_dir() or not any(policy_dir.glob("*.csv")):
                missing.append(spec.directory_name)

        if missing:
            warnings.append(
                f"Skipped {run_dir.name}: missing completed policy folders {', '.join(missing)}."
            )
            continue

        complete_runs.append(run_dir)

    return complete_runs, warnings


def summarize_run(run_dir: Path, run_index: int) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    policy_totals: dict[str, float] = {}
    route_counts: dict[str, int] = {}
    policy_path_hops: dict[str, float] = {}
    policy_latency_avg: dict[str, float] = {}

    for spec in POLICY_SPECS:
        frame = load_policy_frame(run_dir / spec.directory_name)
        if "tcim" not in frame.columns:
            raise KeyError(f"Missing 'tcim' column in {run_dir / spec.directory_name}")
        if "path_hops" not in frame.columns:
            raise KeyError(f"Missing 'path_hops' column in {run_dir / spec.directory_name}")

        tcim_values = frame["tcim"].dropna()
        path_hops_values = frame["path_hops"].dropna()
        latency_values = (
            frame["latency_avg"].dropna()
            if "latency_avg" in frame.columns
            else pd.Series(dtype="float64")
        )
        policy_totals[spec.key] = float(tcim_values.sum())
        route_counts[spec.key] = int(tcim_values.shape[0])
        policy_path_hops[spec.key] = (
            float(path_hops_values.mean()) if not path_hops_values.empty else math.nan
        )
        policy_latency_avg[spec.key] = (
            float(latency_values.mean()) if not latency_values.empty else math.nan
        )

    baseline_total = policy_totals["bgp"]
    baseline_average_path_hops = policy_path_hops["bgp"]
    baseline_average_latency = policy_latency_avg["bgp"]

    for spec in POLICY_SPECS:
        total_tcim = policy_totals[spec.key]
        average_path_hops = policy_path_hops[spec.key]
        average_latency_avg = policy_latency_avg[spec.key]
        if spec.key == "bgp":
            tcim_change_pct = 0.0
            carbon_reduction_pct = 0.0
        elif baseline_total == 0:
            tcim_change_pct = math.nan
            carbon_reduction_pct = math.nan
        else:
            tcim_change_pct = ((total_tcim - baseline_total) / baseline_total) * 100.0
            carbon_reduction_pct = ((baseline_total - total_tcim) / baseline_total) * 100.0

        if pd.notna(average_path_hops) and pd.notna(baseline_average_path_hops):
            path_hops_change_vs_bgp = average_path_hops - baseline_average_path_hops
        else:
            path_hops_change_vs_bgp = math.nan
        if pd.notna(average_latency_avg) and pd.notna(baseline_average_latency):
            latency_change_vs_bgp = average_latency_avg - baseline_average_latency
        else:
            latency_change_vs_bgp = math.nan

        rows.append(
            {
                "run_name": run_dir.name,
                "run_index": run_index,
                "policy_key": spec.key,
                "policy_label": spec.label,
                "route_count": route_counts[spec.key],
                "total_tcim": total_tcim,
                "baseline_total_tcim": baseline_total,
                "tcim_change_vs_bgp_pct": tcim_change_pct,
                "carbon_reduction_pct": carbon_reduction_pct,
                "average_path_hops": average_path_hops,
                "baseline_average_path_hops": baseline_average_path_hops,
                "path_hops_change_vs_bgp": path_hops_change_vs_bgp,
                "average_latency_avg": average_latency_avg,
                "baseline_average_latency_avg": baseline_average_latency,
                "latency_change_vs_bgp": latency_change_vs_bgp,
            }
        )

    return rows


def build_cumulative_metrics(
    run_summary_df: pd.DataFrame,
    *,
    min_runs: int,
    change_threshold: float,
    cv_threshold: float,
) -> pd.DataFrame:
    records: list[dict[str, object]] = []
    subset = run_summary_df[run_summary_df["policy_key"] != "bgp"].copy()
    ordered = subset.sort_values(["policy_key", "run_index"])

    for policy_key, group in ordered.groupby("policy_key", sort=False):
        values = group["carbon_reduction_pct"].tolist()
        run_names = group["run_name"].tolist()
        prev_mean = math.nan

        for index, value in enumerate(values, start=1):
            series = pd.Series(values[:index], dtype="float64")
            cumulative_mean = float(series.mean())
            cumulative_std = float(series.std(ddof=1)) if index > 1 else 0.0
            cumulative_sem = cumulative_std / math.sqrt(index) if index > 1 else 0.0
            ci95_half_width = 1.96 * cumulative_sem

            if index > 1 and pd.notna(prev_mean):
                abs_change = abs(cumulative_mean - prev_mean)
                rel_change = abs_change / abs(prev_mean) if prev_mean != 0 else math.nan
            else:
                abs_change = math.nan
                rel_change = math.nan

            cv = cumulative_std / abs(cumulative_mean) if cumulative_mean != 0 else math.nan
            stable_step = (
                index >= min_runs
                and pd.notna(rel_change)
                and rel_change <= change_threshold
                and pd.notna(cv)
                and cv <= cv_threshold
            )

            records.append(
                {
                    "run_name": run_names[index - 1],
                    "run_count": index,
                    "policy_key": policy_key,
                    "policy_label": POLICY_BY_KEY[policy_key].label,
                    "cumulative_mean_reduction_pct": cumulative_mean,
                    "cumulative_std_reduction_pct": cumulative_std,
                    "cumulative_sem_reduction_pct": cumulative_sem,
                    "ci95_half_width_pct": ci95_half_width,
                    "absolute_change_pct_points": abs_change,
                    "relative_change": rel_change,
                    "cumulative_cv": cv,
                    "stable_step": stable_step,
                }
            )

            prev_mean = cumulative_mean

    return pd.DataFrame(records)


def build_cumulative_hop_increase(run_summary_df: pd.DataFrame) -> pd.DataFrame:
    records: list[dict[str, object]] = []
    subset = run_summary_df[run_summary_df["policy_key"] != "bgp"].copy()
    ordered = subset.sort_values(["policy_key", "run_index"])

    for policy_key, group in ordered.groupby("policy_key", sort=False):
        values = group["path_hops_change_vs_bgp"].tolist()
        run_names = group["run_name"].tolist()

        for index, _ in enumerate(values, start=1):
            series = pd.Series(values[:index], dtype="float64")
            cumulative_mean = float(series.mean())
            cumulative_std = float(series.std(ddof=1)) if index > 1 else 0.0
            cumulative_sem = cumulative_std / math.sqrt(index) if index > 1 else 0.0
            ci95_half_width = 1.96 * cumulative_sem

            records.append(
                {
                    "run_name": run_names[index - 1],
                    "run_count": index,
                    "policy_key": policy_key,
                    "policy_label": POLICY_BY_KEY[policy_key].label,
                    "cumulative_mean_hop_increase": cumulative_mean,
                    "cumulative_std_hop_increase": cumulative_std,
                    "cumulative_sem_hop_increase": cumulative_sem,
                    "ci95_half_width_hop_increase": ci95_half_width,
                }
            )

    return pd.DataFrame(records)


def find_stable_n(group: pd.DataFrame, *, min_runs: int, patience: int) -> int | None:
    tail_source = group.sort_values("run_count").reset_index(drop=True)
    max_runs = int(tail_source["run_count"].max())

    for candidate in range(min_runs, max_runs + 1):
        tail = tail_source[tail_source["run_count"] >= candidate]
        if len(tail) < patience:
            continue
        if bool(tail["stable_step"].all()):
            return candidate

    return None


def build_stability_summary(
    cumulative_df: pd.DataFrame,
    *,
    min_runs: int,
    patience: int,
) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    ordered = cumulative_df.sort_values(["policy_key", "run_count"])

    for policy_key, group in ordered.groupby("policy_key", sort=False):
        stable_n = find_stable_n(group, min_runs=min_runs, patience=patience)
        final_row = group.iloc[-1]
        rows.append(
            {
                "policy_key": policy_key,
                "policy_label": POLICY_BY_KEY[policy_key].label,
                "stable_n": stable_n,
                "available_runs": int(final_row["run_count"]),
                "latest_cumulative_mean_reduction_pct": float(
                    final_row["cumulative_mean_reduction_pct"]
                ),
                "latest_relative_change": float(final_row["relative_change"])
                if pd.notna(final_row["relative_change"])
                else math.nan,
                "latest_cumulative_cv": float(final_row["cumulative_cv"])
                if pd.notna(final_row["cumulative_cv"])
                else math.nan,
            }
        )

    return pd.DataFrame(rows)


def build_policy_average_summary(run_summary_df: pd.DataFrame, *, selected_n: int) -> pd.DataFrame:
    subset = run_summary_df[run_summary_df["run_index"] <= selected_n].copy()
    grouped = (
        subset.groupby(["policy_key", "policy_label"], dropna=False)
        .agg(
            runs_used=("run_index", "count"),
            average_total_tcim=("total_tcim", "mean"),
            average_baseline_total_tcim=("baseline_total_tcim", "mean"),
            average_tcim_change_vs_bgp_pct=("tcim_change_vs_bgp_pct", "mean"),
            average_carbon_reduction_pct=("carbon_reduction_pct", "mean"),
            average_path_hops=("average_path_hops", "mean"),
            average_baseline_path_hops=("baseline_average_path_hops", "mean"),
            average_path_hops_change_vs_bgp=("path_hops_change_vs_bgp", "mean"),
            average_latency_avg=("average_latency_avg", "mean"),
            average_baseline_latency_avg=("baseline_average_latency_avg", "mean"),
            average_latency_change_vs_bgp=("latency_change_vs_bgp", "mean"),
        )
        .reset_index()
    )
    grouped["policy_order"] = grouped["policy_key"].map(
        {spec.key: index for index, spec in enumerate(POLICY_SPECS)}
    )
    grouped = grouped.sort_values("policy_order").drop(columns="policy_order")
    return grouped


def plot_carbon_reduction_convergence(
    cumulative_df: pd.DataFrame,
    *,
    output_dir: Path,
    recommended_n: int | None,
) -> Path:
    figure, axis = plt.subplots(figsize=(10, 6))

    axis.axhline(0, color="#8B8B8B", linestyle=":", linewidth=1.25, label="BGP baseline")

    for spec in TRACKED_POLICY_SPECS:
        policy_rows = cumulative_df[cumulative_df["policy_key"] == spec.key].sort_values("run_count")
        if policy_rows.empty:
            continue
        axis.plot(
            policy_rows["run_count"],
            policy_rows["cumulative_mean_reduction_pct"],
            marker="o",
            linewidth=2,
            label=spec.label,
            color=spec.color,
        )
        axis.fill_between(
            policy_rows["run_count"],
            policy_rows["cumulative_mean_reduction_pct"] - policy_rows["ci95_half_width_pct"],
            policy_rows["cumulative_mean_reduction_pct"] + policy_rows["ci95_half_width_pct"],
            color=spec.color,
            alpha=0.15,
        )

    apply_integer_run_ticks(axis, cumulative_df["run_count"])
    axis.set_xlabel("Number of runs (n)")
    axis.set_ylabel("Average carbon reduction (%)")
    axis.set_ylim(20.0, 25.0)
    axis.yaxis.set_major_formatter(PercentFormatter())
    axis.grid(axis="y", alpha=0.25)
    axis.legend()
    figure.tight_layout()

    output_path = output_dir / "carbon_reduction_convergence.pdf"
    figure.savefig(output_path, format="pdf")
    plt.close(figure)
    return output_path


def plot_hop_increase_convergence(
    hop_increase_cumulative_df: pd.DataFrame,
    *,
    output_dir: Path,
    recommended_n: int | None,
) -> Path:
    figure, axis = plt.subplots(figsize=(10, 6))

    axis.axhline(0, color="#8B8B8B", linestyle=":", linewidth=1.25, label="BGP baseline")

    for spec in TRACKED_POLICY_SPECS:
        policy_rows = hop_increase_cumulative_df[
            hop_increase_cumulative_df["policy_key"] == spec.key
        ].sort_values("run_count")
        if policy_rows.empty:
            continue
        axis.plot(
            policy_rows["run_count"],
            policy_rows["cumulative_mean_hop_increase"],
            marker="o",
            linewidth=2,
            label=spec.label,
            color=spec.color,
        )
        axis.fill_between(
            policy_rows["run_count"],
            policy_rows["cumulative_mean_hop_increase"] - policy_rows["ci95_half_width_hop_increase"],
            policy_rows["cumulative_mean_hop_increase"] + policy_rows["ci95_half_width_hop_increase"],
            color=spec.color,
            alpha=0.12,
        )

    apply_integer_run_ticks(axis, hop_increase_cumulative_df["run_count"])
    axis.set_xlabel("Number of runs (n)")
    axis.set_ylabel("Average hop increase vs BGP (hops)")
    axis.grid(axis="y", alpha=0.25)
    axis.legend()
    figure.tight_layout()

    output_path = output_dir / "hop_increase_convergence.pdf"
    figure.savefig(output_path, format="pdf")
    plt.close(figure)
    return output_path


def plot_path_latency_tradeoff(
    run_summary_df: pd.DataFrame,
    *,
    output_dir: Path,
) -> Path:
    figure, axis = plt.subplots(figsize=(9, 6))

    ordered = run_summary_df.sort_values(["policy_key", "run_index"])

    for spec in POLICY_SPECS:
        policy_rows = ordered[ordered["policy_key"] == spec.key].dropna(
            subset=["average_path_hops", "average_latency_avg"]
        )
        if policy_rows.empty:
            continue
        axis.plot(
            policy_rows["average_path_hops"],
            policy_rows["average_latency_avg"],
            marker="o",
            linewidth=1.75,
            label=spec.label,
            color=spec.color,
            alpha=0.9,
        )
        for _, row in policy_rows.iterrows():
            axis.annotate(
                str(int(row["run_index"])),
                (float(row["average_path_hops"]), float(row["average_latency_avg"])),
                textcoords="offset points",
                xytext=(5, 4),
                fontsize=8,
                color=spec.color,
            )

    axis.set_title("Average Latency vs Average Path Length by Run")
    axis.set_xlabel("Average path length (hops)")
    axis.set_ylabel("Average latency")
    axis.grid(alpha=0.25)
    axis.legend(title="Policy")
    figure.tight_layout()

    output_path = output_dir / "path_hops_vs_latency_by_run.pdf"
    figure.savefig(output_path, format="pdf")
    plt.close(figure)
    return output_path


def plot_tradeoff_scatter(
    policy_average_df: pd.DataFrame,
    *,
    output_dir: Path,
    selected_n: int,
) -> Path:
    figure, axis = plt.subplots(figsize=(8, 6))

    axis.axvline(0, color="#8B8B8B", linestyle=":", linewidth=1.0)
    axis.axhline(0, color="#8B8B8B", linestyle=":", linewidth=1.0)

    for spec in POLICY_SPECS:
        row = policy_average_df[policy_average_df["policy_key"] == spec.key]
        if row.empty:
            continue
        x = float(row.iloc[0]["average_path_hops_change_vs_bgp"])
        y = float(row.iloc[0]["average_carbon_reduction_pct"])
        axis.scatter(
            x,
            y,
            s=120,
            color=spec.color,
            edgecolor="black",
            linewidth=0.5,
            label=spec.label,
            zorder=3,
        )
        axis.annotate(
            spec.label,
            (x, y),
            textcoords="offset points",
            xytext=(6, 6),
            ha="left",
        )

    axis.set_title("Carbon-Reduction versus Hop-Increase Trade-off Across Policies")
    axis.set_xlabel("Average hop increase vs traditional BGP (hops)")
    axis.set_ylabel("Average carbon reduction vs BGP (%)")
    axis.yaxis.set_major_formatter(PercentFormatter())
    axis.grid(alpha=0.25)
    figure.tight_layout()

    output_path = output_dir / "carbon_vs_hop_tradeoff.pdf"
    figure.savefig(output_path, format="pdf")
    plt.close(figure)
    return output_path


def plot_relative_change(
    cumulative_df: pd.DataFrame,
    *,
    output_dir: Path,
    change_threshold: float,
    recommended_n: int | None,
) -> Path:
    subset = cumulative_df[cumulative_df["run_count"] >= 2].copy()
    figure, axis = plt.subplots(figsize=(10, 6))

    for spec in TRACKED_POLICY_SPECS:
        policy_rows = subset[subset["policy_key"] == spec.key].sort_values("run_count")
        if policy_rows.empty:
            continue
        axis.plot(
            policy_rows["run_count"],
            policy_rows["relative_change"],
            marker="o",
            linewidth=2,
            label=spec.label,
            color=spec.color,
        )

    axis.axhline(
        change_threshold,
        color="#7A1F1F",
        linestyle=":",
        linewidth=1.5,
        label=f"Relative-change threshold ({change_threshold:.2%})",
    )
    apply_integer_run_ticks(axis, subset["run_count"])
    axis.set_xlabel("Number of runs (n)")
    axis.set_ylabel("Relative change from n-1 to n")
    axis.yaxis.set_major_formatter(PercentFormatter(xmax=1.0))
    axis.grid(axis="y", alpha=0.25)
    axis.legend()
    figure.tight_layout()

    output_path = output_dir / "carbon_reduction_relative_change.pdf"
    figure.savefig(output_path, format="pdf")
    plt.close(figure)
    return output_path


def plot_variability(
    cumulative_df: pd.DataFrame,
    *,
    output_dir: Path,
    cv_threshold: float,
    recommended_n: int | None,
) -> Path:
    figure, axis = plt.subplots(figsize=(10, 6))

    for spec in TRACKED_POLICY_SPECS:
        policy_rows = cumulative_df[cumulative_df["policy_key"] == spec.key].sort_values("run_count")
        if policy_rows.empty:
            continue
        axis.plot(
            policy_rows["run_count"],
            policy_rows["cumulative_cv"],
            marker="o",
            linewidth=2,
            label=spec.label,
            color=spec.color,
        )

    axis.axhline(
        cv_threshold,
        color="#7A1F1F",
        linestyle=":",
        linewidth=1.5,
        label=f"CV threshold ({cv_threshold:.2%})",
    )
    apply_integer_run_ticks(axis, cumulative_df["run_count"])
    axis.set_xlabel("Number of runs (n)")
    axis.set_ylabel("Coefficient of variation")
    axis.yaxis.set_major_formatter(PercentFormatter(xmax=1.0))
    axis.grid(axis="y", alpha=0.25)
    axis.legend()
    figure.tight_layout()

    output_path = output_dir / "carbon_reduction_variability.pdf"
    figure.savefig(output_path, format="pdf")
    plt.close(figure)
    return output_path


def write_report(
    *,
    output_path: Path,
    total_runs: int,
    selected_n: int,
    recommended_n: int | None,
    min_runs: int,
    change_threshold: float,
    cv_threshold: float,
    patience: int,
    policy_average_df: pd.DataFrame,
    stability_df: pd.DataFrame,
    warnings: list[str],
) -> None:
    lines = [
        "# Repeated-Run Carbon Reduction Convergence Analysis",
        "",
        "- Metric tracked: cumulative average carbon reduction (%) vs traditional BGP",
        "- Per-run value: total TCIM of each policy run, compared against the total TCIM of the BGP baseline from the same run",
        "- Supporting tradeoff view: cumulative average hop increase versus traditional BGP, plus a carbon-vs-hop tradeoff scatter",
        "- Additional run-level latency view: average latency paired with average path length for each run and each policy",
        f"- Runs analyzed: {total_runs}",
        f"- Minimum runs before testing stability: {min_runs}",
        f"- Relative-change threshold: {change_threshold:.2%}",
        f"- Variability threshold (coefficient of variation): {cv_threshold:.2%}",
        f"- Patience: {patience}",
        f"- Selected n for the final average: {selected_n}",
        (
            f"- Recommended stable n: {recommended_n}"
            if recommended_n is not None
            else "- Recommended stable n: not reached yet"
        ),
        "",
        "## Policy Averages",
        "",
        "| Policy | Runs Used | Avg Total TCIM | Avg Carbon Reduction (%) | Avg Path Hops | Avg Hop Change vs BGP | Avg Latency | Avg Latency Change vs BGP |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for _, row in policy_average_df.iterrows():
        lines.append(
            "| "
            + f"{row['policy_label']} | {int(row['runs_used'])} | "
            + f"{row['average_total_tcim']:.0f} | "
            + f"{row['average_carbon_reduction_pct']:.4f} | "
            + f"{row['average_path_hops']:.4f} | "
            + f"{row['average_path_hops_change_vs_bgp']:.4f} | "
            + f"{row['average_latency_avg']:.4f} | "
            + f"{row['average_latency_change_vs_bgp']:.4f} |"
        )

    lines.extend(
        [
            "",
            "## Stability Summary",
            "",
            "| Policy | Stable n | Available Runs | Latest Avg Carbon Reduction (%) | Latest Relative Change | Latest CV |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )

    for _, row in stability_df.iterrows():
        stable_n = "-" if pd.isna(row["stable_n"]) else int(row["stable_n"])
        relative_change = (
            "-"
            if pd.isna(row["latest_relative_change"])
            else f"{row['latest_relative_change']:.2%}"
        )
        latest_cv = (
            "-"
            if pd.isna(row["latest_cumulative_cv"])
            else f"{row['latest_cumulative_cv']:.2%}"
        )
        lines.append(
            "| "
            + f"{row['policy_label']} | {stable_n} | {int(row['available_runs'])} | "
            + f"{row['latest_cumulative_mean_reduction_pct']:.4f} | {relative_change} | {latest_cv} |"
        )

    if warnings:
        lines.extend(["", "## Skipped Runs", ""])
        for warning in warnings:
            lines.append(f"- {warning}")

    output_path.write_text("\n".join(lines) + "\n")


def analyze_runs(
    runs_root: str | Path,
    *,
    output_dir: str | Path | None = None,
    min_runs: int = 5,
    change_threshold: float = 0.01,
    cv_threshold: float = 0.05,
    patience: int = 1,
) -> AnalysisResult:
    runs_root_path = resolve_runs_root(runs_root)
    if not runs_root_path.exists():
        raise FileNotFoundError(f"Runs root does not exist: {runs_root_path}")

    output_dir_path = resolve_path(output_dir) if output_dir else runs_root_path / "analysis"
    output_dir_path.mkdir(parents=True, exist_ok=True)

    run_dirs, warnings = list_complete_runs(runs_root_path)
    if not run_dirs:
        raise FileNotFoundError(f"No complete run folders were found under {runs_root_path}")

    run_rows: list[dict[str, object]] = []
    for run_index, run_dir in enumerate(run_dirs, start=1):
        run_rows.extend(summarize_run(run_dir, run_index))

    run_summary_df = pd.DataFrame(run_rows)
    cumulative_df = build_cumulative_metrics(
        run_summary_df,
        min_runs=min_runs,
        change_threshold=change_threshold,
        cv_threshold=cv_threshold,
    )
    hop_increase_cumulative_df = build_cumulative_hop_increase(run_summary_df)
    stability_df = build_stability_summary(
        cumulative_df,
        min_runs=min_runs,
        patience=patience,
    )

    stable_values = stability_df["stable_n"].tolist()
    if any(pd.isna(value) for value in stable_values):
        recommended_n = None
    else:
        recommended_n = max(int(value) for value in stable_values)

    total_runs = len(run_dirs)
    selected_n = recommended_n if recommended_n is not None else total_runs
    converged = recommended_n is not None and total_runs >= recommended_n

    policy_average_df = build_policy_average_summary(run_summary_df, selected_n=selected_n)

    run_summary_path = output_dir_path / "policy_run_summary.csv"
    cumulative_summary_path = output_dir_path / "carbon_reduction_cumulative_summary.csv"
    hop_increase_summary_path = output_dir_path / "hop_increase_cumulative_summary.csv"
    policy_average_path = output_dir_path / "policy_average_summary.csv"
    stability_summary_path = output_dir_path / "stability_summary.csv"
    report_path = output_dir_path / "convergence_report.md"

    run_summary_df.to_csv(run_summary_path, index=False)
    cumulative_df.to_csv(cumulative_summary_path, index=False)
    hop_increase_cumulative_df.to_csv(hop_increase_summary_path, index=False)
    policy_average_df.to_csv(policy_average_path, index=False)
    stability_df.to_csv(stability_summary_path, index=False)

    convergence_plot_path = plot_carbon_reduction_convergence(
        cumulative_df,
        output_dir=output_dir_path,
        recommended_n=recommended_n,
    )
    hop_increase_plot_path = plot_hop_increase_convergence(
        hop_increase_cumulative_df,
        output_dir=output_dir_path,
        recommended_n=recommended_n,
    )
    path_latency_tradeoff_plot_path = plot_path_latency_tradeoff(
        run_summary_df,
        output_dir=output_dir_path,
    )
    tradeoff_plot_path = plot_tradeoff_scatter(
        policy_average_df,
        output_dir=output_dir_path,
        selected_n=selected_n,
    )
    change_plot_path = plot_relative_change(
        cumulative_df,
        output_dir=output_dir_path,
        change_threshold=change_threshold,
        recommended_n=recommended_n,
    )
    variability_plot_path = plot_variability(
        cumulative_df,
        output_dir=output_dir_path,
        cv_threshold=cv_threshold,
        recommended_n=recommended_n,
    )

    write_report(
        output_path=report_path,
        total_runs=total_runs,
        selected_n=selected_n,
        recommended_n=recommended_n,
        min_runs=min_runs,
        change_threshold=change_threshold,
        cv_threshold=cv_threshold,
        patience=patience,
        policy_average_df=policy_average_df,
        stability_df=stability_df,
        warnings=warnings,
    )

    return AnalysisResult(
        runs_root=runs_root_path,
        output_dir=output_dir_path,
        total_runs=total_runs,
        selected_n=selected_n,
        recommended_n=recommended_n,
        converged=converged,
        run_summary_path=run_summary_path,
        cumulative_summary_path=cumulative_summary_path,
        hop_increase_summary_path=hop_increase_summary_path,
        policy_average_path=policy_average_path,
        stability_summary_path=stability_summary_path,
        report_path=report_path,
        convergence_plot_path=convergence_plot_path,
        hop_increase_plot_path=hop_increase_plot_path,
        path_latency_tradeoff_plot_path=path_latency_tradeoff_plot_path,
        tradeoff_plot_path=tradeoff_plot_path,
        change_plot_path=change_plot_path,
        variability_plot_path=variability_plot_path,
        warnings=warnings,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Analyze repeated GEANT policy runs and find when the cumulative average carbon reduction becomes stable."
        )
    )
    parser.add_argument(
        "runs_root",
        nargs="?",
        default=str(DEFAULT_RUNS_ROOT),
        help="Folder containing repeated run directories, or a single completed run directory.",
    )
    parser.add_argument(
        "--output-dir",
        help="Where to write the plots, CSV summaries, and markdown report. Defaults to <runs_root>/analysis.",
    )
    parser.add_argument(
        "--min-runs",
        type=int,
        default=5,
        help="Do not declare stability before at least this many runs are available.",
    )
    parser.add_argument(
        "--change-threshold",
        type=float,
        default=0.01,
        help="Maximum allowed relative change between cumulative averages at n-1 and n.",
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
        help="How many consecutive stable points must remain stable from the chosen n onward.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = analyze_runs(
        args.runs_root,
        output_dir=args.output_dir,
        min_runs=args.min_runs,
        change_threshold=args.change_threshold,
        cv_threshold=args.cv_threshold,
        patience=args.patience,
    )

    print(f"Analyzed {result.total_runs} complete runs from {result.runs_root}")
    if result.recommended_n is None:
        print("Convergence not reached yet with the current thresholds.")
    else:
        print(f"Recommended stable n: {result.recommended_n}")
    print(f"Policy averages use the first n = {result.selected_n} run(s)")
    print(f"Outputs written to: {result.output_dir}")
    print(f"Summary report: {result.report_path}")

    for warning in result.warnings:
        print(f"Warning: {warning}")


if __name__ == "__main__":
    main()
