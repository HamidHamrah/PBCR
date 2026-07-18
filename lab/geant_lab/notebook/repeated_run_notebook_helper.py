from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.ticker import PercentFormatter
import pandas as pd
import seaborn as sns


NOTEBOOK_DIR = Path(__file__).resolve().parent
GEANT_DIR = NOTEBOOK_DIR.parent
DEFAULT_RUNS_ROOT = GEANT_DIR / "results" / "N_runs"

MATCH_COLS = ["src_as", "dst_as", "dst_ip"]
NUMERIC_COLUMNS = ["latency_avg", "candidate_paths", "path_hops", "tcim"]
POLICY_ORDER = ["bgp", "lcb", "pbcr"]
POLICY_DIRS = {
    "bgp": "baseline_run",
    "lcb": "gps_run",
    "pbcr": "pbcr_run",
}
POLICY_LABELS = {
    "bgp": "BGP",
    "lcb": "LCB",
    "pbcr": "PBCR",
}
POLICY_COLORS = {
    "bgp": "pink",
    "lcb": "green",
    "pbcr": "darkorange",
}

PLOT_TITLE_SIZE = 18
PLOT_LABEL_SIZE = 16
PLOT_TICK_SIZE = 14
TRADEOFF_TICK_SIZE = 17
PLOT_LEGEND_SIZE = 14
PLOT_ANNOTATION_SIZE = 14
PLOT_DPI = 300

TIMES_NEW_ROMAN_FONT_PATHS = [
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
]

POLICY_ANNOTATION_STYLES = {
    "bgp": {"xytext": (8, 8), "ha": "left", "va": "bottom"},
    "lcb": {"xytext": (-10, 18), "ha": "right", "va": "bottom", "arrow": True},
    "pbcr": {"xytext": (12, 14), "ha": "left", "va": "bottom", "arrow": True},
}

sns.set_theme(style="whitegrid", context="paper")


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
        font_family = ["Times New Roman"]
        font_serif = ["Times New Roman"]
        mathtext_fontset = "custom"
        mathtext_rm = "Times New Roman"
        mathtext_it = "Times New Roman:italic"
        mathtext_bf = "Times New Roman:bold"
    else:
        font_family = ["STIXGeneral"]
        font_serif = ["STIXGeneral", "Times", "DejaVu Serif"]
        mathtext_fontset = "stix"
        mathtext_rm = None
        mathtext_it = None
        mathtext_bf = None

    rc_params = {
        "figure.dpi": 180,
        "savefig.dpi": PLOT_DPI,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "font.family": font_family,
        "font.serif": font_serif,
        "font.size": PLOT_TICK_SIZE,
        "axes.titlesize": PLOT_TITLE_SIZE,
        "axes.labelsize": PLOT_LABEL_SIZE,
        "axes.titleweight": "bold",
        "axes.labelweight": "bold",
        "axes.linewidth": 1.4,
        "xtick.labelsize": PLOT_TICK_SIZE,
        "ytick.labelsize": PLOT_TICK_SIZE,
        "legend.fontsize": PLOT_LEGEND_SIZE,
        "legend.title_fontsize": PLOT_LEGEND_SIZE,
        "grid.linewidth": 0.9,
    }
    if mathtext_fontset == "custom":
        rc_params.update(
            {
                "mathtext.fontset": "custom",
                "mathtext.rm": mathtext_rm,
                "mathtext.it": mathtext_it,
                "mathtext.bf": mathtext_bf,
            }
        )
    else:
        rc_params["mathtext.fontset"] = "stix"

    plt.rcParams.update(rc_params)


configure_plot_fonts()


@dataclass
class RepeatedRunContext:
    batch_root: Path
    output_dir: Path
    run_dirs: list[Path]
    run_names: list[str]
    warnings: list[str]
    raw_policy_frames: dict[str, pd.DataFrame]
    averaged_policy_frames: dict[str, pd.DataFrame]


def natural_sort_key(value: str) -> list[object]:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", value)]


def style_axis(
    ax: plt.Axes,
    *,
    title: str | None = None,
    xlabel: str | None = None,
    ylabel: str | None = None,
) -> plt.Axes:
    if title is not None:
        ax.set_title(title, fontweight="bold", fontsize=PLOT_TITLE_SIZE)
    if xlabel is not None:
        ax.set_xlabel(xlabel, fontweight="bold", fontsize=PLOT_LABEL_SIZE)
    if ylabel is not None:
        ax.set_ylabel(ylabel, fontweight="bold", fontsize=PLOT_LABEL_SIZE)

    for tick_label in ax.get_xticklabels() + ax.get_yticklabels():
        tick_label.set_fontweight("bold")
        tick_label.set_fontsize(PLOT_TICK_SIZE)

    legend = ax.get_legend()
    if legend is not None:
        legend.set_title(
            legend.get_title().get_text(),
            prop={"weight": "bold", "size": PLOT_LEGEND_SIZE},
        )
        for text in legend.get_texts():
            text.set_fontweight("bold")
            text.set_fontsize(PLOT_LEGEND_SIZE)

    for spine in ax.spines.values():
        spine.set_linewidth(1.2)

    return ax


def save_plot(filename: str | Path | None) -> None:
    if filename:
        plt.savefig(filename, dpi=PLOT_DPI, bbox_inches="tight")


