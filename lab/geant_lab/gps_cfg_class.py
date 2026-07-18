import os.path
import subprocess
import json


class router():

    def __init__(self, name="", asn="", peerlist=[], testlist=[]):
        self.name = name
        self.testlist = testlist
        self.peerlist = peerlist
        self.asn = asn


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


    def get_peerlist(self):
        try:
            cmd=[f" kathara exec {self.name} -- \"vtysh -c 'show bgp ipv6 summary established remote-as external json'\" "]
            result = subprocess.run(cmd, shell=True, capture_output = True, text = True)

            ### format output of bgp show cmd
            jdata = json.loads(result.stdout)
            peerlist = list(jdata['ipv6Unicast']['peers'].keys())

        except CalledProcessError as e:
            print("Execution failed:", e)

        self.peerlist = peerlist

    def peer_routes(self):
        route_tci = {}
        
        for peer in self.peerlist:
            try:
                cmd=[f" kathara exec {self.name} -- \"vtysh -c 'show bgp ipv6 neighbor {peer} received-routes detail json'\" "]
                result = subprocess.run(cmd, shell=True, capture_output = True, text = True)

                ### format output of bgp
                jdata = json.loads(result.stdout)
                receivedRouteslist = jdata['receivedRoutes'].keys()
                route_tci[peer] = {}

                for route in receivedRouteslist:
                    paths = jdata['receivedRoutes'][route]['paths']

                    for path in paths:

                        if path['peer']['peerId'] == peer:             
                            ci_comm= path['community']['list']
                            tci = 0
                            for i in ci_comm:
                                tci += int(i.split(':')[-1])
                            local_pref = 10000 - tci
                            ### using this method to inverse the tci value, thus the higher tci value the lower local pref, thus less preferred
                            
                            route_tci[peer][route] = str(local_pref)
                            
            except CalledProcessError as e:
                print("Execution failed:", e)

        return route_tci


    def cfg_prefix_list(self):
        ### Create prefix list from the v6testlist

        for prefix in self.testlist:
            try:
                cmd=[f" kathara exec {self.name} -- \"vtysh -c 'configure terminal' -c 'ipv6 prefix-list prefix_{prefix}/64 seq 10 permit {prefix}/64'\" "]
                subprocess.run(cmd, shell=True, capture_output = True, text = True)
                
            except CalledProcessError as e:
                print("Execution failed:", e)
            
        print(f'Configured prefix list on {self.name}')


    def cfg_route_map(self, all_peer_routes):
        ### configure route map with incoming routes assigned local_preference representing tci
        
        for peer in self.peerlist:
            seq = 1
            for prefix, lp in all_peer_routes[peer].items():
                
                try:
                    cmd=[f" kathara exec {self.name} -- \"vtysh -c 'configure terminal' -c 'route-map RM_{peer}_TCI_IN permit {seq}' -c 'match ipv6 address prefix-list prefix_{prefix}' -c 'set local-preference {lp}'\" "]
                    subprocess.run(cmd, shell=True, capture_output = True, text = True)
                    
                    seq += 1
                except CalledProcessError as e:
                    print("Execution failed:", e)

            ### add last permit statement to route-map
            try:
                    cmd=[f" kathara exec {self.name} -- \"vtysh -c 'configure terminal' -c 'route-map RM_{peer}_TCI_IN permit 1000' -c 'exit'\" "]
                    subprocess.run(cmd, shell=True, capture_output = True, text = True)
                    
            except CalledProcessError as e:
                print("Execution failed:", e)

            print(f'Configured route-map RM_{peer}_TCI_IN on {self.name}')
    #### do not have a route map permit any for any any and there losing routes. Look into this please
    ####

    
    def cfg_bgp_gps(self):
        ### apply inbound route-map for green policy to take effect
        
        for peer in self.peerlist:
            try:
                cmd=[f" kathara exec {self.name} -- \"vtysh -c 'configure terminal' -c 'router bgp {self.asn}' -c 'address-family ipv6 unicast' -c 'neighbor {peer} route-map RM_{peer}_TCI_IN in' -c 'end' - 'clear bgp ipv6 {peer} soft'\" "]
                subprocess.run(cmd, shell=True, capture_output = True, text = True)
                print(f'Applied inbound route-map RM_{peer}_TCI_IN to BGP neighbor {peer}')
            except CalledProcessError as e:
                print("Execution failed:", e)


