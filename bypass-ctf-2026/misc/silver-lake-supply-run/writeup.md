# Silver Lake Supply Run

| Field | Value |
| --- | --- |
| **Category** | Miscellaneous |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Silver_Lake_Supply_Run.txt`](challenge/Silver_Lake_Supply_Run.txt) (`199.3 KiB`) |
| **Solvers** | [`solve/solve.py`](solve/solve.py), [`solve/solve_stage2.py`](solve/solve_stage2.py) |
| **Flag** | `BYPASS_CTF{0n3_m0r3_m1l3_83f0r3_d4wn}` |

---

## Challenge Description

> A supply convoy attempting to reach Silver Lake vanished during a brutal winter storm. Its surviving route register documents hazardous crossings, limited supplies, delayed departures and a series of difficult logistical decisions. The travelers updated their plans as conditions changed, leaving behind a record of their reasoning. Their final destination remains unknown, although the register may reveal where they intended to go.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

Solved **Silver Lake Supply Run** ([`challenge/Silver_Lake_Supply_Run.txt`](challenge/Silver_Lake_Supply_Run.txt)).

### Flag
`BYPASS_CTF{0n3_m0r3_m1l3_83f0r3_d4wn}`

### Summary of Solution
1. **Stage 1 — 43 Chained Supply-Run Dockets** ([`solve/solve.py`](solve/solve.py)):
   - Solved all 43 BLAKE2s-chained logistics and combinatorial optimization dockets (`W01`–`W43`) with exact lexicographic tie-breaking, unlocking Docket 44's archive key (`b89fee0bfd51fe1eb0df73eb2ec37871a3fdee450f746a3f677619a3ba21885a`) and decrypting the SHA-256-verified `sealed_archive` (`archive_out.bin`).
2. **Stage 2 — 19-Record Sealed Archive** ([`solve/solve_stage2.py`](solve/solve_stage2.py)):
   - Solved the initial budget-constrained dispatch DP (`DISPATCH-49B3DB2155283054E44965D0376B2853CB38D65D00662998`) and all 36 chained cases across Records 1–18 (SHAKE256 + RFC1924 Base85 + zlib stream), including the final three records:
     - **Rec 16**: `Fracture Plane` (interval DP for minimum-weight 56-gon triangulation with lexicographic diagonal tie-breaking) + `Clockwork Labyrinth` (timed key/door/switch shortest path).
     - **Rec 17**: `vm_plain` + `Integer Lifts` (exact reverse inversion of $a_i \leftarrow a_i + c \cdot a_j^2$).
     - **Rec 18**: `Mixed Radix` (digit-position bijection recovery across prime radices) + `Subset Transcript` (17+17 meet-in-the-middle on weighted sum and cubed-index checksum).
   - Decrypted terminal **Record 19**, revealing `BYPASS_CTF{0n3_m0r3_m1l3_83f0r3_d4wn}`.

---

## Reproduction

```bash
python3 solve/solve.py && python3 solve/solve_stage2.py
```
