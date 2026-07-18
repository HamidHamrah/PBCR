from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from pbcr_cfg_class import router as PbcrRouter


BASE_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BASE_DIR / "results" / "pair_explanations"
POLICIES = ("bgp", "lcb", "pbcr")
POLICY_SCRIPTS = {
    "lcb": "gps_cfg_main.py",
    "pbcr": "pbcr_cfg_main.py",
}


def run_cmd(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    printable = " ".join(cmd)
    print(f"\n$ {printable}")
    return subprocess.run(cmd, cwd=BASE_DIR, check=check, text=True)


def kathara_exec(device: str, command: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        [f" kathara exec {device} -- \"{command}\" "],
        shell=True,
        cwd=BASE_DIR,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed on {device}: {command}\n{result.stderr.strip()}"
        )
    return result


def kathara_json(device: str, command: str) -> dict[str, Any]:
    result = kathara_exec(device, command)
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Invalid JSON from {device} for command: {command}"
        ) from exc


def generate_router_inventory() -> list[str]:
    # The GEANT topology is static, so deriving the inventory from startup files
    # is more reliable than parsing `kathara linfo` shell output.
    routers = sorted(
        path.stem
        for path in BASE_DIR.glob("*.startup")
        if path.stem.endswith(("r1", "r2"))
    )
    if not routers:
        raise FileNotFoundError("Could not derive router inventory from *.startup files")
    return routers


def load_prefix_map() -> dict[str, str]:
    data = json.loads((BASE_DIR / "all_asPrefixes.json").read_text())
    return data["asnPrefixV6Map"]


def build_as_router_map(routers: list[str]) -> dict[str, dict[str, str]]:
    mapping: dict[str, dict[str, str]] = {}
    for router_name in routers:
        local_as = str(
            kathara_json(router_name, "vtysh -c 'show bgp ipv6 summary json'")[
                "ipv6Unicast"
            ]["as"]
        )
        router_type = "r1" if "r1" in router_name else "r2"
        mapping.setdefault(local_as, {})[router_type] = router_name
    return mapping


def reset_lab(wait_seconds: int, *, show_info: bool = False) -> None:
    run_cmd(["kathara", "lclean"], check=False)
    run_cmd(["kathara", "lstart", "--noterminals"])
    if show_info:
        run_cmd(["kathara", "linfo"])
    print(f"Waiting {wait_seconds}s for baseline convergence...")
    time.sleep(wait_seconds)


def apply_policy(policy: str, wait_seconds: int) -> None:
    if policy == "bgp":
        return
    run_cmd([sys.executable, str(BASE_DIR / POLICY_SCRIPTS[policy])])
    print(f"Waiting {wait_seconds}s for {policy} convergence...")
    time.sleep(wait_seconds)


def ping_latency(src_r2: str, target_host: str) -> float:
    result = kathara_exec(src_r2, f"ping {target_host} -c 5")
    lines = result.stdout.splitlines()
    try:
        return float(lines[-1].split("/")[4])
    except (IndexError, ValueError):
        return 0.0


def get_peerlist_ipv6(router_name: str) -> list[str]:
    jdata = kathara_json(
        router_name,
        "vtysh -c 'show bgp ipv6 summary established remote-as external json'",
    )
    return list(jdata["ipv6Unicast"]["peers"].keys())


def extract_tcim_from_path(path: dict[str, Any]) -> tuple[int, list[str]]:
    tcim = 0
    communities = []
    if "community" in path:
        communities = path["community"].get("string", "").split()
        for entry in path["community"].get("list", []):
            if ":" not in entry:
                continue
            try:
                tcim += int(entry.split(":")[-1])
            except ValueError:
                continue
    return tcim, communities


def extract_candidates(router_name: str, prefix_with_mask: str) -> list[dict[str, Any]]:
    candidates = []
    seen_candidates: set[tuple[str, str, tuple[str, ...]]] = set()
    for peer in get_peerlist_ipv6(router_name):
        jdata = kathara_json(
            router_name,
            f"vtysh -c 'show bgp ipv6 neighbor {peer} received-routes detail json'",
        )
        route_data = jdata.get("receivedRoutes", {}).get(prefix_with_mask)
        if not route_data:
            continue

        for path in route_data.get("paths", []):
            if not path.get("valid", True):
                continue
            if path.get("peer", {}).get("peerId") != peer:
                continue

            as_path_str = path.get("aspath", {}).get("string", "")
            as_path = as_path_str.split()
            if not as_path:
                continue

            candidate_key = (peer, prefix_with_mask, tuple(as_path))
            if candidate_key in seen_candidates:
                continue
            seen_candidates.add(candidate_key)

            tcim, communities = extract_tcim_from_path(path)
            candidates.append(
                {
                    "peer": peer,
                    "prefix": prefix_with_mask,
                    "as_path": as_path,
                    "path_hops": len(as_path),
                    "dst_as": as_path[-1],
                    "tcim": tcim,
                    "cim_chain": communities,
                    "nexthops": [hop.get("ip") for hop in path.get("nexthops", [])],
                }
            )

    return candidates


