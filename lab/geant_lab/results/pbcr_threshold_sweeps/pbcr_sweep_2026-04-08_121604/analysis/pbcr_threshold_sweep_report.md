# PBCR Threshold Sweep

- Goal: compare PBCR carbon-gain thresholds for one extra hop and two extra hops.
- Baseline total TCIM: 660790
- Baseline average path hops: 3.7018
- Baseline average latency: 3.0982

## Best Carbon Reduction

- Thresholds: 7% / 15%
- Carbon reduction vs BGP: 21.0565%
- Hop increase vs BGP: 0.1842
- Latency increase vs BGP: 0.0341

## Lowest Hop Penalty

- Thresholds: 10% / 25%
- Carbon reduction vs BGP: 20.3944%
- Hop increase vs BGP: 0.1377
- Latency increase vs BGP: -0.0202

## Current Default (5% / 15%)

- Carbon reduction vs BGP: 20.5221%
- Hop increase vs BGP: 0.1943
- Latency increase vs BGP: 0.1846

## Sweep Summary

| Thresholds | Carbon Reduction vs BGP (%) | Hop Increase vs BGP | Latency Increase vs BGP | Total TCIM |
| --- | ---: | ---: | ---: | ---: |
| 1% / 5% | 20.5805 | 0.1997 | 0.0412 | 524796 |
| 1% / 10% | 20.5720 | 0.1984 | 0.1166 | 524852 |
| 1% / 15% | 20.5720 | 0.1984 | 0.1833 | 524852 |
| 1% / 20% | 20.5448 | 0.1970 | 0.1265 | 525032 |
| 1% / 25% | 20.4257 | 0.1916 | 0.1835 | 525819 |
| 3% / 5% | 20.5805 | 0.1997 | 0.1600 | 524796 |
| 3% / 10% | 20.5720 | 0.1984 | -0.0303 | 524852 |
| 3% / 15% | 20.5720 | 0.1984 | 0.1256 | 524852 |
| 3% / 20% | 20.5448 | 0.1970 | 0.1345 | 525032 |
| 3% / 25% | 20.4257 | 0.1916 | 0.0445 | 525819 |
| 5% / 5% | 20.5306 | 0.1957 | 0.1042 | 525126 |
| 5% / 10% | 20.5221 | 0.1943 | 0.1260 | 525182 |
| 5% / 15% | 20.5221 | 0.1943 | 0.1846 | 525182 |
| 5% / 20% | 20.4949 | 0.1930 | 0.1077 | 525362 |
| 5% / 25% | 20.3758 | 0.1876 | 0.1143 | 526149 |
| 7% / 10% | 21.0565 | 0.1842 | 0.0932 | 521651 |
| 7% / 15% | 21.0565 | 0.1842 | 0.0341 | 521651 |
| 7% / 20% | 21.0292 | 0.1829 | 0.0420 | 521831 |
| 7% / 25% | 20.9101 | 0.1775 | 0.0958 | 522618 |
| 10% / 10% | 20.5407 | 0.1444 | 0.0133 | 525059 |
| 10% / 15% | 20.5407 | 0.1444 | 0.0013 | 525059 |
| 10% / 20% | 20.5135 | 0.1430 | 0.0013 | 525239 |
| 10% / 25% | 20.3944 | 0.1377 | -0.0202 | 526026 |
