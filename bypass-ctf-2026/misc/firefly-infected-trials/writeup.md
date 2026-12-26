# Firefly Infected Trials

| Field | Value |
| --- | --- |
| **Category** | Miscellaneous |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Firefly_Infected_Trials.json`](challenge/Firefly_Infected_Trials.json) (`310,588` B multi-layer JSON archive) |
| **Solvers** | [`solve/ff_helper.py`](solve/ff_helper.py), [`solve/ff2_helper.py`](solve/ff2_helper.py), [`solve/solvers.py`](solve/solvers.py), [`solve/ransac29.c`](solve/ransac29.c) |
| **Flag** | `BYPASS_CTF{7h3_1mp05518l3_m4ch1n3_dr34m3d}` |

---

## Challenge Description

> Beneath the abandoned Firefly hospital, researchers left a notebook documenting a succession of experiments involving an unfamiliar device. Some observations describe its internal behavior, while others record incomplete results from earlier trials. The notebook appears to follow a deliberate progression, with the outcome of one experiment necessary to understand another. Its final pages may reveal what the researchers discovered.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`json`, `hashlib`, `hmac`, `struct`, `zlib`, `base64`, `fractions`, `itertools`, `collections`, `random`)**: Used across [`solve/ff_helper.py`](solve/ff_helper.py) (Layer 1 `SHA3-256` CTR decryptor), [`solve/ff2_helper.py`](solve/ff2_helper.py) (Layer 2 `SHAKE256("IL" ...)` decryptor), and [`solve/solvers.py`](solve/solvers.py) for Boolean circuits, ROBDDs, exact probability arithmetic, SAT / `#SAT` / backbone solvers, Walsh–Hadamard transforms, Moore/DFA automata, and finite-field coding solvers.
- **C (`gcc -O3`) — [`solve/ransac29.c`](solve/ransac29.c)**: Written specifically to accelerate Batch 11 (`Sparse Quadratic Instrument`), where recovering a 29-term quadratic polynomial over $\mathbb{F}_{257}$ under sparse calibration faults requires tens of thousands of $29 \times 29$ finite-field Gaussian eliminations — solving in milliseconds in C instead of minutes in Python.

---

## Layer 1 — 33 Chained Logic, Circuit & Automaton Trials (`L01–L33` → Page 34)

### Cryptographic Chain Structure
In [`challenge/Firefly_Infected_Trials.json`](challenge/Firefly_Infected_Trials.json), Experiment `L01` (`first_experiment`) is provided in plaintext, while `sealed_experiments` (`2..34`) are chained using a **SHA3-256 counter-mode stream** keyed from the compact canonical JSON of the previous trial's exact result (`ff_helper.py`):
$$\text{key}_n = \text{SHA256}(\text{canonical\_json}(\text{result}_{n-1})), \quad \text{block}_{n,c} = \text{SHA3-256}(\text{key}_n \parallel \text{nonce}_n \parallel \text{u32be}(c))$$
Every decrypted page is verified against its expected SHA-256 `digest`.

### Complete `L01–L33` Experiment Inventory & Solving Methods

