# PBCR h_max Sweep

- Goal: compare PBCR across different maximum extra-hop budgets (`h_max`).
- Carbon-gain rule: each extra hop must buy at least 7% more carbon reduction than the shortest-hop path.
- Baseline total TCIM: 660715
- Baseline average path hops: 3.7018
- Baseline average latency: 3.0160

## Best Carbon Reduction

- h_max: 3
- Carbon reduction vs BGP: 21.0475%
- Hop increase vs BGP: 4.9763% (0.1842 hops)
- Latency change vs BGP: 0.2291% (0.0069)

## Lowest Hop Penalty

- h_max: 3
- Carbon reduction vs BGP: 21.0475%
- Hop increase vs BGP: 4.9763% (0.1842 hops)
- Latency change vs BGP: 0.2291% (0.0069)

## Current Default (h_max = 3)

- Carbon reduction vs BGP: 21.0475%
- Hop increase vs BGP: 4.9763% (0.1842 hops)
- Latency change vs BGP: 0.2291% (0.0069)

## Sweep Summary

| h_max | Carbon Reduction vs BGP (%) | Hop Increase vs BGP (%) | Hop Increase vs BGP (hops) | Latency Change vs BGP (%) | Latency Change vs BGP | Total TCIM |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 21.0475 | 4.9763 | 0.1842 | 3.8163 | 0.1151 | 521651 |
| 3 | 21.0475 | 4.9763 | 0.1842 | 0.2291 | 0.0069 | 521651 |
| 4 | 21.0475 | 4.9763 | 0.1842 | 2.7889 | 0.0841 | 521651 |
| 5 | 21.0475 | 4.9763 | 0.1842 | 0.7251 | 0.0219 | 521651 |
| 6 | 21.0475 | 4.9763 | 0.1842 | 5.1386 | 0.1550 | 521651 |
