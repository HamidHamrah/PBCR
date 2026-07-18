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
- Selected n for the final average: 5
- Recommended stable n: 5

## Policy Averages

| Policy | Runs Used | Avg Total TCIM | Avg Carbon Reduction (%) | Avg Path Hops | Avg Hop Change vs BGP | Avg Latency | Avg Latency Change vs BGP |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Traditional BGP | 5 | 663044 | 0.0000 | 3.7018 | 0.0000 | 3.1105 | 0.0000 |
| Low-Carb BGP | 5 | 522175 | 21.2457 | 4.0136 | 0.3119 | 3.2921 | 0.1816 |
| PBCR | 5 | 522857 | 21.1428 | 3.8834 | 0.1816 | 3.1710 | 0.0606 |

## Stability Summary

| Policy | Stable n | Available Runs | Latest Avg Carbon Reduction (%) | Latest Relative Change | Latest CV |
| --- | ---: | ---: | ---: | ---: | ---: |
| Low-Carb BGP | 5 | 30 | 21.2080 | 0.10% | 1.88% |
| PBCR | 5 | 30 | 21.1172 | 0.14% | 2.11% |