def annotate_policy_point(
    ax: plt.Axes,
    label: str,
    x: float,
    y: float,
    policy_key: str | None = None,
) -> None:
    style = POLICY_ANNOTATION_STYLES.get(
        policy_key or "",
        {"xytext": (7, 6), "ha": "left", "va": "bottom"},
    )
    arrowprops = None
    if style.get("arrow"):
        arrowprops = {
            "arrowstyle": "-",
            "color": "#444444",
            "lw": 1.4,
            "shrinkA": 4,
            "shrinkB": 6,
        }

    ax.annotate(
        label,
        (x, y),
        textcoords="offset points",
        xytext=style["xytext"],
        ha=style["ha"],
        va=style["va"],
        fontsize=PLOT_ANNOTATION_SIZE,
        fontweight="bold",
        arrowprops=arrowprops,
        bbox={
            "boxstyle": "round,pad=0.15",
            "facecolor": "white",
            "edgecolor": "none",
            "alpha": 0.85,
        },
    )

def pad_tradeoff_axes(ax: plt.Axes, xs: list[float], ys: list[float]) -> None:
    if not xs or not ys:
        return

    x_min = min(xs)
    x_max = max(xs)
    y_min = min(ys)
    y_max = max(ys)

    x_span = max(x_max - x_min, 1.0)
    y_span = max(y_max - y_min, 1.0)

    left_pad = max(x_span * 0.06, 0.20)
    right_pad = max(x_span * 0.18, 0.35)
    lower_pad = max(y_span * 0.06, 0.6)
    upper_pad = max(y_span * 0.18, 1.8)

    ax.set_xlim(min(0.0, x_min) - left_pad, x_max + right_pad)
    ax.set_ylim(min(0.0, y_min) - lower_pad, y_max + upper_pad)


def style_tradeoff_ticks(ax: plt.Axes) -> None:
    for tick_label in ax.get_xticklabels() + ax.get_yticklabels():
        tick_label.set_fontsize(TRADEOFF_TICK_SIZE)
        tick_label.set_fontweight("bold")


def filter_tradeoff_policies(
    tradeoff_df: pd.DataFrame,
    exclude_policies: tuple[str, ...] = (),
) -> pd.DataFrame:
    if not exclude_policies:
        return tradeoff_df.copy()
    excluded = set(exclude_policies)
    return tradeoff_df[~tradeoff_df["policy"].isin(excluded)].copy()


def resolve_batch_root(raw_path: str | Path) -> Path:
    path = Path(raw_path).expanduser()
    candidates: list[Path] = []

    if path.is_absolute():
        candidates.append(path)
    else:
        candidates.append((NOTEBOOK_DIR / path).resolve())
        candidates.append((GEANT_DIR / path).resolve())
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


def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    cleaned = df.copy()
    if "dst_as" in cleaned.columns:
        cleaned = cleaned[cleaned["dst_as"].fillna("").astype(str) != "Local"].copy()

    for column in MATCH_COLS:
        if column in cleaned.columns:
            cleaned[column] = cleaned[column].astype(str)

    for column in NUMERIC_COLUMNS:
        if column in cleaned.columns:
            cleaned[column] = pd.to_numeric(cleaned[column], errors="coerce")

    return cleaned


def list_complete_runs(batch_root: Path) -> tuple[list[Path], list[str]]:
    warnings: list[str] = []

    if all((batch_root / dirname).is_dir() for dirname in POLICY_DIRS.values()):
        return [batch_root], warnings

    candidates = [
        path
        for path in batch_root.iterdir()
        if path.is_dir() and path.name != "analysis"
    ]
    candidates.sort(key=lambda path: natural_sort_key(path.name))

    complete_runs: list[Path] = []
    for run_dir in candidates:
        missing = []
        for dirname in POLICY_DIRS.values():
            policy_dir = run_dir / dirname
            if not policy_dir.is_dir() or not any(policy_dir.glob("*.csv")):
                missing.append(dirname)
        if missing:
            warnings.append(
                f"Skipped {run_dir.name}: missing completed policy folders {', '.join(missing)}."
            )
            continue
        complete_runs.append(run_dir)

    return complete_runs, warnings


def load_policy_run_frame(policy_dir: Path, *, run_name: str, run_index: int) -> pd.DataFrame:
    files = sorted(policy_dir.glob("*.csv"))
    if not files:
        raise FileNotFoundError(f"No CSV files found in {policy_dir}")

    frames = [pd.read_csv(path) for path in files]
    frame = clean_data(pd.concat(frames, ignore_index=True))
    frame["run_name"] = run_name
    frame["run_index"] = run_index
    return frame


def average_policy_frame(raw_frame: pd.DataFrame) -> pd.DataFrame:
    numeric_cols = [column for column in NUMERIC_COLUMNS if column in raw_frame.columns]
    averaged = (
        raw_frame.groupby(MATCH_COLS, dropna=False)[numeric_cols]
        .mean()
        .reset_index()
    )
    return averaged


def load_repeated_run_context(
    batch_root: str | Path,
    output_dir: str | Path | None = None,
) -> RepeatedRunContext:
    batch_root_path = resolve_batch_root(batch_root)
    if not batch_root_path.exists():
        raise FileNotFoundError(f"Batch root does not exist: {batch_root_path}")

    run_dirs, warnings = list_complete_runs(batch_root_path)
    if not run_dirs:
        raise FileNotFoundError(f"No complete repeated runs were found under {batch_root_path}")

    output_dir_path = Path(output_dir).expanduser().resolve() if output_dir else NOTEBOOK_DIR / "outputs" / batch_root_path.name
    output_dir_path.mkdir(parents=True, exist_ok=True)

    raw_policy_frames: dict[str, pd.DataFrame] = {}
    averaged_policy_frames: dict[str, pd.DataFrame] = {}

    for policy in POLICY_ORDER:
        policy_frames = []
        for run_index, run_dir in enumerate(run_dirs, start=1):
            policy_frames.append(
                load_policy_run_frame(
                    run_dir / POLICY_DIRS[policy],
                    run_name=run_dir.name,
                    run_index=run_index,
                )
            )
        raw_frame = pd.concat(policy_frames, ignore_index=True)
        raw_policy_frames[policy] = raw_frame
        averaged_policy_frames[policy] = average_policy_frame(raw_frame)

    return RepeatedRunContext(
        batch_root=batch_root_path,
        output_dir=output_dir_path,
        run_dirs=run_dirs,
        run_names=[run_dir.name for run_dir in run_dirs],
        warnings=warnings,
        raw_policy_frames=raw_policy_frames,
        averaged_policy_frames=averaged_policy_frames,
    )


