import sys
import os.path
import subprocess
import json
import pandas as pd
from snapshot_class import router
import concurrent.futures
import time
from datetime import datetime


def getRouters():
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


    routers = {}
    ebgp_list = []
    ibgp_list = []


    with open(filename) as f:
        lines = f.readlines()
        for device in lines:
            device = device.split('\n')[0]
            if 'r1' in device:
                ebgp_list.append(device)
            else:
                ibgp_list.append(device)
        f.close()

    routers['ebgp'] = ebgp_list
    routers['ibgp'] = ibgp_list

    return routers

def getTestPrefixes(ipversion):
    ### Get prefixes to be used for testing, you need to add host address for testing .1 or .2
    with open('all_asPrefixes.json') as json_data:
        prefixes = json.load(json_data)
        json_data.close()
    ip_testlist = []
    if ipversion == 'v4':
        for prefix in prefixes['asnPrefixMap'].values():
            ipaddr = prefix.split('/')[0]
            ip_testlist.append(ipaddr)
    elif ipversion == 'v6':
        for prefix in prefixes['asnPrefixV6Map'].values():
            ipaddr = prefix.split('/')[0]
            ip_testlist.append(ipaddr)

    return ip_testlist

now = datetime.now()
datestamp = now.strftime("%d-%m-%Y_%H%M%S")
subject = str(sys.argv[1])

allrouters = getRouters()
ibgp_routers = allrouters['ibgp']
v6testlist = getTestPrefixes('v6')

def run(name, routelist):
    ### instantiate gps_class
    dev = router()

    ### assign router name as value for name attribute
    dev.name = name

    ### assign routelist as value for testlist attribute
    dev.testlist = routelist

    ### run function to get peers of this router
    testresults = []
    print(f'Initiating Ping test from {dev.name} ...')
    src_as = dev.local_as()
    for ip in routelist:
    
        latency_avg = dev.ping(ip)
        if latency_avg > 0:
            #print(f'Initiating Traceroute test from {dev.name} ...')
            #hop_cnt = dev.traceroute(ip)
            print(f'Initiating BGP test from {dev.name} ...')
            bgpresult = dev.get_bgp_attr(ip)
            as_path = bgpresult['as_path']
            path_hops = bgpresult['path_hops']
            candidate_paths = bgpresult['candidate_paths']
            dst_as = bgpresult['dst_as']
            dst_ip = f'{ip}/64'
            cim_chain = bgpresult['cim_chain']
            tcim = bgpresult['tcim']

        else:
            #hop_cnt = 0
            as_path = ""
            path_hops = 0
            candidate_paths = 0
            dst_as = ""
            dst_ip = f'{ip}/64'
            cim_chain = ""
            tcim = 0
        
        one_result = [name, src_as, dst_as, dst_ip, latency_avg, candidate_paths, as_path, cim_chain, path_hops, tcim]  

        ### Append each testrun(destination ip) result to overall testresults for a single router
        testresults.append(one_result)
    
        #one_result = [name, src_as, dst_as, dst_ip, latency_avg, candidate_paths, as_path, cim_chain, path_hops, tcim]  
    header=['router_name', 'src_as', 'dst_as', 'dst_ip', 'latency_avg', 'candidate_paths', 'as_path', 'cim_chain', 'path_hops', 'tcim']
    df_result = pd.DataFrame(testresults, columns=header)
    df_result.to_csv(f'results/{datestamp}_{dev.name}_{subject}.csv', index=False)

    print(f"Saved file to 'results/{datestamp}_{dev.name}_{subject}.csv'")        


print("Running threaded:")
threaded_start = time.time()
with concurrent.futures.ThreadPoolExecutor() as executor:
    futures = []
    for i in ibgp_routers:
        futures.append(executor.submit(run, name=i, routelist=v6testlist))
    for future in concurrent.futures.as_completed(futures):
        print("Thread Completed!")
print("Threaded time:", time.time() - threaded_start)

    