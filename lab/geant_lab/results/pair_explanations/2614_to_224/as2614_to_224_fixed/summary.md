# Pair Explanation: AS2614 to AS224

Destination prefix: `0:35::/64`

## BGP

- Source router: `roedunet_ror2`
- Decision router: `roedunet_ror1`
- Destination host tested: `0:35::2`
- Chosen AS path: `2614 -> 9199 -> 12687 -> 9112 -> 680 -> 1835 -> 224`
- Latency: `4.27`
- Path hops: `6`
- TCIM: `2272`

### Step-by-step decisions

- AS2614 on `roedunet_ror1`
  Chosen suffix: `2614 -> 9199 -> 12687 -> 9112 -> 680 -> 1835 -> 224`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=AS Path)
  Winning candidate: peer `0:0:d:f::1`, tcim `2272`, hops `6`
- AS9199 on `renam_mdr1`
  Chosen suffix: `9199 -> 12687 -> 9112 -> 680 -> 1835 -> 224`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=First path received)
  Winning candidate: peer `0:0:c:d::1`, tcim `1871`, hops `5`
- AS12687 on `uran_uar1`
  Chosen suffix: `12687 -> 9112 -> 680 -> 1835 -> 224`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=First path received)
  Winning candidate: peer `0:0:5:c::1`, tcim `871`, hops `4`
- AS9112 on `pozman_plr1`
  Chosen suffix: `9112 -> 680 -> 1835 -> 224`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=AS Path)
  Winning candidate: peer `0:0:5:6::2`, tcim `320`, hops `3`
- AS680 on `dfn_der1`
  Chosen suffix: `680 -> 1835 -> 224`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=First path received)
  Winning candidate: peer `0:0:4:6::1`, tcim `126`, hops `2`
- AS1835 on `fsknet_dkr1`
  Chosen suffix: `1835 -> 224`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=AS Path)
  Winning candidate: peer `0:0:4:23::2`, tcim `37`, hops `1`

## LCB

- Source router: `roedunet_ror2`
- Decision router: `roedunet_ror1`
- Destination host tested: `0:35::2`
- Chosen AS path: `2614 -> 9199 -> 12687 -> 9112 -> 680 -> 1835 -> 224`
- Latency: `4.718`
- Path hops: `6`
- TCIM: `2272`

### Step-by-step decisions

- AS2614 on `roedunet_ror1`
  Chosen suffix: `2614 -> 9199 -> 12687 -> 9112 -> 680 -> 1835 -> 224`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:e:f::1`, tcim `1858`, hops `7`
- AS9199 on `renam_mdr1`
  Chosen suffix: `9199 -> 12687 -> 9112 -> 680 -> 1835 -> 224`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:c:d::1`, tcim `1871`, hops `5`
- AS12687 on `uran_uar1`
  Chosen suffix: `12687 -> 9112 -> 680 -> 1835 -> 224`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:5:c::1`, tcim `871`, hops `4`
- AS9112 on `pozman_plr1`
  Chosen suffix: `9112 -> 680 -> 1835 -> 224`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:5:6::2`, tcim `320`, hops `3`
- AS680 on `dfn_der1`
  Chosen suffix: `680 -> 1835 -> 224`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:4:6::1`, tcim `126`, hops `2`
- AS1835 on `fsknet_dkr1`
  Chosen suffix: `1835 -> 224`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:4:23::2`, tcim `37`, hops `1`

## PBCR

- Source router: `roedunet_ror2`
- Decision router: `roedunet_ror1`
- Destination host tested: `0:35::2`
- Chosen AS path: `2614 -> 9199 -> 12687 -> 9112 -> 680 -> 1835 -> 224`
- Latency: `4.881`
- Path hops: `6`
- TCIM: `2272`

### Step-by-step decisions

- AS2614 on `roedunet_ror1`
  Chosen suffix: `2614 -> 9199 -> 12687 -> 9112 -> 680 -> 1835 -> 224`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:e:f::1`, tcim `1858`, hops `7`
- AS9199 on `renam_mdr1`
  Chosen suffix: `9199 -> 12687 -> 9112 -> 680 -> 1835 -> 224`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:c:d::1`, tcim `1871`, hops `5`
- AS12687 on `uran_uar1`
  Chosen suffix: `12687 -> 9112 -> 680 -> 1835 -> 224`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:5:c::1`, tcim `871`, hops `4`
- AS9112 on `pozman_plr1`
  Chosen suffix: `9112 -> 680 -> 1835 -> 224`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:5:6::2`, tcim `320`, hops `3`
- AS680 on `dfn_der1`
  Chosen suffix: `680 -> 1835 -> 224`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:4:6::1`, tcim `126`, hops `2`
- AS1835 on `fsknet_dkr1`
  Chosen suffix: `1835 -> 224`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:4:23::2`, tcim `37`, hops `1`