def build_long_metric_df(ctx: RepeatedRunContext, metric: str) -> pd.DataFrame:
    frames = []
    for policy in POLICY_ORDER:
        frame = ctx.averaged_policy_frames[policy][MATCH_COLS + [metric]].copy()
        frame["policy"] = policy
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def get_selected_policies(exclude_policies: tuple[str, ...] = ()) -> list[str]:
    excluded = set(exclude_policies)
    return [policy for policy in POLICY_ORDER if policy not in excluded]


def merge_metric_frames_for_run(
    ctx: RepeatedRunContext,
    metric: str,
    run_name: str,
) -> pd.DataFrame:
    merged = None
    for policy in POLICY_ORDER:
        frame = ctx.raw_policy_frames[policy]
        run_frame = frame[frame["run_name"] == run_name]
        subset = run_frame[MATCH_COLS + [metric]].copy()
        subset.rename(columns={metric: f"{metric}_{policy}"}, inplace=True)
        if merged is None:
            merged = subset
        else:
            merged = merged.merge(subset, on=MATCH_COLS, how="inner")
    return merged


def as_metric_table(
    ctx: RepeatedRunContext,
    metric: str,
    agg: str = "median",
    exclude_policies: tuple[str, ...] = (),
) -> pd.DataFrame:
    per_run_tables = []
    selected_policies = get_selected_policies(exclude_policies)
    metric_cols = [f"{metric}_{policy}" for policy in selected_policies]

    for run_name in ctx.run_names:
        merged = merge_metric_frames_for_run(ctx, metric, run_name)
        if merged.empty:
            continue
        run_table = merged.groupby("src_as")[metric_cols].agg(agg).reset_index()
        run_table["run_name"] = run_name
        per_run_tables.append(run_table)

    if not per_run_tables:
        raise ValueError(f"No comparable rows found for metric '{metric}'.")

    combined = pd.concat(per_run_tables, ignore_index=True)
    table = combined.groupby("src_as")[metric_cols].mean()
    table = table.sort_values(by=f"{metric}_bgp")
    return table


def plot_as_metric(
    ctx: RepeatedRunContext,
    metric: str,
    agg: str = "median",
    exclude_policies: tuple[str, ...] = (),
    ylabel: str | None = None,
    filename: str | Path | None = None,
) -> pd.DataFrame:
    selected_policies = get_selected_policies(exclude_policies)
    table = as_metric_table(ctx, metric, agg=agg, exclude_policies=exclude_policies)
    colors = [POLICY_COLORS[policy] for policy in selected_policies]
    ax = table.plot(kind="bar", color=colors)
    ax.legend([POLICY_LABELS[policy] for policy in selected_policies], title=None)
    style_axis(
        ax,
        xlabel="Autonomous System",
        ylabel=ylabel or f"Average {agg.title()} {metric.upper()} Across Runs",
    )
    plt.tight_layout()
    save_plot(filename)
    plt.show()
    return table


def plot_as_metric_with_pct_vs_bgp(
    ctx: RepeatedRunContext,
    metric: str,
    agg: str = "mean",
    exclude_policies: tuple[str, ...] = (),
    ylabel: str | None = None,
    filename: str | Path | None = None,
) -> pd.DataFrame:
    selected_policies = get_selected_policies(exclude_policies)
    table = as_metric_table(ctx, metric, agg=agg, exclude_policies=exclude_policies)
    colors = [POLICY_COLORS[policy] for policy in selected_policies]
    ax = table.plot(kind="bar", color=colors)
    ax.legend([POLICY_LABELS[policy] for policy in selected_policies], title=None)
    style_axis(
        ax,
        xlabel="Autonomous System",
        ylabel=ylabel or f"Average {agg.title()} {metric.upper()} Across Runs",
    )
    bgp_col = f"{metric}_bgp"
    for idx, policy in enumerate(selected_policies):
        if policy == "bgp":
            continue
        policy_col = f"{metric}_{policy}"
        container = ax.containers[idx]
        for patch, (_, row) in zip(container.patches, table.iterrows()):
            bgp_val = row[bgp_col]
            policy_val = row[policy_col]
            if bgp_val == 0:
                continue
            pct = ((policy_val - bgp_val) / bgp_val) * 100
            ax.annotate(
                f"{pct:.1f}%",
                (patch.get_x() + patch.get_width() / 2, patch.get_height()),
                xytext=(0, 2),
                textcoords="offset points",
                ha="center",
                va="bottom",
                rotation=90,
                fontsize=PLOT_TICK_SIZE,
                fontweight="bold",
            )
    plt.tight_layout()
    save_plot(filename)
    plt.show()
    return table