| ID | Official Record Title | Technical Problem & Exact Solving Method |
| :-: | --- | --- |
| `L01` | **Anonymous gate bench** | 9 primary inputs; recover unknown 2-input gate op (`AND, OR, XOR, NAND, NOR, XNOR`) per node despite 13 faulty probe cells via per-node minimum-mismatch scoring. |
| `L02` | **Unlabeled circuit inputs** | Known gate ops, unknown pair of distinct primary inputs per output with 9 faulty probes; test all $\binom{n}{2}$ input pairs per gate to minimize probe error count. |
| `L03` | **Opaque combinational module** | 7 internal gates have unknown ops in `{AND, OR, XOR, XNOR}`, only tapped outputs observed; backtrack/prune over $4^7 = 16{,}384$ assignments using vectorized bit-parallel simulation across all test vectors simultaneously. |
| `L04` | **Unordered reversible gates** | 9 reversible `CNOT`/`TOFFOLI` gates executed once in unknown order; **bit-parallel 4+5 Meet-in-the-Middle** (hash forward 4-gate states, meet inverse 5-gate states) avoids $9! = 362{,}880$ full simulations. |
| `L05` | **Faulted controller** | Nominal circuit has exactly 2 corrupted gate labels; enumerate all $\binom{G}{2} \times 5^2$ two-gate substitutions with bit-parallel evaluation. |
| `L06` | **Decision register** | 9-variable Boolean truth vector (MSB-first); construct canonical **Reduced Ordered Binary Decision Diagram (ROBDD)** via memoized unique-table reduction and count nodes per level. |
| `L07` | **Signal reliability** | Independent primary inputs with $p_i = n_i/10$ and reconvergent fanout (so naive gate-by-gate independence fails!); compute exact rational probability `[num, den]` via Shannon/ROBDD decomposition with `fractions.Fraction`. |
| `L08` | **Minimal sum of products** | 5-variable Boolean function with don't-cares; **Quine–McCluskey** prime implicant generation + Petrick / exact-cover search for minimum product-term count and literals. |
| `L09` | **Safety interlock** | CNF SAT with fixed assignments; DPLL/unit-propagation backtracking finds the complete satisfying 0/1 vector. |
| `L10` | **Three-valued gate bank** | Ternary logic (`MIN, MAX, ADD3, MUL3, SUB3, EQ`) with known wires and 10 faulty output cells; select the operation minimizing disagreements per gate. |
| `L11` | **Unlabeled multiplexers** | Each output is `MUX(c, a, b)` for distinct inputs `a, b, c` with 12 noisy cells; search all ordered triples `(a, b, c)` per output for minimum Hamming error. |
| `L12` | **Comparator memory** | Sorting/comparator network recording only swap bits and terminal cell values; replay comparators in reverse, swapping back whenever `swap_bit == 1`. |
| `L13` | **Carryless cell bus** | Multiplication modulo irreducible binary polynomial in $\text{GF}(2)[t]$; compute multiplicative inverse of the kernel via Extended Euclidean Algorithm in $\text{GF}(2)[t]$. |
| `L14` | **Stable interlock states** | Synchronous monotone Boolean network (`AND`/`OR` + pinned cells); by Knaster–Tarski, iterate from all-`0` to converge to **least fixed point** and from all-`1` to **greatest fixed point**. |
| `L15` | **Weighted interlock count** | Exact weighted `#SAT` over CNF clauses; component-decomposed recursive DPLL with memoized subproblem caching computes exact integer weight sum. |
| `L16` | **Transport-delay waveform** | Event-driven discrete-time digital simulator applying simultaneous transitions in insertion order and scheduling downstream gate delays in a min-heap priority queue. |
| `L17` | **Threshold cell calibration** | Integer affine accumulators $w \cdot x + b$ where 12 probe cells are off by $\pm 1$; exact integer RANSAC over 10-row subsets verifies all residuals $\in \{-1, 0, +1\}$ with exact count 12. |
| `L18` | **Corrupted parity cell** | Boolean parity function $\text{parity}(x \land m) \oplus b$ with 13 corrupted rows; exact enumeration over all $2^8 \times 2 = 512$ `(m, b)` candidates picks the unique pair with 13 mismatches. |
| `L19` | **Emergency contacts** | Weighted **Minimum Hitting Set** breaking ties by smallest bitmask; branch-and-bound with frequency/cost lower bounds. |
| `L20` | **Mutually exclusive switches** | **Maximum Weight Independent Set** with smallest-mask tie-breaking; Bron–Kerbosch / branch-and-bound with vertex-ordering pruning. |
| `L21` | **Signed Boolean spectrum** | Given all Walsh–Hadamard coefficients $W[m] = \sum_x (-1)^{f(x) \oplus \langle x, m\rangle}$, invert directly via the fast inverse Walsh–Hadamard Transform ($f(x) = \frac{1}{2}(1 - 2^{-n}\sum_m W[m] \cdot (-1)^{\langle x,m\rangle})$). |
| `L22` | **Unknown shift recurrence** | 9-bit right-shift LFSR with unknown initial state and feedback tap mask `m`; solve linear recurrence over $\text{GF}(2)$ (or exhaustive $512 \times 512$ check in milliseconds). |
| `L23` | **Single-fault propagation** | Evaluate nominal circuit, then for each wire sequentially flip and hold its value while recomputing downstream gates in topological order to measure stuck-at-fault outputs. |
| `L24` | **Switch permutation cycles** | Compose permutations $B \circ A$ and decompose into disjoint cycles, returning sorted cycle lengths. |
| `L25` | **Distinguishing sequences** | Moore automaton; BFS over product-state graph `(s1, s2)` finds the lexicographically shortest binary distinguishing word for every unordered pair of states. |
| `L26` | **Toggle sensitivity** | Boolean function in ANF (XOR of monomials); for each input wire $i$, compute the Boolean derivative $\partial f / \partial x_i$ (all monomials containing $i$, dropping $i$) and count its truth-table weight. |
| `L27` | **Probe column assignment** | Known circuit whose probe output columns were permuted; simulate nominal outputs across all probes and match each observed column to its smallest matching output wire index. |
| `L28` | **Hamming interconnect** | Compute exact pairwise bit-disagreement counts `(a ^ b).bit_count()` across 10-bit cell integers. |
| `L29` | **Affine latch orbit** | Simultaneous $\text{GF}(2)$ affine state transition $s' = Ms \oplus b$; trace orbit with a visited-state dictionary to find `[first_repeated_state, earliest_index, cycle_length]`. |
| `L30` | **Backbone interlocks** | CNF SAT backbone extraction: find one model, then test opposite assignment of every variable with a SAT solver to classify always-true and always-false backbone bitmasks. |
| `L31` | **Automaton word counts** | DFA over `{0, 1, 2}`; propagate state-count vector $v_{k} = v_{k-1} T \pmod{M}$ for lengths $1..45$ (exact matrix-vector multiplication). |
| `L32` | **Noisy majority calibration** | Each cell outputs `1` iff active group wires $\ge \theta$; evaluate candidate thresholds per cell to minimize weighted mismatches with recorded observations. |
| `L33` | **Parity compatibility** | Constraints `bit[a] ^ bit[b] == v`; 2-color connected components via BFS/Union-Find to detect contradictions or enumerate all $2^c$ satisfying bitmasks in ascending order. |

