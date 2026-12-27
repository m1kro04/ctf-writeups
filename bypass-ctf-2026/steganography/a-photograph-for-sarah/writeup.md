# A Photograph for Sarah

| Field | Value |
| --- | --- |
| **Category** | Steganography |
| **Points** | 100 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/A_Photograph_for_Sarah.bmp`](challenge/A_Photograph_for_Sarah.bmp) (`699.0 KiB`) |
| **Solvers** | [`solve/auto_solve.py`](solve/auto_solve.py), [`solve/sarah_helper.py`](solve/sarah_helper.py), [`solve/solve_01.py`](solve/solve_01.py), [`solve/solve_02.py`](solve/solve_02.py) |
| **Flag** | `BYPASS_CTF{4_m3m0ry_7h3_w0rld_c4nn07_3r453}` |

---

## Challenge Description

> Among the belongings left behind in an abandoned house, Joel finds a contact sheet with paired photographs. Several of the exposures look distorted, while others have tiny differences that seem deliberate. Someone used the surviving image record to preserve a message that could not safely be written on paper.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

Solved **A Photograph for Sarah** from [`challenge/A_Photograph_for_Sarah.bmp`](challenge/A_Photograph_for_Sarah.bmp).

### Summary
1. **Contact-Sheet Panels & Embedded Payload**: Extracted the trailing `PHOT4` JSON container after the 312×19 24-bit BMP pixel data (`offset 17838`), inverted the per-panel affine coordinate transform ($\bmod\ 19$) and affine brightness transform ($\bmod\ 251$) across all 8 paired 19×19 panels, and read out the ±1 differential bits to recover the native token unlocking Note 1 (`77a4226f5c81947caccc5addfaefaa10e1129e02ff8910ce05c4510aca1e4a3d6e8535bc6d528efc`).
2. **Chained Field Notes (Notes 1–20)**: Solved all 20 chained HMAC-SHA256 + zlib-encrypted notes (SHA-256 verified at every step) using [`solve/sarah_helper.py`](solve/sarah_helper.py) and [`solve/auto_solve.py`](solve/auto_solve.py):
   - **Notes 1–5**: Shuffled differential BMP plates, astrometric plate alignment, dual-instrument affine calibration, 7×7 rotated PPM mural jigsaw, and 20-bit GF(2) affine fault-tolerant calibration.
   - **Notes 6–10**: 3D beacon trilateration, degree-7 $\mathbb{F}_{257}$ polynomial-coded shards with corrupt-shard detection, discrete projection reconstruction, sparse pairwise interaction regression, and signed/permuted 5-channel registry matching.
   - **Notes 11–15**: 11-instrument quadratic assignment, 3D point-cloud registration, boustrophedon row-masked grid, PPM calibration film decoding, and cyclically shifted scanlines with mirror decoys.
   - **Notes 16–20**: RGB fiducial LSB parity extraction, noisy ultrametric tree recovery, foundry tiling, $\mathbb{F}_{257}$ phase-mesh synchronization via cycle voting, and edit-distance-2 inscription consensus with CRC32 verification.
3. **Note 21 (Final Flag)**: Decrypted with Note 20's reconstructed inscriptions and verified against Note 21's SHA-256 digest.

### Flag
`BYPASS_CTF{4_m3m0ry_7h3_w0rld_c4nn07_3r453}`

---

## Reproduction

```bash
python3 solve/auto_solve.py
```