def plot_tcim_across_source_ases(
    ctx: RepeatedRunContext,
    agg: str = "median",
    exclude_policies: tuple[str, ...] = (),
    filename: str | Path | None = None,
) -> pd.DataFrame:
    return plot_as_metric(
        ctx,
        metric="tcim",
        agg=agg,
        exclude_policies=exclude_policies,
        ylabel=f"Average {agg.title()} TCIM Across Source ASes",
        filename=filename,
    )


def plot_tcim_across_source_ases_pct_vs_bgp(
    ctx: RepeatedRunContext,
    agg: str = "median",
    exclude_policies: tuple[str, ...] = (),
    filename: str | Path | None = None,
) -> pd.DataFrame:
    return plot_as_metric_with_pct_vs_bgp(
        ctx,
        metric="tcim",
        agg=agg,
        exclude_policies=exclude_policies,
        ylabel=f"Average {agg.title()} TCIM Across Source ASes",
        filename=filename,
    )


def plot_metric_distribution(
    ctx: RepeatedRunContext,
    metric: str,
    kind: str = "violin",
    ylabel: str | None = None,
    filename: str | Path | None = None,
) -> pd.DataFrame:
    long_df = build_long_metric_df(ctx, metric)
    palette = [POLICY_COLORS[policy] for policy in POLICY_ORDER]

    if kind == "violin":
        ax = sns.violinplot(
            data=long_df,
            x="policy",
            y=metric,
            hue="policy",
            order=POLICY_ORDER,
            palette=palette,
            inner="box",
            cut=0,
            legend=False,
        )
    elif kind == "box":
        ax = sns.boxplot(
            data=long_df,
            x="policy",
            y=metric,
            hue="policy",
            order=POLICY_ORDER,
            palette=palette,
            dodge=False,
            showfliers=False,
            legend=False,
        )
    elif kind == "strip":
        ax = sns.stripplot(
            data=long_df,
            x="policy",
            y=metric,
            hue="policy",
            order=POLICY_ORDER,
            palette=palette,
            dodge=False,
            jitter=0.22,
            alpha=0.4,
            size=3,
            legend=False,
        )
    elif kind == "swarm":
        ax = sns.swarmplot(
            data=long_df,
            x="policy",
            y=metric,
            hue="policy",
            order=POLICY_ORDER,
            palette=palette,
            dodge=False,
            alpha=0.7,
            size=3,
            legend=False,
        )
    else:
        raise ValueError(f"Unsupported distribution plot kind: {kind}")

    if ax.legend_ is not None:
        ax.legend_.remove()

    style_axis(
        ax,
        xlabel="Policy",
        ylabel=ylabel or f"Average {metric.upper()} Across Runs",
    )
    plt.tight_layout()
    save_plot(filename)
    plt.show()
    return long_df


def plot_metric_ecdf(
    ctx: RepeatedRunContext,
    metric: str,
    xlabel: str | None = None,
    filename: str | Path | None = None,
) -> pd.DataFrame:
    long_df = build_long_metric_df(ctx, metric)
    ax = sns.ecdfplot(
        data=long_df,
        x=metric,
        hue="policy",
        hue_order=POLICY_ORDER,
        palette=[POLICY_COLORS[policy] for policy in POLICY_ORDER],
        linewidth=2,
    )
    style_axis(
        ax,
        xlabel=xlabel or f"Average {metric.upper()} Across Runs",
        ylabel="Empirical Cumulative Probability",
    )
    handles, labels = ax.get_legend_handles_labels()
    if labels:
        ax.legend(
            handles=handles,
            labels=[POLICY_LABELS.get(label, label) for label in labels],
            title=None,
        )
    plt.tight_layout()
    save_plot(filename)
    plt.show()
    return long_df


def build_policy_summary(ctx: RepeatedRunContext) -> pd.DataFrame:
    rows = []
    for policy in POLICY_ORDER:
        frame = ctx.raw_policy_frames[policy]
        per_run = (
            frame.groupby("run_name")
            .agg(
                rows=("dst_ip", "size"),
                total_tcim=("tcim", "sum"),
                median_tcim=("tcim", "median"),
                mean_path_hops=("path_hops", "mean"),
                median_path_hops=("path_hops", "median"),
                mean_latency_avg=("latency_avg", "mean"),
                median_latency_avg=("latency_avg", "median"),
            )
            .reset_index()
        )
        rows.append(
            {
                "policy": policy,
                "rows": per_run["rows"].mean(),
                "total_tcim": per_run["total_tcim"].mean(),
                "median_tcim": per_run["median_tcim"].mean(),
                "mean_path_hops": per_run["mean_path_hops"].mean(),
                "median_path_hops": per_run["median_path_hops"].mean(),
                "mean_latency_avg": per_run["mean_latency_avg"].mean(),
                "median_latency_avg": per_run["median_latency_avg"].mean(),
            }
        )
    return pd.DataFrame(rows).set_index("policy")


def build_tcim_reduction_summary(summary_df: pd.DataFrame) -> pd.DataFrame:
    bgp_total = summary_df.loc["bgp", "total_tcim"]
    rows = []
    for policy in POLICY_ORDER:
        total = summary_df.loc[policy, "total_tcim"]
        rows.append(
            {
                "policy": policy,
                "total_tcim": total,
                "pct_vs_bgp": ((total - bgp_total) / bgp_total) * 100,
            }
        )
    return pd.DataFrame(rows).set_index("policy")


