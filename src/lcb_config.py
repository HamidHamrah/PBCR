from bgp_class import router, lab, routepolicy
import argparse
import yaml
import concurrent.futures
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

def effective_router_scope(policy_mode, router_scope):
    """
    Return the explicit router scope override if the user supplied one,
    otherwise default to applying the policy across all routers.
    """

    if router_scope:
        return router_scope
    return "all"


def select_policy_routers(routers, router_scope):
    if router_scope == "ebgp":
        return routers["ebgp"]
    if router_scope == "ibgp":
        return routers["ibgp"]
    return routers["ebgp"] + routers["ibgp"]


def run(rtr_name, testname, policy_mode):
    ### instantiate router class
    dev = router(name=rtr_name)

    ### get reference the correct collection in mongo accoding to asn
    dev.my_asn()

    ### get peers
    dev.get_peers()

     
    ### run function to get peer routes stored in mongo
    policy = routepolicy(dev)

    # Load from Mongo
    policy.import_peer_routes(testname)    

    # Create prefixlists and route-maps
    policy.cfg_prefix_list_and_route_map(policy_mode=policy_mode)


    
    # Apply route-map to router
    policy.apply_route_maps()          

    
def main():
    parser = argparse.ArgumentParser(description="Run routing policy config against a lab topology.")
    parser.add_argument("--labname", type=str, required=True, help="Name of the lab directory.")
    parser.add_argument("--testname", type=str, required=True, help="Mongodb snapshot testname.")
    parser.add_argument(
        "--policy-mode",
        type=str,
        default="gpf",
        choices=["gpf", "peer"],
        help="Routing policy to apply. 'gpf' matches the current Low-Carb BGP flow.",
    )
    parser.add_argument(
        "--router-scope",
        type=str,
        choices=["all", "ebgp", "ibgp"],
        help="Which router group should receive the policy. Defaults to 'all' unless overridden.",
    )
    args = parser.parse_args()

    lab_project = lab(args.labname)
    router_file = lab_project.hosts
    allrouters = getRouters(router_file)
    scope = effective_router_scope(args.policy_mode, args.router_scope)
    bgp_routers = select_policy_routers(allrouters, scope)

    logger.info(
        "Applying %s policy to %d router(s) in scope '%s'",
        args.policy_mode,
        len(bgp_routers),
        scope,
    )
    logger.info(
        "Start from a clean baseline lab before applying %s if you want a clean comparison snapshot.",
        args.policy_mode,
    )
    
    logger.info("Running threaded:")
    with concurrent.futures.ThreadPoolExecutor() as executor:
        futures = [
            executor.submit(run, rtr_name=i, testname=args.testname, policy_mode=args.policy_mode)
            for i in bgp_routers
        ]
        for future in concurrent.futures.as_completed(futures):
            try:
                future.result()
            except Exception as e:
                logger.exception("Thread generated an exception: %s", e)
    

if __name__ == "__main__":
    main()
