from __future__ import annotations

import argparse
from typing import Any

from explain_pair import (
    build_as_router_map,
    extract_candidates,
    generate_router_inventory,
    load_prefix_map,
)


def summarize_pair(
    src_as: str,
    dst_as: str,
    source_r1: str,
    prefix_with_mask: str,
) -> dict[str, Any] | None:
    candidates = extract_candidates(source_r1, prefix_with_mask)
    if len(candidates) < 2:
        return None

    # Deduplicate by effective path shape so we focus on meaningfully distinct routes.
    unique_candidates: list[dict[str, Any]] = []
    seen = set()
    for candidate in candidates:
        key = (tuple(candidate["as_path"]), candidate["tcim"], candidate["path_hops"])
        if key in seen:
            continue
        seen.add(key)
        unique_candidates.append(candidate)

    if len(unique_candidates) < 2:
        return None

    shortest = min(
        unique_candidates,
        key=lambda c: (c["path_hops"], c["tcim"], c["peer"]),
    )
    greenest = min(
        unique_candidates,
        key=lambda c: (c["tcim"], c["path_hops"], c["peer"]),
    )

    # Interesting means the shortest route and greenest route are not the same route.
    if shortest["as_path"] == greenest["as_path"]:
        return None

    return {
        "src_as": src_as,
        "dst_as": dst_as,
        "source_r1": source_r1,
        "prefix": prefix_with_mask,
        "candidate_count": len(unique_candidates),
        "shortest": shortest,
        "greenest": greenest,
        "hop_gap": greenest["path_hops"] - shortest["path_hops"],
        "tcim_gap": shortest["tcim"] - greenest["tcim"],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Find source/destination pairs where the source router sees multiple "
            "candidate routes and the shortest route differs from the greenest route."
        )
    )
    parser.add_argument(
        "--src-as",
        help="Optional source AS to limit the search to one source, for example 224",
    )
    parser.add_argument(
        "--dst-as",
        help="Optional destination AS to limit the search to one destination, for example 2200",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Maximum number of interesting pairs to print.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    prefix_map = load_prefix_map()
    routers = generate_router_inventory()
    as_router_map = build_as_router_map(routers)

    src_ases = [args.src_as] if args.src_as else sorted(as_router_map.keys(), key=int)
    dst_ases = [args.dst_as] if args.dst_as else sorted(prefix_map.keys(), key=int)

    results: list[dict[str, Any]] = []
    for src_as in src_ases:
        source_r1 = as_router_map.get(src_as, {}).get("r1")
        if not source_r1:
            continue

        for dst_as in dst_ases:
            if dst_as == src_as:
                continue
            prefix = prefix_map.get(dst_as)
            if not prefix:
                continue

            summary = summarize_pair(src_as, dst_as, source_r1, prefix)
            if summary:
                results.append(summary)

    results.sort(
        key=lambda row: (
            -row["tcim_gap"],
            row["hop_gap"],
            int(row["src_as"]),
            int(row["dst_as"]),
        )
    )

    if not results:
        print("No interesting pairs found with the current live BGP state.")
        return

    print(
        "Pairs where the source router sees multiple candidate routes and the "
        "shortest route differs from the greenest route:\n"
    )
    for row in results[: args.limit]:
        shortest = row["shortest"]
        greenest = row["greenest"]
        print(
            f"AS{row['src_as']} -> AS{row['dst_as']}  "
            f"(router {row['source_r1']}, prefix {row['prefix']}, "
            f"{row['candidate_count']} candidates)"
        )
        print(
            "  shortest: "
            + " -> ".join([row["src_as"], *shortest["as_path"]])
            + f"  tcim={shortest['tcim']} hops={shortest['path_hops']}"
        )
        print(
            "  greenest: "
            + " -> ".join([row["src_as"], *greenest["as_path"]])
            + f"  tcim={greenest['tcim']} hops={greenest['path_hops']}"
        )
        print(
            f"  tradeoff: tcim improves by {row['tcim_gap']}, "
            f"hops change by {row['hop_gap']}\n"
        )


if __name__ == "__main__":
    main()
