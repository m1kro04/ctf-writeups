# Salt Lake Cipher

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Salt_Lake_Cipher.json`](challenge/Salt_Lake_Cipher.json) (`130.3 KiB`) |
| **Solvers** | [`solve/salt_lake_part2.py`](solve/salt_lake_part2.py), [`solve/salt_lake_solver.py`](solve/salt_lake_solver.py) |
| **Flag** | `BYPASS_CTF{7h3_7ru7h_5urv1v35_7h3_f1r3}` |

---

## Challenge Description

> In the final days of the Firefly hospital, a researcher concealed a confidential report inside an unusual laboratory notebook. The surviving pages contain mathematical observations that appear unrelated, yet each experiment was part of a deliberate sequence. The researcher never wrote the report openly, and the only way to uncover its contents is to understand the experiments they left behind.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

### Flag

`BYPASS_CTF{7h3_7ru7h_5urv1v35_7h3_f1r3}`

---

### Solution Overview

[`challenge/Salt_Lake_Cipher.json`](challenge/Salt_Lake_Cipher.json) is a three-stage sequential cryptographic puzzle chain:

1. **Outer Notebook (`A01`–`A44` → Sealed Archive)**
   - Solved all 44 finite-field algebra, polynomial error-correction, discrete-log, elliptic-curve, matrix, and moment problems in [`solve/salt_lake_solver.py`](solve/salt_lake_solver.py), unlocking each HMAC-SHA256 stream-encrypted page in sequence.
   - Page 45 yielded the archive token `168da72a4b6efa03db08f3aa2f702b6edb52bb6542a130f52df0eb9a2c4a1c61`, which XOR-decrypted and zlib-inflated `sealed_archive` to `restored_salt_lake.json` (SHA-256 verified: `2c8cbca4cab5f540c05d92cd1369e8055dec0e80f2334189f180895989cfa0db`).

2. **FC9 Instrument (Initial Dispatch Recovery)**
   - Recovered the bench modulus `p = 65539` from pairwise GCDs of the noisy `(a*b + c - r)` bench rows (15/18 clean).
   - Recovered the affine `tag(x)` and `export(y)` calibrations for both streams, ran Berlekamp–Welch decoding on `S(x) = A(x) + B(x)` (deg 9) and `P(x) = A(x) * B(x)` (deg 18) with 7 corrupted rows per stream, factored `S(x)^2 - 4 P(x)` over `F_65539` to recover the four degree-9 polynomials, and unpacked their `u16be` coefficients with CRC32 validation to obtain the initial dispatch:
     `DISPATCH-7273EA76C863A0149C0EB719A07BD38D95FB37F7FB16FD30`.

3. **Inner Archive (`Folios 1–18` → Terminal Entry 19)**
   - Chained SHAKE256 + zlib decryption across all 18 folios (36 cryptograms covering noisy affine/ring/quadratic/polynomial systems, Hamming/convolutional/Viterbi/Huffman/arithmetic decoding, GF(2) lattices & T-functions, CRT error correction, CYK parsing, and exact integer lifts) in [`solve/salt_lake_part2.py`](solve/salt_lake_part2.py).
   - Decrypting terminal entry 19 with Folio 18's answers revealed the flag: `BYPASS_CTF{7h3_7ru7h_5urv1v35_7h3_f1r3}`.

---

## Reproduction

```bash
python3 solve/salt_lake_solver.py && python3 solve/salt_lake_part2.py
```
