# Emergency Interlock

| Field | Value |
| --- | --- |
| **Category** | Hardware / Digital Signals |
| **Points** | 100 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Emergency_Interlock.vcd`](challenge/Emergency_Interlock.vcd) |
| **Solvers** | [`solve/notes_helper.py`](solve/notes_helper.py), `solve/solve_01.py`–`solve_20.py`, [`solve/p16_solve.c`](solve/p16_solve.c) |
| **Flag** | `BYPASS_CTF{0n3_m0r3_h34r78347}` |

---

## Challenge Description

> A portable recorder found in the hospital basement captured the final activity of a safety interlock. The electrical lines were rewired after a fault, and some of the readings are incomplete. Patterns in the observed signals suggest the circuit was trying to preserve a message before it failed.
>
> Flag format: `BYPASS_CTF{...}`

---

## Stage 1 — Differential VCD Signal Recovery (`CONTROL4` & `NOTES4`)

`Emergency_Interlock.vcd` embeds a `$comment CONTROL4` specification and a `$comment NOTES4` 21-note sealed archive.

1. Sampled each of the 10 hardware modules on its designated clock edge (`rising` or `falling`).
2. For each module, inferred the unknown bit order (`MSB-first` vs. `LSB-first`) and differential toggle convention (`same = 0, toggle = 1` vs. inverted) by matching the three known training words `[150, 59, 208]` with even parity verification.
3. Decoded all 10 modules' data bytes and concatenated them into the 90-byte native hex token unlocking Note 1.

---

## Stage 2 — 21-Note Chained Field Notes (`NOTES4`)

Each note's canonical answer derives an HMAC-SHA256 CTR keystream (`SHA256(answer || salt)`) to decrypt and zlib-inflate the next note, verified by SHA-256.

| Note | Description / Problem Family |
| :---: | --- |
| 01 | Ghost Instrument: Coupled Sensors — Sensor B permutation `(6,3,4,0,7,2,5,1)`, quantization gain/bias `(3,-10)`, and 9-coeff integer affine model via RANSAC. |
| 02 | Locked Circuit: Clockwork Labyrinth — State-space Dijkstra over `(r, c, keys/doors, switches, t mod 5)` with lexicographic tie-breaking (`time=124`). |
| 03 | Broken Telegraph — Erased canonical Huffman lengths (`4:4,R:6,T:8,Y:5`), dual burst repair (`54:2,261:4`), 4-lane deinterleaving & CRC32. |
| 04 | Clockwork Oracle: Scrambled Register Bus — 20-register export bus permutation and 7-opcode reversible VM inversion. |
| 05 | State Echo — 11-state Mealy machine recovery from noisy compound traces (trusted first emissions + second-emission majority voting) to decode 220 symbols. |
| 06 | Resonance Kernel — 9-tap FIR filter kernel & bias via RANSAC, circular rotation `25`, causal deconvolution & CRC32. |
| 07 | Reversible Loom — 47-bit radius-1 reversible CA rule (`176`) & bit rotation (`22`), rewound 3,612 steps. |
| 08 | Packed Oracle — 3-byte instruction field order/masks, 16-register export permutation, and 7-opcode VM inversion on `program.bin`. |
| 09 | Projection Calc — 6×6 integer tomography grid (`0..3`) with 7 corrupted projections solved via L1 LP relaxation. |
| 10 | Unwritten Parities — 63-unknown GF(2) linear parity system for 13×13 binary image + CRC32. |
| 11 | Nonlinear Parity — Degree-2 ANF over GF(2) for each bit of an 8-bit permutation via RANSAC + ciphertext inversion. |
| 12 | Rational Refraction — Degree 5/4 rational function over $\mathbb{F}_{65537}$ with 12 faults via RANSAC/Welch–Berlekamp. |
| 13 | Noncommuting Operations — Per-letter affine cell updates mod `65537` despite 10 faulty probes, rewound from terminal. |
| 14 | Parity-Coupled / Affine Bit Bus — 32-bit affine GF(2) map with 17 single-bit faults, inverting little-endian ASCII words. |
| 15 | Physical Instruction Bus — 4-byte physical instruction packing/masks & 4-opcode mapping on 16-register VM. |
| 16 | Sparse Quadratic Instrument — 29-term quadratic polynomial over $\mathbb{F}_{257}$ with 18 false probes via C RANSAC (`p16_solve.c`). |
| 17 | Prism Matrix — 6-channel export permutation & $\mathbb{F}_{31}$ affine map (9 bad calibration IDs) + CBC block inversion. |
| 18 | Frozen Recurrence — Order-11 linear recurrence over $\mathbb{F}_{65537}$ from traces with single post-seed faults, forecasting 32 residues. |
| 19 | Spectrum Card — Dual-tone WAV DSP with clock factor `0.975` (`624` samples/symbol), alternating `624`/`702` durations ($\Delta=78$), base-32 CRC32. |
| 20 | Serial Operators — Per-letter affine bijections over $\mathbb{F}_{65537}$, rewinding `terminal=59106` to `34039`. |

Decrypting Note 21 with Note 20's answer (`34039`) yields the flag.

---

## Flag

```text
BYPASS_CTF{0n3_m0r3_h34r78347}
```
