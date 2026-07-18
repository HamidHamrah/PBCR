# Pair Explanation: AS6802 to AS12046

Destination prefix: `0:20::/64`

## BGP

- Source router: `unicom_bgr2`
- Decision router: `unicom_bgr1`
- Destination host tested: `0:20::2`
- Chosen AS path: `6802 -> 57961 -> 137 -> 12046`
- Latency: `3.086`
- Path hops: `3`
- TCIM: `2183`

### Step-by-step decisions

- AS6802 on `unicom_bgr1`
  Chosen suffix: `6802 -> 57961 -> 137 -> 12046`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=Older Path)
  Winning candidate: peer `0:0:2:e::1`, tcim `2183`, hops `3`
- AS57961 on `rash_alr1`
  Chosen suffix: `57961 -> 137 -> 12046`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=AS Path)
  Winning candidate: peer `0:0:2:b::2`, tcim `1183`, hops `2`
- AS137 on `garr_itr1`
  Chosen suffix: `137 -> 12046`
  Reason: FRR chose this path using its normal BGP best-path process (selectionReason=AS Path)
  Winning candidate: peer `0:0:b:14::2`, tcim `1000`, hops `1`

## LCB

- Source router: `unicom_bgr2`
- Decision router: `unicom_bgr1`
- Destination host tested: `0:20::2`
- Chosen AS path: `6802 -> 57961 -> 137 -> 12046`
- Latency: `3.474`
- Path hops: `3`
- TCIM: `2183`

### Step-by-step decisions

- AS6802 on `unicom_bgr1`
  Chosen suffix: `6802 -> 57961 -> 137 -> 12046`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:e:11::2`, tcim `1281`, hops `3`
- AS57961 on `rash_alr1`
  Chosen suffix: `57961 -> 137 -> 12046`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:2:b::2`, tcim `1183`, hops `2`
- AS137 on `garr_itr1`
  Chosen suffix: `137 -> 12046`
  Reason: LCB sets local-preference = 10000 - tcim, so the lowest total carbon path wins.
  Winning candidate: peer `0:0:b:14::2`, tcim `1000`, hops `1`

## PBCR

- Source router: `unicom_bgr2`
- Decision router: `unicom_bgr1`
- Destination host tested: `0:20::2`
- Chosen AS path: `6802 -> 57961 -> 137 -> 12046`
- Latency: `2.864`
- Path hops: `3`
- TCIM: `2183`

### Step-by-step decisions

- AS6802 on `unicom_bgr1`
  Chosen suffix: `6802 -> 57961 -> 137 -> 12046`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:e:11::2`, tcim `1281`, hops `3`
- AS57961 on `rash_alr1`
  Chosen suffix: `57961 -> 137 -> 12046`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:2:b::2`, tcim `1183`, hops `2`
- AS137 on `garr_itr1`
  Chosen suffix: `137 -> 12046`
  Reason: PBCR filters dominated routes, enforces a hop budget and carbon-gain threshold, then picks the route with the lowest regret score.
  Winning candidate: peer `0:0:b:14::2`, tcim `1000`, hops `1`