def build_hop_summary(summary_df: pd.DataFrame) -> pd.DataFrame:
    bgp_mean = summary_df.loc["bgp", "mean_path_hops"]
    bgp_median = summary_df.loc["bgp", "median_path_hops"]
    rows = []
    for policy in POLICY_ORDER:
        mean_hops = summary_df.loc[policy, "mean_path_hops"]
        median_hops = summary_df.loc[policy, "median_path_hops"]
        rows.append(
            {
                "policy": policy,
                "mean_path_hops": mean_hops,
                "median_path_hops": median_hops,
                "mean_hops_delta_vs_bgp": mean_hops - bgp_mean,
                "median_hops_delta_vs_bgp": median_hops - bgp_median,
            }
        )
    return pd.DataFrame(rows).set_index("policy")


def build_hop_increase_summary_table(
    ctx: RepeatedRunContext,
    decimals: int = 4,
) -> pd.DataFrame:
    analyzed_summary_df = load_policy_average_summary(ctx)
    if analyzed_summary_df is not None and {
        "policy_key",
        "average_path_hops",
        "average_baseline_path_hops",
        "average_path_hops_change_vs_bgp",
    }.issubset(analyzed_summary_df.columns):
        hop_df = analyzed_summary_df.rename(
            columns={
                "policy_key": "policy",
                "average_path_hops": "average_path_hops",
                "average_baseline_path_hops": "baseline_path_hops",
                "average_path_hops_change_vs_bgp": "hop_increase_vs_bgp",
            }
        ).copy()
        hop_df["hop_increase_pct_vs_bgp"] = hop_df.apply(
            lambda row: 0.0
            if row["baseline_path_hops"] == 0
            else (row["hop_increase_vs_bgp"] / row["baseline_path_hops"]) * 100.0,
            axis=1,
        )
    else:
        summary_df = build_policy_summary(ctx)
        bgp_mean_hops = summary_df.loc["bgp", "mean_path_hops"]
        rows = []
        for policy in POLICY_ORDER:
            mean_path_hops = summary_df.loc[policy, "mean_path_hops"]
            hop_increase_vs_bgp = mean_path_hops - bgp_mean_hops
            rows.append(
                {
                    "policy": policy,
                    "average_path_hops": mean_path_hops,
                    "hop_increase_vs_bgp": hop_increase_vs_bgp,
                    "hop_increase_pct_vs_bgp": (
                        0.0
                        if bgp_mean_hops == 0
                        else (hop_increase_vs_bgp / bgp_mean_hops) * 100.0
                    ),
                }
            )
        hop_df = pd.DataFrame(rows)

    hop_df["policy_order"] = hop_df["policy"].map(
        {policy: index for index, policy in enumerate(POLICY_ORDER)}
    )
    hop_df["Policy"] = hop_df["policy"].map(POLICY_LABELS)
    hop_df = hop_df.sort_values("policy_order").drop(columns="policy_order")
    hop_df = hop_df.rename(
        columns={
            "average_path_hops": "Avg path hops",
            "hop_increase_vs_bgp": "Hop increase vs BGP (hops)",
            "hop_increase_pct_vs_bgp": "Hop increase vs BGP (%)",
        }
    )
    hop_df = hop_df[
        [
            "Policy",
            "Avg path hops",
            "Hop increase vs BGP (%)",
            "Hop increase vs BGP (hops)",
        ]
    ]
    return hop_df.round(decimals)


def load_policy_average_summary(ctx: RepeatedRunContext) -> pd.DataFrame | None:
    summary_path = ctx.batch_root / "analysis" / "policy_average_summary.csv"
    if not summary_path.exists():
        return None

    summary_df = pd.read_csv(summary_path)
    required_columns = {
        "policy_key",
        "average_carbon_reduction_pct",
        "average_path_hops_change_vs_bgp",
    }
    if not required_columns.issubset(summary_df.columns):
        return None

    return summary_df


def build_carbon_hop_tradeoff_df(ctx: RepeatedRunContext) -> pd.DataFrame:
    analyzed_summary_df = load_policy_average_summary(ctx)
    if analyzed_summary_df is not None and {
        "policy_key",
        "average_carbon_reduction_pct",
        "average_path_hops_change_vs_bgp",
        "average_baseline_path_hops",
    }.issubset(analyzed_summary_df.columns):
        tradeoff_df = analyzed_summary_df.rename(
            columns={
                "policy_key": "policy",
                "average_carbon_reduction_pct": "carbon_reduction_pct",
                "average_path_hops_change_vs_bgp": "hop_increase_vs_bgp",
                "average_baseline_path_hops": "baseline_path_hops",
            }
        ).copy()
        tradeoff_df["hop_increase_pct_vs_bgp"] = tradeoff_df.apply(
            lambda row: 0.0
            if row["baseline_path_hops"] == 0
            else (row["hop_increase_vs_bgp"] / row["baseline_path_hops"]) * 100.0,
            axis=1,
        )
        tradeoff_df["policy_label"] = tradeoff_df["policy"].map(POLICY_LABELS)
        return tradeoff_df[
            [
                "policy",
                "policy_label",
                "carbon_reduction_pct",
                "hop_increase_vs_bgp",
                "hop_increase_pct_vs_bgp",
            ]
        ]

    summary_df = build_policy_summary(ctx)
    bgp_total_tcim = summary_df.loc["bgp", "total_tcim"]
    bgp_mean_hops = summary_df.loc["bgp", "mean_path_hops"]

    rows = []
    for policy in POLICY_ORDER:
        total_tcim = summary_df.loc[policy, "total_tcim"]
        mean_path_hops = summary_df.loc[policy, "mean_path_hops"]
        carbon_reduction_pct = (
            0.0
            if bgp_total_tcim == 0
            else ((bgp_total_tcim - total_tcim) / bgp_total_tcim) * 100
        )
        rows.append(
            {
                "policy": policy,
                "policy_label": POLICY_LABELS[policy],
                "carbon_reduction_pct": carbon_reduction_pct,
                "hop_increase_vs_bgp": mean_path_hops - bgp_mean_hops,
                "hop_increase_pct_vs_bgp": (
                    0.0
                    if bgp_mean_hops == 0
                    else ((mean_path_hops - bgp_mean_hops) / bgp_mean_hops) * 100.0
                ),
            }
        )

    return pd.DataFrame(rows)


