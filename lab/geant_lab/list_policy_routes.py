from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from repeated_run_analysis import (
    POLICY_BY_KEY,
    POLICY_SPECS,
    list_complete_runs,
    load_policy_frame,
    parse_as_path_value,
    resolve_runs_root,
    stringify_as_path,
)


DISPLAY_COLUMNS = [
    "run_index",
    "run_name",
    "policy",
    "router_name",
    "src_as",
    "dst_as",
    "dst_ip",
    "as_path_text",
    "path_hops",
    "tcim",
    "latency_avg",
]


def load_policy_routes(run_dir: Path, run_index: int, policy_key: str) -> pd.DataFrame:
    spec = POLICY_BY_KEY[policy_key]
    frame = load_policy_frame(run_dir / spec.directory_name).copy()

    required = {"router_name", "src_as", "dst_as", "dst_ip", "as_path", "path_hops", "tcim"}
    missing = required.difference(frame.columns)
    if missing:
        raise KeyError(
            f"Missing columns in {run_dir / spec.directory_name}: {', '.join(sorted(missing))}"
        )

    frame["as_path_tuple"] = frame["as_path"].apply(parse_as_path_value)
    frame["as_path_text"] = frame["as_path_tuple"].apply(stringify_as_path)
    frame["run_name"] = run_dir.name
    frame["run_index"] = run_index
    frame["policy"] = policy_key

    if "latency_avg" not in frame.columns:
        frame["latency_avg"] = pd.NA

    keep_columns = [
        "run_index",
        "run_name",
        "policy",
        "router_name",
        "src_as",
        "dst_as",
        "dst_ip",
        "as_path_text",
        "path_hops",
        "tcim",
        "latency_avg",
    ]
    return frame[keep_columns].copy()


def collect_routes(runs_root: Path, policy_keys: list[str]) -> pd.DataFrame:
    run_dirs, warnings = list_complete_runs(runs_root)
    if warnings:
        for warning in warnings:
            print(f"[warning] {warning}")

    if not run_dirs:
        raise FileNotFoundError(f"No completed runs found under {runs_root}")

    frames = []
    for run_index, run_dir in enumerate(run_dirs, start=1):
        for policy_key in policy_keys:
            frames.append(load_policy_routes(run_dir, run_index, policy_key))

    if not frames:
        return pd.DataFrame(columns=DISPLAY_COLUMNS)

    combined = pd.concat(frames, ignore_index=True)
    combined["src_as"] = combined["src_as"].astype(str)
    combined["dst_as"] = combined["dst_as"].astype(str)
    combined["dst_ip"] = combined["dst_ip"].astype(str)
    combined["router_name"] = combined["router_name"].astype(str)
    combined["policy"] = combined["policy"].astype(str)
    return combined


def build_unique_summary(filtered: pd.DataFrame) -> pd.DataFrame:
    if filtered.empty:
        return pd.DataFrame(
            columns=[
                "policy",
                "router_name",
                "src_as",
                "dst_as",
                "dst_ip",
                "as_path_text",
                "path_hops",
                "tcim",
                "latency_avg_mean",
                "times_seen",
                "runs",
            ]
        )

    grouped = (
        filtered.groupby(
            ["policy", "router_name", "src_as", "dst_as", "dst_ip", "as_path_text", "path_hops", "tcim"],
            dropna=False,
            as_index=False,
        )
        .agg(
            latency_avg_mean=("latency_avg", "mean"),
            times_seen=("run_name", "size"),
            runs=("run_name", lambda values: ", ".join(sorted(set(map(str, values))))),
        )
        .sort_values(
            by=["policy", "times_seen", "router_name", "dst_ip"],
            ascending=[True, False, True, True],
        )
        .reset_index(drop=True)
    )
    return grouped


def format_for_terminal(frame: pd.DataFrame) -> str:
    printable = frame.copy()
    if "latency_avg" in printable.columns:
        printable["latency_avg"] = printable["latency_avg"].map(
            lambda value: "" if pd.isna(value) else f"{float(value):.4f}"
        )
    if "latency_avg_mean" in printable.columns:
        printable["latency_avg_mean"] = printable["latency_avg_mean"].map(
            lambda value: "" if pd.isna(value) else f"{float(value):.4f}"
        )
    if "tcim" in printable.columns:
        printable["tcim"] = printable["tcim"].map(
            lambda value: "" if pd.isna(value) else f"{float(value):.0f}"
        )
    return printable.to_string(index=False)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "List the final route(s) chosen from one source AS to one destination AS "
            "for one policy or for all policies across a saved batch."
        )
    )
    parser.add_argument(
        "runs_root",
        help="Batch root or run root containing baseline_run/gps_run/pbcr_run",
    )
    parser.add_argument("--src-as", required=True, help="Source AS number, for example 137")
    parser.add_argument("--dst-as", required=True, help="Destination AS number, for example 1103")
    parser.add_argument(
        "--policy",
        choices=["all", "bgp", "lcb", "pbcr"],
        default="all",
        help="Filter to one policy or show all policies (default: all)",
    )
    parser.add_argument(
        "--dst-ip",
        help="Optional destination prefix filter, for example 0:1::/64",
    )
    parser.add_argument(
        "--router-name",
        help="Optional router filter, for example garr_itr2",
    )
    parser.add_argument(
        "--unique",
        action="store_true",
        help="Collapse repeated identical routes and show how often each one appears across runs",
    )
    parser.add_argument(
        "--output",
        help="Optional CSV output path. Defaults to printing only.",
    )
    args = parser.parse_args()

    policy_keys = [args.policy] if args.policy != "all" else [spec.key for spec in POLICY_SPECS]
    runs_root = resolve_runs_root(args.runs_root)
    routes = collect_routes(runs_root, policy_keys)

    filtered = routes[
        (routes["src_as"] == str(args.src_as)) & (routes["dst_as"] == str(args.dst_as))
    ].copy()

    if args.dst_ip:
        filtered = filtered[filtered["dst_ip"] == str(args.dst_ip)].copy()
    if args.router_name:
        filtered = filtered[filtered["router_name"] == str(args.router_name)].copy()

    filtered = filtered.sort_values(
        by=["run_index", "policy", "router_name", "dst_ip"],
        ascending=[True, True, True, True],
    ).reset_index(drop=True)

    if filtered.empty:
        print(
            f"No routes found for src_as={args.src_as}, dst_as={args.dst_as}, "
            f"policy={args.policy}, dst_ip={args.dst_ip or '*'}, router_name={args.router_name or '*'}"
        )
        return

    output_frame = build_unique_summary(filtered) if args.unique else filtered[DISPLAY_COLUMNS]

    if args.output:
        output_path = Path(args.output).expanduser().resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_frame.to_csv(output_path, index=False)
        print(f"Wrote CSV: {output_path}")

    print(format_for_terminal(output_frame))


if __name__ == "__main__":
    main()
