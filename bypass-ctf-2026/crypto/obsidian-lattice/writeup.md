# Obsidian Lattice

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 200 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Obsidian_Lattice.json`](challenge/Obsidian_Lattice.json) (`1.63 MiB`) |
| **Solvers** | [`solve/qap_solve.cpp`](solve/qap_solve.cpp), [`solve/solver.py`](solve/solver.py) |
| **Flag** | `BYPASS_CTF{obsidian_lattice_585116ffe1087faf5185db9c00b2f23a}` |

---

## Challenge Description

> The Fireflies concealed the results of a failed expedition in the records of an isolated research facility. Years later, the archive has resurfaced.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

### Flag

`BYPASS_CTF{obsidian_lattice_585116ffe1087faf5185db9c00b2f23a}`

### Summary of Solution

1. **Initial Dispatch Recovery (`FC9` header in [`challenge/Obsidian_Lattice.json`](challenge/Obsidian_Lattice.json)):**
   - Recovered the prime modulus $p = 65539$ from consensus across the `bench` records (15/18 clean, 3 faulty).
   - Recovered the per-stream affine `tag` and `export` calibrations mod $65539$ (discarding corrupted calibration points).
   - Applied Berlekamp–Welch decoding to each stream's sum polynomial $S(x) = P(x) + Q(x)$ (degree 9) and product polynomial $M(x) = P(x)Q(x)$ (degree 18) with 7 corrupted samples each, took the polynomial square root of $S(x)^2 - 4M(x)$ over $\mathbb{F}_{65539}[x]$ to recover the four degree-9 polynomials, and unpacked the big-endian `u16` coefficients (verified by CRC32) to recover the initial dispatch:
     `DISPATCH-5A8F7C43DF5FAB6B4A1B5560EFD573BBFCB4A3488276062B`

2. **55-Entry Chained Archive (`archive.entries`):**
   - Decrypted each entry $i \in \{1, \dots, 55\}$ using `XOR SHAKE256("OL" || u32be(i) || previous)` followed by `zlib` inflation, where `previous` is the newline-joined canonical answers from folio $i-1$.
   - Implemented automated solvers in [`solve/solver.py`](solve/solver.py) (with a C++ branch-and-bound QAP helper [`solve/qap_solve.cpp`](solve/qap_solve.cpp)) covering all 94 distinct cryptogram types across Folios 1–54 (covering coding theory, finite-field/ring linear algebra, MILP/combinatorial optimization, dynamic programming, automata/VM reversal, DSP spread-spectrum demodulation, nonograms, jigsaw/polyform exact cover, De Bruijn assembly, linguistic morphology, and BWT/MTF/Huffman/arithmetic decoding).
   - Solving Folio 54 (`Mosaic of Salt: Damaged Tesserae` and `Stripe Morgue`) decrypted Entry 55/55 containing the flag.

---

## Reproduction

```bash
g++ -O3 solve/qap_solve.cpp -o solve/qap_solve && python3 solve/solver.py
```
