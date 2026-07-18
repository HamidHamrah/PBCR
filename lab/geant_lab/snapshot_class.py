import os.path
import subprocess
import json

class router():

    def __init__(self, name="", asn="", peerlist=[], testlist=[]):
        self.name = name
        self.testlist = testlist
        self.asn = asn


    def ping(self, target):
        ### run ping to destination ip
        try:
            cmd=[f" kathara exec {self.name} 'ping {target}2 -c 5' "]
            result = subprocess.run(cmd, shell=True, capture_output = True, text = True)
        except CalledProcessError as e:
            print("Execution failed:", e)
            
        cmd_output = result.stdout
        
        ### parse output to get average latency
        try: 
            latency_avg = float(cmd_output.splitlines()[-1:][0].split('/')[4])
        except IndexError as e:
            latency_avg = 0

        return latency_avg

    def traceroute(self, target):
        ### run traceroute to destination ip
        try:
            cmd=[f" kathara exec {self.name} 'traceroute {target}2' "]
            result = subprocess.run(cmd, shell=True, capture_output = True, text = True)
        except CalledProcessError as e:
            print("Execution failed:", e)
        cmd_output = result.stdout
        filtered_output = "\n".join([ll.rstrip() for ll in cmd_output.splitlines() if ll.strip()])

        ### format output of traceroute
        try: 
            hop_cnt = int(filtered_output.splitlines()[-1:][0].split(" ")[1]) -1
            if hop_cnt < 1:
                hop_cnt = 0
        except ValueError as e:
            hop_cnt = 0
        
        return hop_cnt
        

    def get_bgp_attr(self, target):
        device = self.name
        ebgp_device = device.replace('r2', 'r1', 1)

        try:
            cmd=[f" kathara exec {ebgp_device} -- \"vtysh -c 'show bgp ipv6 {target} json'\" "]
            result = subprocess.run(cmd, shell=True, capture_output = True, text = True)
        except CalledProcessError as e:
            print("Execution failed:", e)


        ### format output of bgp
        jdata = json.loads(result.stdout)
        bgpresult = {}
        for i in jdata['paths']:
            if "bestpath" in i:
                bgpresult['as_path'] = i['aspath']['string'].split(" ")
                bgpresult['path_hops'] = len(bgpresult['as_path'])
                bgpresult['dst_as'] = bgpresult['as_path'][-1]
                if  bgpresult['dst_as'] == "Local":
                    bgpresult['cim_chain']= ""
                    bgpresult['tcim'] = 0
                else:
                    bgpresult['cim_chain'] = i['community']['string'].split(" ")
                    tmpci= i['community']['list']
                    tcim = 0
                    for i in tmpci:
                        tcim += int(i.split(':')[-1])

                    bgpresult['tcim'] = tcim
        bgpresult['candidate_paths'] = len(jdata['paths'])
        return bgpresult

    
    def local_as(self):
        try:
            cmd=[f" kathara exec {self.name} -- \"vtysh -c 'show bgp ipv6 summary json'\" "]
            result = subprocess.run(cmd, shell=True, capture_output = True, text = True)

            ### format output of bgp show cmd
            jdata = json.loads(result.stdout)
            local_asn = jdata['ipv6Unicast']['as']
        except CalledProcessError as e:
            print("Execution failed:", e)
        
        self.asn = local_asn
        return local_asn
