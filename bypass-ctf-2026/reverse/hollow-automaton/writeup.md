# Hollow Automaton

| Field | Value |
| --- | --- |
| **Category** | Reverse Engineering |
| **Points** | 200 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Hollow_Automaton.cvm`](challenge/Hollow_Automaton.cvm) (`1,652,222` B binary `CVM3` TLV container) |
| **Solvers** | [`solve/decode_cvm3.py`](solve/decode_cvm3.py), [`solve/cvm.py`](solve/cvm.py), `solve/solve_01.py`–`solve_47.py`, [`solve/auto_finish.py`](solve/auto_finish.py), [`solve/cpp/`](solve/cpp/) (`9` C++ solvers), [`solve/answers.json`](solve/answers.json) |
| **Flag** | `BYPASS_CTF{hollow_automaton_02be89f94ee7acaa85671ca7c3b50e9f}` |

---

## Challenge Description

> An abandoned FEDRA controller still holds the remnants of its final operation. Its operator disappeared before the system could be shut down.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`struct`, `hashlib`, `zlib`, `json`, `numpy`, `sympy`, `z3`, `PIL`)**:
  - [`solve/decode_cvm3.py`](solve/decode_cvm3.py): Parses the outer `CVM3` binary TLV container, recovers the obfuscated assembler, export wire map, and VM opcode table, and rewinds `6,500` instructions to recover the Stage 1 dispatch.
  - [`solve/cvm.py`](solve/cvm.py): `SHAKE256("HA" ...)` stream decryptor, `CVM4` TLV parser (`SPEC`/`DATA`), and verification harness storing verified answers in [`solve/answers.json`](solve/answers.json).
  - **`z3` & `sympy`**: Used for exact SAT/SMT combinatorial constraints (e.g., Killer Latin Squares, stability/scheduling constraints) and symbolic/finite-field algebra.
  - **`Pillow` (`PIL`) & `numpy`**: Used for damaged jigsaw/image forensics (`Mosaic of Salt`, `Serpentine Film`, `Glass Orchard`) and DSP/tomography linear algebra.
- **9 Compiled C++17 (`g++ -O3`) Accelerators in [`solve/cpp/`](solve/cpp/)**: Written whenever Python search loops hit exponential bottlenecks on NP-hard or high-iteration stages:
  1. [`solve/cpp/qap.cpp`](solve/cpp/qap.cpp) — Exact branch-and-bound solver for **Coupled Placement** (Quadratic Assignment Problem).
  2. [`solve/cpp/balcut.cpp`](solve/cpp/balcut.cpp) — Exact branch-and-bound minimum-cut balanced partitioner for **Balanced Severance**.
  3. [`solve/cpp/col4.cpp`](solve/cpp/col4.cpp) — Exact minimum-cost 4-coloring branch-and-bound for **Interference Spectrum**.
  4. [`solve/cpp/jobshop.cpp`](solve/cpp/jobshop.cpp) — Exact makespan + lexicographic job-shop scheduler for **Factory Interlock**.
  5. [`solve/cpp/knap3d.cpp`](solve/cpp/knap3d.cpp) — 3D constrained knapsack branch-and-bound for **Threefold Budget**.
  6. [`solve/cpp/labyrinth.cpp`](solve/cpp/labyrinth.cpp) — High-speed state-space Dijkstra with lexicographic tie-breaking for **Locked Circuit: Clockwork Labyrinth**.
  7. [`solve/cpp/mitm34.cpp`](solve/cpp/mitm34.cpp) — 17/17 Meet-in-the-Middle with popcount buckets for **Subset Transcript**.
  8. [`solve/cpp/pendulum.cpp`](solve/cpp/pendulum.cpp) — Fast period/phase search for **Black Pendulum: Phantom Clock**.
  9. [`solve/cpp/ransac257.cpp`](solve/cpp/ransac257.cpp) — High-throughput $29 \times 29$ $\mathbb{F}_{257}$ Gaussian elimination RANSAC for **Sparse Quadratic Instrument**.

---

## Stage 0 — Reverse Engineering the Outer `CVM3` Reversible Virtual Machine

Inspecting [`challenge/Hollow_Automaton.cvm`](challenge/Hollow_Automaton.cvm) (`1,652,222` bytes) reveals magic **`CVM3`** followed by 7 big-endian TLV chunks (`type:4s | len:u32be | payload`):

| Chunk | Size | Role |
| --- | ---: | --- |
| `HEAD` | `383` B | Architecture metadata: 80 unsigned byte cells mod 256, 7 reversible ops (`XOR`, `ADD`, `ROL`, `SWAP`, `MIX`, `MUL`, `XORMIX`), initial frame layout `CV\|length:u8\|data\|crc32be\|padding`. |
| `ASMB` | `288` B | 48 `(logical[3], physical[3])` assembler calibration pairs (with 5 corrupted rows). |
| `TRCE` | `17,165` B | 100 compound execution traces (`count:u8, before[80], physical[3*count], export[80]`). |
| `PROG` | `19,500` B | `6,500` 3-byte physical VM instructions executed on the initial frame. |
| `TERM` | `80` B | Exported terminal 80-byte register state after executing `PROG`. |
| `ARCI` | `418` B | Archive index (`domain = "HA"`, `count = 55`, `SHAKE256` KDF spec). |
| `ARCV` | `1,614,328` B | 55 `u32be` length-prefixed encrypted `CVM4` archive records. |

### Exact Recovery Steps ([`solve/decode_cvm3.py`](solve/decode_cvm3.py))
1. **Assembler De-obfuscation (Outlier-Tolerant Field Matching):** Testing all $3! = 6$ byte permutations between `logical = (op, a, b)` and `physical = (p0, p1, p2)` across the 48 `ASMB` rows shows that **43/48 rows** (all except intentionally corrupted indices `0, 11, 22, 33, 44`) agree identically on a single permutation + XOR key:
   $$p_0 = b \oplus \text{0x9f}, \quad p_1 = a \oplus \text{0xa3}, \quad p_2 = \text{op} \oplus \text{0x5c}$$
2. **Export Bus Permutation & Mask Recovery (Majority Voting):** For every cell $i \in [0, 79]$ untouched by a trace's instructions, `export[j] ^ before[i]` equals the constant `mask[j]` whenever `perm[j] == i`. Taking the modal `(i, mask)` across all 100 traces uniquely recovers the entire bijective export transform `export[j] = after[perm[j]] ^ mask[j]` with zero ambiguity.
3. **Opcode Identification:** Un-exporting every trace's terminal state and matching isolated/compound instruction effects uniquely identifies all 7 reversible opcodes (**100/100 traces verified**):
   - `0: ROL` (`cell[a] = rol8(cell[a], b & 7)` — inverse `ror8`)
   - `1: ADD` (`cell[a] = (cell[a] + b) & 0xff` — inverse `SUB`)
   - `2: MUL` (`cell[a] = (cell[a] * (2*b + 1)) & 0xff` — inverse multiply by `(2*b + 1)^(-1) mod 256`)
   - `3: MIX` (`cell[a] = (cell[a] + cell[b]) & 0xff` — inverse subtract `cell[b]`)
   - `4: XOR` (`cell[a] ^= b` — self-inverse)
   - `5: XORMIX` (`cell[a] ^= cell[b]` — self-inverse)
   - `6: SWAP` (`swap(cell[a], cell[b])` — self-inverse)
4. **Rewinding `PROG` (6,500 Instructions):** Un-exporting `TERM` and executing the inverse of all `6,500` instructions in strict reverse order reconstructs the 80-byte initial frame (`CV`, length `57`, CRC32 verified):
   ```text
   DISPATCH-152035707A662EA746BBDF89044EC6E2688DB81D7845FC40
   ```

---

## Stages 1–54 — Chained `CVM4` Gauntlet (108 Sub-Puzzles)

Each stage $i \in [1, 55]$ decrypts `ARCV[i-1]` via `SHAKE256("HA" || u32be(i) || prev_answers_utf8)` + `zlib` into a `CVM4` container holding two `SPEC`/`DATA` TLV sub-puzzles. Stages `01..47` cover all unique puzzle families (`solve_01.py`–`solve_47.py`), and Stages `48..54` repeat earlier puzzle families handled automatically by [`solve/auto_finish.py`](solve/auto_finish.py).

| Stage | Solver | Record 0 | Record 1 |
| :---: | --- | --- | --- |
| 01 | `solve_01.py` | Ivory Mosaic: Missing Runs | Blackout Timetable |
| 02 | `solve_02.py` | Copper Ledger: Split Settlement | Exponent Ledger |
| 03 | `solve_03.py` + `ransac257.cpp` | Physical Instruction Bus | Sparse Quadratic Instrument |
| 04 | `solve_04.py` | Last Logbook: Anonymous Media | Network Projection |
| 05 | `solve_05.py` | Adjacent Powers | Reservoir Relay |
| 06 | `solve_06.py` | Causal Order | Mosaic of Salt: Damaged Tesserae |
| 07 | `solve_07.py` | Polyform Foundry | Overlapping Export |
| 08 | `solve_08.py` | Hidden Dendrite | Residue Chronicle |
| 09 | `solve_09.py` | Textile Codec | Projection Calc |
| 10 | `solve_10.py` | Two Half-Rounds | Rational Refraction |
| 11 | `solve_11.py` + `pendulum.cpp` | Quiet Carrier: Overlapping Frames | Black Pendulum: Phantom Clock |
| 12 | `solve_12.py` | Broken Telegraph: Lost Codebook | Trellis Echo |
| 13 | `solve_13.py` | Unwritten Parities | Triangular Function |
| 14 | `solve_14.py` | Circular Multiplication | Postfix Scriptorium |
| 15 | `solve_15.py` | Drift Register | State Bus |
| 16 | `solve_16.py` | Serial Operators | Serpentine Film |
| 17 | `solve_17.py` | Root Register | Frozen Recurrence |
| 18 | `solve_18.py` | Residue Mirror | Trajectory Forge |
| 19 | `solve_19.py` | Fractional Press | Twofold Inventory |
| 20 | `solve_20.py` | Glass Orchard: False Plates | Sable Grammar: Fractured Dialects |
| 21 | `solve_21.py` | Feedback Cell | Mutual Preference |
| 22 | `solve_22.py` + `qap.cpp` | Coupled Placement | Parity Cathedral: Twin Choirs |
| 23 | `solve_23.py` | Scarred Inscription | Binary Lattice |
| 24 | `solve_24.py` | Carry Cipher | Nonlinear Parity |
| 25 | `solve_25.py` | Integer Lifts | Archive of Echoes: Broken Directory |
| 26 | `solve_26.py` | Composite Register | Congruence Matrix |
| 27 | `solve_27.py` | Mixed Radix | Single-Pass Itinerary |
| 28 | `solve_28.py` | Weighted Syntax | Phase Mesh |
| 29 | `solve_29.py` | Unglossed Register | Split Codeword |
| 30 | `solve_30.py` + `knap3d.cpp` | Threefold Budget | Fracture Plane |
| 31 | `solve_31.py` | Column Cipher | Predicate Machine |
| 32 | `solve_32.py` | Feedback Alphabet | Ghost Instrument: Coupled Sensors |
| 33 | `solve_33.py` | Sequence Alignment | Clockwork Oracle: Scrambled Register Bus |
| 34 | `solve_34.py` + `balcut.cpp` | Sheared Codebook | Balanced Severance |
| 35 | `solve_35.py` + `mitm34.cpp` | Subset Transcript | State Echo |
| 36 | `solve_36.py` + `col4.cpp` | Cipher Cages | Interference Spectrum |
| 37 | `solve_37.py` | Spectrum Card | Halfword Machine |
| 38 | `solve_38.py` + `jobshop.cpp` | Factory Interlock | Noncommuting Operations |
| 39 | `solve_39.py` | Resonance Kernel | Anonymous Scans |
| 40 | `solve_40.py` | Numbered Shares | Packed Oracle |
| 41 | `solve_41.py` | Rotated Bit Bus | Stripe Morgue |
| 42 | `solve_42.py` | Projective Alphabet | Field of Mirrors |
| 43 | `solve_43.py` | Latent Channel | Reversible Loom |
| 44 | `solve_44.py` | Fragmented Seating | Red Dispatch: Shared Rig |
| 45 | `solve_45.py` + `labyrinth.cpp` | Relative Datum | Locked Circuit: Clockwork Labyrinth |
| 46 | `solve_46.py` | Phantom Choir: Detuned Pilot | Interaction Ghost |
| 47 | `solve_47.py` | Matching Vault | Prism Matrix |
| 48 | `auto_finish.py` | Causal Order | Circular Multiplication |
| 49 | `auto_finish.py` | Ghost Instrument: Coupled Sensors | Stripe Morgue |
| 50 | `auto_finish.py` | Balanced Severance | Two Half-Rounds |
| 51 | `auto_finish.py` | Parity Cathedral: Twin Choirs | Factory Interlock |
| 52 | `auto_finish.py` | Projective Alphabet | Glass Orchard: False Plates |
| 53 | `auto_finish.py` | Split Codeword | Overlapping Export |
| 54 | `auto_finish.py` | Copper Ledger: Split Settlement | Fractional Press |

### Why Key Sub-Puzzles Needed Specialized Algorithms
- **7×7 Damaged PPM Jigsaw (`Mosaic of Salt`):** Border-color dissimilarity matrix across 4 rotations per tile + edge-locked greedy/backtracking assembly to handle damaged corners.
- **24×24 Damaged Nonogram (`Ivory Mosaic`):** Bitmask line-DP with erased run constraints + quadrant/diagonal counts converges without blind search.
- **Noisy 2-Round / Feistel / Polynomial Crypto (`Two Half-Rounds`, `Rational Refraction`, `Parity Cathedral`, `Numbered Shares`, `Field of Mirrors`, `Congruence Matrix`):** Meet-in-the-middle / differential recovery for 2-round ciphers, Berlekamp–Welch + $\sqrt{S^2 - 4P}$ over $\mathbb{F}_{65537}$, and modular matrix inversion.
- **Linguistics & Grammars (`Sable Grammar: Fractured Dialects`, `Weighted Syntax`, `Unglossed Register`):** Morphological affix segmentation with dialect-fault tolerance and weighted CYK parsing.
- **3D Spatial & Trajectory Reconstruction (`Relative Datum`, `Anonymous Scans`, `Trajectory Forge`, `Red Dispatch: Shared Rig`):** Octahedral 48-rotation consensus, RANSAC 3D trilateration, discrete projectile/kinematic inversion, and multi-station TDOA/sensor calibration.

---

## Stage 55 — Terminal Flag & Reproduction

```bash
# Stage 0: Reverse CVM3 outer VM and verify initial dispatch
python3 solve/decode_cvm3.py

# Stage 1..55: Replay/verify all 55 stages via solve/cvm.py and solve/answers.json
```

Submitting Stage 54's canonical answers decrypted and inflated the 69-byte terminal `ARCV` record directly to the UTF-8 flag:

```text
BYPASS_CTF{hollow_automaton_02be89f94ee7acaa85671ca7c3b50e9f}
```
