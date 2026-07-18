# PBCR Distinct-Route Example

Run `run_001` route `0:17::/64` from AS `12687` to AS `5408` on router `uran_uar2` is a strong PBCR example. BGP chose `9199 2614 6802 5408` (TCIM 827, hops 4), LCB chose `9112 680 1103 786 2200 137 5408` (TCIM 220, hops 7), and PBCR chose `9112 680 559 137 5408` (TCIM 265, hops 5). That means PBCR saves 562 TCIM units versus BGP while using 2 fewer hops than LCB.

## Top Candidate Metrics

- `all_paths_distinct`: True
- `pbcr_good_tradeoff`: True
- `pbcr_carbon_gain_vs_bgp`: 562
- `pbcr_hop_advantage_vs_lcb`: 2
- `pbcr_carbon_gap_vs_best_green`: 45

## Files

- Full candidate table: `pbcr_distinct_route_candidates.csv`