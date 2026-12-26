# Seraphite Headcount

| Field | Value |
| --- | --- |
| **Category** | Misc / Combinatorial Puzzles |
| **Points** | 100 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Seraphite_Headcount.csv`](challenge/Seraphite_Headcount.csv) |
| **Solvers** | [`solve/sh_helper.py`](solve/sh_helper.py), `solve/solve_01.py`–`solve_20.py` |
| **Flag** | `BYPASS_CTF{n0_0n3_15_ju57_4_num83r}` |

---

## Challenge Description

> A fragmented Seraphite settlement register lists its residents in unusual arrangements. The missing names and positions were recorded indirectly through witness observations and comparisons between groups. Each surviving entry captures only part of the truth, but the full record might still be recovered from the combined evidence.
>
> Flag format: `BYPASS_CTF{...}`

---

## Stage 1 — Three Census Logic Puzzles

`Seraphite_Headcount.csv` encodes three logic puzzles whose combined SHA-256 hash forms the native token unlocking Note 1:

1. **5×5 Latin Square:** Reconstructed uniquely from adjacent pair sums.
2. **8-Resident Procession Order:** Reconstructed from relative positional offsets (`[5, 1, 2, 3, 4, 0, 6, 7]`).
3. **13-Witness Boolean Group Counts:** Solved uniquely over binary indicators for resident membership.

---

## Stage 2 — 21-Note Chained Field Notes

Each note unlocks the next via HMAC-SHA256 CTR (`SHA256(answer || salt)`) + `zlib`, verified against each page's SHA-256 digest.

| Note | Description / Problem Family |
| :---: | --- |
| 01 | Cold Constellation: Twin Plates — Unlabeled 5-fiducial matching (`S0031,S0172,S0545,S0566,S0679`) under reflected similarity (`scale ≈ 1.7301`) to recover 42 star IDs. |
| 02 | Ivory Mosaic: Missing Runs — Damaged 24×24 nonogram (erased runs, quadrant & diagonal counts) solved via bitmask constraint propagation. |
| 03 | Cipher Cages — Unique 8×8 Killer Latin Square solved via MILP/CP. |
| 04 | Polyform Foundry — Anchored polyomino exact cover on a 9×9 holed board. |
| 05 | Relative Datum — 5-frame 3D survey alignment (`F0..F4`, 18 corrupted ties) + RANSAC trilateration → beacon `(-725,-99,-409)` (18 rejected ranges). |
| 06 | Twofold Inventory — 5-class exact `(mass, flux)` subset sum via 3+2 meet-in-the-middle. |
| 07 | Blackout Timetable — 9 periodic gate schedules `(p, a, s)` + constrained voucher/color/resource shortest path (`cost=161, arrival=32, voucher=Q066`). |
| 08 | Unwritten Parities — 13×13 binary image via GF(2) Gaussian elimination on 63 missing cells. |
| 09 | Network Projection — 25-node export permutation + 62 undirected graph edges via per-channel L1 LP relaxation. |
| 10 | Nonlinear Parity — Degree-2 ANF over GF(2) for 8-bit permutation via RANSAC + ciphertext inversion. |
| 11 | Balanced Severance — Minimum-cut 22-vertex balanced partition respecting 5 quotas (`cost=1214`). |
| 12 | Anonymous Scans — 5 anonymous 3D point clouds (`R00..R04`) aligned to global reference via 48 signed-axis-permutation voting. |
| 13 | Mutual Preference — Minimum-cost stable bijection for `N=9` (`cost=2087`). |
| 14 | Single-Pass Itinerary — 15-node precedence-constrained TSP via Held–Karp DP (`fee=555`). |
| 15 | Interference Spectrum — Minimum-cost 4-coloring on 21 vertices via MILP (`cost=867`). |
| 16 | Subset Transcript — 34-bit weight + cubed-index subset sum (`k=15`) via 17/17 meet-in-the-middle. |
| 17 | Meridian Ash: Broken Datum — 3-frame 2D survey datum alignment (`A,B,C`, 12 bad ties) + trilateration → `(-1208,549)` (47 rejected ranges). |
| 18 | Hidden Dendrite — 32-leaf binary ultrametric hierarchy from replicate modes (5/7 agreement per pair). |
| 19 | Reservoir Relay — Exact integer minimum-cost flow for `demand=21` (`total_cost=154073059`). |
| 20 | Signed Road Register — 24-station west-to-east line ordering despite 6 false offset constraints via L1 LP relaxation. |

Decrypting Note 21 directly revealed the flag.

---

## Flag

```text
BYPASS_CTF{n0_0n3_15_ju57_4_num83r}
```