def get_best_route(router_name: str, target_prefix_with_mask: str) -> dict[str, Any]:
    jdata = kathara_json(
        router_name,
        f"vtysh -c 'show bgp ipv6 {target_prefix_with_mask} json'",
    )
    paths = jdata.get("paths", [])

    best = None
    for path in paths:
        if "bestpath" in path:
            best = path
            break
    if best is None and paths:
        best = paths[0]
    if best is None:
        raise RuntimeError(f"No BGP paths found on {router_name} for {target_prefix_base}")

    as_path = best.get("aspath", {}).get("string", "").split()
    tcim, communities = extract_tcim_from_path(best)
    bestpath_info = best.get("bestpath", {})

    return {
        "as_path": as_path,
        "path_hops": len(as_path),
        "dst_as": as_path[-1] if as_path else None,
        "tcim": tcim,
        "cim_chain": communities,
        "selection_reason": bestpath_info.get("selectionReason"),
        "locPrf": best.get("locPrf"),
        "nexthops": [hop.get("ip") for hop in best.get("nexthops", [])],
        "raw": best,
    }


def build_effective_path(src_as: str, chosen_as_path: list[str]) -> list[str]:
    if not chosen_as_path:
        return [src_as]
    if chosen_as_path[0] == src_as:
        return chosen_as_path
    return [src_as, *chosen_as_path]


def explain_bgp(
    candidates: list[dict[str, Any]],
    chosen_route: dict[str, Any],
) -> dict[str, Any]:
    chosen_as_path = chosen_route["as_path"]
    rows = []
    for candidate in candidates:
        row = candidate.copy()
        row["chosen"] = candidate["as_path"] == chosen_as_path
        rows.append(row)

    return {
        "winner": next((row for row in rows if row["chosen"]), None),
        "candidates": rows,
        "reason": (
            "FRR chose this path using its normal BGP best-path process"
            + (
                f" (selectionReason={chosen_route['selection_reason']})"
                if chosen_route.get("selection_reason")
                else ""
            )
        ),
    }


