from __future__ import annotations

import argparse
import ast
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd

from repeated_run_analysis import (
    POLICY_SPECS,
    list_complete_runs,
    load_policy_frame,
    parse_as_path_value,
    resolve_runs_root,
)

DISPLAY_LABELS = {
    "bgp": "BGP",
    "lcb": "LCB",
    "pbcr": "PBCR",
}


def parse_cim_chain_value(value: object) -> dict[str, int]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return {}

    if isinstance(value, list):
        items = value
    else:
        text = str(value).strip()
        if not text:
            return {}
        try:
            parsed = ast.literal_eval(text)
            items = parsed if isinstance(parsed, list) else [text]
        except (ValueError, SyntaxError):
            items = [part.strip() for part in text.strip("[]").split(",") if part.strip()]

    mapping: dict[str, int] = {}
    for item in items:
        token = str(item).strip().strip("'\"")
        if ":" not in token:
            continue
        asn, cim = token.split(":", 1)
        try:
            mapping[str(asn)] = int(float(cim))
        except ValueError:
            continue
    return mapping


def summarize_policy_run(policy_dir: Path, run_name: str, policy_key: str) -> pd.DataFrame:
    frame = load_policy_frame(policy_dir)
    required = {"as_path", "cim_chain"}
    missing = required - set(frame.columns)
    if missing:
        raise KeyError(f"Missing columns in {policy_dir}: {', '.join(sorted(missing))}")

    transit_counter: dict[str, int] = defaultdict(int)
    cim_lookup: dict[str, int] = {}

    for _, row in frame.iterrows():
        as_path = parse_as_path_value(row["as_path"])
        if not as_path:
            continue

        # Count transit usage, not the destination AS itself.
        transit_ases = as_path[:-1]
        cim_map = parse_cim_chain_value(row["cim_chain"])

        for asn in transit_ases:
            transit_counter[str(asn)] += 1
            if str(asn) not in cim_lookup and str(asn) in cim_map:
                cim_lookup[str(asn)] = cim_map[str(asn)]

    rows = []
    for asn, transits in transit_counter.items():
        rows.append(
            {
                "run_name": run_name,
                "policy": policy_key,
                "asn": asn,
                "cim": cim_lookup.get(asn, pd.NA),
                "transits": transits,
            }
        )

    return pd.DataFrame(rows)


def collect_transit_counts(runs_root: Path) -> pd.DataFrame:
    run_dirs, warnings = list_complete_runs(runs_root)
    if warnings:
        for warning in warnings:
            print(f"[warning] {warning}")

    if not run_dirs:
        raise FileNotFoundError(f"No completed runs found under {runs_root}")

    frames: list[pd.DataFrame] = []
    for run_dir in run_dirs:
        for spec in POLICY_SPECS:
            policy_dir = run_dir / spec.directory_name
            frames.append(summarize_policy_run(policy_dir, run_dir.name, spec.key))

    if not frames:
        return pd.DataFrame(columns=["run_name", "policy", "asn", "cim", "transits"])

    return pd.concat(frames, ignore_index=True)


def build_policy_summary(transit_df: pd.DataFrame) -> pd.DataFrame:
    total_runs = transit_df[["policy", "run_name"]].drop_duplicates().groupby("policy").size()
    summary = (
        transit_df.groupby(["policy", "asn"], as_index=False)
        .agg(
            cim=("cim", lambda values: next((value for value in values if pd.notna(value)), pd.NA)),
            total_transits=("transits", "sum"),
            runs_seen=("run_name", "nunique"),
        )
    )
    summary["total_runs"] = summary["policy"].map(total_runs).astype(int)
    summary["average_transits"] = summary["total_transits"] / summary["total_runs"]
    summary = summary.sort_values(
        ["policy", "average_transits", "total_transits"],
        ascending=[True, False, False],
    ).reset_index(drop=True)
    summary["rank"] = summary.groupby("policy").cumcount() + 1
    return summary


def build_topn_wide_table(summary_df: pd.DataFrame, top_n: int) -> pd.DataFrame:
    topn = summary_df[summary_df["rank"] <= top_n].copy()
    rank_index = pd.Index(range(1, top_n + 1), name="Rank")
    wide = pd.DataFrame(index=rank_index)

    for spec in POLICY_SPECS:
        policy_df = (
            topn[topn["policy"] == spec.key]
            .set_index("rank")
            .reindex(rank_index)
        )
        wide[(DISPLAY_LABELS[spec.key], "ASN")] = policy_df["asn"]
        wide[(DISPLAY_LABELS[spec.key], "CIM")] = policy_df["cim"]
        wide[(DISPLAY_LABELS[spec.key], "Avg Transits")] = policy_df["average_transits"].round(2)

    wide.columns = pd.MultiIndex.from_tuples(wide.columns)
    return wide


