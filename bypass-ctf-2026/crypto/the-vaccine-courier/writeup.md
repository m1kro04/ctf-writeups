# The Vaccine Courier

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 100 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/The_Vaccine_Courier.dat`](challenge/The_Vaccine_Courier.dat) (`139,188` B binary `VAC4` container) |
| **Solvers** | [`solve/vac_helper.py`](solve/vac_helper.py), [`solve/vac_dispatch.py`](solve/vac_dispatch.py), [`solve/solvers.py`](solve/solvers.py) |
| **Flag** | `BYPASS_CTF{50m3wh3r3_83y0nd_7h3_w4ll}` |

---

## Challenge Description

> A Firefly courier carried a coded medical dispatch toward the hospital, but the terminal was damaged before it arrived. Redundant observations survived alongside damaged symbols and torn sequences. Recovering the communication requires understanding how the sender protected the information before it was lost.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`struct`, `json`, `hashlib`, `hmac`, `zlib`, `base64`, `fractions`, `random`, `itertools`)**: Binary unpacking of the `VAC4` container, HMAC-SHA256 CTR page decryption, finite-field arithmetic ($\text{GF}(2)$, $\mathbb{F}_{31}$, $\mathbb{F}_{257}$, $\mathbb{F}_{65537}$, $\mathbb{F}_{65543}$, $\mathbb{F}_{1000003}$), and arbitrary-precision rational arithmetic.
- **Modular Solver Library ([`solve/solvers.py`](solve/solvers.py) & [`solve/vac_dispatch.py`](solve/vac_dispatch.py))**: Implements Berlekamp–Welch algebraic error correction, Cantor–Zassenhaus polynomial factorization, Tonelli–Shanks / polynomial square roots over prime fields, Viterbi convolutional decoding, RANSAC over finite fields & $\mathbb{Q}$, and triangle-consensus phase synchronization.

---

## Stage 1 — `VAC4` Container & 5 Classical Error-Correcting Codes

### Container Structure
Inspecting the header of [`challenge/The_Vaccine_Courier.dat`](challenge/The_Vaccine_Courier.dat) (`139,188` bytes) shows a 4-byte ASCII magic **`VAC4`**, followed by a 4-byte little-endian length **`139,180`** (`struct.unpack("<4sI", ...)`), wrapping a UTF-8 JSON document containing:
- `records`: 5 independent error-correcting code blocks whose decoded payloads concatenate into a 49-byte (98-hex-character) native token.
- `notebook`: A 22-page encrypted chain (`vac_notes.json`, `137,069` bytes, SHA-256 `bcdfc03967267e90cf0420c41e191c416774f121d73c1d2b74b5d86bbd428274`).

### Why Each Decoder Was Chosen for `records[0..4]`
Because every record has small block dimensions or standard algebraic structure, **exact maximum-likelihood (ML) or bounded-distance algebraic decoding** guarantees exact recovery with zero heuristics:

1. **`records[0]` — Extended Hamming `[8, 4, 4]` (9 payload bytes / 18 nibbles):**
   - Only $2^4 = 16$ codewords exist per nibble. Exhaustive minimum-Hamming-distance lookup against the 16 codewords directly corrects every single-bit error and detects double-bit faults.
2. **`records[1]` — First-Order Reed–Muller $RM(1, 5)$ `[32, 6, 16]` (9 payload bytes):**
   - Minimum distance $d = 16$ corrects up to $\lfloor(16-1)/2\rfloor = 7$ bit flips per 32-bit block. With only $2^6 = 64$ codewords, direct minimum-distance lookup recovers all 6-bit messages instantaneously.
3. **`records[2]` — Arbitrary Linear `[24, 8]` Basis Code (9 payload bytes):**
   - Multiplying all $2^8 = 256$ byte values by the provided $8 \times 24$ binary generator matrix precomputes the complete codebook; nearest-codeword Hamming lookup decodes every byte uniquely.
4. **`records[3]` — Rate-1/2 Convolutional Code with 2 Zero Tail Bits (12 payload bytes):**
   - Because bit errors correlate across sliding constraint windows, blockwise decoding fails. A **4-state Viterbi dynamic-programming decoder** finds the global minimum-Hamming-distance trellis path terminating in state `0`.
5. **`records[4]` — Reed–Solomon Code over $\mathbb{F}_{257}$ (10 payload bytes, degree 9, up to 4 symbol errors):**
   - Using **Berlekamp–Welch decoding** over $\mathbb{F}_{257}$ solves the linear system $Q(x_i) - y_i E(x_i) = 0$ ($\deg E = 4, \deg Q \le 13$), divides $P(x) = Q(x)/E(x)$, and reads the 10 message bytes without testing $\binom{n}{4}$ subsets.

Concatenating all 5 decoded payloads yields the exact 49-byte (98-hex-character) native token unlocking Page 1:
```text
d8bfe0cff663d0af055fb88a36b354ba9c312dc13520e652d1a712acb57fe86bd8794e209d0f1d47ea5cb37f4e5263419e
```

---

## Stage 2 — 22-Page Chained Field Notebook

### Cryptographic Chain Structure
Each page $n \in [1, 22]$ is encrypted using an HMAC-SHA256 counter-mode keystream over zlib-compressed UTF-8 text (implemented in [`solve/vac_helper.py`](solve/vac_helper.py)):
$$\text{key}_n = \text{SHA256}(\text{prev\_answer\_utf8} \parallel \text{salt}), \quad \text{block}_{n,c} = \text{HMAC-SHA256}(\text{key}_n,\ \text{pack}(\text{"!HI"}, n, c))$$
Every decrypted page is verified against its expected SHA-256 digest before proceeding, providing cryptographic proof that every previous answer was 100% exact.

### Complete 22-Page Inventory & Solving Methods

| Page | Puzzle Family | Mathematical / Algorithmic Technique & Why Chosen |
| :-: | --- | --- |
| 01 | **Paired Polynomial Shares ($\mathbb{F}_{65537}$)** | Observations give unordered pairs $\{P(x), Q(x)\}$ with 9 faulty points. Running Berlekamp–Welch on pair sums $S(x) = P(x) + Q(x)$ isolates the 9 bad $x$ values; interpolating $M(x) = P(x)Q(x)$ on clean points and computing the polynomial square root $\sqrt{S^2 - 4M}$ over $\mathbb{F}_{65537}[x]$ separates $P$ and $Q$ cleanly. |
| 02 | **Archive of Echoes (Broken Directory)** | Dual-revision (`A` little-endian / `B` big-endian) whitened RLE + XOR-delta 29-block chain; testing revision encodings per block and verifying `terminal_crc32` and `archive_sha256` reconstructs the full archive. |
| 03 | **Quiet Carrier (DSSS Audio)** | `pilot.i16` exhibits fractional clock drift (`base=3` samples/chip, +1 sample every `p=19`th chip). Cross-correlating against candidate Gold/m-sequence chips locates the sync peak (`start=112`, code `7`, polarity `-1`), followed by column-major deinterleaving and Hamming(7,4) FEC $\rightarrow$ `TXDMUXZFHWYU6C4HWYZHJYDGG4NFJTBU`. |
| 04 | **Broken Telegraph** | Canonical Huffman codebook with 4 erased lengths: enumerating valid Kraft-sum length assignments, 4-lane deinterleaving, and repairing two bit-burst flips verified by CRC32. |
| 05 | **Prism Matrix ($\mathbb{F}_{31}$)** | Consensus voting across noisy probes recovers the 6-channel export wire permutation; RANSAC solves the $6 \times 6$ invertible affine map over $\mathbb{F}_{31}$, which is inverted in CBC mode to decrypt the message. |
| 06 | **Binary Lattice** | 20-bit invertible affine transformation over $\text{GF}(2)$ with per-bit faulty calibration traces. Per-bit RANSAC (`solve_binary_lattice` in `vac_dispatch.py`) samples 21 rows, solves over $\text{GF}(2)$, accepts any row with $\le \text{max\_faults}$ mismatches, then inverts the $20 \times 20$ matrix over $\text{GF}(2)$. |
| 07 | **Field of Mirrors** | Prime modulus recovery (`p = 65543`) from CRT/GCD constraints, affine tag relabeling `(16557, 28441)`, and paired degree-8 polynomial separation via $S(x), M(x)$ and $\sqrt{S^2 - 4M}$. |
| 08 | **Phase Mesh** | 55-node complete graph $K_{55}$ with pairwise phase differences mod `257` and 260 corrupted edges. Because clean triangles satisfy $\Delta_{ij} + \Delta_{jk} \equiv \Delta_{ik} \pmod{257}$, triangle-support consensus isolates all clean edges and BFS recovers node phases. |
| 09 | **Unglossed Register** | Prefix-free variable-length (2–4 char) symbol lexicon inferred across 224 3-symbol compound strings by solving the linear length equations and verifying the reconstructed payload against CRC32. |
| 10 | **Postfix Scriptorium** | Recovers the hidden bijection between 6 printed mnemonics and operations `{ADD, SUB, MUL, XOR, ROL, MIX}` by scoring all $6! = 720$ permutations against noisy calibration traces (tolerating 5 faults). |
| 11 | **Composite Register** | Noisy $6 \times 6$ invertible affine map over $\mathbb{F}_{257}$ recovered by RANSAC over 7-sample subsets and inverted via Gauss–Jordan mod `257`. |
| 12 | **Exponent Ledger** | 8-channel odd discrete logarithms in the multiplicative subgroup of order $65536 = 2^{16}$ mod `65537`, solved directly in $O(16)$ steps via Pohlig–Hellman (bit-by-bit lifting). |
| 13 | **Residue Mirror** | For each prime modulus, solving quadratic/cubic congruence tags selects the valid residue per prime, and the Chinese Remainder Theorem (CRT) lifts them to `34751549723423326287741687504452`. |
| 14 | **Projective Alphabet** | Noisy Möbius transformation $x \mapsto (ax+b)/(cx+d)$ on $\mathbb{P}^1(\mathbb{F}_{257})$: 3-point homogeneous nullspace RANSAC uniquely determines `[a, b, c, d]` up to scaling and inverts the symbol table. |
| 15 | **Root Register** | Monic degree-9 polynomial over $\mathbb{F}_{1000003}$ factored into linear roots using Cantor–Zassenhaus equal-degree splitting ($\gcd(f(x), (x+a)^{(p-1)/2} - 1)$). |
| 16 | **RAID-5 XOR Stripes** | Reconstructs missing data shards via XOR parity across surviving stripe disks and extracts `bytes[256:304]`. |
| 17 | **Reordered Alphabet** | Infers a permuted 32-character Base32 alphabet from framed record invariants and filters authentic records via CRC32. |
| 18 | **Sheared Codebook** | Recovers unknown 7-bit wire permutation and polarity XOR mask wrapping a Hamming(7,4) serializer by matching against calibration codewords, then decodes the stream. |
| 19 | **Perspective Survey** | Noisy 2D projective homography over exact rationals $\mathbb{Q}$ solved via 4-point DLT RANSAC using `fractions.Fraction`, eliminating floating-point drift and recovering exact coordinates `(6, 2)`. |
| 20 | **Integer Lifts** | Reverses an exact arbitrary-precision integer quadratic register step-by-step using `math.isqrt` discriminant checks. |
| 21 | **Erased Stripes** | Degree-5 Reed–Solomon erasure recovery over $\mathbb{F}_{257}$ via Lagrange interpolation on surviving stripe cells $\rightarrow$ `M2HKUW7ZK3YT3KW7JUUZGHLZ9Y42THJBU6RS9A9V7XBB6DQJ`. |
| 22 | **Terminal Page** | Decrypts directly to the plaintext UTF-8 flag. |

---

## Reproduction

- [`solve/vac_helper.py`](solve/vac_helper.py) handles HMAC-SHA256 CTR decryption and SHA-256 verification of each page (`decrypt_vac(n, prev_ans)`).
- [`solve/vac_dispatch.py`](solve/vac_dispatch.py) and [`solve/solvers.py`](solve/solvers.py) contain the algebraic and coding-theory solver functions used to unlock Pages 1–22 sequentially from the Stage 1 native token.

---

## Flag

```text
BYPASS_CTF{50m3wh3r3_83y0nd_7h3_w4ll}
```
