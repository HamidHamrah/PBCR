import sys
import os.path
import subprocess
import json
import pandas as pd
import concurrent.futures
import time
from datetime import datetime

class Router():

    def __init__(self, name="", asn="", peerlist=[]):
        self.name = name
        self.peerlist = peerlist
        self.asn = asn

    def get_peerlist(self):
        try:
            cmd=[f" kathara exec {self.name} -- \"vtysh -c 'show ip bgp summary established remote-as external json'\" "]
            result = subprocess.run(cmd, shell=True, capture_output = True, text = True)

            ### format output of bgp show cmd
            jdata = json.loads(result.stdout)
            peerlist = list(jdata['ipv4Unicast']['peers'].keys())

        except CalledProcessError as e:
            print("Execution failed:", e)

        self.peerlist = peerlist


    def get_bgp_path(self):
        result_list = []
        for peer in self.peerlist:
            try:
                cmd=[f" kathara exec {self.name} -- \"vtysh -c 'show ip bgp neighbor {peer} received-routes detail json'\" "]
                result = subprocess.run(cmd, shell=True, capture_output = True, text = True)
            except CalledProcessError as e:
                print("Execution failed:", e)

            
            bgptable_dict = {}
            ### format output of bgp
            jdata = json.loads(result.stdout)
            src_as = jdata['localAS']
            
            for k, v  in jdata['receivedRoutes'].items():
                route = k
                
                paths = v['paths']
                for path in paths:
                    if path['valid']:
                        if "local" not in path:
                            peerid = path['peer']['peerId']
                            as_path = path['aspath']['string'].split(" ")
                            if "bestpath" in path:
                                bestpath = 1
                                selectionReason = path['bestpath']['selectionReason']
                            else:
                                bestpath = 0
                                selectionReason = None

                            nexthops = []
                            for hop in path['nexthops']:
                                nexthops.append(hop['ip'])

                            if "locPrf" in path:
                                locPrf = path['locPrf']
                            else:
                                locPrf = jdata['defaultLocPrf']
                            
                            cimchain = path['community']['string'].split(" ")
                            cimchainlist= path['community']['list']
                            tcim = 0
                            for cim in cimchainlist:
                                tcim += int(cim.split(':')[-1])
                            
                            path_hops = len(as_path)
                            dst_as = as_path[-1]

                            bgptable_dict = {'router': self.name, 'src_as': src_as, 'route': route, 'as_path': as_path, 'peerid': peerid, 'bestpath': bestpath, 'selectionReason': selectionReason,'nexthops': nexthops, 'locPrf': locPrf, 'cimchain': cimchain, 'tcim': tcim, 'path_hops': path_hops, 'dst_as': dst_as}
                            result_list.append(bgptable_dict)
                        else:
                            continue
        record = pd.DataFrame.from_records(result_list)
        return record

def dev_inventory():
    ### funtion to get list of lab routers to work with

    filename = "all_routers.txt"
 
    if not os.path.exists(filename):
        print(f"File does not exist, creating {filename}... ")

        try:
            cmd=["kathara linfo | awk '{print $4}' | grep -E '*.r1|*.r2' > all_routers.txt"]
            subprocess.run(cmd, shell=True)
            print("Creating list of test devices as a file test_routers.txt... ")
        except CalledProcessError as e:
            print("Execution failed:", e)
    else:
         print(f"Reading existing {filename}... ")


    inventory_list = []

    with open(filename) as f:
        lines = f.readlines()
        for device in lines:
            device = device.split('\n')[0]
            if 'r1' in device:
                inventory_list.append(device)
        f.close()

    return inventory_list


def run(name):

    now = datetime.now()
    datestamp = now.strftime("%d-%m-%Y_%H%M%S")
    subject = str(sys.argv[1])

    ### instantiate gps_class
    dev = Router()

    ### assign router name as value for name pathribute
    dev.name = name
    dev.get_peerlist()
    print(f'Retrieving BGP table results from {dev.name} ...')
    bgpresult = dev.get_bgp_path()

    bgpresult.to_json(f'results/{subject}/{datestamp}_{dev.name}_{subject}.json', orient='records')

    print(f"Saved file to 'results/{datestamp}_{dev.name}_{subject}.json'")        



def main():

    
    allrouters = dev_inventory()


    print("Running threaded:")
    threaded_start = time.time()
    with concurrent.futures.ThreadPoolExecutor() as executor:
        futures = []
        for i in allrouters:
            futures.append(executor.submit(run, name=i))
        for future in concurrent.futures.as_completed(futures):
            print("Thread Completed!")
    print("Threaded time:", time.time() - threaded_start)

if __name__ == "__main__":
    main()