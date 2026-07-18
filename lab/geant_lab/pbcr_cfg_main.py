import argparse
import concurrent.futures
import time
from pathlib import Path

from candidate_snapshot import (
    get_router_snapshot,
    load_candidate_snapshot,
    load_router_inventory,
    load_test_prefixes,
)
from pbcr_cfg_class import router

BASE_DIR = Path(__file__).resolve().parent


def run(
    name,
    routelist,
    candidate_snapshot=None,
    *,
    max_extra_hops=None,
    one_hop_gain=None,
    two_hop_gain=None,
    three_hop_gain=None,
    per_hop_gain=None,
    hop_regret_weight=None,
):
    router_snapshot = (
        get_router_snapshot(candidate_snapshot, name)
        if candidate_snapshot is not None
        else None
    )

    if router_snapshot is not None:
        dev = router(
            name=name,
            asn=str(router_snapshot["asn"]),
            peerlist=list(router_snapshot["peerlist"]),
            testlist=routelist,
            max_extra_hops=max_extra_hops,
            one_hop_gain=one_hop_gain,
            two_hop_gain=two_hop_gain,
            three_hop_gain=three_hop_gain,
            per_hop_gain=per_hop_gain,
            hop_regret_weight=hop_regret_weight,
        )
        all_peer_routes = router_snapshot["routes_by_prefix"]
    else:
        dev = router(
            name=name,
            testlist=routelist,
            max_extra_hops=max_extra_hops,
            one_hop_gain=one_hop_gain,
            two_hop_gain=two_hop_gain,
            three_hop_gain=three_hop_gain,
            per_hop_gain=per_hop_gain,
            hop_regret_weight=hop_regret_weight,
        )
        dev.get_peerlist()
        all_peer_routes = dev.peer_routes()
        dev.local_as()

    print(f"Configuring PBCR policy on {dev.name} ...")
    route_assignments = dev.build_route_assignments(all_peer_routes)

    dev.cfg_prefix_list()
    dev.cfg_route_map(route_assignments)
    dev.cfg_bgp_pbcr()


def parse_args():
    parser = argparse.ArgumentParser(
        description="Configure PBCR in the GEANT lab."
    )
    parser.add_argument(
        "--candidate-snapshot",
        help=(
            "Optional JSON snapshot of baseline candidate paths. "
            "When provided, PBCR uses this shared input instead of querying live received-routes."
        ),
    )
    parser.add_argument(
        "--one-hop-gain",
        type=float,
        help="Minimum carbon reduction ratio required to accept one extra hop. Example: 0.05 for 5%%.",
    )
    parser.add_argument(
        "--two-hop-gain",
        type=float,
        help="Minimum carbon reduction ratio required to accept two extra hops. Example: 0.15 for 15%%.",
    )
    parser.add_argument(
        "--three-hop-gain",
        type=float,
        help="Minimum carbon reduction ratio required to accept three extra hops. Example: 0.21 for 21%%.",
    )
    parser.add_argument(
        "--max-extra-hops",
        type=int,
        help="Maximum number of extra hops PBCR is allowed to consider.",
    )
    parser.add_argument(
        "--per-hop-gain",
        type=float,
        help=(
            "Optional generalized carbon-gain rule. "
            "Example: 0.07 means each extra hop must buy at least 7%% more carbon reduction "
            "than the shortest-hop path, so +3 hops requires at least 21%%."
        ),
    )
    parser.add_argument(
        "--hop-regret-weight",
        type=float,
        help="Weight applied to hop regret in PBCR scoring.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    allrouters = load_router_inventory(BASE_DIR)
    ebgp_routers = allrouters["ebgp"]
    v6testlist = load_test_prefixes("v6", BASE_DIR)
    candidate_snapshot = (
        load_candidate_snapshot(args.candidate_snapshot)
        if args.candidate_snapshot
        else None
    )

    print("Running threaded:")
    threaded_start = time.time()
    with concurrent.futures.ThreadPoolExecutor() as executor:
        futures = []
        for device in ebgp_routers:
            futures.append(
                executor.submit(
                    run,
                    name=device,
                    routelist=v6testlist,
                    candidate_snapshot=candidate_snapshot,
                    max_extra_hops=args.max_extra_hops,
                    one_hop_gain=args.one_hop_gain,
                    two_hop_gain=args.two_hop_gain,
                    three_hop_gain=args.three_hop_gain,
                    per_hop_gain=args.per_hop_gain,
                    hop_regret_weight=args.hop_regret_weight,
                )
            )
        for future in concurrent.futures.as_completed(futures):
            future.result()
            print("Thread Completed!")
    print("Threaded time:", time.time() - threaded_start)


if __name__ == "__main__":
    main()
