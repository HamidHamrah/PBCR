# Pair Explanation: AS2614 to AS5538

Destination prefix: `0:39::/64`

## BGP

- Source router: `roedunet_ror2`
- Decision router: `roedunet_ror1`
- Destination host tested: `0:39::2`
- Chosen AS path: `2614 -> 9199 -> 12687 -> 9112 -> 2847 -> 5538`
- Latency: `3.893`
- Path hops: `5`
- TCIM: `2206`

### Step-by-step decisions

- AS2614 on `roedunet_ror1`
  Chosen suffix: `2614 -> 9199 -> 12687 -> 9112 -> 2847 -> 5538`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=First path received)
  Winning candidate: peer `0:0:d:f::1`, tcim `2206`, hops `5`
- AS9199 on `renam_mdr1`
  Chosen suffix: `9199 -> 12687 -> 9112 -> 2847 -> 5538`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=First path received)
  Winning candidate: peer `0:0:c:d::1`, tcim `1805`, hops `4`
- AS12687 on `uran_uar1`
  Chosen suffix: `12687 -> 9112 -> 2847 -> 5538`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=First path received)
  Winning candidate: peer `0:0:5:c::1`, tcim `805`, hops `3`
- AS9112 on `pozman_plr1`
  Chosen suffix: `9112 -> 2847 -> 5538`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=First path received)
  Winning candidate: peer `0:0:5:1f::2`, tcim `254`, hops `2`
- AS2847 on `litnet_ltr1`
  Chosen suffix: `2847 -> 5538`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=First path received)
  Winning candidate: peer `0:0:1f:27::2`, tcim `139`, hops `1`

## LCB

- Source router: `roedunet_ror2`
- Decision router: `roedunet_ror1`
- Destination host tested: `0:39::2`
- Chosen AS path: `2614 -> 9199 -> 12687 -> 9112 -> 2847 -> 5538`
- Latency: `4.173`
- Path hops: `5`
- TCIM: `2206`

### Step-by-step decisions

- AS2614 on `roedunet_ror1`
  Chosen suffix: `2614 -> 9199 -> 12687 -> 9112 -> 2847 -> 5538`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:d:f::1`, tcim `2206`, hops `5`
- AS9199 on `renam_mdr1`
  Chosen suffix: `9199 -> 12687 -> 9112 -> 2847 -> 5538`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:c:d::1`, tcim `1805`, hops `4`
- AS12687 on `uran_uar1`
  Chosen suffix: `12687 -> 9112 -> 2847 -> 5538`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:5:c::1`, tcim `805`, hops `3`
- AS9112 on `pozman_plr1`
  Chosen suffix: `9112 -> 2847 -> 5538`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:5:1f::2`, tcim `254`, hops `2`
- AS2847 on `litnet_ltr1`
  Chosen suffix: `2847 -> 5538`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:1f:27::2`, tcim `139`, hops `1`

## PBCR

- Source router: `roedunet_ror2`
- Decision router: `roedunet_ror1`
- Destination host tested: `0:39::2`
- Chosen AS path: `2614 -> 9199 -> 12687 -> 9112 -> 2847 -> 5538`
- Latency: `4.212`
- Path hops: `5`
- TCIM: `2206`

### Step-by-step decisions

- AS2614 on `roedunet_ror1`
  Chosen suffix: `2614 -> 9199 -> 12687 -> 9112 -> 2847 -> 5538`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:d:f::1`, tcim `2206`, hops `5`
- AS9199 on `renam_mdr1`
  Chosen suffix: `9199 -> 12687 -> 9112 -> 2847 -> 5538`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:c:d::1`, tcim `1805`, hops `4`
- AS12687 on `uran_uar1`
  Chosen suffix: `12687 -> 9112 -> 2847 -> 5538`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:5:c::1`, tcim `805`, hops `3`
- AS9112 on `pozman_plr1`
  Chosen suffix: `9112 -> 2847 -> 5538`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:5:1f::2`, tcim `254`, hops `2`
- AS2847 on `litnet_ltr1`
  Chosen suffix: `2847 -> 5538`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:1f:27::2`, tcim `139`, hops `1`