def build_carbon_hop_tradeoff_table(
    ctx: RepeatedRunContext,
    decimals: int = 4,
) -> pd.DataFrame:
    tradeoff_df = build_carbon_hop_tradeoff_df(ctx).copy()
    tradeoff_df["policy_order"] = tradeoff_df["policy"].map(
        {policy: index for index, policy in enumerate(POLICY_ORDER)}
    )
    tradeoff_df = tradeoff_df.sort_values("policy_order").drop(columns="policy_order")
    tradeoff_df = tradeoff_df.rename(
        columns={
            "policy_label": "Policy",
            "carbon_reduction_pct": "Avg carbon reduction vs BGP (%)",
            "hop_increase_pct_vs_bgp": "Avg hop increase vs BGP (%)",
            "hop_increase_vs_bgp": "Avg hop increase vs BGP (hops)",
        }
    )
    tradeoff_df = tradeoff_df[
        [
            "Policy",
            "Avg carbon reduction vs BGP (%)",
            "Avg hop increase vs BGP (%)",
            "Avg hop increase vs BGP (hops)",
        ]
    ]
    return tradeoff_df.round(decimals)


def build_carbon_latency_tradeoff_df(ctx: RepeatedRunContext) -> pd.DataFrame:
    analyzed_summary_df = load_policy_average_summary(ctx)
    if analyzed_summary_df is not None and {
        "policy_key",
        "average_carbon_reduction_pct",
        "average_latency_change_vs_bgp",
        "average_baseline_latency_avg",
    }.issubset(analyzed_summary_df.columns):
        tradeoff_df = analyzed_summary_df.rename(
            columns={
                "policy_key": "policy",
                "average_carbon_reduction_pct": "carbon_reduction_pct",
                "average_latency_change_vs_bgp": "latency_increase_vs_bgp",
                "average_baseline_latency_avg": "baseline_latency_avg",
            }
        ).copy()
        tradeoff_df["latency_increase_pct_vs_bgp"] = tradeoff_df.apply(
            lambda row: 0.0
            if row["baseline_latency_avg"] == 0
            else (row["latency_increase_vs_bgp"] / row["baseline_latency_avg"]) * 100.0,
            axis=1,
        )
        tradeoff_df["policy_label"] = tradeoff_df["policy"].map(POLICY_LABELS)
        return tradeoff_df[
            [
                "policy",
                "policy_label",
                "carbon_reduction_pct",
                "latency_increase_vs_bgp",
                "latency_increase_pct_vs_bgp",
            ]
        ]

    summary_df = build_policy_summary(ctx)
    bgp_total_tcim = summary_df.loc["bgp", "total_tcim"]
    bgp_mean_latency = summary_df.loc["bgp", "mean_latency_avg"]

    rows = []
    for policy in POLICY_ORDER:
        total_tcim = summary_df.loc[policy, "total_tcim"]
        mean_latency = summary_df.loc[policy, "mean_latency_avg"]
        carbon_reduction_pct = (
            0.0
            if bgp_total_tcim == 0
            else ((bgp_total_tcim - total_tcim) / bgp_total_tcim) * 100
        )
        rows.append(
            {
                "policy": policy,
                "policy_label": POLICY_LABELS[policy],
                "carbon_reduction_pct": carbon_reduction_pct,
                "latency_increase_vs_bgp": mean_latency - bgp_mean_latency,
                "latency_increase_pct_vs_bgp": (
                    0.0
                    if bgp_mean_latency == 0
                    else ((mean_latency - bgp_mean_latency) / bgp_mean_latency) * 100.0
                ),
            }
        )

    return pd.DataFrame(rows)


def build_carbon_latency_tradeoff_table(
    ctx: RepeatedRunContext,
    decimals: int = 4,
) -> pd.DataFrame:
    tradeoff_df = build_carbon_latency_tradeoff_df(ctx).copy()
    tradeoff_df["policy_order"] = tradeoff_df["policy"].map(
        {policy: index for index, policy in enumerate(POLICY_ORDER)}
    )
    tradeoff_df = tradeoff_df.sort_values("policy_order").drop(columns="policy_order")
    tradeoff_df = tradeoff_df.rename(
        columns={
            "policy_label": "Policy",
            "carbon_reduction_pct": "Avg carbon reduction vs BGP (%)",
            "latency_increase_pct_vs_bgp": "Avg latency increase vs BGP (%)",
            "latency_increase_vs_bgp": "Avg latency increase vs BGP",
        }
    )
    tradeoff_df = tradeoff_df[
        [
            "Policy",
            "Avg carbon reduction vs BGP (%)",
            "Avg latency increase vs BGP (%)",
            "Avg latency increase vs BGP",
        ]
    ]
    return tradeoff_df.round(decimals)


