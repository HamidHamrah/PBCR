# Repeated-Run Carbon Reduction Convergence Analysis

- Metric tracked: cumulative average carbon reduction (%) vs traditional BGP
- Per-run value: total TCIM of each policy run, compared against the total TCIM of the BGP baseline from the same run
- Supporting tradeoff view: cumulative average hop increase versus traditional BGP, plus a carbon-vs-hop tradeoff scatter
- Additional run-level latency view: average latency paired with average path length for each run and each policy
- Runs analyzed: 30
- Minimum runs before testing stability: 30
- Relative-change threshold: 1.00%
- Variability threshold (coefficient of variation): 5.00%
- Patience: 1
- Selected n for the final average: 30
- Recommended stable n: 30

## Policy Averages

| Policy | Runs Used | Avg Total TCIM | Avg Carbon Reduction (%) | Avg Path Hops | Avg Hop Change vs BGP | Avg Latency | Avg Latency Change vs BGP |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Traditional BGP | 30 | 659679 | 0.0000 | 3.7018 | 0.0000 | 3.0519 | 0.0000 |
| Low-Carb BGP | 30 | 520979 | 21.0226 | 4.0118 | 0.3100 | 3.2183 | 0.1665 |
| PBCR | 30 | 521274 | 20.9776 | 3.8856 | 0.1839 | 3.1758 | 0.1239 |

## Stability Summary

| Policy | Stable n | Available Runs | Latest Avg Carbon Reduction (%) | Latest Relative Change | Latest CV |
| --- | ---: | ---: | ---: | ---: | ---: |
| Low-Carb BGP | 30 | 30 | 21.0226 | 0.07% | 2.03% |
| PBCR | 30 | 30 | 20.9776 | 0.07% | 2.14% |
