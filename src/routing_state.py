import json
from pathlib import Path
from rtr_class import router, lab
from datetime import datetime
import argparse
import yaml
import pandas as pd
import concurrent.futures
import time
import logging


logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

def getRouters(filename):
    """
    Reads an Ansible-style hosts.yml file and returns a dictionary
    with routers grouped by 'ebgp' and 'ibgp' as defined in the file.
    """
    with open(filename, 'r') as f:
        data = yaml.safe_load(f)

    routers = {'ebgp': [], 'ibgp': []}

    # Safely extract ebgp hosts
    if 'ebgp' in data and isinstance(data['ebgp'], dict) and 'hosts' in data['ebgp']:
        routers['ebgp'] = sorted(list(data['ebgp']['hosts'].keys()))

    # Safely extract ibgp hosts
    if 'ibgp' in data and isinstance(data['ibgp'], dict) and 'hosts' in data['ibgp']:
        routers['ibgp'] = sorted(list(data['ibgp']['hosts'].keys()))

    return routers

def getPrefixes(ipversion, filename):
    """
    Reads a JSON file with ASN prefix maps and returns a list of prefixes.
    """
    with open(filename, 'r') as json_data:
        prefixes = json.load(json_data)

    ip_testlist = []
    if ipversion == 'v4':
        key = 'asnPrefixMap'
    elif ipversion == 'v6':
        key = 'asnPrefixV6Map'
    else:
        return []

    if key in prefixes:
        for prefix in prefixes[key].values():
            ipaddr = prefix.split('/')[0]
            ip_testlist.append(ipaddr)

    return ip_testlist

def run(rtr_name, testlist, testname, lab_project):
    ### instantiate router class
    dev = router(name=rtr_name, testlist=testlist)

    ### run function to get peers of this router
    testresults = []
    logger.info("🟢 [PING]  Initiating Ping test from %-5s", dev.name)
    logger.info("🔵 [BGP]  Initiating BGP test from %-5s", dev.name)
    src_as = dev.my_asn()
    for ip in testlist:
        latency_avg = dev.ping(ip)
        if latency_avg > 0:
            bgpresult = dev.get_bgp_attr(ip) or {}
            as_path = bgpresult.get('as_path', [])
            path_hops = bgpresult.get('path_hops', 0)
            candidate_paths = bgpresult.get('candidate_paths', 0)
            dst_as = bgpresult.get('dst_as', "")
            cim_chain = bgpresult.get('cim_chain', "")
            tcim = bgpresult.get('tcim', 0)
            dst_ip = bgpresult.get('prefix', f'{ip}/64')
        else:
            logger.debug("⚠️  Ping test failed for %-6s → %-15s", dev.name, ip)
            logger.debug("⚠️  BGP test failed for %-6s → %-15s", dev.name, ip)
            as_path = []
            path_hops = 0
            candidate_paths = 0
            dst_as = ""
            dst_ip = f'{ip}/64'
            cim_chain = ""
            tcim = 0

        one_result = [rtr_name, src_as, dst_as, dst_ip, latency_avg, candidate_paths, as_path, cim_chain, path_hops, tcim]
        testresults.append(one_result)

    header=['router_name', 'src_as', 'dst_as', 'dst_ip', 'latency_avg', 'candidate_paths', 'as_path', 'cim_chain', 'path_hops', 'tcim']
    
    now = datetime.now()
    datestamp = now.strftime("%d-%m-%Y_%H%M%S")

    results_dir = lab_project.path / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    
    df_result = pd.DataFrame(testresults, columns=header)
    output_path = results_dir / f'{datestamp}_{dev.name}_{testname}.csv'
    df_result.to_csv(output_path, index=False)
    logger.info(f"✅ [{dev.name}] All tests completed successfully!")

def main():
    parser = argparse.ArgumentParser(description="Run snapshot tests against a lab topology.")
    parser.add_argument("--testname", type=str, help="A test name for the test run.")
    parser.add_argument("--labname", type=str, required=True, help="Name of the lab directory.")
    args = parser.parse_args()

    lab_project = lab(args.labname)

    router_file = lab_project.hosts
    allrouters = getRouters(router_file)
    bgp_routers = allrouters['ebgp'] + allrouters['ibgp']

    prefix_file = lab_project.prefixes
    v6testlist = getPrefixes('v6', prefix_file)
    
    logger.info("Running threaded:")
    threaded_start = time.time()
    with concurrent.futures.ThreadPoolExecutor() as executor:
        futures = [executor.submit(run, rtr_name=i, testlist=v6testlist, testname=args.testname, lab_project=lab_project) for i in bgp_routers]
        for future in concurrent.futures.as_completed(futures):
            try:
                future.result()
                #logger.info("Thread Completed Successfully!")
            except Exception as e:
                logger.exception("Thread generated an exception: %s", e)
    #logger.info("Threaded time: %s", time.time() - threaded_start)

if __name__ == "__main__":
    main()