def build_reachable_prefix_df(ctx: RepeatedRunContext) -> pd.DataFrame:
    frames = []
    for policy in POLICY_ORDER:
        frame = ctx.raw_policy_frames[policy]
        total_per_run = frame.groupby("run_name")["dst_ip"].nunique().rename("total_prefixes").reset_index()
        as_per_run = (
            frame.groupby(["run_name", "src_as"])
            .agg(prefix_cnt=("dst_ip", "nunique"))
            .reset_index()
        )
        reachable = as_per_run.merge(total_per_run, on="run_name", how="left")
        reachable["pct_prefixes_reachable"] = (
            reachable["prefix_cnt"] / reachable["total_prefixes"]
        ) * 100
        averaged = (
            reachable.groupby("src_as", as_index=False)["pct_prefixes_reachable"]
            .mean()
        )
        averaged["policy"] = policy
        frames.append(averaged)
    return pd.concat(frames, ignore_index=True)


def plot_reachable_prefixes(
    ctx: RepeatedRunContext,
    filename: str | Path | None = None,
) -> pd.DataFrame:
    reachable_df = build_reachable_prefix_df(ctx)
    ax = sns.barplot(
        data=reachable_df,
        x="src_as",
        y="pct_prefixes_reachable",
        hue="policy",
        hue_order=POLICY_ORDER,
        palette=[POLICY_COLORS[policy] for policy in POLICY_ORDER],
    )
    ax.tick_params(axis="x", labelrotation=90)
    style_axis(
        ax,
        xlabel="Source AS",
        ylabel="Average Reachable Prefixes (%) Across Runs",
    )
    ax.legend(
        title=None,
        loc="center left",
        bbox_to_anchor=(1.01, 0.5),
        borderaxespad=0.0,
    )
    plt.tight_layout(rect=(0, 0, 0.88, 1))
    save_plot(filename)
    plt.show()
    return reachable_df


def build_tcim_hops_tradeoff_df(
    ctx: RepeatedRunContext,
    agg: str = "median",
) -> pd.DataFrame:
    frames = []
    for policy in POLICY_ORDER:
        per_run = (
            ctx.raw_policy_frames[policy]
            .groupby(["run_name", "src_as"])
            .agg(tcim=("tcim", agg), path_hops=("path_hops", agg))
            .reset_index()
        )
        averaged = (
            per_run.groupby("src_as", as_index=False)[["tcim", "path_hops"]]
            .mean()
        )
        averaged["policy"] = policy
        frames.append(averaged)
    return pd.concat(frames, ignore_index=True)


def plot_tcim_vs_hops_scatter(
    ctx: RepeatedRunContext,
    agg: str = "median",
    filename: str | Path | None = None,
) -> pd.DataFrame:
    tradeoff_df = build_tcim_hops_tradeoff_df(ctx, agg=agg)
    ax = sns.scatterplot(
        data=tradeoff_df,
        x="path_hops",
        y="tcim",
        hue="policy",
        hue_order=POLICY_ORDER,
        style="policy",
        palette=[POLICY_COLORS[policy] for policy in POLICY_ORDER],
        s=90,
        alpha=0.85,
    )
    style_axis(
        ax,
        xlabel=f"Average {agg.title()} Path Hops per AS Across Runs",
        ylabel=f"Average {agg.title()} TCIM per AS Across Runs",
    )
    ax.legend(title=None)
    plt.tight_layout()
    save_plot(filename)
    plt.show()
    return tradeoff_df


def plot_carbon_vs_hop_tradeoff(
    ctx: RepeatedRunContext,
    exclude_policies: tuple[str, ...] = (),
    filename: str | Path | None = None,
) -> pd.DataFrame:
    tradeoff_df = filter_tradeoff_policies(
        build_carbon_hop_tradeoff_df(ctx),
        exclude_policies=exclude_policies,
    )
    xs: list[float] = []
    ys: list[float] = []

    fig, ax = plt.subplots(figsize=(8.5, 6.5))
    ax.axvline(0, color="#8B8B8B", linestyle=":", linewidth=1.0, alpha=0.7)
    ax.axhline(0, color="#8B8B8B", linestyle=":", linewidth=1.0, alpha=0.7)

    for policy in POLICY_ORDER:
        row = tradeoff_df[tradeoff_df["policy"] == policy]
        if row.empty:
            continue
        if policy == "bgp":
            continue
        x = float(row.iloc[0]["hop_increase_pct_vs_bgp"])
        y = float(row.iloc[0]["carbon_reduction_pct"])
        xs.append(x)
        ys.append(y)
        ax.scatter(
            x,
            y,
            s=170,
            color=POLICY_COLORS[policy],
            edgecolor="black",
            linewidth=1.0,
            zorder=3,
        )
        annotate_policy_point(ax, row.iloc[0]["policy_label"], x, y, policy)

    style_axis(
        ax,
        xlabel="Average hop increase (%)",
        ylabel="Average carbon reduction (%)",
    )
    pad_tradeoff_axes(ax, xs, ys)
    ax.set_ylim(15, 25)
    ax.xaxis.set_major_formatter(PercentFormatter())
    ax.yaxis.set_major_formatter(PercentFormatter())
    style_tradeoff_ticks(ax)
    ax.grid(alpha=0.25)
    plt.tight_layout()
    save_plot(filename)
    plt.show()
    return tradeoff_df


