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
from gps_cfg_class import router


BASE_DIR = Path(__file__).resolve().parent


def build_snapshot_peer_routes(router_snapshot):
    route_tci = {peer: {} for peer in router_snapshot["peerlist"]}
    for peer in router_snapshot["peerlist"]:
        for prefix, candidates in router_snapshot.get("routes_by_peer", {}).get(peer, {}).items():
            for candidate in candidates:
                route_tci[peer][prefix] = str(10000 - int(candidate["tcim"]))
    return route_tci


def run(name, routelist, candidate_snapshot=None):
    router_snapshot = (
        get_router_snapshot(candidate_snapshot, name)
        if candidate_snapshot is not None
        else None
    )

    dev = router()
    dev.name = name
    dev.testlist = routelist

    if router_snapshot is not None:
        dev.peerlist = list(router_snapshot["peerlist"])
        dev.asn = str(router_snapshot["asn"])
        all_peer_routes = build_snapshot_peer_routes(router_snapshot)
    else:
        dev.get_peerlist()
        all_peer_routes = dev.peer_routes()
        dev.local_as()

    dev.cfg_prefix_list()
    dev.cfg_route_map(all_peer_routes)
    dev.cfg_bgp_gps()


def parse_args():
    parser = argparse.ArgumentParser(
        description="Configure Low-Carb BGP (gps) in the GEANT lab."
    )
    parser.add_argument(
        "--candidate-snapshot",
        help=(
            "Optional JSON snapshot of baseline candidate paths. "
            "When provided, gps uses this shared input instead of querying live received-routes."
        ),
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
                )
            )
        for future in concurrent.futures.as_completed(futures):
            future.result()
            print("Thread Completed!")
    print("Threaded time:", time.time() - threaded_start)


if __name__ == "__main__":
    main()

    
