from __future__ import annotations

import json
import subprocess
from collections import defaultdict
from typing import Any


class router:
    MAX_EXTRA_HOPS = 2
    ONE_HOP_GAIN = 0.05
    TWO_HOP_GAIN = 0.15
    THREE_HOP_GAIN = None
    PER_HOP_GAIN = None
    HOP_REGRET_WEIGHT = 0.9
    EPSILON = 1e-9

    def __init__(
        self,
        name: str = "",
        asn: str = "",
        peerlist: list[str] | None = None,
        testlist: list[str] | None = None,
        *,
        max_extra_hops: int | None = None,
        one_hop_gain: float | None = None,
        two_hop_gain: float | None = None,
        three_hop_gain: float | None = None,
        per_hop_gain: float | None = None,
        hop_regret_weight: float | None = None,
    ) -> None:
        self.name = name
        self.testlist = testlist or []
        self.peerlist = peerlist or []
        self.asn = asn
        if max_extra_hops is not None:
            self.MAX_EXTRA_HOPS = max_extra_hops
        if one_hop_gain is not None:
            self.ONE_HOP_GAIN = one_hop_gain
        if two_hop_gain is not None:
            self.TWO_HOP_GAIN = two_hop_gain
        if three_hop_gain is not None:
            self.THREE_HOP_GAIN = three_hop_gain
        if per_hop_gain is not None:
            self.PER_HOP_GAIN = per_hop_gain
        if hop_regret_weight is not None:
            self.HOP_REGRET_WEIGHT = hop_regret_weight

    def _run(self, command: str) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            [f" kathara exec {self.name} -- \"{command}\" "],
            shell=True,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Command failed on {self.name}: {command}\n{result.stderr.strip()}"
            )
        return result

    def _run_json(self, command: str) -> dict[str, Any]:
        result = self._run(command)
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"Invalid JSON from {self.name} for command: {command}"
            ) from exc

    def _normalize_test_prefix(self, prefix: str) -> str:
        return prefix if "/" in prefix else f"{prefix}/64"

    def _prefix_list_name(self, prefix: str) -> str:
        return f"prefix_{prefix}"

    def _route_map_name(self, peer: str) -> str:
        return f"RM_{peer}_PBCR_IN"

    def local_as(self) -> str:
        jdata = self._run_json("vtysh -c 'show bgp ipv6 summary json'")
        local_asn = str(jdata["ipv6Unicast"]["as"])
        self.asn = local_asn
        return local_asn

    def get_peerlist(self) -> list[str]:
        jdata = self._run_json(
            "vtysh -c 'show bgp ipv6 summary established remote-as external json'"
        )
        self.peerlist = list(jdata["ipv6Unicast"]["peers"].keys())
        return self.peerlist

    def peer_routes(self) -> dict[str, list[dict[str, Any]]]:
        routes_by_prefix: dict[str, list[dict[str, Any]]] = defaultdict(list)
        allowed_prefixes = {
            self._normalize_test_prefix(prefix) for prefix in self.testlist
        }

        for peer in self.peerlist:
            jdata = self._run_json(
                f"vtysh -c 'show bgp ipv6 neighbor {peer} received-routes detail json'"
            )
            for prefix, route_data in jdata.get("receivedRoutes", {}).items():
                if allowed_prefixes and prefix not in allowed_prefixes:
                    continue

                for path in route_data.get("paths", []):
                    candidate = self._candidate_from_path(peer, prefix, path)
                    if candidate is not None:
                        routes_by_prefix[prefix].append(candidate)

        return dict(routes_by_prefix)

    def _candidate_from_path(
        self, peer: str, prefix: str, path: dict[str, Any]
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

    def pareto_filter(
        self, candidates: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        pareto_candidates = []
        for idx, candidate in enumerate(candidates):
            dominated = False
            for other_idx, other in enumerate(candidates):
                if idx == other_idx:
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
            if not dominated:
                pareto_candidates.append(candidate.copy())
        return pareto_candidates

    def apply_hop_budget(
        self, candidates: list[dict[str, Any]], max_extra_hops: int | None = None
    ) -> list[dict[str, Any]]:
        if not candidates:
            return []

        max_extra_hops = (
            self.MAX_EXTRA_HOPS if max_extra_hops is None else max_extra_hops
        )
        min_hops = min(candidate["path_hops"] for candidate in candidates)
        hop_ceiling = min_hops + max_extra_hops

        return [
            candidate.copy()
            for candidate in candidates
            if candidate["path_hops"] <= hop_ceiling
        ]

    def apply_carbon_gain_rule(
        self,
        candidates: list[dict[str, Any]],
        one_hop_gain: float | None = None,
        two_hop_gain: float | None = None,
        three_hop_gain: float | None = None,
        per_hop_gain: float | None = None,
    ) -> list[dict[str, Any]]:
        if not candidates:
            return []

        one_hop_gain = self.ONE_HOP_GAIN if one_hop_gain is None else one_hop_gain
        two_hop_gain = self.TWO_HOP_GAIN if two_hop_gain is None else two_hop_gain
        three_hop_gain = self.THREE_HOP_GAIN if three_hop_gain is None else three_hop_gain
        per_hop_gain = self.PER_HOP_GAIN if per_hop_gain is None else per_hop_gain

        min_hops = min(candidate["path_hops"] for candidate in candidates)
        shortest_candidates = [
            candidate for candidate in candidates if candidate["path_hops"] == min_hops
        ]
        carbon_shortest = min(candidate["tcim"] for candidate in shortest_candidates)

        feasible_candidates = []
        for candidate in candidates:
            hop_extra = candidate["path_hops"] - min_hops
            if carbon_shortest <= 0:
                carbon_gain = 0.0
            else:
                carbon_gain = round(
                    (carbon_shortest - candidate["tcim"]) / carbon_shortest,
                    6,
                )

            enriched = candidate.copy()
            enriched["hop_extra"] = hop_extra
            enriched["carbon_gain_vs_shortest"] = carbon_gain

            if hop_extra <= 0:
                feasible_candidates.append(enriched)
            elif per_hop_gain is not None and hop_extra <= self.MAX_EXTRA_HOPS:
                required_gain = per_hop_gain * hop_extra
                if carbon_gain >= required_gain:
                    feasible_candidates.append(enriched)
            elif hop_extra == 1 and carbon_gain >= one_hop_gain:
                feasible_candidates.append(enriched)
            elif hop_extra == 2 and carbon_gain >= two_hop_gain:
                feasible_candidates.append(enriched)
            elif hop_extra == 3 and three_hop_gain is not None and carbon_gain >= three_hop_gain:
                feasible_candidates.append(enriched)

        return feasible_candidates

    def score_candidate(
        self,
        candidate: dict[str, Any],
        carbon_shortest: int,
        carbon_min: int,
        hop_min: int,
    ) -> float:
        carbon_regret = (candidate["tcim"] - carbon_min) / max(
            carbon_shortest - carbon_min,
            self.EPSILON,
        )
        hop_regret = (candidate["path_hops"] - hop_min) / max(
            self.MAX_EXTRA_HOPS,
            1,
        )
        return round(
            max(carbon_regret, self.HOP_REGRET_WEIGHT * hop_regret),
            6,
        )

    def rank_prefix_candidates(
        self, candidates: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        if not candidates:
            return []

        pareto_candidates = self.pareto_filter(candidates)
        budgeted_candidates = self.apply_hop_budget(pareto_candidates)
        feasible_candidates = self.apply_carbon_gain_rule(budgeted_candidates)
        if not feasible_candidates:
            feasible_candidates = self.apply_carbon_gain_rule(
                self.apply_hop_budget(candidates)
            )
        if not feasible_candidates:
            feasible_candidates = [candidate.copy() for candidate in candidates]

        hop_min = min(candidate["path_hops"] for candidate in feasible_candidates)
        shortest_candidates = [
            candidate
            for candidate in feasible_candidates
            if candidate["path_hops"] == hop_min
        ]
        carbon_shortest = min(candidate["tcim"] for candidate in shortest_candidates)
        carbon_min = min(candidate["tcim"] for candidate in feasible_candidates)

        ranked = []
        for candidate in feasible_candidates:
            enriched = candidate.copy()
            enriched.setdefault("hop_extra", candidate["path_hops"] - hop_min)
            if carbon_shortest <= 0:
                carbon_gain = 0.0
            else:
                carbon_gain = round(
                    (carbon_shortest - candidate["tcim"]) / carbon_shortest,
                    6,
                )
            enriched["carbon_gain_vs_shortest"] = carbon_gain
            enriched["pbcr_score"] = self.score_candidate(
                enriched,
                carbon_shortest=carbon_shortest,
                carbon_min=carbon_min,
                hop_min=hop_min,
            )
            enriched["carbon_regret"] = round(
                (enriched["tcim"] - carbon_min)
                / max(carbon_shortest - carbon_min, self.EPSILON),
                6,
            )
            enriched["hop_regret"] = round(
                enriched["hop_extra"] / max(self.MAX_EXTRA_HOPS, 1),
                6,
            )
            ranked.append(enriched)

        ranked.sort(
            key=lambda candidate: (
                candidate["pbcr_score"],
                candidate["hop_extra"],
                candidate["tcim"],
                candidate["peer"],
            )
        )

        current_rank = 0
        previous_rank_key: tuple[float, int, int] | None = None
        for candidate in ranked:
            rank_key = (
                candidate["pbcr_score"],
                candidate["hop_extra"],
                candidate["tcim"],
            )
            if rank_key != previous_rank_key:
                current_rank += 1
                previous_rank_key = rank_key
            candidate["rank"] = current_rank

        return ranked

    def rank_to_local_pref(
        self, ranked_candidates: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        with_local_pref = [candidate.copy() for candidate in ranked_candidates]
        for candidate in with_local_pref:
            candidate["local_pref"] = max(0, 10001 - candidate["rank"])
        return with_local_pref

    def build_route_assignments(
        self, routes_by_prefix: dict[str, list[dict[str, Any]]]
    ) -> dict[str, dict[str, dict[str, Any]]]:
        assignments: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)

        for prefix, candidates in routes_by_prefix.items():
            ranked = self.rank_to_local_pref(self.rank_prefix_candidates(candidates))
            for candidate in ranked:
                peer = candidate["peer"]
                existing = assignments[peer].get(prefix)
                if (
                    existing is not None
                    and existing["local_pref"] >= candidate["local_pref"]
                ):
                    continue

                assignments[peer][prefix] = {
                    "local_pref": candidate["local_pref"],
                    "rank": candidate["rank"],
                    "pbcr_score": candidate["pbcr_score"],
                    "tcim": candidate["tcim"],
                    "path_hops": candidate["path_hops"],
                    "hop_extra": candidate["hop_extra"],
                    "carbon_gain_vs_shortest": candidate["carbon_gain_vs_shortest"],
                    "dst_as": candidate["dst_as"],
                }

        return {peer: dict(prefixes) for peer, prefixes in assignments.items()}

    def cfg_prefix_list(self) -> None:
        for prefix in self.testlist:
            normalized_prefix = self._normalize_test_prefix(prefix)
            prefix_list_name = self._prefix_list_name(normalized_prefix)
            self._run(
                "vtysh "
                "-c 'configure terminal' "
                f"-c 'ipv6 prefix-list {prefix_list_name} seq 10 permit {normalized_prefix}'"
            )

        print(f"Configured prefix list on {self.name}")

    def cfg_route_map(
        self, route_assignments: dict[str, dict[str, dict[str, Any]]]
    ) -> None:
        for peer in self.peerlist:
            seq = 1
            route_map_name = self._route_map_name(peer)
            peer_routes = route_assignments.get(peer, {})

            for prefix, assignment in sorted(peer_routes.items()):
                prefix_list_name = self._prefix_list_name(prefix)
                self._run(
                    "vtysh "
                    "-c 'configure terminal' "
                    f"-c 'route-map {route_map_name} permit {seq}' "
                    f"-c 'match ipv6 address prefix-list {prefix_list_name}' "
                    f"-c 'set local-preference {assignment['local_pref']}'"
                )
                seq += 1

            self._run(
                "vtysh "
                "-c 'configure terminal' "
                f"-c 'route-map {route_map_name} permit 1000'"
            )
            print(f"Configured route-map {route_map_name} on {self.name}")

    def cfg_bgp_pbcr(self) -> None:
        for peer in self.peerlist:
            route_map_name = self._route_map_name(peer)
            self._run(
                "vtysh "
                "-c 'configure terminal' "
                f"-c 'router bgp {self.asn}' "
                "-c 'address-family ipv6 unicast' "
                f"-c 'neighbor {peer} route-map {route_map_name} in' "
                "-c 'end' "
                f"-c 'clear bgp ipv6 {peer} soft in'"
            )
            print(f"Applied inbound route-map {route_map_name} to BGP neighbor {peer}")
