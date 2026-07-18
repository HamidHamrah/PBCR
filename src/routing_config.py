import os.path
import subprocess
import json
from rtr_class import lab, router, routepolicy
import concurrent.futures
import argparse
import time
from datetime import datetime
import yaml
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

def run(rtr_name, testlist):
    ### instantiate router class
    dev = router(name=rtr_name)
    
    ### get local asn value to configure router bgp x
    dev.my_asn()   
    ### run function to get peers of this router
    dev.get_peers()
    

    ### run function to get all the recieved routes of this router's peers
    all_peer_routes = dev.peer_routes()
   
    ### instantiate routepolicy class
 
    rp = routepolicy(router=dev)
    rp.apply_full_policy()

def main():
    parser = argparse.ArgumentParser(description="Run configuration against a lab topology.")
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
        futures = [executor.submit(run, rtr_name=i, testlist=v6testlist) for i in bgp_routers]
        for future in concurrent.futures.as_completed(futures):
            try:
                future.result()
                #logger.info("Thread Completed Successfully!")
            except Exception as e:
                logger.exception("Thread generated an exception: %s", e)
    #logger.info("Threaded time: %s", time.time() - threaded_start)

if __name__ == "__main__":
    main()