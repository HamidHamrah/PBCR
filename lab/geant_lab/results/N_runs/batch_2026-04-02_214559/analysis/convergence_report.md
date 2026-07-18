# Repeated-Run Carbon Reduction Convergence Analysis

- Metric tracked: cumulative average carbon reduction (%) vs traditional BGP
- Per-run value: total TCIM of each policy run, compared against the total TCIM of the BGP baseline from the same run
- Supporting tradeoff view: cumulative average hop increase versus traditional BGP, plus a carbon-vs-hop tradeoff scatter
- Additional run-level latency view: average latency paired with average path length for each run and each policy
- Runs analyzed: 30
- Minimum runs before testing stability: 5
- Relative-change threshold: 1.00%
- Variability threshold (coefficient of variation): 5.00%
- Patience: 1
- Selected n for the final average: 25
- Recommended stable n: 25

## Policy Averages

| Policy | Runs Used | Avg Total TCIM | Avg Carbon Reduction (%) | Avg Path Hops | Avg Hop Change vs BGP | Avg Latency | Avg Latency Change vs BGP |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Traditional BGP | 25 | 661439 | 0.0000 | 3.7018 | 0.0000 | 3.0644 | 0.0000 |
| Low-Carb BGP | 25 | 522424 | 21.0094 | 4.0236 | 0.3219 | 3.2092 | 0.1448 |
| PBCR | 25 | 524980 | 20.6193 | 3.8961 | 0.1944 | 3.1413 | 0.0769 |

## Stability Summary

| Policy | Stable n | Available Runs | Latest Avg Carbon Reduction (%) | Latest Relative Change | Latest CV |
| --- | ---: | ---: | ---: | ---: | ---: |
| Low-Carb BGP | 5 | 30 | 21.0180 | 0.04% | 2.99% |
| PBCR | 5 | 30 | 20.6653 | 0.19% | 4.57% |
