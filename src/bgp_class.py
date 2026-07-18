import subprocess
import json
import re
import logging
from pathlib import Path
from subprocess import CalledProcessError
from datetime import datetime
from db_connection import get_database, get_collection
from pymongo import MongoClient, ASCENDING, DESCENDING
import ipaddress
from datetime import datetime, timezone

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
        self.db = get_database()  # 🔥 Use shared connection
        
        # lab_project was removed (not used by router); keep router
        # lightweight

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

    def store_bgp_table(self, targets, testname="baseline"):
        """
        Query BGP attributes for each prefix in 'targets' (via netlab)
        and store all results in ONE MongoDB document under:
        BGP_DATA.<asn>_<router_name>_bgp_route_table

        Only stores:
        - router
        - timestamp
        - table (list of per-prefix data)
        """

        collection_name = f"{self.asn}_{self.name}_bgp_table_{testname}"
        collection = self.db[collection_name]

        # ✅ Ensure index for router + timestamp for fast retrieval
        collection.create_index(
            [("router", ASCENDING), ("timestamp", DESCENDING)],
            name="router_timestamp_idx",
            background=True
        )

        results = []          # All targets' BGP results
        success_count = 0
        failure_count = 0
        total_targets = len(targets)

        for target in targets:
            cmd = f"netlab connect -i default {self.name} --show bgp ipv6 {target} json"
            stdout, stderr, rc = _run_cmd(cmd, check=False)

            if rc != 0:
                logger.warning("store_bgp_table command failed for '%s' target '%s': %s",
                            self.name, target, stderr.strip())
                failure_count += 1
                continue

            jdata, json_str = _extract_json(stdout)
            if jdata is None:
                logger.debug("Failed to find/parse JSON for '%s' target '%s'. Raw output:\n%s",
                            self.name, target, json_str)
                failure_count += 1
                continue

            if "paths" not in jdata or not jdata["paths"]:
                logger.debug("No 'paths' key found in BGP JSON for '%s' target '%s'. JSON: %s",
                            self.name, target, jdata)
                failure_count += 1
                continue

            # --- Select Best Path ---
            best_path = next(
                (p for p in jdata["paths"] if p.get("bestpath", {}).get("overall")),
                jdata["paths"][0]
            )

            as_path_str = best_path.get("aspath", {}).get("string", "")
            as_path_list = as_path_str.split()
            path_hops = best_path.get("aspath", {}).get("length") or len(as_path_list)
            dst_as = as_path_list[-1] if as_path_list else None

            # --- Build green_path (formerly cim_chain) ---
            community_list = best_path.get("community", {}).get("list", [])
            community_map = {}
            for c in community_list:
                try:
                    asn, val = c.split(":")
                    community_map[asn] = c
                except ValueError:
                    continue  # Skip malformed entries

            green_path = [community_map[asn] for asn in as_path_list if asn in community_map]

            # --- Compute metrics ---
            path_green_metric = sum(
                int(c.split(":")[-1]) for c in green_path if c.split(":")[-1].isdigit()
            )

            best_as = best_path.get("bestpath", {}).get("bestpathFromAs")
            peer_green_metric = None
            if best_as and str(best_as) in community_map:
                try:
                    peer_green_metric = int(community_map[str(best_as)].split(":")[-1])
                except ValueError:
                    peer_green_metric = None

            # --- Append individual BGP result ---
            results.append({
                "router_name": self.name,
                "src_as": self.asn,
                "dst_as": dst_as,
                "dst_ip": jdata.get("prefix"),
                "candidate_paths": jdata.get("pathCount"),
                "as_path": as_path_list,
                "green_path": green_path,
                "path_hops": path_hops,
                "path_green_metric": path_green_metric,
                "peer_green_metric": peer_green_metric
            })
            success_count += 1

        # --- Final MongoDB Document ---
        try:
            doc = {
                "router": self.name,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "table": results
            }

            collection.insert_one(doc)
            logger.info(
                "📤 Stored combined BGP route table for '%s': %d/%d targets successful",
                self.name, success_count, total_targets
            )
        except Exception as e:
            logger.error("❌ Failed to store combined BGP document for '%s': %s", self.name, e)
    
    import ipaddress

    def store_peer_routes(self, testlist=None, testname="baseline"):
        """
        Collect BGP received-routes for all peers on this router and store them
        in a single MongoDB document per router per snapshot.

        Only stores routes whose BGP prefix *contains* at least one host from `testlist`.
        (`testlist` contains host routes like 2001:db8:deed:3::1)
        """

        if not self.peers:
            logger.warning("No peers found for %s — run get_peers() first", self.name)
            return

        # ✅ Pre-parse all host addresses in testlist for fast lookup
        normalized_hosts = []
        if testlist:
            for addr in testlist:
                try:
                    normalized_hosts.append(ipaddress.ip_address(addr))
                except ValueError:
                    logger.warning("Skipping invalid host address in testlist: %s", addr)
        else:
            logger.warning("No testlist provided — storing all routes for %s", self.name)

        collection_name = f"{self.asn}_{self.name}_received_routes_{testname}"
        collection = self.db[collection_name]

        # ✅ Ensure index for router + timestamp
        collection.create_index(
            [("router", ASCENDING), ("timestamp", DESCENDING)],
            name="router_timestamp_idx",
            background=True
        )

        all_peers_data = {}
        peers_processed, peers_with_routes, peers_skipped = [], {}, []

        for peer_dict in self.peers:
            peer_name, peer_addr = next(iter(peer_dict.items()))
            peers_processed.append((peer_name))

            cmd = (
                f"netlab connect -i default {self.name} "
                f"--show bgp ipv6 neighbor {peer_name} received-routes detail json"
            )
            stdout, stderr, rc = _run_cmd(cmd, check=False)
            if rc != 0:
                logger.warning("Command failed for %s → %s: %s", self.name, peer_name, stderr.strip())
                peers_skipped.append((peer_name, "cmd_fail"))
                continue

            parsed, _ = _extract_json(stdout)
            if not parsed:
                peers_skipped.append((peer_name, "no_json"))
                continue

            received = parsed.get("receivedRoutes", {})
            processed_routes = {}

            for prefix, info in received.items():
                try:
                    network = ipaddress.ip_network(prefix, strict=False)
                except ValueError:
                    logger.debug("Skipping invalid received prefix %s on %s", prefix, self.name)
                    continue

                # ✅ Skip if none of the testlist host addresses are inside this prefix
                if normalized_hosts and not any(host in network for host in normalized_hosts):
                    continue

                updated_paths = []

                for path in info.get("paths", []):
                    peer_hostname = path.get("peer", {}).get("hostname")
                    if peer_hostname != peer_name:
                        continue

                    # --- Extract BGP community metrics ---
                    communities = path.get("community", {}).get("list", [])
                    path_green_metric = 0
                    for comm in communities:
                        try:
                            path_green_metric += int(comm.split(":")[-1])
                        except (ValueError, IndexError):
                            continue

                    # --- Extract peer_green_metric based on ASN match ---
                    peer_green_metric = None
                    bestpath_as = path.get("bestpath", {}).get("bestpathFromAs")
                    for comm in communities:
                        try:
                            first, second = comm.split(":")
                            if int(first) == int(bestpath_as):
                                peer_green_metric = int(second)
                                break
                        except (ValueError, IndexError):
                            continue

                    # --- Attach computed metrics ---
                    path["path_green_metric"] = path_green_metric
                    path["peer_green_metric"] = peer_green_metric
                    updated_paths.append(path)

                if updated_paths:
                    info["paths"] = updated_paths
                    processed_routes[str(network)] = info

            if not processed_routes:
                peers_skipped.append((peer_name, peer_addr, "no_matching_routes"))
                continue

            all_peers_data[peer_addr] = {
                "peer_name": peer_name,
                "peer_addr": peer_addr,
                "routes": processed_routes
            }
            peers_with_routes[peer_addr] = len(processed_routes)

        if not all_peers_data:
            logger.warning("No matching routes found for any peer on router %s", self.name)
            logger.info(
                "Peer processing summary for %s: processed=%d, with_routes=%d, skipped=%d",
                self.name, len(peers_processed), len(peers_with_routes), len(peers_skipped)
            )
            return

        # ✅ Store all peers' filtered routes in one document
        doc = {
            "router": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "peers": all_peers_data
        }

        collection.insert_one(doc)
        logger.info(
            "Stored BGP peer routes snapshot for %s (filtered by host testlist): processed=%d, stored=%d, skipped=%d",
            self.name, len(peers_processed), len(peers_with_routes), len(peers_skipped)
        )

        if logger.isEnabledFor(logging.DEBUG):
            if peers_with_routes:
                details = ", ".join(f"{addr}:{count}" for addr, count in peers_with_routes.items())
                logger.debug("Peers with stored routes (peer_addr:count): %s", details)
            if peers_skipped:
                skipped_details = ", ".join(f"{p[0]}({p[1]}:{p[2]})" for p in peers_skipped)
                logger.debug("Peers skipped (name(addr:reason)): %s", skipped_details)    

