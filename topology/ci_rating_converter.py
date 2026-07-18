import json

def getCI():
    ### Get CI metric for conversion to rating based
    rating_dict = {}
    with open('ci_metric.json') as json_data:
        ci_dict = json.load(json_data)
        json_data.close()
    for k, v in ci_dict.items():
        if v in range(0, 51):
            rating_dict[k] = 50
        elif v in range(51, 101):
            rating_dict[k] = 100 
        elif v in range(101, 201):
            rating_dict[k] = 200  
        elif v in range(201, 301):
            rating_dict[k] = 300
        elif v in range(301, 401):
            rating_dict[k] = 400
        elif v > 400:
            rating_dict[k] = 500
    return rating_dict


ci_ratings = getCI()

with open("ci_ratings", "w") as fp:
    json.dump(ci_ratings , fp)

print('Converted Carbon Intensity Metric to Carbon Intensity Ratings!')