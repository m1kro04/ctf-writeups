# Feral Circuit

| Field | Value |
| --- | --- |
| **Category** | Hardware |
| **Points** | 200 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Feral_Circuit.vcd`](challenge/Feral_Circuit.vcd) (`14,611,314` B IEEE-1364 VCD waveform) |
| **Solvers** | [`solve/parse_vcd.py`](solve/parse_vcd.py), [`solve/harness.py`](solve/harness.py), [`solve/solve.py`](solve/solve.py), [`solve/qap_solver.cpp`](solve/qap_solver.cpp), [`solve/lab_solver.cpp`](solve/lab_solver.cpp), [`solve/state.json`](solve/state.json) |
| **Flag** | `BYPASS_CTF{feral_circuit_73fbfc602356d5cc79253748c5511ec1}` |

---

## Challenge Description

> A salvaged electronic recorder captured the final moments of an underground laboratory. Its last activity remains unexplained.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`numpy`, `hashlib`, `zlib`, `struct`, `json`, `collections`, `heapq`, `itertools`, `random`)**:
  - [`solve/parse_vcd.py`](solve/parse_vcd.py): Streams the 14.6 MB VCD waveform, recovers the scrambled 8-bit `BUS` wiring, extracts the Stage 1 dispatch, and assembles all 55 `FWR3` archive records.
  - [`solve/harness.py`](solve/harness.py): `SHAKE256("FC" ...)` decryption engine and `SPEC`/`DATA` TLV record parser backed by [`solve/state.json`](solve/state.json).
  - [`solve/solve.py`](solve/solve.py) (`295 KB`): Unified solver engine covering every puzzle family encountered across all 108 sub-puzzles.
- **2 Compiled C++17 (`g++ -O3`) Accelerators**:
  - [`solve/qap_solver.cpp`](solve/qap_solver.cpp): Exact Gilmore–Lawler / branch-and-bound Quadratic Assignment solver written in C++ because **Coupled Placement** (`Record 01`) requires pruning tens of millions of permutation nodes.
  - [`solve/lab_solver.cpp`](solve/lab_solver.cpp): High-speed state-space Dijkstra solver written in C++ for **Locked Circuit: Clockwork Labyrinth** (`Record 29`) to explore periodic door/key/switch states with deterministic lexicographic path tie-breaking instantaneously.

---

## Stage 1 — VCD Transport Extraction (`CONTROL` / `FWR3`)

Parsing `$comment CONTROL` inside [`challenge/Feral_Circuit.vcd`](challenge/Feral_Circuit.vcd) (`14.6 MB`) and sampling bus values strictly on rising edges of `CLK` (`A`) via [`solve/parse_vcd.py`](solve/parse_vcd.py) decodes a 3-mode logic-analyzer stream:

1. **`MODE 0` (80 Calibration Cycles):** Because 11 probe bit faults were injected into the recorded `BUS`, a single comparison fails. Instead, taking **majority agreement** between each `BUS` wire $j \in [0, 7]$ and each `REF` wire $i \in [0, 7]$ (testing both normal and inverted polarity) uniquely recovers the exact 8-bit wire permutation and XOR polarity mask.
2. **`MODE 1` (57 Dispatch Cycles):** Unscrambling the 8-bit `BUS` bytes produces the initial 57-byte dispatch anchor verified against `anchor_crc32 = 1085955926`:
   ```text
   DISPATCH-A0E25A9E8A60280987624EA7041BD051F20C1DBC90B6F84E
   ```
3. **`MODE 2` (49,245 × 256-Bit Words):** Packing all 256-bit big-endian data words consecutively and truncating to `1,575,824` bytes yields 55 `u32be` length-prefixed encrypted `FWR3` records.

---

## Stage 2 — 55-Record `FWR3` Chained Gauntlet (`domain = "FC"`)

Each record $i \in [1, 55]$ decrypts via:
$$\text{keystream}_i = \text{SHAKE256}(\text{"FC"} \parallel \text{u32be}(i) \parallel \text{prev\_answers\_utf8})$$
followed by `zlib.decompress` into two `SPEC`/`DATA` TLV sub-puzzles (`108` sub-puzzles total across Records `1..54`, with Records `48..54` repeating earlier families).

| Record | Sub-Puzzle 0 | Sub-Puzzle 1 |
| :---: | --- | --- |
| 01 | Coupled Placement (`qap_solver.cpp`) | Frozen Recurrence |
| 02 | Packed Oracle | Halfword Machine |
| 03 | Predicate Machine | Quadrature Watermark |
| 04 | Interference Spectrum | Factory Interlock |
| 05 | Fragmented Seating | Eight-Lane Stegogram |
| 06 | Postfix Scriptorium | Rational Refraction |
| 07 | Split Codeword | Projective Alphabet |
| 08 | Fractional Press | Threefold Budget |
| 09 | Mosaic of Salt: Damaged Tesserae | Last Logbook: Anonymous Media |
| 10 | Textile Codec | Physical Instruction Bus |
| 11 | State Echo | Masked Parity Volume |
| 12 | Sheared Codebook | Serial Operators |
| 13 | State Bus | Reversible Loom |
| 14 | Noncommuting Operations | Spectrum Card |
| 15 | Column Cipher | Balanced Severance |
| 16 | Interaction Ghost | Unwritten Parities |
| 17 | Network Projection | Matching Vault |
| 18 | Unglossed Register | Prism Matrix |
| 19 | Feedback Alphabet | Sable Grammar: Fractured Dialects |
| 20 | Causal Order | Phase Mesh |
| 21 | Red Dispatch: Shared Rig | Parity-Coupled Permutation |
| 22 | Clockwork Oracle: Scrambled Register Bus | Field of Mirrors |
| 23 | Sequence Alignment | Quiet Carrier: Overlapping Frames |
| 24 | Mixed Radix | Feedback Cell |
| 25 | Composite Register | Congruence Matrix |
| 26 | Drift Register | Weighted Syntax |
| 27 | Carry Cipher | Phantom Choir: Detuned Pilot |
| 28 | Extension Field Bus | Numbered Shares |
| 29 | Overlapping Export | Locked Circuit: Clockwork Labyrinth (`lab_solver.cpp`) |
| 30 | Trajectory Forge | Two Half-Rounds |
| 31 | Stripe Morgue | Subset Transcript |
| 32 | Glass Orchard: False Plates | Residue Chronicle |
| 33 | Reservoir Relay | Relative Datum |
| 34 | Polyform Foundry | Copper Ledger: Split Settlement |
| 35 | Adjacent Powers | Broken Telegraph: Lost Codebook |
| 36 | Root Register | Serpentine Film |
| 37 | Binary Lattice | Black Pendulum: Phantom Clock |
| 38 | Integer Lifts | Exponent Ledger |
| 39 | Trellis Echo | Ivory Mosaic: Missing Runs |
| 40 | Cipher Cages | Twofold Inventory |
| 41 | Scarred Inscription | Rotated Bit Bus |
| 42 | Triangular Function | Nonlinear Parity |
| 43 | Parity Cathedral: Twin Choirs | Blackout Timetable |
| 44 | Latent Channel | Hidden Dendrite |
| 45 | Resonance Kernel | Projection Calc |
| 46 | Single-Pass Itinerary | Archive of Echoes: Broken Directory |
| 47 | Circular Multiplication | Ghost Instrument: Coupled Sensors |
| 48 | Single-Pass Itinerary | Congruence Matrix |
| 49 | Integer Lifts | Interaction Ghost |
| 50 | Halfword Machine | Phase Mesh |
| 51 | Interference Spectrum | Glass Orchard: False Plates |
| 52 | Factory Interlock | Triangular Function |
| 53 | Threefold Budget | Archive of Echoes: Broken Directory |
| 54 | Parity Cathedral: Twin Choirs | Causal Order |

### Unified Solver Design ([`solve/solve.py`](solve/solve.py))
Why we consolidated all handlers into a single cached engine (`solve.py` + `state.json`):
- Because `Feral Circuit` chains 108 sub-puzzles across ~70 distinct problem families and repeats families in Records `48..54`, dispatching automatically by sub-puzzle title to reusable parameterized solvers (and caching every cryptographically verified answer in `state.json`) lets Records `48..54` solve completely automatically once Records `1..47` are implemented.
- **Steganography & Watermark DSP (`Quadrature Watermark`, `Eight-Lane Stegogram`, `Quiet Carrier`, `Phantom Choir`, `Spectrum Card`):** Extracts I/Q modulated watermarks via coherent matched-filter correlation, de-permutes 8-lane LSB/bitplane stegograms, and estimates fractional pilot clock drift.
- **Reversible Hardware & VMs (`Packed Oracle`, `Halfword Machine`, `Predicate Machine`, `Physical Instruction Bus`, `State Bus`, `Scrambled Register Bus`, `Reversible Loom`, `State Echo`):** Recovers bus permutations, instruction field bit-packing, opcode tables, reversible CA rules, and Mealy transition graphs before executing backward to initial states.
- **Algebraic & Fault-Tolerant Solvers (`Frozen Recurrence`, `Rational Refraction`, `Projective Alphabet`, `Extension Field Bus`, `Parity Cathedral`, `Numbered Shares`, `Field of Mirrors`, `Binary Lattice`, `Composite Register`, `Prism Matrix`, `Congruence Matrix`, `Nonlinear Parity`, `Root Register`, `Exponent Ledger`):** Uses Berlekamp–Welch, RANSAC over prime/binary/extension fields, Cantor–Zassenhaus factorization, and Pohlig–Hellman discrete logs.
- **Combinatorial & Optimization Solvers (`Coupled Placement`, `Locked Circuit`, `Blackout Timetable`, `Interference Spectrum`, `Factory Interlock`, `Threefold Budget`, `Balanced Severance`, `Single-Pass Itinerary`, `Subset Transcript`, `Twofold Inventory`, `Reservoir Relay`, `Cipher Cages`, `Polyform Foundry`, `Ivory Mosaic`):** Combines C++ branch-and-bound (`qap_solver.cpp`, `lab_solver.cpp`), Held–Karp bitmask DP, Meet-in-the-Middle, min-cost flow, and constraint propagation.

---

## Reproduction

```bash
# Compile C++ accelerators
g++ -O3 -std=c++17 solve/qap_solver.cpp -o /tmp/qap_solver
g++ -O3 -std=c++17 solve/lab_solver.cpp -o /tmp/lab_solver

# Stage 1: Parse VCD and extract FWR3 records + dispatch
python3 solve/parse_vcd.py

# Stage 2: Run/verify unified solver engine (cached verified results in solve/state.json)
python3 solve/solve.py
```

Submitting Record 54's answers decrypted terminal Record 55 directly to the UTF-8 flag.

---

## Flag

```text
BYPASS_CTF{feral_circuit_73fbfc602356d5cc79253748c5511ec1}
```
