# The Reservoir Crossing

| Field | Value |
| --- | --- |
| **Category** | Miscellaneous |
| **Points** | 100 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/The_Reservoir_Crossing.txt`](challenge/The_Reservoir_Crossing.txt) (`79.4 KiB`) |
| **Solvers** | [`solve/solve_reservoir.py`](solve/solve_reservoir.py) |
| **Flag** | `BYPASS_CTF{c4rry_7h3_w319h7_70937h3r}` |

---

## Challenge Description

> A small group of survivors attempted to cross a flooded reservoir with a limited supply of food and fuel. Their route register contains several plans, measurements and conflicting schedules. Determine which plans could actually have worked, and the register may reveal why the group never reached its destination.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

The flag is:

`BYPASS_CTF{c4rry_7h3_w319h7_70937h3r}`

### Solution Summary

[`challenge/The_Reservoir_Crossing.txt`](challenge/The_Reservoir_Crossing.txt) starts with a 3-task combinatorial `register` whose SHA-256 token unlocks a 21-page HMAC-SHA256 CTR + zlib chained field notebook:

1. **Stage 0 (`register`):**
   - **Fuel route** (constrained shortest path with 1 optional portal jump): `[17, 5, 0]`
   - **Dispatch jobs** (EDF maximum-profit deadline scheduling over 12 jobs): `[250, 30, 3821]`
   - **Relief assignment** (quota-constrained minimum-cost matching over 8 missions): `[72, [3, 0, 4, 6, 7, 2, 5, 1]]`
   - Native token: `118b96c7e5f9b1decd189f4e6955a19baffb89e48e04ab35275c3614cf02c3ab`
2. **Sealed Field Notes (Pages 1–20, all verified by SHA-256):**
   - **Page 1 (`network.json`):** 49-node DAG multi-resource constrained route (checkpoints, periodic departure windows, color-change fees, voucher) solved via Pareto-frontier DP (`N00>N05>N10>N15>N21>N25>N31>N32>N33>N37>N43>N48|E188|184|42`).
   - **Page 2 (`sensor.json`):** Fixed-point mechanics backward integration + shifted/corrupted sensor parameter recovery.
   - **Page 3 (`damaged-clues.json`):** 24×24 damaged nonogram with quadrant/diagonal totals solved via bitmask constraint propagation + MRV backtracking (25 search nodes).
   - **Page 4 (`schedule.json`):** 7-crew, 14-job ordered-pair scheduling with shared-rig non-overlap solved via binary MILP + lexicographic tie-breaking (`total_cost = 10572`).
   - **Page 5 (`cages.json`):** 8×8 Killer Latin Square solved via binary MILP.
   - **Page 6 (`echo-ranges.json`):** Noisy ultrametric hierarchy reconstruction via mode filtering + single-linkage Union-Find.
   - **Page 7 (`reservoir.json`):** Exact integer min-cost flow (`demand = 21`, `total_cost = 164427914`).
   - **Page 8 (`inventory.json`):** Exact 5-class `(mass, flux)` subset sum via balanced Meet-in-the-Middle.
   - **Page 9 (`left/right-register.json`):** Signed axis-permutation + offset recovery under calibration faults and 4-of-5 channel matching.
   - **Page 10 (`placement.json`):** 11-site Quadratic Assignment Problem solved via MRV branch-and-bound (`cost = 8021`).
   - **Page 11 (`cargo.json`):** 15-item incompatible bin packing solved via exact bitmask DP with lexicographic container reconstruction (`7` bins).
   - **Page 12 (`partition.json`):** 22-vertex quota-constrained min-bisection solved via MILP + greedy lexicographic fixing (`cut = 1797`).
   - **Page 13 (`polygon.json`):** 56-gon minimum-weight triangulation via $O(N^3)$ interval DP (`cost = 45051`).
   - **Page 14 (`parse.json`):** Weighted binary CYK parsing (`cost = 111`).
   - **Page 15 (`budgets.json`):** 3D 0-1 knapsack via MILP + lexicographic tie-breaking (`benefit = 1500`).
   - **Page 16 (`observations.json`):** Mixed-radix export permutation recovery (`3131670507290`).
   - **Page 17 (`calibration.json`, `program.json`):** 20-register reversible VM with scrambled export bus.
   - **Page 18 (`impulse-calibration.json`, `shuffled-ring.json`):** 9-tap FIR deconvolution over circularly shifted capture.
   - **Page 19 (`tracks.json`):** Constant-acceleration anchored 2D trajectory recovery from cluttered detections.
   - **Page 20 (`job-shop.json`):** 5-job, 3-machine job-shop scheduling solved via lex-ordered branch-and-bound (`32|0,0,0,1,2,2,3,2,4,3,1,4,3,1,4`).
3. **Page 21:** Decrypted directly to `BYPASS_CTF{c4rry_7h3_w319h7_70937h3r}`.

---

## Reproduction

```bash
python3 solve/solve_reservoir.py
```
