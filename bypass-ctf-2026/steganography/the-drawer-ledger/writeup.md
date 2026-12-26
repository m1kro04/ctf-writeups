# The Drawer Ledger

| Field | Value |
| --- | --- |
| **Category** | Steganography / Combinatorial Crypto |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/The_Drawer_Ledger.png`](challenge/The_Drawer_Ledger.png) |
| **Solvers** | [`solve/extract_drwr.py`](solve/extract_drwr.py), [`solve/sym_dlx.cpp`](solve/sym_dlx.cpp), [`solve/solve_transversal.py`](solve/solve_transversal.py), [`solve/decode_rm410.py`](solve/decode_rm410.py) |
| **Flag** | `BYPASS_CTF{l457_5p00n_54v3d_c1v1l1z4710n}` |

---

## Challenge Description

> Firefly scavengers kept a running joke about the treasures they rescued from abandoned offices. The archive clerk's duplicate-colored filing labels were shuffled during a blackout, and the inventory registers still disagree. With the final supply run approaching, recover the one selection worth saving.
>
> Flag format: `BYPASS_CTF{...}`

---

## Stage 1 — Shuffled `PLTE` Aliases & `S₄`-Scrambled `208×208` Ink Matrix

1. **Palette Alias Partitioning:**
   - `The_Drawer_Ledger.png` is a `2304×2304` 8-bit paletted PNG (`color_type = 3`) whose 256-entry `PLTE` consists of **64 unique RGB colors**, each duplicated **4 times** (4 shuffled palette aliases representing 4 logical "inks" `0..3`).
   - Grouping the image into `288×288` blocks of `8×8` pixels reveals every `8×8` block uses exactly one logical ink. Running Union-Find over co-occurring palette indices within every `8×8` block cleanly partitions all 256 indices into **4 disjoint 64-color ink classes** with zero conflicts, exposing the `208×208` ink matrix `Z` at cell offset `(78, 40)`.

   ![Frequency-Ranked Ink Layer Preview](assets/freq_combined.png)

2. **Recovering Row & Column $S_4$ Permutations:**
   - Each cell obeys $Z[i, j] = R_i(C_j(X[i, j]))$ for unknown row/column permutations $R_i, C_j \in S_4$.
   - Fixing the gauge $R_0 = \text{id}$ and matching the top-left `16×16` SHA-256 anchor $X[i, j] = \text{SHA256}("[i,j]")[0] \bmod 4$ uniquely solves $R_{0..15}$ and $C_{0..15}$.
   - Using the known periodic rails on `cols 0:7` ($X = j \bmod 4$) and `rows 0:7` ($X = i \bmod 4$) recovers all remaining `192` row and `192` column permutations with zero conflicts.
   - Decoding the base-4 rail indices (`8:11`) and checksums (`12:15`: sum mod 4, XOR, `3`, `2`) unshuffles the inner `192×192` matrix (`9,216` bytes, 4 quads/byte MSB-first) to extract the `DRWR` JSON header (`4,713` bytes) and `256` 9-byte cell records (`2,304` bytes).

---

## Stage 2 — `16×16` MOLS-3 Grids & Minimum-Cost Simultaneous Transversal

1. **Per-Symbol 3D-Matching Exact Cover ([`solve/sym_dlx.cpp`](solve/sym_dlx.cpp)):**
   - Three mutually orthogonal `16×16` Latin squares (`A`, `B`, `C`) with per-cell candidate bitmasks, irregular 16-cell group partitions, and coupled modular relation $(3a + 5b + 7c + ab + bc + ca) \bmod 13 = r_{i,j}$ must be reconstructed.
   - Decomposing each grid by symbol $v \in [0, 15]$ into valid 16-cell `(row, col, group)` 3D matchings reduces each grid to ~6k–9k candidate symbol placements, solved uniquely by Dancing Links (DLX) in ~12.8s total:
     - Verified `grid_sha256 = e1282c4587bc674d1a81c1eee47fc1d9f666320669a4cc41f02704006db35009`
     - All 3 pairwise orthogonality constraints (`256/256` distinct pairs) and all 256 mod-13 relations satisfied.
2. **Minimum-Cost Simultaneous Transversal ([`solve/solve_transversal.py`](solve/solve_transversal.py)):**
   - Selecting 16 cells covering every row, column, group (`gA`, `gB`, `gC`), and symbol (`A`, `B`, `C`) exactly once via HiGHS MILP achieves the exact target minimum cost `467324`, decrypting the next sealed envelope (`sha256 = 3c082ad841c44edba3484e144d9c82ace2e8a72f199328cdf62d091ac626e342`).

---

## Stage 3 — $RM(4, 10)$ Reed Majority-Logic Decoding

1. The decrypted payload provides 3 affine-indexed views $x = (a j + b) \bmod 1024$ of a 10-variable degree-$\le 4$ Boolean truth table, each with 7 disjoint bit inversions.
2. Taking the pointwise majority across the 3 views eliminates the 7 per-view inversions and leaves a truth table at exact Hamming distance `28` from the true $RM(4, 10)$ codeword (within its unique-decoding radius $\lfloor(2^{10-4} - 1)/2\rfloor = 31$).
3. Applying Reed's majority-logic decoding from degree `4` down to `0` ([`solve/decode_rm410.py`](solve/decode_rm410.py)) recovers all `386` ANF coefficients (verified at distance `28` from majority and `35` from each view).
4. Hashing the serialized coefficients unlocks the final HMAC-SHA256 envelope (`sha256 = b1e29535b2a04f7a8b6dac9edd57eb2a7430dc38dbb1e453a44e08c40df7739b`) to recover the flag.

---

## Flag

```text
BYPASS_CTF{l457_5p00n_54v3d_c1v1l1z4710n}
```
