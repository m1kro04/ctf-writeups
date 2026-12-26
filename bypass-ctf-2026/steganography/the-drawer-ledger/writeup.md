# The Drawer Ledger

| Field | Value |
| --- | --- |
| **Category** | Steganography |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/The_Drawer_Ledger.png`](challenge/The_Drawer_Ledger.png) (`1,522,378` B `2304×2304` 8-bit paletted PNG) |
| **Solvers** | [`solve/extract_drwr.py`](solve/extract_drwr.py), [`solve/sym_dlx.cpp`](solve/sym_dlx.cpp), [`solve/solve_transversal.py`](solve/solve_transversal.py), [`solve/decode_rm410.py`](solve/decode_rm410.py), [`solve/drwr_payload.json`](solve/drwr_payload.json) |
| **Visual Evidence** | [`assets/freq_combined.png`](assets/freq_combined.png) |
| **Flag** | `BYPASS_CTF{l457_5p00n_54v3d_c1v1l1z4710n}` |

---

## Challenge Description

> Firefly scavengers kept a running joke about the treasures they rescued from abandoned offices. The archive clerk's duplicate-colored filing labels were shuffled during a blackout, and the inventory registers still disagree. With the final supply run approaching, recover the one selection worth saving.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 + Pillow (`PIL.Image`) + NumPy** ([`solve/extract_drwr.py`](solve/extract_drwr.py)): Raw PNG `PLTE` palette inspection, Disjoint-Set Union (Union-Find) partitioning over `8×8` pixel blocks, and algebraic $S_4$ permutation recovery.
- **C++17 (`g++ -O3`) — Dancing Links (Algorithm X / DLX)** ([`solve/sym_dlx.cpp`](solve/sym_dlx.cpp)): Written specifically in compiled C++ because solving three coupled `16×16` Mutually Orthogonal Latin Squares (MOLS-3) with irregular group constraints is orders of magnitude too slow for naive cell-by-cell Python backtracking; per-symbol 3D-matching + DLX solves all three grids in ~12.8 seconds total.
- **SciPy (`scipy.optimize.milp` / HiGHS solver)** ([`solve/solve_transversal.py`](solve/solve_transversal.py)): Chosen to guarantee the **exact global minimum** simultaneous transversal cost (`467324`) over 256 binary cell variables and 112 exact-cover equality constraints in milliseconds.
- **Python 3 (`hashlib`, `hmac`, `zlib`)** ([`solve/decode_rm410.py`](solve/decode_rm410.py)): Exact Reed majority-logic decoding of a degree-4 Reed–Muller $RM(4, 10)$ codeword and final HMAC-SHA256 envelope decryption.

---

## Stage 1 — Shuffled `PLTE` Aliases & $S_4$-Scrambled `208×208` Ink Matrix

### 1. Discovering the 64×4 Duplicate-Palette Steganography
Inspecting the PNG headers and `PLTE` chunk of [`challenge/The_Drawer_Ledger.png`](challenge/The_Drawer_Ledger.png) (`2304×2304`, `color_type = 3` indexed color) reveals the clue behind *"duplicate-colored filing labels were shuffled"*:
- The 256-entry palette contains **only 64 distinct RGB colors**, each appearing **exactly 4 times** at shuffled palette indices.
- Visually, all 4 aliases of any color are indistinguishable, so standard RGB viewing sees only the cover drawing!
- However, grouping pixels into `288×288` tiles of `8×8` pixels reveals that **every `8×8` block draws exclusively from 1 of 4 hidden "ink" classes** (`0..3`), each spanning 64 distinct RGB colors.

**Why Union-Find solves the alias partition cleanly:** Within any `8×8` tile, every pair of palette indices that appear together must belong to the same logical ink class. Running Disjoint-Set Union over co-occurring indices across all `288×288 = 82,944` tiles partitions all 256 palette indices into **exactly 4 disjoint 64-entry equivalence classes** with zero conflicts! Plotting the ink indices immediately exposes an embedded `208×208` data matrix `Z` starting at tile offset `(78, 40)`:

![Frequency-Ranked Ink Layer Preview](assets/freq_combined.png)

### 2. Inverting Row & Column $S_4$ Permutations (`extract_drwr.py`)
Each base-4 symbol in the extracted `208×208` matrix obeys a row-and-column $S_4$ substitution:
$$Z[i, j] = R_i\big(C_j(X[i, j])\big), \quad R_i, C_j \in S_4$$
where $X$ is the unscrambled matrix.

1. **Breaking Gauge Symmetry on the `16×16` Anchor:** Since $(R_i \circ \pi^{-1}, \pi \circ C_j)$ produces identical outputs for any $\pi \in S_4$, we fix the gauge $R_0 = \text{id}$. Matching the top-left `16×16` deterministic SHA-256 anchor $X[i, j] = \text{SHA256}(\texttt{"[i,j]"})[0] \bmod 4$ uniquely pins down $C_{0..15}$ (from row `0`) and then $R_{1..15}$ (from columns `0..15`).
2. **Propagating Across All 192 Remaining Rows & Columns:** Rows `0..7` carry known periodic column rails ($X[i, j] = i \bmod 4$) and columns `0..7` carry known periodic row rails ($X[i, j] = j \bmod 4$). Applying the already-recovered $R_{0..7}$ and $C_{0..7}$ uniquely solves every remaining $C_{16..207}$ and $R_{16..207}$ with zero conflicts.
3. **Unshuffling the Inner `192×192` Payload:** Rail indices `8:11` encode base-4 original row/column positions and indices `12:15` store verification checksums (sum mod 4, XOR, `3`, `2`). Unshuffling the inner `192×192` base-4 matrix and packing 4 base-4 quads per byte (MSB-first) recovers `9,216` bytes containing the **`DRWR`** container: a `4,713`-byte JSON header (`solve/drwr_payload.json`) and `256` 9-byte cell records (`2,304` bytes).

---

## Stage 2 — `16×16` MOLS-3 Exact Cover (`sym_dlx.cpp`) & Minimum-Cost Transversal

### 1. Why Per-Symbol 3D-Matching + C++ Dancing Links Beats Cell-Level Search
The `DRWR` payload defines three `16×16` Latin squares (`A`, `B`, `C`) satisfying:
- Per-cell candidate value bitmasks (`maskA`, `maskB`, `maskC`);
- Three distinct irregular 16-cell group partitions (`gA`, `gB`, `gC` — jigsaw-Sudoku style);
- Pairwise **mutual orthogonality** (MOLS-3: every ordered pair $(A_{ij}, B_{ij})$, $(B_{ij}, C_{ij})$, $(A_{ij}, C_{ij})$ occurs once across all 256 cells);
- A coupled modular relation at every cell $(i, j)$:
  $$(3a + 5b + 7c + ab + bc + ca) \bmod 13 = r_{i,j}$$

Solving 768 variables cell-by-cell explodes combinatorially. Instead, [`solve/sym_dlx.cpp`](solve/sym_dlx.cpp) decomposes each Latin square by **symbol** $v \in [0, 15]$:
- First, for each symbol $v$, a fast DFS enumerates all valid **16-cell `(row, col, group)` 3D matchings** compatible with the cell bitmasks (yielding only ~6,000–9,000 candidate full-symbol placements per grid).
- Next, **Knuth's Algorithm X with Dancing Links (DLX)** selects 16 disjoint symbol placements (one per symbol `0..15`) covering all 256 cells simultaneously, solving all three `16×16` grids uniquely in **~12.8 seconds**!
- Verification confirms all `256/256` distinct pairs for `(A, B)`, `(B, C)`, `(A, C)`, all 256 mod-13 relations, and an exact match to:
  ```text
  grid_sha256 = e1282c4587bc674d1a81c1eee47fc1d9f666320669a4cc41f02704006db35009
  ```

### 2. Exact Minimum-Cost Simultaneous Transversal via HiGHS MILP (`solve_transversal.py`)
Each cell $(i, j)$ carries an integer cost $w_{ij}$. We must choose 16 cells $x_{ij} \in \{0, 1\}$ that cover every row (`16`), column (`16`), irregular group (`gA`, `gB`, `gC`: `48`), and Latin square symbol (`A`, `B`, `C`: `48`) **exactly once** while minimizing $\sum w_{ij} x_{ij}$.

Formulating this directly as a 256-variable binary Integer Linear Program in [`solve/solve_transversal.py`](solve/solve_transversal.py) and solving with `scipy.optimize.milp` (HiGHS backend) immediately proves the unique optimal cost **`467324`**. Hashing the canonical selected cell list unlocks the Stage 3 sealed envelope:
```text
stage3_sha256 = 3c082ad841c44edba3484e144d9c82ace2e8a72f199328cdf62d091ac626e342
```

---

## Stage 3 — Reed–Muller $RM(4, 10)$ Majority-Logic Decoding

1. **Eliminating Per-View Faults:** The Stage 3 payload contains **3 affine-indexed views** $x = (a_k j + b_k) \bmod 1024$ of a 10-variable degree-$\le 4$ Boolean function $f: \mathbb{F}_2^{10} \to \mathbb{F}_2$, each corrupted by 7 disjoint bit flips. Unscrambling all three views to standard $0..1023$ indexing and taking the **pointwise majority vote** cancels all $3 \times 7$ view-specific bit flips completely, leaving only the shared channel errors.
2. **Why Reed's Majority-Logic Algorithm Guarantees Exact Recovery:**
   - The Reed–Muller code $RM(4, 10)$ has length $2^{10} = 1024$, dimension $\sum_{d=0}^{4} \binom{10}{d} = 386$, and minimum distance $d_{\min} = 2^{10 - 4} = 64$.
   - Its unique-decoding radius is therefore $t = \lfloor(64 - 1)/2\rfloor = 31$.
   - The shared channel error weight is **28 $\le$ 31**, so Reed's classical majority-logic decoder ([`solve/decode_rm410.py`](solve/decode_rm410.py)) recovers every degree-$d$ ANF monomial coefficient strictly top-down from $d = 4$ to $d = 0$: for each monomial $M$ of degree $d$, every coset of the complementary $(10 - d)$-dimensional subspace yields an independent checksum vote for the coefficient $c_M$; taking the majority vote across all $2^{10-d}$ cosets recovers $c_M$ without error, and subtracting $c_M \cdot M$ peels off layer $d$ before descending to $d - 1$.
3. **Verification & Final Decryption:** Re-evaluating the recovered `386`-term ANF matches the majority truth table at exact Hamming distance **`28`** and each of the 3 views at exact distance **`35` (`28 + 7`)**. Hashing the canonical ANF coefficients derives the final HMAC-SHA256 keystream (`sha256 = b1e29535b2a04f7a8b6dac9edd57eb2a7430dc38dbb1e453a44e08c40df7739b`) and decrypts the flag.

---

## Reproduction

```bash
# Stage 1: Partition PLTE aliases, invert S4 matrix, and extract DRWR payload
python3 solve/extract_drwr.py

# Stage 2a: Compile and run C++ Dancing Links solver for 16x16 MOLS-3
g++ -O3 -std=c++17 solve/sym_dlx.cpp -o /tmp/sym_dlx
/tmp/sym_dlx

# Stage 2b & Stage 3: Solve minimum-cost transversal (HiGHS MILP) and RM(4,10) majority decoding
python3 solve/solve_transversal.py
python3 solve/decode_rm410.py
```

---

## Flag

```text
BYPASS_CTF{l457_5p00n_54v3d_c1v1l1z4710n}
```
