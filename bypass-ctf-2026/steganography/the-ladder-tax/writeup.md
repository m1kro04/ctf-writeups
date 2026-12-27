# The Ladder Tax

| Field | Value |
| --- | --- |
| **Category** | Steganography |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/The_Ladder_Tax.png`](challenge/The_Ladder_Tax.png) (`9.21 MiB`) |
| **Solvers** | [`solve/ladder_dp.cpp`](solve/ladder_dp.cpp), [`solve/solve_stage2.py`](solve/solve_stage2.py) |
| **Flag** | `BYPASS_CTF{gr4v17y_h45_n0_jur15d1c710n}` |

---

## Challenge Description

> Two exhausted survivors documented the least glamorous part of crossing a ruined city. A Firefly survey team kept the same image as a stack of faulty exposures, with a final route somewhere in the recording.
>
> Flag format: BYPASS_CTF{...}
> fyi, these images are ai generated, we ran out of memes xD

---

## Technical Analysis & Solution

### Flag

`BYPASS_CTF{gr4v17y_h45_n0_jur15d1c710n}`

### Summary of Solution

1. **APNG Frame Extraction & Orthogonal Unmixing ([`challenge/The_Ladder_Tax.png`](challenge/The_Ladder_Tax.png)):**
   - The image is an APNG containing 129 frames: a `960×960` baseline frame, 8 exposure frames (`576×176` at `(64, 300)`, `delay_num = 201..208`), and 120 projection frames (`72×264` at `(64, 128)`, 40 labels × 3 copies each, with 4 labels `{17, 21, 32, 37}` missing).
   - Differencing the 8 exposure frames against the baseline revealed constant `2×2` red/blue opposite displacements forming an exact 256-vector Hadamard lattice in $\mathbb{Z}^8$. Recovering the $8\times 8$ orthogonal basis matrix $H$ ($H H^T = 8 I_8$) unmixed the 8 binary planes:
     - Plane 0 renders the instructions (`FIREFLY SURVEY / REGISTER 43`).
     - XORing two 4-plane subsets `(1, 4, 5, 6)` and `(2, 3, 5, 7)` yielded SHA-256-verified shards `LDR0` and `LDR1`, which join into the full JSON specification (`spec.json`).

2. **Ink Filter Log Anchors & $\mathbb{F}_{43}$ Radon Tomography:**
   - Concatenating PNG scanline filter-type digits (base-5) from Frame 0 and exposure frames `201..208` yielded 250 exact anchor cells `(y, x, value)` of the $43 \times 43$ 6-bit grid $M$.
   - Decoding the 120 projection frames (`44×12` modules on `6×6` pixel blocks) un-permuted each copy's 43 12-bit bin sums via `(a*j + b) mod 43`, repaired anchored views (`1..7`, `44`) by strict majority to obtain common total $T = 58551$, and resolved the two 3-way damaged bins per unanchored label via sum conservation.
   - Using the finite Radon moment identity $F_m(s) = \sum_v v^m P_s(v) \pmod{43}$ (which is flat for $m=1,2,3$ and a degree-$m$ polynomial in $s$ for $m=4,5,6,7$ with leading coefficient determined by $P_\infty$), we uniquely matched all 32 shuffled labels to their true slopes and identified the 4 missing slopes `{9, 17, 25, 36}`.
   - Solving the $254 \times 172$ full-rank linear system from the 250 anchors plus total conservation recovered the 4 missing views and reconstructed all 1,849 cells of $M$ with zero residual.

3. **Constrained Ladder Path Optimization ([`solve/ladder_dp.cpp`](solve/ladder_dp.cpp)):**
   - Ran exact dynamic programming over `(r, c, rl, dl, turns, dir, stamp_mod11)` from `(0, 0)` to `(42, 42)` with 4 rightward and 6 downward 3-cell ladders, 22 turns, and terminal stamp sum $\equiv 5 \pmod{11}$.
   - The unique optimum (`primary = 237`, `secondary = 31603`) decrypted the Stage 1 HMAC-SHA256 envelope (SHA-256 verified).

4. **6D Hidden Number Problem with Outliers:**
   - Stage 2 gave 36 quantized residues $q_i = \lfloor (\sum_{j=0}^5 t_{ij} z_j \bmod p) / 2^{37} \rfloor$ over $p = 2^{61} - 1$ with 2 corrupted outliers.
   - Sampling 22-equation subsets and reducing the 29-dimensional Kannan embedding lattice with `sympy` LLL recovered the exact secret vector:
     `z = [35900510938410147, 1710646391533624967, 737954183725865737, 1497640478797869895, 938270050401056517, 2177549792023700243]`
   - Decrypting the final HMAC-SHA256 envelope (SHA-256 verified) produced the flag.

---

## Reproduction

```bash
g++ -O3 solve/ladder_dp.cpp -o solve/ladder_dp && python3 solve/solve_stage2.py
```
