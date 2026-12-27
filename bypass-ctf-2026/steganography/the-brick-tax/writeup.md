# The Brick Tax

| Field | Value |
| --- | --- |
| **Category** | Steganography |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/The_Brick_Tax.png`](challenge/The_Brick_Tax.png) (`2.54 MiB`) |
| **Solvers** | [`solve/solve_domino.py`](solve/solve_domino.py), [`solve/solve_wall.py`](solve/solve_wall.py), [`solve/sweep_affine.cpp`](solve/sweep_affine.cpp) |
| **Visual Evidence** | [`assets/comb_xor.png`](assets/comb_xor.png) |
| **Flag** | `BYPASS_CTF{0n3_p3bbl3_07h3r_w4y_70_v1c70ry}` |

---

## Challenge Description

> A battered Firefly meme survived two faulty print passes in an abandoned supply depot. Only two registration marks survived the transfer. The group insists a single brick can solve every problem, but this copy preserves a meticulous wall survey.
>
> Flag format: BYPASS_CTF{...}
> fyi, these images are ai generated, we ran out of memes xD

---

## Technical Analysis & Solution

Solved **The Brick Tax** from [`challenge/The_Brick_Tax.png`](challenge/The_Brick_Tax.png).

### Flag
```
BYPASS_CTF{0n3_p3bbl3_07h3r_w4y_70_v1c70ry}
```

### Summary of Solution

1. **Print-pass extraction & affine registration ([`solve/sweep_affine.cpp`](solve/sweep_affine.cpp)):**
   The 2118×2118 RGB image partitions into a 353×353 grid of 6×6 blocks where `G` holds the base grayscale image and the two passes are encoded in `(G - R) // 2` and `(G - B) // 2` (2-bit shares `{0,1,2,3}` plus two special registration marks `-1` and `-2` at `(68, 5), (68, 347)` in Pass 1 and `(301, 73), (199, 279)` in Pass 2). Sweeping the affine maps over $\mathbb{F}_{353}^2$ mapping the registration marks uniquely recovered:
   $$(y', x') = \begin{pmatrix} 303 & 266 \\ 19 & 238 \end{pmatrix}\begin{pmatrix} y \\ x \end{pmatrix} + \begin{pmatrix} 253 \\ 62 \end{pmatrix} \pmod{353}$$
   XORing the aligned shares revealed the [`assets/comb_xor.png`](assets/comb_xor.png) and `header specification`.

2. **Stone canonicalization & 10×10 wall assembly ([`solve/solve_wall.py`](solve/solve_wall.py)):**
   Each of the 100 24×24 stones was canonicalized by identifying its frame ink (`0`) and edge-dot ink (`1`) at the inset-1 corners `(3, 2, 1, 0)`, uniquely undoing both the dihedral $D_4$ rotation and local $S_4$ ink permutation. Decoding the 15-bit Hamming(15,11) edges against the codebook `[0, 3, 5, 6, 8, 11, 13, 14, 17]` (up to 2 bit errors) and solving the 10×10 edge-matching puzzle with the `wall_sha256` check uniquely assembled the wall and extracted the 3435-byte JSON receipt.

3. **Constrained minimum-cost domino tiling ([`solve/solve_domino.py`](solve/solve_domino.py)):**
   Formulated the 180-edge domino cover (exact cover of all 100 bricks, 24 vertical dominoes, seam contribution sum $\equiv 7 \pmod{11}$, stamp contribution sum $\equiv 3 \pmod 7$) as a MILP in `scipy.optimize.milp`, finding the exact optimal tiling of cost `340037` and decrypting + decompressing the `zlib` load-test record (matching SHA-256 `9c80ed...`).

4. **50-support facing-bit optimization:**
   Solved the resulting 50-variable binary optimization problem (`b[0] = 0`, 25 ones, $\sum (i+1)b_i \equiv 7 \pmod{17}$, minimizing weighted XOR disagreement across 136 observations) via MILP to optimal disagreement cost `125` (≤ 131), whose SHA-256 HMAC-CTR stream decrypted the flag (matching SHA-256 `060df0...`).

## Visual Evidence

![comb_xor.png](assets/comb_xor.png)

---

## Reproduction

```bash
g++ -O3 solve/sweep_affine.cpp -o solve/sweep_affine && python3 solve/solve_wall.py && python3 solve/solve_domino.py
```
