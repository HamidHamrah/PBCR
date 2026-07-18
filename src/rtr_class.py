import os.path
import subprocess
import json
import re
import logging
from pathlib import Path
from subprocess import CalledProcessError

logger = logging.getLogger(__name__)

def find_project_root(marker_files=("pyproject.toml", ".git")) -> Path:
    """Find the project root by looking for known marker files (e.g.
    pyproject.toml, .git.)."""
    current = Path(__file__).resolve()
    for parent in [current] + list(current.parents):
        if any((parent / marker).exists() for marker in marker_files):
            return parent
    # fallback: assume the parent of src/ if nothing is found
    return Path(__file__).resolve().parent.parent

# Centralized command runner and JSON extractor helpers
def _run_cmd(cmd: str, check: bool = False):
    """
    Run a shell command and return (stdout, stderr, returncode).
    Use check=False to avoid raising CalledProcessError; caller inspects returncode.
    """
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, check=check)
        return (result.stdout or "", result.stderr or "", result.returncode)
    except CalledProcessError as e:
        out = e.stdout or ""
        err = e.stderr or str(e)
        rc = getattr(e, "returncode", 1)
        return (out, err, rc)

def _extract_json(text: str):
    """
    Find first '{' in text and attempt to parse JSON from there.
    Returns tuple (parsed_dict | None, json_string_used).
    """
    if not text:
        return None, ""
    idx = text.find("{")
    if idx == -1:
        return None, text
    json_str = text[idx:]
    try:
        parsed = json.loads(json_str)
        return parsed, json_str
    except json.JSONDecodeError:
        return None, json_str

class lab:

    """
    Represents a lab environment, providing paths to key files.
    """
    def __init__(self, labname: str):
        """
        Initializes the Lab object.

        Args:
            labname: The name of the lab directory.
        """
        self.name = labname
        project_root = find_project_root()
        self.path = project_root / "lab" / self.name
        self.topo = self.path / "topology.yml"
        self.hosts = self.path / "hosts.yml"
        self.prefixes = self.path / "prefixes.json"