def explain_lcb(candidates: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    for candidate in candidates:
        row = candidate.copy()
        row["local_pref"] = 10000 - row["tcim"]
        rows.append(row)

    rows.sort(key=lambda row: (-row["local_pref"], row["tcim"], row["peer"]))
    for idx, row in enumerate(rows, start=1):
        row["rank"] = idx
        row["chosen"] = idx == 1

    winner = rows[0] if rows else None
    reason = (
        "LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins."
    )
    return {"winner": winner, "candidates": rows, "reason": reason}


def explain_pbcr(candidates: list[dict[str, Any]]) -> dict[str, Any]:
    helper = PbcrRouter(name="explain")
    rows = [candidate.copy() for candidate in candidates]

    for row in rows:
        row["dominated"] = False
        row["within_hop_budget"] = False
        row["passed_carbon_rule"] = False
        row["chosen"] = False

    pareto_rows: list[dict[str, Any]] = []
    for idx, candidate in enumerate(rows):
        dominated = False
        for jdx, other in enumerate(rows):
            if idx == jdx:
                continue
            if (
                other["tcim"] <= candidate["tcim"]
                and other["path_hops"] <= candidate["path_hops"]
                and (
                    other["tcim"] < candidate["tcim"]
                    or other["path_hops"] < candidate["path_hops"]
                )
            ):
                dominated = True
                break
        candidate["dominated"] = dominated
        if not dominated:
            pareto_rows.append(candidate)

    hop_min = min(row["path_hops"] for row in pareto_rows) if pareto_rows else min(
        row["path_hops"] for row in rows
    )
    hop_ceiling = hop_min + helper.MAX_EXTRA_HOPS
    budget_rows = [row for row in pareto_rows if row["path_hops"] <= hop_ceiling]
    for row in budget_rows:
        row["within_hop_budget"] = True

    if budget_rows:
        carbon_shortest = min(
            row["tcim"] for row in budget_rows if row["path_hops"] == hop_min
        )
    else:
        carbon_shortest = min(row["tcim"] for row in rows if row["path_hops"] == hop_min)

    feasible_rows = []
    for row in budget_rows:
        hop_extra = row["path_hops"] - hop_min
        if carbon_shortest <= 0:
            carbon_gain = 0.0
        else:
            carbon_gain = round((carbon_shortest - row["tcim"]) / carbon_shortest, 6)
        row["hop_extra"] = hop_extra
        row["carbon_gain_vs_shortest"] = carbon_gain

        if hop_extra <= 0:
            row["passed_carbon_rule"] = True
            feasible_rows.append(row)
        elif hop_extra == 1 and carbon_gain >= helper.ONE_HOP_GAIN:
            row["passed_carbon_rule"] = True
            feasible_rows.append(row)
        elif hop_extra == 2 and carbon_gain >= helper.TWO_HOP_GAIN:
            row["passed_carbon_rule"] = True
            feasible_rows.append(row)

    final_pool = feasible_rows if feasible_rows else budget_rows if budget_rows else rows
    carbon_min = min(row["tcim"] for row in final_pool)

    ranked = []
    for row in final_pool:
        enriched = row.copy()
        enriched.setdefault("hop_extra", enriched["path_hops"] - hop_min)
        enriched.setdefault("carbon_gain_vs_shortest", 0.0)
        enriched["carbon_regret"] = round(
            (enriched["tcim"] - carbon_min) / max(carbon_shortest - carbon_min, helper.EPSILON),
            6,
        )
        enriched["hop_regret"] = round(
            enriched["hop_extra"] / max(helper.MAX_EXTRA_HOPS, 1),
            6,
        )
        enriched["pbcr_score"] = round(
            max(
                enriched["carbon_regret"],
                helper.HOP_REGRET_WEIGHT * enriched["hop_regret"],
            ),
            6,
        )
        ranked.append(enriched)

    ranked.sort(
        key=lambda row: (row["pbcr_score"], row["hop_extra"], row["tcim"], row["peer"])
    )
    for idx, row in enumerate(ranked, start=1):
        row["rank"] = idx
        row["local_pref"] = max(0, 10001 - idx)
        row["chosen"] = idx == 1

    winner = ranked[0] if ranked else None
    reason = (
        "PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, "
        "then picks the route with the lowest regret score."
    )
    return {"winner": winner, "candidates": ranked, "reason": reason}


def explain_policy_candidates(
    policy: str, candidates: list[dict[str, Any]], chosen_route: dict[str, Any]
) -> dict[str, Any]:
    if policy == "bgp":
        return explain_bgp(candidates, chosen_route)
    if policy == "lcb":
        return explain_lcb(candidates)
    if policy == "pbcr":
        return explain_pbcr(candidates)
    raise ValueError(f"Unsupported policy: {policy}")


def explain_steps_for_path(
    policy: str,
    effective_path: list[str],
    dst_prefix_with_mask: str,
    as_router_map: dict[str, dict[str, str]],
) -> list[dict[str, Any]]:
    steps = []
    for current_as in effective_path[:-1]:
        router_info = as_router_map.get(current_as, {})
        current_r1 = router_info.get("r1")
        if not current_r1:
            steps.append(
                {
                    "as": current_as,
                    "error": f"No r1 router found for AS{current_as}",
                }
            )
            continue

        chosen_route = get_best_route(current_r1, dst_prefix_with_mask)
        candidates = extract_candidates(current_r1, dst_prefix_with_mask)
        explanation = explain_policy_candidates(policy, candidates, chosen_route)

        steps.append(
            {
                "as": current_as,
                "router": current_r1,
                "chosen_suffix_as_path": build_effective_path(current_as, chosen_route["as_path"]),
                "chosen_tcim": chosen_route["tcim"],
                "chosen_hops": chosen_route["path_hops"],
                "reason": explanation["reason"],
                "winner": explanation["winner"],
                "candidates": explanation["candidates"],
            }
        )

    return steps


def build_summary_markdown(
    src_as: str,
    dst_as: str,
    dst_prefix: str,
    results: dict[str, dict[str, Any]],
) -> str:
    lines = [
        f"# Pair Explanation: AS{src_as} to AS{dst_as}",
        "",
        f"Destination prefix: `{dst_prefix}`",
        "",
    ]

    for policy in POLICIES:
        result = results[policy]
        lines.extend(
            [
                f"## {policy.upper()}",
                "",
                f"- Source router: `{result['source_r2']}`",
                f"- Decision router: `{result['source_r1']}`",
                f"- Destination host tested: `{result['destination_host']}`",
                f"- Chosen AS path: `{' -> '.join(result['effective_as_path'])}`",
                f"- Latency: `{result['latency_avg']}`",
                f"- Path hops: `{result['path_hops']}`",
                f"- TCIM: `{result['tcim']}`",
                "",
                "### Step-by-step decisions",
                "",
            ]
        )

        for step in result["steps"]:
            if "error" in step:
                lines.append(f"- AS{step['as']}: {step['error']}")
                continue
            lines.extend(
                [
                    f"- AS{step['as']} on `{step['router']}`",
                    f"  Chosen suffix: `{' -> '.join(step['chosen_suffix_as_path'])}`",
                    f"  Reason: {step['reason']}",
                ]
            )
            winner = step.get("winner")
            if winner:
                lines.append(
                    f"  Winning candidate: peer `{winner['peer']}`, tcim `{winner['tcim']}`, hops `{winner['path_hops']}`"
                )
        lines.append("")

    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Explain one src_as -> dst_as pair for BGP, LCB, and PBCR."
    )
    parser.add_argument("--src-as", required=True, help="Source AS number, e.g. 224")
    parser.add_argument("--dst-as", required=True, help="Destination AS number, e.g. 1955")
    parser.add_argument(
        "--run-name",
        help="Optional output folder name. Defaults to a timestamp.",
    )
    parser.add_argument(
        "--baseline-wait",
        type=int,
        default=120,
        help="Seconds to wait after starting a clean lab.",
    )
    parser.add_argument(
        "--policy-wait",
        type=int,
        default=90,
        help="Seconds to wait after applying a policy.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    prefix_map = load_prefix_map()
    if args.dst_as not in prefix_map:
        raise KeyError(f"Destination AS{args.dst_as} not found in all_asPrefixes.json")

    dst_prefix_with_mask = prefix_map[args.dst_as]
    dst_prefix_base = dst_prefix_with_mask.split("/")[0]
    destination_host = f"{dst_prefix_base}2"

    run_name = args.run_name or datetime.now().strftime("%Y-%m-%d_%H%M%S")
    output_dir = RESULTS_DIR / f"{args.src_as}_to_{args.dst_as}" / run_name
    output_dir.mkdir(parents=True, exist_ok=False)

    print(f"Writing pair explanation to {output_dir}")

    policy_results: dict[str, dict[str, Any]] = {}

    for idx, policy in enumerate(POLICIES):
        print(f"\n=== {policy.upper()} ===")
        reset_lab(args.baseline_wait, show_info=idx == 0)
        apply_policy(policy, args.policy_wait)

        routers = generate_router_inventory()
        as_router_map = build_as_router_map(routers)

        source_info = as_router_map.get(args.src_as, {})
        source_r2 = source_info.get("r2")
        source_r1 = source_info.get("r1")
        if not source_r2 or not source_r1:
            raise RuntimeError(
                f"Could not find both r1 and r2 routers for source AS{args.src_as}"
            )

        chosen_route = get_best_route(source_r1, dst_prefix_with_mask)
        candidates = extract_candidates(source_r1, dst_prefix_with_mask)
        top_level_explanation = explain_policy_candidates(policy, candidates, chosen_route)
        effective_as_path = build_effective_path(args.src_as, chosen_route["as_path"])
        steps = explain_steps_for_path(
            policy,
            effective_as_path,
            dst_prefix_with_mask,
            as_router_map,
        )

        result = {
            "policy": policy,
            "source_as": args.src_as,
            "destination_as": args.dst_as,
            "destination_prefix": dst_prefix_with_mask,
            "destination_host": destination_host,
            "source_r2": source_r2,
            "source_r1": source_r1,
            "latency_avg": ping_latency(source_r2, destination_host),
            "effective_as_path": effective_as_path,
            "path_hops": chosen_route["path_hops"],
            "tcim": chosen_route["tcim"],
            "cim_chain": chosen_route["cim_chain"],
            "top_level_reason": top_level_explanation["reason"],
            "top_level_winner": top_level_explanation["winner"],
            "top_level_candidates": top_level_explanation["candidates"],
            "steps": steps,
        }

        policy_results[policy] = result
        (output_dir / f"{policy}.json").write_text(json.dumps(result, indent=2))

    summary = build_summary_markdown(
        args.src_as,
        args.dst_as,
        dst_prefix_with_mask,
        policy_results,
    )
    (output_dir / "summary.md").write_text(summary)

    print("\nDone.")
    print(f"Results written to: {output_dir}")
    print(f"- {(output_dir / 'summary.md')}")
    for policy in POLICIES:
        print(f"- {(output_dir / f'{policy}.json')}")


if __name__ == "__main__":
    main()
