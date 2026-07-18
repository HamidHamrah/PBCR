from __future__ import annotations

import concurrent.futures
import json
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent


def load_router_inventory(base_dir: Path = BASE_DIR) -> dict[str, list[str]]:
    inventory_path = base_dir / "all_routers.txt"
    if not inventory_path.exists():
        routers = sorted(
            path.stem
            for path in base_dir.glob("*.startup")
            if path.stem.endswith(("r1", "r2"))
        )
        if not routers:
            raise FileNotFoundError(
                f"Could not build {inventory_path.name} because no GEANT *.startup files were found."
            )
        inventory_path.write_text("\n".join(routers) + "\n")

    inventory = {"ebgp": [], "ibgp": []}
    for device in inventory_path.read_text().splitlines():
        if not device:
            continue
        if "r1" in device:
            inventory["ebgp"].append(device)
        else:
            inventory["ibgp"].append(device)

    return inventory


def load_test_prefixes(ipversion: str, base_dir: Path = BASE_DIR) -> list[str]:
    with open(base_dir / "all_asPrefixes.json") as json_data:
        prefixes = json.load(json_data)

    ip_testlist = []
    if ipversion == "v4":
        for prefix in prefixes["asnPrefixMap"].values():
            ip_testlist.append(prefix.split("/")[0])
    elif ipversion == "v6":
        for prefix in prefixes["asnPrefixV6Map"].values():
            ip_testlist.append(prefix.split("/")[0])
    else:
        raise ValueError(f"Unsupported IP version: {ipversion}")

    return ip_testlist


def _run_json(router_name: str, command: str, base_dir: Path = BASE_DIR) -> dict[str, Any]:
    result = subprocess.run(
        [f" kathara exec {router_name} -- \"{command}\" "],
        shell=True,
        capture_output=True,
        text=True,
        cwd=base_dir,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed on {router_name}: {command}\n{result.stderr.strip()}"
        )

    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Invalid JSON from {router_name} for command: {command}"
        ) from exc


def _normalize_test_prefix(prefix: str) -> str:
    return prefix if "/" in prefix else f"{prefix}/64"


def _candidate_from_path(
    peer: str, prefix: str, path: dict[str, Any]
) -> dict[str, Any] | None:
    if path.get("peer", {}).get("peerId") != peer:
        return None
    if not path.get("valid", True):
        return None

    as_path_str = path.get("aspath", {}).get("string", "")
    as_path = as_path_str.split()
    if not as_path:
        return None

    tcim = 0
    for community in path.get("community", {}).get("list", []):
        if ":" not in community:
            continue
        try:
            tcim += int(community.split(":")[-1])
        except ValueError:
            continue

    return {
        "peer": peer,
        "prefix": prefix,
        "tcim": tcim,
        "path_hops": len(as_path),
        "as_path": as_path,
        "dst_as": as_path[-1],
    }


def collect_router_candidate_snapshot(
    router_name: str,
    testlist: list[str],
    *,
    base_dir: Path = BASE_DIR,
) -> dict[str, Any]:
    allowed_prefixes = {_normalize_test_prefix(prefix) for prefix in testlist}
    summary = _run_json(router_name, "vtysh -c 'show bgp ipv6 summary json'", base_dir)
    peer_summary = _run_json(
        router_name,
        "vtysh -c 'show bgp ipv6 summary established remote-as external json'",
        base_dir,
    )

    peerlist = list(peer_summary["ipv6Unicast"]["peers"].keys())
    routes_by_prefix: dict[str, list[dict[str, Any]]] = defaultdict(list)
    routes_by_peer: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(
        lambda: defaultdict(list)
    )

    for peer in peerlist:
        received = _run_json(
            router_name,
            f"vtysh -c 'show bgp ipv6 neighbor {peer} received-routes detail json'",
            base_dir,
        )
        for prefix, route_data in received.get("receivedRoutes", {}).items():
            if allowed_prefixes and prefix not in allowed_prefixes:
                continue

            for path in route_data.get("paths", []):
                candidate = _candidate_from_path(peer, prefix, path)
                if candidate is None:
                    continue

                routes_by_prefix[prefix].append(candidate.copy())
                routes_by_peer[peer][prefix].append(candidate.copy())

    return {
        "asn": str(summary["ipv6Unicast"]["as"]),
        "peerlist": peerlist,
        "routes_by_prefix": {
            prefix: candidates for prefix, candidates in sorted(routes_by_prefix.items())
        },
        "routes_by_peer": {
            peer: {prefix: candidates for prefix, candidates in sorted(prefixes.items())}
            for peer, prefixes in sorted(routes_by_peer.items())
        },
    }


def collect_candidate_snapshot(
    router_names: list[str],
    testlist: list[str],
    *,
    base_dir: Path = BASE_DIR,
) -> dict[str, Any]:
    routers: dict[str, Any] = {}

    with concurrent.futures.ThreadPoolExecutor() as executor:
        futures = {
            executor.submit(
                collect_router_candidate_snapshot,
                router_name,
                testlist,
                base_dir=base_dir,
            ): router_name
            for router_name in router_names
        }
        for future in concurrent.futures.as_completed(futures):
            router_name = futures[future]
            routers[router_name] = future.result()

    return {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "testlist": [_normalize_test_prefix(prefix) for prefix in testlist],
        "routers": {router_name: routers[router_name] for router_name in sorted(routers)},
    }


def save_candidate_snapshot(snapshot: dict[str, Any], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n")
    return output_path


def load_candidate_snapshot(snapshot_path: str | Path) -> dict[str, Any]:
    return json.loads(Path(snapshot_path).read_text())


def get_router_snapshot(
    snapshot: dict[str, Any], router_name: str
) -> dict[str, Any]:
    try:
        return snapshot["routers"][router_name]
    except KeyError as exc:
        raise KeyError(
            f"Router {router_name} was not found in the candidate snapshot."
        ) from exc