class router():
    """
    Represents a router device in a lab environment.
    """
    def __init__(self, name="", asn=None, peers=None, testlist=None):
        
        """
        Initializes the router object.
        avoid mutable default args
        """
        self.name = name
        self.testlist = testlist or []
        self.peers = peers or []
        self.asn = asn
        
        # lab_project was removed (not used by router); keep router lightweight

    def ping(self, target):
        """Run ping on the router via netlab and return average latency (float) or 0 on failure."""
        # target is expected to be an IP (or prefix base); caller may append digits as required
        cmd = f"netlab exec -i default {self.name} ping -c 5 {target}"
        stdout, stderr, rc = _run_cmd(cmd, check=False)
        if rc != 0:
            logger.warning("Ping command failed for %s -> %s: %s", self.name, target, stderr.strip())
            return 0

        output = stdout

        # parse output to get average latency
        try:
            match = re.search(r"round-trip.*=\s*[\d.]+/([\d.]+)/", output)
            if match:
                latency_avg = float(match.group(1))
            else:
                # fallback when parsing fails
                logger.debug("Average latency not found in ping output for %s -> %s; output:\n%s", self.name, target, output)
                latency_avg = 0
        except Exception:
            logger.exception("Unexpected error parsing ping output for %s -> %s", self.name, target)
            latency_avg = 0

        return latency_avg
        

    def get_bgp_attr(self, target):
        """Query BGP attributes for the given prefix (via netlab) and return a dict or None on failure."""
        cmd = f"netlab connect -i default {self.name} --show bgp ipv6 {target} json"
        stdout, stderr, rc = _run_cmd(cmd, check=False)
        if rc != 0:
            logger.warning("get_bgp_attr command failed for '%s': %s", self.name, stderr.strip())
            return None

        jdata, json_str = _extract_json(stdout)
        if jdata is None:
            logger.debug("Failed to find/parse JSON in get_bgp_attr output for '%s'. Raw output:\n%s", self.name, json_str)
            return None

        # Parse BGP attributes
        if "paths" not in jdata or not jdata["paths"]:
            logger.debug("No 'paths' key found in BGP JSON for '%s'. JSON: %s", self.name, jdata)
            return {}

        bgpresult = {}
        bgpresult["prefix"] = jdata.get("prefix")
        for path in jdata["paths"]:
            if "bestpath" in path:
                # AS path info
                bgpresult["as_path"] = path.get("aspath", {}).get("string", "").split()
                bgpresult["path_hops"] = len(bgpresult["as_path"])
                bgpresult["dst_as"] = bgpresult["as_path"][-1] if bgpresult["as_path"] else None

                # Community info
                if bgpresult["dst_as"] == "Local":
                    bgpresult["cim_chain"] = ""
                    bgpresult["tcim"] = 0
                else:
                    community_str = path.get("community", {}).get("string", "")
                    community_list = path.get("community", {}).get("list", [])

                    # Create dict: {AS: community}
                    community_map = {}
                    for c in community_list:
                        try:
                            asn, val = c.split(":")
                            community_map[asn] = c
                        except ValueError:
                            continue  # skip malformed

                    # Reorder cim_chain to follow as_path order
                    ordered_cim_chain = []
                    for asn in bgpresult["as_path"]:
                        if asn in community_map:
                            ordered_cim_chain.append(community_map[asn])

                    bgpresult["cim_chain"] = ordered_cim_chain

                    # Compute tcim (sum of last parts of all communities)
                    tcim = 0
                    for c in ordered_cim_chain:
                        try:
                            tcim += int(c.split(":")[-1])
                        except ValueError:
                            pass
                    bgpresult["tcim"] = tcim

        # Add total path count
        bgpresult["candidate_paths"] = len(jdata["paths"])
        return bgpresult

    def my_asn(self):
        """Return the router's ASN (int) or None on failure."""
        cmd = f"netlab connect -i default {self.name} --show bgp ipv6 summary json"
        stdout, stderr, rc = _run_cmd(cmd, check=False)
        if rc != 0:
            logger.warning("my_asn command failed for '%s': %s", self.name, stderr.strip())
            return None

        parsed, json_str = _extract_json(stdout)
        if parsed is None:
            logger.debug("Failed to decode JSON from my asn for '%s'. Output was: %s", self.name, json_str)
            return None

        asn = parsed.get("ipv6Unicast", {}).get("as")
        if asn is not None:
            self.asn = asn
            return asn
        else:
            logger.debug("Could not find 'as' in JSON output for '%s'. JSON: %s", self.name, parsed)
            return None

    def get_peers(self) -> list[dict[str, str]]:
        """Populate and return peers as a list of {hostname: peer_ip} dicts.
        """
        cmd = f"netlab connect -i default {self.name} --show bgp ipv6 summary established remote-as external json"

        stdout, stderr, rc = _run_cmd(cmd, check=False)
        if rc != 0:
            logger.warning("get_peers command failed for '%s': %s", self.name, stderr.strip())
            return []

        parsed, raw = _extract_json(stdout)
        if parsed is None:
            logger.debug("Failed to parse JSON in get_peers for '%s'. Raw output:\n%s", self.name, raw)
            return []

        peers_obj = parsed.get("ipv6Unicast", {}).get("peers", {}) or {}
        result: list[dict[str, str]] = []
        ip_list: list[str] = []

        for peer_ip, info in peers_obj.items():
            # prefer explicit hostname, fall back to desc or the peer IP itself
            hostname = None
            if isinstance(info, dict):
                hostname = info.get("hostname") or info.get("desc")
            if not hostname:
                hostname = peer_ip
            result.append({hostname: peer_ip})
            ip_list.append(peer_ip)

        self.peers = result
        
        # ✅ Only log once after loop completion
        logger.info("Completed peer discovery for %s: %d peers found", self.name, len(result))
        return result
    

    def peer_routes(self) -> dict[str, dict[str, str]]:
        """
        For each peer, fetch received routes and compute inverted-TCI local-preference mapping.
        Returns:
            {
                peer_ip: {
                    prefix: <local_pref_str>,
                    ...
                }
            }
        """
        route_tci: dict[str, dict[str, str]] = {}
        total_routes = 0
        processed_peers = 0

        for peer_dict in self.peers:
            peer_name, peer_addr = next(iter(peer_dict.items()))

            cmd = (
                f"netlab connect -i default {self.name} "
                f"--show bgp ipv6 neighbor {peer_addr} received-routes detail json"
            )
            stdout, stderr, rc = _run_cmd(cmd, check=False)
            if rc != 0:
                logger.warning(
                    "peer_routes command failed for '%s' peer '%s' (%s): %s",
                    self.name, peer_name, peer_addr, stderr.strip()
                )
                continue

            parsed, raw = _extract_json(stdout)
            if not parsed:
                logger.debug(
                    "Failed to parse JSON for peer '%s' on %s. Raw output:\n%s",
                    peer_name, self.name, raw
                )
                continue

            received = parsed.get("receivedRoutes", {})
            if not received:
                logger.info("No received routes for peer %s (%s)", peer_name, peer_addr)
                continue

            route_tci[peer_addr] = {}
            route_count = 0

            for route, info in received.items():
                for path in info.get("paths", []):
                    peer_id = path.get("peer", {}).get("peerId")
                    if peer_id != peer_addr:
                        continue

                    communities = path.get("community", {}).get("list", [])
                    tci_sum = 0
                    for comm in communities:
                        try:
                            tci_sum += int(comm.split(":")[-1])
                        except (ValueError, IndexError):
                            continue  # Skip malformed communities silently

                    local_pref = 10000 - tci_sum
                    route_tci[peer_addr][route] = str(local_pref)
                    route_count += 1

            total_routes += route_count
            processed_peers += 1

            logger.info(
                "Completed route processing for %s (%s): %d routes",
                peer_name, peer_addr, route_count
            )

        logger.info(
            "Route computation complete for %s: %d peers processed, %d total routes",
            self.name, processed_peers, total_routes
        )
        return route_tci

