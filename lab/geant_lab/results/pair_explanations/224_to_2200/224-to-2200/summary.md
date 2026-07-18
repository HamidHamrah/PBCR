# Pair Explanation: AS224 to AS2200

Destination prefix: `0:9::/64`

## BGP

- Source router: `uninett_nor2`
- Decision router: `uninett_nor1`
- Destination host tested: `0:9::2`
- Chosen AS path: `224 -> 1835 -> 680 -> 559 -> 2200`
- Latency: `3.244`
- Path hops: `4`
- TCIM: `230`

### Step-by-step decisions

- AS224 on `uninett_nor1`
  Chosen suffix: `224 -> 1835 -> 680 -> 559 -> 2200`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=First path received)
  Winning candidate: peer `0:0:4:23::1`, tcim `230`, hops `4`
- AS1835 on `fsknet_dkr1`
  Chosen suffix: `1835 -> 680 -> 559 -> 2200`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=First path received)
  Winning candidate: peer `0:0:4:6::2`, tcim `130`, hops `3`
- AS680 on `dfn_der1`
  Chosen suffix: `680 -> 559 -> 2200`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=AS Path)
  Winning candidate: peer `0:0:6:a::2`, tcim `110`, hops `2`
- AS559 on `switch_chr1`
  Chosen suffix: `559 -> 2200`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=AS Path)
  Winning candidate: peer `0:0:9:a::1`, tcim `10`, hops `1`

## LCB

- Source router: `uninett_nor2`
- Decision router: `uninett_nor1`
- Destination host tested: `0:9::2`
- Chosen AS path: `224 -> 1835 -> 680 -> 559 -> 2200`
- Latency: `3.403`
- Path hops: `4`
- TCIM: `230`

### Step-by-step decisions

- AS224 on `uninett_nor1`
  Chosen suffix: `224 -> 1835 -> 680 -> 559 -> 2200`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:4:23::1`, tcim `230`, hops `4`
- AS1835 on `fsknet_dkr1`
  Chosen suffix: `1835 -> 680 -> 559 -> 2200`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:4:6::2`, tcim `130`, hops `3`
- AS680 on `dfn_der1`
  Chosen suffix: `680 -> 559 -> 2200`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:1:6::1`, tcim `95`, hops `3`
- AS559 on `switch_chr1`
  Chosen suffix: `559 -> 2200`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:9:a::1`, tcim `10`, hops `1`

## PBCR

- Source router: `uninett_nor2`
- Decision router: `uninett_nor1`
- Destination host tested: `0:9::2`
- Chosen AS path: `224 -> 1835 -> 680 -> 559 -> 2200`
- Latency: `3.31`
- Path hops: `4`
- TCIM: `230`

### Step-by-step decisions

- AS224 on `uninett_nor1`
  Chosen suffix: `224 -> 1835 -> 680 -> 559 -> 2200`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:4:23::1`, tcim `230`, hops `4`
- AS1835 on `fsknet_dkr1`
  Chosen suffix: `1835 -> 680 -> 559 -> 2200`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:4:6::2`, tcim `130`, hops `3`
- AS680 on `dfn_der1`
  Chosen suffix: `680 -> 559 -> 2200`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:1:6::1`, tcim `95`, hops `3`
- AS559 on `switch_chr1`
  Chosen suffix: `559 -> 2200`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:9:a::1`, tcim `10`, hops `1`
