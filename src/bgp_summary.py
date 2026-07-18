#!/usr/bin/env python3

import json
import subprocess
import yaml
import argparse
import logging
import pandas as pd
import concurrent.futures
from bgp_class import lab


# -------------------------------------------------------------
# Logging setup
# -------------------------------------------------------------
logging.basicConfig(level=logging.INFO, format='[%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)


# -------------------------------------------------------------
# Helper: Extract JSON block
# -------------------------------------------------------------
def _extract_json(text: str):
    """Find the first '{' and parse JSON from that point."""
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


# -------------------------------------------------------------
# Helper: Run shell command
# -------------------------------------------------------------
def _run_cmd(cmd, check=True):
    proc = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise RuntimeError(proc.stderr)
    return proc.stdout, proc.stderr, proc.returncode


# -------------------------------------------------------------
# Load router list from hosts.yml
# -------------------------------------------------------------
def getRouters(filename):
    with open(filename, "r") as f:
        data = yaml.safe_load(f)

    routers = {"ebgp": [], "ibgp": []}

    if "ebgp" in data and isinstance(data["ebgp"], dict):
        routers["ebgp"] = sorted(list(data["ebgp"].get("hosts", {}).keys()))

    if "ibgp" in data and isinstance(data["ibgp"], dict):
        routers["ibgp"] = sorted(list(data["ibgp"].get("hosts", {}).keys()))

    return routers


# -------------------------------------------------------------
# Run per-router: show bgp ipv6 summary json
# -------------------------------------------------------------
def get_bgp_summary(router):
    """Collect BGP summary for a router and return list of row dicts."""
    cmd = f"netlab connect -i default {router} --show bgp ipv6 summary json"

    stdout, stderr, rc = _run_cmd(cmd, check=False)

    if rc != 0:
        logger.warning("Failed BGP summary for %s: %s", router, stderr.strip())
        return []

    parsed, json_str = _extract_json(stdout)
    if parsed is None:
        logger.warning("Invalid JSON returned from %s", router)
        return []

    ipv6 = parsed.get("ipv6Unicast", {})
    peers = ipv6.get("peers", {})

    rows = []
    for peer_ip, pdata in peers.items():
        rows.append({
            "router": router,
            "neighbor": peer_ip,
            "description": pdata.get("desc", ""),
            "state": pdata.get("state", ""),
            "remote_as": pdata.get("remoteAs", ""),
            "pfx_received": pdata.get("pfxRcd", 0),
            "uptime": pdata.get("peerUptime", "")
        })

    return rows


# -------------------------------------------------------------
# Main
# -------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Collect BGP summary for all routers in a lab.")
    parser.add_argument("--labname", required=True, help="Netlab project directory name")
    args = parser.parse_args()

    # Load lab metadata
    lab_project = lab(args.labname)
    router_file = lab_project.hosts

    allrouters = getRouters(router_file)
    bgp_routers = allrouters["ebgp"] + allrouters["ibgp"]

    if not bgp_routers:
        logger.error("No routers found in hosts.yml!")
        return

    # Query each router concurrently
    all_rows = []
    print(f"📡 Fetching BGP summary from {len(bgp_routers)} routers...")
    with concurrent.futures.ThreadPoolExecutor() as executor:
        # executor.map runs get_bgp_summary for each router in parallel
        results = executor.map(get_bgp_summary, bgp_routers)
        for rows in results:
            all_rows.extend(rows)

    if not all_rows:
        print("⚠ No BGP data collected.")
        return

    # Build DataFrame
    df = pd.DataFrame(all_rows)

    print("\n📊 BGP Summary Table:")
    print(df.to_string(index=False))

    # Save to CSV
    df.to_csv("bgp_summary.csv", index=False)
    print("\n💾 Saved bgp_summary.csv")


# -------------------------------------------------------------
# Entrypoint
# -------------------------------------------------------------
if __name__ == "__main__":
    main()