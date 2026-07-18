# Repeated-Run Carbon Reduction Convergence Analysis

- Metric tracked: cumulative average carbon reduction (%) vs traditional BGP
- Per-run value: total TCIM of each policy run, compared against the total TCIM of the BGP baseline from the same run
- Supporting tradeoff view: cumulative average hop increase versus traditional BGP, plus a carbon-vs-hop tradeoff scatter
- Runs analyzed: 5
- Minimum runs before testing stability: 5
- Relative-change threshold: 1.00%
- Variability threshold (coefficient of variation): 5.00%
- Patience: 1
- Selected n for the final average: 5
- Recommended stable n: 5

## Policy Averages

| Policy | Runs Used | Avg Total TCIM | Avg Carbon Reduction (%) | Avg Path Hops | Avg Hop Change vs BGP |
| --- | ---: | ---: | ---: | ---: | ---: |
| Traditional BGP | 5 | 662690 | 0.0000 | 3.7018 | 0.0000 |
| Low-Carb BGP | 5 | 522734 | 21.1167 | 4.0270 | 0.3252 |
| PBCR | 5 | 525445 | 20.7048 | 3.8957 | 0.1939 |

## Stability Summary

| Policy | Stable n | Available Runs | Latest Avg Carbon Reduction (%) | Latest Relative Change | Latest CV |
| --- | ---: | ---: | ---: | ---: | ---: |
| Low-Carb BGP | 5 | 5 | 21.1167 | 0.04% | 2.20% |
| PBCR | 5 | 5 | 20.7048 | 0.73% | 4.42% |