Decrypting Page 34 (`ff_34.txt`) yielded the exact 64-hex archive token:
```text
29f14f58e2172cf056fd421ac309230a2667ddba48e239d087505d3788d1dbbd
```
Unlocking `sealed_archive` via `HMAC-SHA256(SHA256(token), nonce || ctr_u32be)` (`nonce = 270bccfaba391255da19fc1c8574787a`) + `zlib` yielded `ff_archive.json` (`245,156` bytes, SHA-256 `36d5b0457e6809333fbfdfa32872a657e3f67f8c1e3156fd4bb3adc5d26d18df`).

---

## Layer 2 — `GF(2)` Dispatch Matrix & 20-Batch Chained Archive (`domain = "IL"`)

1. **Inverting the $64 \times 64$ $\text{GF}(2)$ Observation Matrix:** Using Gaussian elimination over $\text{GF}(2)$ on the calibration observations inside `ff_archive.json` recovered the 57-byte CRC32-verified dispatch anchor:
   ```text
   DISPATCH-5046693F11014701A87C8C3F8CB592D3EEE7A8B38E13A2AA
   ```
2. **20-Batch `SHAKE256("IL" ...)` Archive (`ff2_helper.py`):** Each batch $i \in [1, 20]$ decrypts via `SHAKE256("IL" || u32be(i) || prev_answers_lf)` + `zlib`:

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
| 11 | Sparse Quadratic Instrument (`ransac29.c`) | Weighted Syntax |
| 12 | Triangular Function | Interference Spectrum |
| 13 | Mutual Preference | Projection Calc |
| 14 | State Bus | Binary Lattice |
| 15 | Polyform Foundry | Ghost Instrument: Coupled Sensors |
| 16 | Serial Operators | Integer Lifts |
| 17 | Parity-Coupled Permutation | Subset Transcript |
| 18 | Fracture Plane | Balanced Severance |
| 19 | Nonlinear Parity | Rotated Bit Bus |

### Key Layer-2 Solver Highlights
- **C RANSAC Accelerator ([`solve/ransac29.c`](solve/ransac29.c)):** Used for Batch 11 (`Sparse Quadratic Instrument`) to sample 29 probes mod `257` and run ultra-fast modular Gaussian elimination until locating the fault-free polynomial.
- **Weighted Grammar Parsing (`Weighted Syntax`):** Exact **CYK dynamic programming** computing the minimum-weight derivation tree over a weighted context-free grammar.
- **Combinatorial Optimization (`Coupled Placement`, `Cipher Cages`, `Interference Spectrum`, `Mutual Preference`, `Balanced Severance`, `Sealed Cargo`, `Polyform Foundry`, `Ivory Mosaic`, `Subset Transcript`, `Twofold Inventory`):** Solved via exact MILP / branch-and-bound / Meet-in-the-Middle / bitmask line-DP.
- **Reversible Machines & Finite-Field Algebra (`Scrambled Register Bus`, `Halfword Machine`, `Packed Oracle`, `Physical Instruction Bus`, `Predicate Machine`, `State Bus`, `Reversible Loom`, `Parity Cathedral`, `Binary Lattice`, `Nonlinear Parity`, `Rotated Bit Bus`):** Wire-permutation voting, reverse VM execution, Berlekamp–Welch + polynomial square root, and per-bit $\text{GF}(2)$ RANSAC.

Decrypting terminal Record 20 with Batch 19's answers revealed the flag.

---

## Reproduction

```bash
# Compile C RANSAC accelerator for Layer 2 Batch 11
gcc -O3 solve/ransac29.c -o /tmp/ransac29

# Layer 1 decryption helper: solve/ff_helper.py
# Layer 2 decryption helper: solve/ff2_helper.py (with solve/solvers.py)
```

---

## Flag

```text
BYPASS_CTF{7h3_1mp05518l3_m4ch1n3_dr34m3d}
```