###################################################################################

class routepolicy:
    """
    Represents a route policy configuration for a router.
    Automates prefix-list and route-map creation based on peer route data.
    """

    POLICY_DEFINITIONS = {
        "gpf": {
            "metric_key": "path_green_metric",
            "route_map_prefix": "LCB",
            "description": "network-wide greenest-path-first policy",
        },
        "peer": {
            "metric_key": "peer_green_metric",
            "route_map_prefix": "PEER",
            "description": "lowest-carbon ingress-peer policy",
        },
    }

    def __init__(self, router: router):
        self.router = router
        self.unique_prefixes = []
        self.peer_prefix_metrics = {}
        self.db = get_database()  # 🔥 Use shared connection
        self.generated_maps = {}  # track peer_id -> route_map_name

    # ---------------------------------------------------------
    # IMPORT BGP DATA FROM MONGODB
    # ---------------------------------------------------------
    def import_peer_routes(self, testname="baseline"):
        """
        Import latest received BGP routes for this router's ASN from MongoDB.

        Builds:
        - self.unique_prefixes: sorted list of all prefixes observed
        - self.peer_prefix_metrics: structured as

            {
            "<peer_id>": {
                "hostname": "<hostname>",
                "prefixes": [
                    {
                        "prefix": "<ipv6_prefix>",
                        "path_green_metric": <int>,
                        "peer_green_metric": <int>
                    },
                    ...
                ]
            },
            ...
            }
        """

        collection_name = f"{self.router.asn}_{self.router.name}_received_routes_{testname}"
        db = get_database()

        # ✅ Check if collection exists
        if collection_name not in db.list_collection_names():
            logger.warning("⚠️ Collection '%s' not found in MongoDB", collection_name)
            return

        # ✅ Fetch latest document for this router (contains all peers)
        latest_doc = db[collection_name].find_one(
            {"router": self.router.name},
            sort=[("timestamp", DESCENDING)]
        )

        if not latest_doc:
            logger.warning(
                "⚠️ No BGP data found for router %s in %s",
                self.router.name,
                collection_name
            )
            return

        logger.info(
            "📡 Loaded latest consolidated BGP data for %s (timestamp: %s)",
            self.router.name,
            latest_doc.get("timestamp", "unknown")
        )

        # ✅ Extract peer data
        peers_data = latest_doc.get("peers", {})
        unique_prefixes = set()
        peer_prefix_metrics = {}

        # Loop through all peers in the document
        for peer_id, peer_entry in peers_data.items():
            hostname = peer_entry.get("peer_name", "unknown")
            routes = peer_entry.get("routes", {})

            # Loop through each route (prefix)
            for prefix, route_info in routes.items():
                unique_prefixes.add(prefix)

                for path in route_info.get("paths", []):
                    path_green_metric = path.get("path_green_metric")
                    peer_green_metric = path.get("peer_green_metric")

                    # Initialize peer entry if missing
                    if peer_id not in peer_prefix_metrics:
                        peer_prefix_metrics[peer_id] = {
                            "hostname": hostname,
                            "prefixes": []
                        }

                    # Append prefix details
                    peer_prefix_metrics[peer_id]["prefixes"].append({
                        "prefix": prefix,
                        "path_green_metric": path_green_metric,
                        "peer_green_metric": peer_green_metric
                    })

        # ✅ Store the parsed results
        self.unique_prefixes = sorted(list(unique_prefixes))
        self.peer_prefix_metrics = peer_prefix_metrics

        # ✅ Summary logging
        logger.info(
            "✅ Imported %d unique prefixes and %d peers for router %s",
            len(self.unique_prefixes),
            len(self.peer_prefix_metrics),
            self.router.name
        )


    # ---------------------------------------------------------
    # CONFIGURE PREFIX-LISTS AND ROUTE-MAPS
    # ---------------------------------------------------------
    def _normalize_policy_mode(self, metric_source: str = "path", policy_mode: str | None = None):
        """
        Normalize legacy metric-source values into a named policy mode.

        The current project used ``path``/``peer`` before introducing explicit
        policy modes. Keeping this shim lets older commands continue to work.
        """

        raw_mode = (policy_mode or metric_source or "gpf").strip().lower()
        legacy_aliases = {
            "path": "gpf",
            "peer": "peer",
        }
        selected_mode = legacy_aliases.get(raw_mode, raw_mode)

        if selected_mode not in self.POLICY_DEFINITIONS:
            valid_modes = ", ".join(sorted(self.POLICY_DEFINITIONS))
            raise ValueError(
                f"Unsupported policy mode '{raw_mode}'. Expected one of: {valid_modes}"
            )

        return selected_mode, self.POLICY_DEFINITIONS[selected_mode]

    def cfg_prefix_list_and_route_map(self, metric_source: str = "path", policy_mode: str | None = None):
        """
        Configure IPv6 prefix-lists and route-maps for each peer.
        Ensures each prefix-list is created only once across all peers.

        metric_source: legacy alias for ``path`` or ``peer``.
        policy_mode: explicit policy selector.

        Supported policy modes:
        - ``gpf``: network-wide greenest-path-first using ``path_green_metric``
        - ``peer``: prefer the greenest ingress peer using ``peer_green_metric``

        Returns:
            self.generated_maps — dictionary with peer_id as key and route-map name as value.
        """

        selected_mode, policy = self._normalize_policy_mode(metric_source, policy_mode)
        processed_prefix_lists = set()
        self.generated_maps = {}
        total_pl_created = 0
        total_rm_created = 0

        logger.info(
            "⚙️ Generating prefix-lists and route-maps for %s on %s",
            policy["description"],
            self.router.name,
        )

        for peer_id, pdata in self.peer_prefix_metrics.items():
            hostname = pdata.get("hostname", "unknown")
            route_map_name = f"{policy['route_map_prefix']}_{hostname.upper()}_RM_IN"
            seq = 1

            for prefix_entry in pdata.get("prefixes", []):
                prefix = prefix_entry.get("prefix")
                if not prefix:
                    continue

                # ✅ Generate sanitized prefix-list name
                safe_prefix = re.sub(r"[:/]+", "_", prefix.split("/")[0])
                safe_prefix = safe_prefix.rstrip("_")
                plist_name = f"LCB_PL_{safe_prefix.upper()}"

                # ✅ Ensure prefix-list is only created once
                if plist_name not in processed_prefix_lists:
                    cmd_pl = (
                        f"netlab exec -i default {self.router.name} vtysh "
                        f"-c 'configure terminal' "
                        f"-c 'ipv6 prefix-list {plist_name} seq 1 permit {prefix}'"
                    )
                    _stdout, _stderr, _rc = _run_cmd(cmd_pl, check=False)

                    if _rc != 0:
                        logger.error(f"❌ Failed to configure prefix-list {plist_name} for {prefix}")
                    else:
                        processed_prefix_lists.add(plist_name)
                        total_pl_created += 1

                # ✅ Calculate local preference
                green_metric = prefix_entry.get(policy["metric_key"])
                if green_metric is None:
                    logger.debug(
                        "Skipping %s/%s on %s because %s is unavailable",
                        hostname,
                        prefix,
                        self.router.name,
                        policy["metric_key"],
                    )
                    continue

                local_pref = max(0, 10000 - green_metric)

                # ✅ Create route-map entry matching this prefix-list
                cmd_rm = (
                    f"netlab exec -i default {self.router.name} vtysh "
                    f"-c 'configure terminal' "
                    f"-c \"route-map {route_map_name} permit {seq}\" "
                    f"-c \"match ipv6 address prefix-list {plist_name}\" "
                    f"-c \"set local-preference {local_pref}\""
                )
                _stdout, _stderr, _rc = _run_cmd(cmd_rm, check=False)

                if _rc != 0:
                    logger.error(f"❌ Failed to add route-map entry {seq} for peer {hostname}")
                else:
                    seq += 1

            # ✅ Add final "permit any" rule
            cmd_end = (
                f"netlab exec -i default {self.router.name} vtysh "
                f"-c 'configure terminal' "
                f"-c 'route-map {route_map_name} permit 1000' -c 'end'"
            )
            _stdout, _stderr, _rc = _run_cmd(cmd_end, check=False)
            if _rc != 0:
                logger.error(f"❌ Failed to finalize route-map {route_map_name}")
            else:
                total_rm_created += 1
                self.generated_maps[peer_id] = route_map_name

        # ✅ Final summary logs
        logger.info(
            "✅ Created %d unique prefix-lists and %d route-maps for router %s",
            total_pl_created, total_rm_created, self.router.name
        )

        return self.generated_maps

    # ---------------------------------------------------------
    # APPLY ROUTE-MAPS TO BGP NEIGHBORS
    # ---------------------------------------------------------
    def apply_route_maps(self):
        """
        Apply each generated route-map inbound to the corresponding BGP neighbor.
        """
    
        if not self.generated_maps:
            logger.warning("⚠️ No generated route-maps found. Run cfg_prefix_list_and_route_map() first.")
            return

        failed_applies = 0
        total_applies = 0

        for peer_id, rm in self.generated_maps.items():
            cmd_apply = (
                f"netlab exec -i default {self.router.name} vtysh "
                f"-c 'configure terminal' "
                f"-c 'router bgp {self.router.asn}' "
                f"-c 'address-family ipv6 unicast' "
                f"-c 'neighbor {peer_id} route-map {rm} in' "
                f"-c 'end'"
                )
            _stdout, _stderr, _rc = _run_cmd(cmd_apply, check=False)
            if _rc != 0:
                failed_applies += 1
                logger.warning("⚠️ Failed to apply route-map %s to neighbor %s (%s)", rm, peer_id, _stderr)
                continue

            total_applies += 1

        logger.info(
            "%s: ✅ Applied route-maps inbound to BGP neighbors", self.router.name
            )