def plot_carbon_vs_latency_tradeoff(
    ctx: RepeatedRunContext,
    exclude_policies: tuple[str, ...] = (),
    x_mode: str = "pct",
    filename: str | Path | None = None,
) -> pd.DataFrame:
    tradeoff_df = filter_tradeoff_policies(
        build_carbon_latency_tradeoff_df(ctx),
        exclude_policies=exclude_policies,
    )
    xs: list[float] = []
    ys: list[float] = []

    if x_mode == "pct":
        x_column = "latency_increase_pct_vs_bgp"
        x_label = "Average latency increase (%)"
        x_transform = lambda value: value
        use_percent_formatter = True
    elif x_mode == "ms":
        x_column = "latency_increase_vs_bgp"
        x_label = "Average latency increase (ms)"
        x_transform = lambda value: value
        use_percent_formatter = False
    elif x_mode == "seconds":
        x_column = "latency_increase_vs_bgp"
        x_label = "Average latency increase (s)"
        x_transform = lambda value: value / 1000.0
        use_percent_formatter = False
    else:
        raise ValueError("x_mode must be one of: 'pct', 'ms', 'seconds'")

    fig, ax = plt.subplots(figsize=(8.5, 6.5))
    ax.axvline(0, color="#8B8B8B", linestyle=":", linewidth=1.0, alpha=0.7)
    ax.axhline(0, color="#8B8B8B", linestyle=":", linewidth=1.0, alpha=0.7)

    for policy in POLICY_ORDER:
        row = tradeoff_df[tradeoff_df["policy"] == policy]
        if row.empty:
            continue
        if policy == "bgp":
            continue
        x = float(x_transform(float(row.iloc[0][x_column])))
        y = float(row.iloc[0]["carbon_reduction_pct"])
        xs.append(x)
        ys.append(y)
        ax.scatter(
            x,
            y,
            s=170,
            color=POLICY_COLORS[policy],
            edgecolor="black",
            linewidth=1.0,
            zorder=3,
        )
        annotate_policy_point(ax, row.iloc[0]["policy_label"], x, y, policy)

    style_axis(
        ax,
        xlabel=x_label,
        ylabel="Average carbon reduction (%)",
    )
    pad_tradeoff_axes(ax, xs, ys)
    ax.set_ylim(15, 25)
    if use_percent_formatter:
        ax.xaxis.set_major_formatter(PercentFormatter())
    ax.yaxis.set_major_formatter(PercentFormatter())
    style_tradeoff_ticks(ax)
    ax.grid(alpha=0.25)
    plt.tight_layout()
    save_plot(filename)
    plt.show()
    return tradeoff_df


def build_latency_tcim_tradeoff_df(
    ctx: RepeatedRunContext,
    agg: str = "median",
) -> pd.DataFrame:
    frames = []
    for policy in POLICY_ORDER:
        per_run = (
            ctx.raw_policy_frames[policy]
            .groupby(["run_name", "src_as"])
            .agg(tcim=("tcim", agg), latency_avg=("latency_avg", agg))
            .reset_index()
        )
        averaged = (
            per_run.groupby("src_as", as_index=False)[["tcim", "latency_avg"]]
            .mean()
        )
        averaged["policy"] = policy
        frames.append(averaged)
    return pd.concat(frames, ignore_index=True)


def plot_latency_vs_tcim_scatter(
    ctx: RepeatedRunContext,
    agg: str = "median",
    filename: str | Path | None = None,
) -> pd.DataFrame:
    tradeoff_df = build_latency_tcim_tradeoff_df(ctx, agg=agg)
    ax = sns.scatterplot(
        data=tradeoff_df,
        x="latency_avg",
        y="tcim",
        hue="policy",
        hue_order=POLICY_ORDER,
        style="policy",
        palette=[POLICY_COLORS[policy] for policy in POLICY_ORDER],
        s=90,
        alpha=0.85,
    )
    style_axis(
        ax,
        xlabel=f"Average {agg.title()} Latency per AS Across Runs",
        ylabel=f"Average {agg.title()} TCIM per AS Across Runs",
    )
    ax.legend(title=None)
    plt.tight_layout()
    save_plot(filename)
    plt.show()
    return tradeoff_df


def build_policy_win_counts(
    ctx: RepeatedRunContext,
    metrics: tuple[str, ...] = ("tcim", "path_hops"),
) -> pd.DataFrame:
    rows = []
    metric_labels = {"tcim": "Lowest TCIM", "path_hops": "Lowest Path Hops"}

    for run_name in ctx.run_names:
        for metric in metrics:
            merged = merge_metric_frames_for_run(ctx, metric, run_name)
            metric_cols = [f"{metric}_{policy}" for policy in POLICY_ORDER]
            min_values = merged[metric_cols].min(axis=1)
            for policy in POLICY_ORDER:
                col = f"{metric}_{policy}"
                win_count = float((merged[col] == min_values).sum())
                rows.append(
                    {
                        "run_name": run_name,
                        "metric": metric,
                        "metric_label": metric_labels.get(metric, metric),
                        "policy": policy,
                        "win_count": win_count,
                    }
                )

    win_counts_df = pd.DataFrame(rows)
    averaged = (
        win_counts_df.groupby(["metric", "metric_label", "policy"], as_index=False)["win_count"]
        .mean()
        .rename(columns={"win_count": "average_win_count"})
    )
    return averaged


def plot_policy_win_counts(
    ctx: RepeatedRunContext,
    filename: str | Path | None = None,
) -> pd.DataFrame:
    win_counts_df = build_policy_win_counts(ctx)
    ax = sns.barplot(
        data=win_counts_df,
        x="metric_label",
        y="average_win_count",
        hue="policy",
        hue_order=POLICY_ORDER,
        palette=[POLICY_COLORS[policy] for policy in POLICY_ORDER],
    )
    style_axis(
        ax,
        xlabel="Benchmark Objective",
        ylabel="Average Winning Route Count per Run",
    )
    ax.legend(title=None)
    for container in ax.containers:
        ax.bar_label(container, fmt="%.1f", padding=3, fontsize=PLOT_TICK_SIZE, fontweight="bold")
    plt.tight_layout()
    save_plot(filename)
    plt.show()
    return win_counts_df
