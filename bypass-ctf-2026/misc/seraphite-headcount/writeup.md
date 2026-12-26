# Seraphite Headcount

| Field | Value |
| --- | --- |
| **Category** | Miscellaneous |
| **Points** | 100 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Seraphite_Headcount.csv`](challenge/Seraphite_Headcount.csv) (`76,067` B structured CSV archive) |
| **Solvers** | [`solve/sh_helper.py`](solve/sh_helper.py), `solve/solve_01.py`–`solve_20.py` |
| **Flag** | `BYPASS_CTF{n0_0n3_15_ju57_4_num83r}` |

---

## Challenge Description

> A fragmented Seraphite settlement register lists its residents in unusual arrangements. The missing names and positions were recorded indirectly through witness observations and comparisons between groups. Each surviving entry captures only part of the truth, but the full record might still be recovered from the combined evidence.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`csv`, `json`, `hashlib`, `hmac`, `zlib`, `base64`, `fractions`, `heapq`, `itertools`, `random`)**: Used in [`solve/sh_helper.py`](solve/sh_helper.py) and `solve/solve_01.py`–`solve_20.py` to parse the chunked CSV notebook, decrypt all 21 chained notes via HMAC-SHA256 CTR, and implement exact combinatorial algorithms (Held–Karp bitmask DP, meet-in-the-middle, bitmask nonogram line propagation, exact cover, ultrametric clustering).
- **NumPy & SciPy (`scipy.optimize.milp`, `scipy.optimize.linprog`)**: Used where exact integer/linear optimization guarantees optimality over NP-hard combinatorial puzzles — specifically 8×8 Killer Latin Squares, 21-vertex minimum-cost 4-coloring, 22-vertex balanced graph min-cut, minimum-cost network flow, and outlier-robust $L_1$ regression for noisy graph projections and road registers.

---

## Stage 1 — Three Census Logic Puzzles & Native Token Recovery

Parsing the `census` rows of [`challenge/Seraphite_Headcount.csv`](challenge/Seraphite_Headcount.csv) presents three constraint-satisfaction puzzles whose combined canonical solution hashes directly to the native token for Note 1:

1. **5×5 Latin Square (`census,0`):** Digits `1..5` appear once per row and column, constrained by 40 adjacent pair sums `[r, c, r2, c2, s]`. Anchoring cell `(0, 0) ∈ {1..5}` deterministically propagates every remaining cell via BFS over the sum graph; only one anchor satisfies the Latin row/column uniqueness constraints.
2. **8-Resident Procession Line (`census,1`):** Reconstructed uniquely from relative positional offsets `[u, v, dist]` to yield the exact ordering:
   ```text
   [5, 1, 2, 3, 4, 0, 6, 7]
   ```
3. **13-Witness Boolean Group Counts (`census,2`):** Solved uniquely over binary indicators (`2^13 = 8192` states checked directly against all subset counts) to yield:
   ```text
   [1, 0, 1, 0, 1, 1, 0, 1, 0, 1, 0, 1, 0]
   ```

Hashing the canonical combined JSON of all three solutions yields the exact 64-hex native token unlocking Note 1:
```text
09515f1c3c5aa28218aafb219a984771dfd48db47aefb7c889b13182fbaa50fe
```

---

## Stage 2 — 21-Note Chained Field Notes

Each note $n \in [1, 21]$ is reassembled from chunked `body` CSV rows and decrypted via HMAC-SHA256 CTR (`SHA256(prev_answer_utf8 || salt)`, counter `struct.pack(">HI", n, ctr)`) + `zlib`, with SHA-256 verification ([`solve/sh_helper.py`](solve/sh_helper.py)).

| Note | Solver | Puzzle Family & Why Chosen Technique Works |
| :---: | --- | --- |
| 01 | `solve_01.py` | **Cold Constellation: Twin Plates** — Matches 5 unlabeled fiducial stars (`S0031, S0172, S0545, S0566, S0679`) across two astronomical plates under an unknown reflected 2D similarity transform (`scale ≈ 1.7301`) using invariant pairwise distance ratios, recovering all 42 star IDs. |
| 02 | `solve_02.py` | **Ivory Mosaic: Missing Runs** — Damaged 24×24 nonogram with erased run lengths plus quadrant and diagonal cell-count constraints. Solved via exact per-line bitmask DP + iterative constraint propagation (`solve_02.py`). |
| 03 | `solve_03.py` | **Cipher Cages** — Unique 8×8 Killer Latin Square solved directly via binary MILP (`scipy.optimize.milp`) encoding row/col/cage-sum and cage-uniqueness constraints cleanly in <1s. |
| 04 | `solve_04.py` | **Polyform Foundry** — Anchored polyomino exact cover on a 9×9 holed board solved via MRV (minimum remaining values) exact-cover backtracking. |
| 05 | `solve_05.py` | **Relative Datum** — Aligns 5 local 3D survey frames (`F0..F4`) despite 18 corrupted tie points using rigid-body RANSAC (`SO(3)` Procrustes / signed-axis alignment), then applies RANSAC trilateration to locate the beacon at `(-725, -99, -409)` (isolating 18 rejected ranges). |
| 06 | `solve_06.py` | **Twofold Inventory** — 5-class exact `(mass, flux)` subset sum split 3+2 for **Meet-in-the-Middle** hashing, reducing exponential brute force to milliseconds. |
| 07 | `solve_07.py` | **Blackout Timetable** — Infers 9 periodic gate open/close schedules `(p, a, s)` from noisy sightings, then runs constrained state-space Dijkstra over `(node, time, voucher, color, resource)` to achieve `cost = 161, arrival = 32, voucher = Q066`. |
| 08 | `solve_08.py` | **Unwritten Parities** — Reconstructs 63 missing pixels of a 13×13 binary image via exact $\text{GF}(2)$ Gaussian elimination verified by CRC32. |
| 09 | `solve_09.py` | **Network Projection** — Recovers a 25-node export permutation and 62 undirected graph edges from noisy linear projections via per-channel $L_1$ LP relaxation (`scipy.optimize.linprog`). |
| 10 | `solve_10.py` | **Nonlinear Parity** — Recovers the degree-2 $\text{GF}(2)$ ANF of an 8-bit permutation via RANSAC and inverts the lookup table. |
| 11 | `solve_11.py` | **Balanced Severance** — Finds the exact minimum-cut balanced partition of a 22-vertex graph honoring 5 subgroup quotas (`cost = 1214`) via linearized quadratic-cut MILP (`scipy.optimize.milp`). |
| 12 | `solve_12.py` | **Anonymous Scans** — Aligns 5 anonymous 3D point clouds (`R00..R04`) to the global reference frame by voting across all 48 signed-axis permutations (`octahedral group`) and translations. |
| 13 | `solve_13.py` | **Mutual Preference** — Finds the minimum-cost stable matching for `N = 9` (`cost = 2087`) via binary MILP with explicit stability constraints ($x_{ij} + \sum_{k \succ_i j} x_{ik} + \sum_{\ell \succ_j i} x_{\ell j} \ge 1$). |
| 14 | `solve_14.py` | **Single-Pass Itinerary** — Exact 15-node precedence-constrained Traveling Salesman Problem solved in $O(n^2 2^n)$ via **Held–Karp bitmask dynamic programming** (`fee = 555`). |
| 15 | `solve_15.py` | **Interference Spectrum** — Minimum-cost proper 4-coloring on 21 vertices (`cost = 867`) solved globally via binary MILP. |
| 16 | `solve_16.py` | **Subset Transcript** — Exact 34-item subset sum (`k = 15`) matching both total weight and a cubed-index checksum, solved via **17/17 Meet-in-the-Middle** grouped by popcount. |
| 17 | `solve_17.py` | **Meridian Ash: Broken Datum** — Aligns 3 2D survey frames (`A, B, C`) despite 12 corrupted tie points via 2D rigid RANSAC, then trilaterates beacon `(-1208, 549)` (47 rejected ranges). |
| 18 | `solve_18.py` | **Hidden Dendrite** — Reconstructs a 32-leaf binary ultrametric tree from 7 noisy distance replicates by taking per-pair modes (5/7 agreement) and applying exact ultrametric hierarchical clustering. |
| 19 | `solve_19.py` | **Reservoir Relay** — Solves exact integer minimum-cost network flow for `demand = 21` (`total_cost = 154073059`) via LP/MILP (total unimodularity guarantees integer optimality). |
| 20 | `solve_20.py` | **Signed Road Register** — Recovers the west-to-east ordering of 24 stations despite 6 corrupted offset constraints via $L_1$ LP relaxation (`scipy.optimize.linprog`). |
| 21 | — | Decrypts directly to the UTF-8 flag. |

---

## Reproduction

Run [`solve/sh_helper.py`](solve/sh_helper.py) together with `solve/solve_01.py` through `solve/solve_20.py` against `challenge/Seraphite_Headcount.csv` to reproduce Stage 1 and every encrypted note through Note 21.

---

## Flag

```text
BYPASS_CTF{n0_0n3_15_ju57_4_num83r}
```
