# Emergency Interlock

| Field | Value |
| --- | --- |
| **Category** | Reverse Engineering |
| **Points** | 100 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Emergency_Interlock.vcd`](challenge/Emergency_Interlock.vcd) (`472,529` B IEEE-1364 Value Change Dump) |
| **Solvers** | [`solve/notes_helper.py`](solve/notes_helper.py), `solve/solve_01.py`–`solve_20.py`, [`solve/p16_solve.c`](solve/p16_solve.c) |
| **Flag** | `BYPASS_CTF{0n3_m0r3_h34r78347}` |

---

## Challenge Description

> A portable recorder found in the hospital basement captured the final activity of a safety interlock. The electrical lines were rewired after a fault, and some of the readings are incomplete. Patterns in the observed signals suggest the circuit was trying to preserve a message before it failed.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`numpy`, `scipy.optimize.linprog`, `heapq`, `wave`, `hashlib`, `hmac`, `zlib`, `struct`)**: Used in [`solve/notes_helper.py`](solve/notes_helper.py) and `solve/solve_01.py`–`solve_20.py` to parse VCD waveforms, invert custom reversible VMs, solve $L_1$ linear programs for noisy tomography, invert GF(2)/$\mathbb{F}_{31}$/$\mathbb{F}_{65537}$ faulted algebraic maps, and demodulate dual-tone WAV signals.
- **C (`gcc -O3`) — [`solve/p16_solve.c`](solve/p16_solve.c)**: Written specifically for **Note 16 (`Sparse Quadratic Instrument`)**, where recovering a 29-term quadratic polynomial over $\mathbb{F}_{257}$ despite 18 false probes requires tens of thousands of $29 \times 29$ Gaussian eliminations over $\mathbb{F}_{257}$; compiling in C with `-O3` finishes RANSAC in milliseconds instead of minutes in pure Python.

---

## Stage 1 — Differential VCD Signal Recovery (`CONTROL4` & `NOTES4`)

### 1. Parsing Embedded `$comment` Blocks
Inspecting [`challenge/Emergency_Interlock.vcd`](challenge/Emergency_Interlock.vcd) reveals two structured metadata blocks inside VCD `$comment ... $end` sections:
- **`CONTROL4`**: Defines 10 independent hardware modules, each specifying its clock wire, active edge (`rising` or `falling`), data wire, and 3 known calibration/training words `[150, 59, 208]` with even parity.
- **`NOTES4`**: A 21-note encrypted archive unlocked by the concatenated output of all 10 hardware modules.

### 2. Inferring Unknown Wiring Conventions Per Module
Because *"the electrical lines were rewired after a fault"*, each module independently uses an unknown combination of:
- Bit transmission order (`MSB-first` vs. `LSB-first`);
- Differential transition encoding (`same = 0, toggle = 1` vs. `same = 1, toggle = 0`).

For each module, sampling the data wire strictly on its active clock edge and testing all $2 \times 2 = 4$ conventions against the 3 known training words `[150, 59, 208]` plus the even-parity bit uniquely identifies that module's exact encoding with zero ambiguity.

Decoding all 10 modules' data bytes and concatenating them produces the exact 90-byte (180-hex-character) native token unlocking Note 1:
```text
8a86e5f0e8dbc68f67321a9c75e0a7d636cbba9e551f7ba983b4bedbac2432f2e079937f7bf5bc6a5446e27e2cd2c9b243fa22a819703a5b2b3ac7739504d7552f9927711cbebc9e7acd6c032737199ee082a07f9d525275b068
```

---

## Stage 2 — 21-Note Chained Field Notes (`NOTES4`)

Each note $n \in [1, 21]$ is decrypted with an HMAC-SHA256 CTR stream keyed by `SHA256(prev_answer_utf8 || salt)`, zlib-inflated, and verified against its expected SHA-256 digest via [`solve/notes_helper.py`](solve/notes_helper.py).

| Note | Solver | Puzzle Family & Detailed Technical Approach |
| :---: | --- | --- |
| 01 | `solve_01.py` | **Ghost Instrument: Coupled Sensors** — Recovers Sensor B's wire permutation `(6, 3, 4, 0, 7, 2, 5, 1)`, quantization gain/bias `(3, -10)`, and 9-coefficient integer affine model via RANSAC despite faulty calibration probes. |
| 02 | `solve_02.py` | **Locked Circuit: Clockwork Labyrinth** — Shortest-path state-space Dijkstra over `(r, c, key_mask, switch_mask, t mod 5)` with lexicographic path tie-breaking (`time = 124`). |
| 03 | `solve_03.py` | **Broken Telegraph** — Recovers 4 erased canonical Huffman codeword lengths (`4:4, R:6, T:8, Y:5`) via Kraft-sum feasibility, 4-lane deinterleaves, and repairs dual bit bursts (`54:2, 261:4`) verified by CRC32. |
| 04 | `solve_04.py` | **Clockwork Oracle: Scrambled Register Bus** — Recovers the 20-register export permutation and 7-opcode mapping from compound execution traces, then executes the reversible VM backward from terminal to initial state. |
| 05 | `solve_05.py` | **State Echo** — Infers an 11-state Mealy automaton from noisy compound traces (using trusted first emissions to partition states and majority voting on second emissions), then decodes all 220 symbols. |
| 06 | `solve_06.py` | **Resonance Kernel** — Fits a 9-tap FIR filter kernel & bias via RANSAC, recovers circular rotation `25`, and applies causal deconvolution verified by CRC32. |
| 07 | `solve_07.py` | **Reversible Loom** — Identifies the 47-bit radius-1 reversible cellular automaton rule (`176`) and cyclic shift (`22`), then rewinds 3,612 exact generations to recover the seed state. |
| 08 | `solve_08.py` | **Packed Oracle** — Reverses unknown 3-byte physical instruction field packing/masks, 16-register export permutation, and 7-opcode VM encoding on `program.bin`, then inverts the entire trace. |
| 09 | `solve_09.py` | **Projection Calc** — Recovers a 6×6 integer tomography grid (`0..3`) with 7 corrupted projection sums by formulating minimum-$L_1$-residual linear programming (`scipy.optimize.linprog`), which naturally ignores sparse outliers unlike $L_2$ least squares. |
| 10 | `solve_10.py` | **Unwritten Parities** — Solves a 63-unknown $\text{GF}(2)$ linear parity system via Gaussian elimination to reconstruct a 13×13 binary image verified by CRC32. |
| 11 | `solve_11.py` | **Nonlinear Parity** — Fits a degree-2 Algebraic Normal Form (ANF) over $\text{GF}(2)$ for each output bit of an 8-bit bijective S-box via RANSAC, then builds the inverse lookup table to decrypt the ciphertext. |
| 12 | `solve_12.py` | **Rational Refraction** — Recovers a degree-5/degree-4 rational function $P(x)/Q(x)$ over $\mathbb{F}_{65537}$ despite 12 corrupted evaluations using linearized Welch–Berlekamp / RANSAC (`P(x) - y Q(x) = 0`). |
| 13 | `solve_13.py` | **Noncommuting Operations** — Recovers per-letter invertible affine cell maps mod `65537` despite 10 faulty probes via RANSAC, then rewinds from the terminal register state. |
| 14 | `solve_14.py` | **Parity-Coupled / Affine Bit Bus** — Recovers a 32-bit invertible affine $\text{GF}(2)$ transformation despite 17 single-bit faults via per-bit RANSAC, then inverts little-endian ASCII ciphertext words. |
| 15 | `solve_15.py` | **Physical Instruction Bus** — Reverses 4-byte physical instruction packing/XOR masks and 4-opcode mapping on a 16-register reversible VM, then runs the program backward. |
| 16 | `solve_16.py` + `p16_solve.c` | **Sparse Quadratic Instrument** — Recovers a 29-term sparse quadratic polynomial over $\mathbb{F}_{257}$ despite 18 false probes using compiled C RANSAC (`p16_solve.c`), achieving $\sim 500\times$ speedup over Python. |
| 17 | `solve_17.py` | **Prism Matrix** — Recovers the 6-channel export wire permutation and $6 \times 6$ $\mathbb{F}_{31}$ affine map (isolating 9 bad calibration IDs), then inverts CBC-chained ciphertext blocks. |
| 18 | `solve_18.py` | **Frozen Recurrence** — Recovers an order-11 linear recurrence over $\mathbb{F}_{65537}$ from traces containing single post-seed faults via RANSAC Hankel systems, then forecasts 32 future residues. |
| 19 | `solve_19.py` | **Spectrum Card** — Demodulates a dual-tone WAV audio transmission with clock-stretch factor `0.975` (`624` samples/symbol) and alternating `624`/`702` symbol durations ($\Delta = 78$), decoding a CRC32-verified base-32 payload. |
| 20 | `solve_20.py` | **Serial Operators** — Infers per-letter affine bijections mod `65537` and rewinds `terminal = 59106` back to `34039`. |
| 21 | — | Decrypting Note 21 with Note 20's answer (`34039`) directly reveals the UTF-8 flag. |

---

## Reproduction

```bash
# Compile C RANSAC accelerator required by Note 16
gcc -O3 solve/p16_solve.c -o /tmp/p16_solve

# Run stage solvers sequentially using solve/notes_helper.py (solve/solve_01.py .. solve/solve_20.py)
```

---

## Flag

```text
BYPASS_CTF{0n3_m0r3_h34r78347}
```