class routepolicy:
    """
    Represents a route policy configuration for a router.
    Automates prefix-list and route-map creation based on peer route data.
    Uses LCB_ naming for all generated policy elements.
    Logs only summary information for clarity.
    """

    def __init__(self, router: router):
        self.router = router
        self.prefix_lists = {}  # {peer_ip: {hostname: str, groups: {local_pref: [prefixes]}}}
        self.route_maps = {}    # {peer_ip: route_map_name}

    # ---------------------------------------------------------
    # STEP 1: Import and group route data
    # ---------------------------------------------------------
    def import_peer_routes(self):
        """Import and group prefixes from router.peer_routes() by identical local-pref (TCI)."""
        all_peer_routes = self.router.peer_routes()
        total_peers = len(all_peer_routes)

        for peer_ip, routes in all_peer_routes.items():
            hostname = routes.get("hostname", "UNKNOWN").upper()
            pref_groups: dict[str, list[str]] = {}
            for prefix, lp in routes.items():
                if prefix == "hostname":
                    continue
                pref_groups.setdefault(lp, []).append(prefix)

            self.prefix_lists[peer_ip] = {
                "hostname": hostname,
                "groups": pref_groups
            }

        logger.info("Imported and grouped prefixes by TCI for %d peers on %s", total_peers, self.router.name)

    # ---------------------------------------------------------
    # STEP 2: Configure prefix-lists
    # ---------------------------------------------------------
    def cfg_prefix_lists(self):
        """Configure IPv6 prefix-lists for each peer, grouped by identical local-pref (TCI)."""
        total_pl = 0
        for peer_ip, data in self.prefix_lists.items():
            hostname = data["hostname"].upper()
            for lp_value, prefixes in data["groups"].items():
                plist_name = f"LCB_{hostname}_LP{lp_value}".upper()
                seq = 10
                for prefix in prefixes:
                    cmd = (
                        f"netlab exec -i default {self.router.name} vtysh "
                        f"-c 'configure terminal' "
                        f"-c 'ipv6 prefix-list {plist_name} seq {seq} permit {prefix}'"
                    )
                    _stdout, _stderr, _rc = _run_cmd(cmd, check=False)
                    seq += 1
                total_pl += 1

        logger.info("Configured %d LCB prefix-lists across all peers on %s", total_pl, self.router.name)

    # ---------------------------------------------------------
    # STEP 3: Configure route-maps
    # ---------------------------------------------------------
    def cfg_route_maps(self):
        """Configure route-maps for each peer, referencing grouped prefix-lists."""
        total_rm = 0
        for peer_ip, data in self.prefix_lists.items():
            hostname = data["hostname"].upper()
            route_map_name = f"LCB_{hostname}_TCI_IN".upper()
            seq = 10

            for lp_value in sorted(data["groups"].keys(), reverse=True):
                plist_name = f"LCB_{hostname}_LP{lp_value}".upper()
                cmd = (
                    f"netlab exec -i default {self.router.name} vtysh "
                    f"-c 'configure terminal' "
                    f"-c 'route-map {route_map_name} permit {seq}' "
                    f"-c 'match ipv6 address prefix-list {plist_name}' "
                    f"-c 'set local-preference {lp_value}'"
                )
                _stdout, _stderr, _rc = _run_cmd(cmd, check=False)
                seq += 1

            # Final permit any
            cmd_end = (
                f"netlab exec -i default {self.router.name} vtysh "
                f"-c 'configure terminal' "
                f"-c 'route-map {route_map_name} permit 1000' -c 'end'"
            )
            _stdout, _stderr, _rc = _run_cmd(cmd_end, check=False)
            self.route_maps[peer_ip] = route_map_name
            total_rm += 1

        logger.info("Configured %d LCB route-maps across all peers on %s", total_rm, self.router.name)

    # ---------------------------------------------------------
    # STEP 4: Apply to BGP neighbors
    # ---------------------------------------------------------
    def cfg_bgp_policy(self):
        """Apply inbound route-maps to BGP neighbors."""
        total_applied = 0
        for peer_ip, route_map_name in self.route_maps.items():
            cmd = (
                f"netlab exec -i default {self.router.name} vtysh "
                f"-c 'configure terminal' "
                f"-c 'router bgp {self.router.asn}' "
                f"-c 'address-family ipv6 unicast' "
                f"-c 'neighbor {peer_ip} route-map {route_map_name} in' "
                f"-c 'end'"
            )
            _stdout, _stderr, _rc = _run_cmd(cmd, check=False)

            # Soft clear BGP session
            clear_cmd = f"netlab exec -i default {self.router.name} vtysh -c 'clear bgp ipv6 {peer_ip} soft'"
            _stdout, _stderr, _rc = _run_cmd(clear_cmd, check=False)
            total_applied += 1

        logger.info("Applied LCB route-maps to %d BGP neighbors on %s", total_applied, self.router.name)

    # ---------------------------------------------------------
    # STEP 5: Full automation wrapper
    # ---------------------------------------------------------
    def apply_full_policy(self):
        """
        End-to-end route policy automation with reduced logging noise:
        1. Import & group peer routes
        2. Configure prefix-lists
        3. Configure route-maps
        4. Apply route-maps to BGP neighbors
        """
        logger.info("Starting LCB route-policy configuration for %s", self.router.name)

        self.import_peer_routes()
        self.cfg_prefix_lists()
        self.cfg_route_maps()
        self.cfg_bgp_policy()

        logger.info("Completed LCB route-policy configuration for %s", self.router.name)

