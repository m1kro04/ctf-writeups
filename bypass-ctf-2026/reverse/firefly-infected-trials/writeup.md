# Firefly Infected Trials

| Field | Value |
| --- | --- |
| **Category** | Reverse Engineering / Logic & Circuits |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Firefly_Infected_Trials.json`](challenge/Firefly_Infected_Trials.json) |
| **Solvers** | [`solve/ff_helper.py`](solve/ff_helper.py), [`solve/ff2_helper.py`](solve/ff2_helper.py), [`solve/solvers.py`](solve/solvers.py), [`solve/ransac29.c`](solve/ransac29.c) |
| **Flag** | `BYPASS_CTF{7h3_1mp05518l3_m4ch1n3_dr34m3d}` |

---

## Challenge Description

> Beneath the abandoned Firefly hospital, researchers left a notebook documenting a succession of experiments involving an unfamiliar device. Some observations describe its internal behavior, while others record incomplete results from earlier trials. The notebook appears to follow a deliberate progression, with the outcome of one experiment necessary to understand another. Its final pages may reveal what the researchers discovered.
>
> Flag format: `BYPASS_CTF{...}`

---

## Layer 1 — 33 Logic, Circuit & Automaton Trials (`L01–L33` → Page 34 Token)

Each page in `Firefly_Infected_Trials.json` is encrypted via `SHA3-256(SHA256(canonical_json(prev_result)) || nonce || ctr_u32be)` and verified against its SHA-256 digest.

- **`L01–L03`, `L05`, `L10–L11`:** Noisy gate, input-wiring, and MUX truth-table inference.
- **`L04`:** Bit-parallel meet-in-the-middle search over reversible logic gates.
- **`L06`–`L08`:** Exact ROBDD level counting, exact circuit reliability probability, and minimal Sum-of-Products (SOP) minimization.
- **`L09`, `L15`, `L30`:** SAT solving, weighted `#SAT` model counting, and backbone variable extraction.
- **`L12`–`L14`:** Comparator network reversal, $\text{GF}(2)[t]$ polynomial inversion, and monotone operator fixed-point computation.
- **`L16`–`L18`, `L32`:** Transport-delay waveform simulation; noisy affine, parity, and majority-gate calibration.
- **`L19`–`L21`:** Minimum hitting set, maximum independent set, and inverse Walsh–Hadamard transform.
- **`L22`–`L26`:** 9-bit LFSR tap recovery, stuck-at fault propagation, permutation cycle decomposition, Moore automaton distinguishing sequences, and toggle sensitivity.
- **`L27`–`L29`, `L31`, `L33`:** Probe column matching, Hamming weight/distance distributions, affine orbit lengths, DFA word counting via matrix exponentiation, and parity compatibility.

Page 34 yielded the archive token `29f14f58e2172cf056fd421ac309230a2667ddba48e239d087505d3788d1dbbd`, unlocking `sealed_archive` via HMAC-SHA256 CTR + `zlib` (`sha256: 36d5b045...26d18df`).

---

## Layer 2 — `GF(2)` Dispatch & 20-Batch Archive (`domain = "IL"`)

Inverting the $64 \times 64$ $\text{GF}(2)$ observation matrix recovered the 57-byte CRC32-verified dispatch:
```text
DISPATCH-5046693F11014701A87C8C3F8CB592D3EEE7A8B38E13A2AA
```

Batches `1..19` were sequentially decrypted using `SHAKE256("IL" || seq_u32be || prev_answers_lf)` + `zlib`:

| Batch | Case 0 | Case 1 |
| :---: | --- | --- |
| 01 | Reversible Loom | Unwritten Parities |
| 02 | Parity Cathedral: Twin Choirs | Latent Channel |
| 03 | Clockwork Oracle: Scrambled Register Bus | Predicate Machine |
| 04 | Ivory Mosaic: Missing Runs | Adjacent Powers |
| 05 | Twofold Inventory | Coupled Placement |
| 06 | Sealed Cargo | Halfword Machine |
| 07 | Residue Chronicle | Packed Oracle |
| 08 | Network Projection | Fragmented Seating |
| 09 | Postfix Scriptorium | Cipher Cages |
| 10 | Physical Instruction Bus | Sheared Codebook |
| 11 | Sparse Quadratic Instrument | Weighted Syntax |
| 12 | Triangular Function | Interference Spectrum |
| 13 | Mutual Preference | Projection Calc |
| 14 | State Bus | Binary Lattice |
| 15 | Polyform Foundry | Ghost Instrument: Coupled Sensors |
| 16 | Serial Operators | Integer Lifts |
| 17 | Parity-Coupled Permutation | Subset Transcript |
| 18 | Fracture Plane | Balanced Severance |
| 19 | Nonlinear Parity | Rotated Bit Bus |

Decrypting terminal Record 20 with Batch 19's answers revealed the flag.

---

## Flag

```text
BYPASS_CTF{7h3_1mp05518l3_m4ch1n3_dr34m3d}
```
