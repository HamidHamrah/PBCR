import networkx as nx
import json
import requests
import time

G = nx.read_gml('geant_top2023.gml')

def get_ci(cc):
    #use electricity map api to get ci value for a country

    url = f'https://api-access.electricitymaps.com/free-tier/carbon-intensity/history?zone={cc}'

    payload = {}
    headers = {
    'auth-token': '5m6EI8P1i3dEMnz6OxEb'
    }

    try:
        response = requests.request("GET", url, headers=headers, data=payload)
        response.raise_for_status()
        ctmp = response.json()
        
        if ctmp['zone'] == cc:
            ci = ctmp['history'][0]['carbonIntensity']
            if ci is None:
                print('Carbon Intensity value is None')
                ci = 1000
        else:
            print('Country alpha code is not found in Electricity Map')
            ci = 1000
    except requests.exceptions.HTTPError as errh:
        print ("Http Error:",errh)
        ci = 'null'
    return ci

def main():

    ci_dict = {}
    for i in G.nodes.data():
        #loop through nodes in gml and fetch for ci value based on country
        #as input

        cc = i[0].split('_')[1]
        ci_value = get_ci(cc)
        time.sleep(2)
        ci_dict[i[1]['asn']] = ci_value
    print(ci_dict)

    #write dictionary ci_dict to a json file
    with open("ci_metric.json", "w") as outfile:
        json.dump(ci_dict, outfile)

if __name__ == "__main__":
    main()