def write_markdown_table(path: Path, wide_df: pd.DataFrame) -> None:
    header_top = ["Rank"]
    header_bottom = ["---"]
    policy_labels = list(dict.fromkeys(label for label, _ in wide_df.columns))
    for policy_label in policy_labels:
        header_top.extend([policy_label, "", ""])
        header_bottom.extend(["ASN", "CIM", "Avg Transits"])

    lines = [
        "# Top Ten Most Transited ASs",
        "",
        "| " + " | ".join(header_top) + " |",
        "| " + " | ".join(header_bottom) + " |",
    ]

    for rank, row in wide_df.iterrows():
        cells = [str(rank)]
        for policy_label, subcolumn in wide_df.columns:
            value = row[(policy_label, subcolumn)]
            if pd.isna(value):
                cells.append("")
            elif subcolumn == "Avg Transits":
                cells.append(f"{float(value):.2f}")
            else:
                cells.append(str(value))
        lines.append("| " + " | ".join(cells) + " |")

    path.write_text("\n".join(lines) + "\n")


def plot_topn(summary_df: pd.DataFrame, output_path: Path, top_n: int) -> Path:
    topn = summary_df[summary_df["rank"] <= top_n].copy()
    figure, axes = plt.subplots(1, len(POLICY_SPECS), figsize=(6 * len(POLICY_SPECS), 5), sharex=False)
    axes = [axes] if len(POLICY_SPECS) == 1 else list(axes)

    for axis, spec in zip(axes, POLICY_SPECS):
        policy_df = (
            topn[topn["policy"] == spec.key]
            .sort_values("average_transits", ascending=True)
            .copy()
        )
        labels = [f"AS{asn}" for asn in policy_df["asn"]]
        axis.barh(labels, policy_df["average_transits"], color=spec.color, alpha=0.9)
        axis.set_title(DISPLAY_LABELS[spec.key], fontweight="bold")
        axis.set_xlabel("Average transits per run")
        axis.grid(axis="x", alpha=0.25)
        for patch, value in zip(axis.patches, policy_df["average_transits"]):
            axis.text(
                patch.get_width() + 0.5,
                patch.get_y() + patch.get_height() / 2,
                f"{value:.1f}",
                va="center",
                fontsize=8,
            )

    figure.suptitle(f"Top {top_n} Most Transited ASs per Policy", fontsize=15, fontweight="bold")
    figure.tight_layout()
    figure.savefig(output_path, format="pdf")
    plt.close(figure)
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Summarize the top transited ASs across a repeated-run batch and produce a top-10 table and plot."
        )
    )
    parser.add_argument(
        "runs_root",
        help="Batch root or run root containing baseline_run/gps_run/pbcr_run",
    )
    parser.add_argument(
        "--output-dir",
        help="Optional output directory. Defaults to <runs_root>/analysis/top_transited_ases",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=10,
        help="Number of ranked ASes to keep per policy (default: 10)",
    )
    args = parser.parse_args()

    runs_root = resolve_runs_root(args.runs_root)
    output_dir = (
        Path(args.output_dir).expanduser().resolve()
        if args.output_dir
        else (runs_root / "analysis" / "top_transited_ases")
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    transit_df = collect_transit_counts(runs_root)
    summary_df = build_policy_summary(transit_df)
    wide_df = build_topn_wide_table(summary_df, args.top)

    long_csv_path = output_dir / "top_transited_ases_long.csv"
    table_csv_path = output_dir / f"top_transited_ases_top{args.top}_table.csv"
    markdown_path = output_dir / f"top_transited_ases_top{args.top}.md"
    plot_path = output_dir / f"top_transited_ases_top{args.top}.pdf"

    summary_df.to_csv(long_csv_path, index=False)
    wide_df.to_csv(table_csv_path)
    write_markdown_table(markdown_path, wide_df)
    plot_topn(summary_df, plot_path, args.top)

    print(f"Wrote: {long_csv_path}")
    print(f"Wrote: {table_csv_path}")
    print(f"Wrote: {markdown_path}")
    print(f"Wrote: {plot_path}")
    print("\nTop 10 table preview:\n")
    print(wide_df.to_string())


if __name__ == "__main__":
    main()
