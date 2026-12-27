# Clockwork Requiem

| Field | Value |
| --- | --- |
| **Category** | Reverse Engineering |
| **Points** | 250 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Clockwork_Requiem.cvm`](challenge/Clockwork_Requiem.cvm) (`702,333` B binary `CVM3` container) |
| **Solvers** | [`solve/cr_runner.py`](solve/cr_runner.py), [`solve/answers.json`](solve/answers.json) (reusing [`cc_solvers.py`](../../misc/cordyceps-census/solve/cc_solvers.py), [`dah_solver.py`](../../steganography/dead-air-hymn/solve/dah_solver.py), [`fbl_runner.py`](../../forensics/fedra-blackout-logs/solve/fbl_runner.py)) |
| **Flag** | `BYPASS_CTF{clockwork_requiem_f38c7f1ac5e4b2e2c79f95b27d2120c6}` |

---

## Challenge Description

> A salvaged FEDRA terminal bears the remnants of a final evacuation order. Whatever happened afterward remains buried in history.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`struct`, `itertools`, `hashlib`, `zlib`, `json`, `base64`, `collections`)**:
  - [`solve/cr_runner.py`](solve/cr_runner.py): Parses the outer `CVM3` reversible VM container, recovers the scrambled instruction encoding, export bus map, and 7-opcode ISA, rewinds `6,500` instructions to extract the initial dispatch, and runs all 60 `CVM4` stages (`120` sub-puzzles) through the terminal Stage 61 flag.
  - **Unified Solver Reuse:** Dispatches every sub-puzzle automatically across our verified solver libraries ([`cc_solvers.py`](../../misc/cordyceps-census/solve/cc_solvers.py), [`dah_solver.py`](../../steganography/dead-air-hymn/solve/dah_solver.py), and [`fbl_runner.py`](../../forensics/fedra-blackout-logs/solve/fbl_runner.py)), sweeping all 120 sub-puzzles from scratch in **26 seconds** with zero new puzzle families needed.

---

## Stage 0 — Reversing the Outer `CVM3` Virtual Machine

[`challenge/Clockwork_Requiem.cvm`](challenge/Clockwork_Requiem.cvm) (`702,333` bytes) shares the `CVM3` big-endian TLV architecture seen in [`Hollow Automaton`](../hollow-automaton/writeup.md) (`HEAD`, `ASMB`, `TRCE`, `PROG`, `TERM`, `ARCI`, `ARCV`), with fresh per-challenge randomization:

1. **Physical Instruction Decoding (`ASMB`, 48 pairs with 5 corrupted rows):**
   Testing all $3! = 6$ byte permutations over `(p0, p1, p2)` yields an exact **43/48** modal consensus:
   $$\text{logical} = \big(p_1 \oplus \text{0x9e},\; p_0 \oplus \text{0x75},\; p_2 \oplus \text{0x03}\big)$$
2. **80-Cell Export Bus Inversion (`TRCE`, 100 execution traces):**
   For every cell untouched by a trace's instructions, `export[j] ^ before[i]` equals `mask[j]` iff `perm[j] == i`. Modal voting across all 100 traces uniquely recovers the entire 80-cell bijection `(perm, mask)`.
3. **7-Opcode Identification (`TRCE`):**
   Un-exporting all 100 trace outputs, pruning via single-instruction traces, and backtracking across remaining permutations uniquely identifies all 7 reversible opcodes (**100/100 traces verified**):
   ```text
   0: SWAP   1: ROL   2: ADD   3: MIX   4: XORMIX   5: MUL   6: XOR
   ```
4. **Rewinding `PROG` (6,500 Instructions) on `TERM`:**
   Executing the exact algebraic inverse of all 6,500 instructions in reverse order recovers the `CV`-prefixed initial frame (`length = 57`, `CRC-32` verified):
   ```text
   DISPATCH-9927B37413FDF6BD03939E75862524944384AA9E80D74667
   ```

---

## Stages 1–60 — Chained `CVM4` Gauntlet (`domain = "CR"`, 120 Sub-Puzzles)

Each stage $i \in [1, 61]$ decrypts `ARCV[i - 1]` via:
$$\text{keystream}_i = \text{SHAKE256}(\text{"CR"} \parallel \text{u32be}(i) \parallel \text{prev\_answers\_utf8})$$
followed by `zlib.decompress` into a `CVM4` TLV container (`SPEC`/`DATA` pairs), culminating in the plaintext terminal flag at Stage `61`:

| Stage | Record 0 | Record 1 |
| :---: | --- | --- |
| 01 | Interaction Ghost | Exponent Ledger |
| 02 | Rotated Bit Bus | Binary Lattice |
| 03 | Split Codeword | Reordered Alphabet |
| 04 | Interference Spectrum | Quiet Carrier: Overlapping Frames |
| 05 | Numbered Shares | Circular Multiplication |
| 06 | Rational Refraction | Affine Transport |
| 07 | Composite Register | Triangular Function |
| 08 | Resonance Kernel | Packed Oracle |
| 09 | Sheared Codebook | Locked Circuit: Clockwork Labyrinth |
| 10 | Textile Codec | Projective Alphabet |
| 11 | Serpentine Film | Black Pendulum: Phantom Clock |
| 12 | Residue Chronicle | Factory Interlock |
| 13 | Feedback Alphabet | Single-Pass Itinerary |
| 14 | Clockwork Oracle: Scrambled Register Bus | Mixed Radix |
| 15 | Erased Stripes | Weighted Syntax |
| 16 | Lane Permutation | Archive of Echoes: Broken Directory |
| 17 | Serial Operators | Adjacent Powers |
| 18 | Broken Telegraph: Lost Codebook | Nonlinear Parity |
| 19 | Polyform Foundry | Integer Lifts |
| 20 | Transposed Bitplanes | Root Register |
| 21 | Calibration Film | Blackout Timetable |
| 22 | Parity Cathedral: Twin Choirs | Scarred Inscription |
| 23 | Frozen Recurrence | Cipher Cages |
| 24 | Two Half-Rounds | Phase Mesh |
| 25 | Matching Vault | Trellis Echo |
| 26 | Projection Calc | State Echo |
| 27 | Threefold Budget | Ghost Instrument: Coupled Sensors |
| 28 | Unglossed Register | State Bus |
| 29 | Overlapping Export | Unwritten Parities |
| 30 | Coupled Placement | Differential Stream |
| 31 | Feedback Cell | Sequence Alignment |
| 32 | Network Projection | Reservoir Relay |
| 33 | Sable Grammar: Fractured Dialects | Stripe Morgue |
| 34 | Fractional Press | Prism Matrix |
| 35 | Postfix Scriptorium | Spectrum Card |
| 36 | Field of Mirrors | Balanced Severance |
| 37 | Subset Transcript | Reversible Loom |
| 38 | Carry Cipher | Fragmented Seating |
| 39 | Latent Channel | Column Cipher |
| 40 | Congruence Matrix | Two Half-Rounds |
| 41 | Exponent Ledger | Residue Chronicle |
| 42 | Projective Alphabet | Cipher Cages |
| 43 | State Bus | Postfix Scriptorium |
| 44 | Numbered Shares | Threefold Budget |
| 45 | Column Cipher | Circular Multiplication |
| 46 | Blackout Timetable | Broken Telegraph: Lost Codebook |
| 47 | Calibration Film | Root Register |
| 48 | Prism Matrix | Overlapping Export |
| 49 | Reversible Loom | Latent Channel |
| 50 | Feedback Alphabet | Lane Permutation |
| 51 | Coupled Placement | Ghost Instrument: Coupled Sensors |
| 52 | Spectrum Card | Polyform Foundry |
| 53 | Feedback Cell | Affine Transport |
| 54 | Fractional Press | Congruence Matrix |
| 55 | Unglossed Register | Field of Mirrors |
| 56 | Frozen Recurrence | Clockwork Oracle: Scrambled Register Bus |
| 57 | Resonance Kernel | Sable Grammar: Fractured Dialects |
| 58 | Quiet Carrier: Overlapping Frames | Nonlinear Parity |
| 59 | Projection Calc | Differential Stream |
| 60 | Single-Pass Itinerary | Serial Operators |
| **61** | **Terminal Record** | **`BYPASS_CTF{clockwork_requiem_f38c7f1ac5e4b2e2c79f95b27d2120c6}`** |

---

## Reproduction

```bash
# Rewind CVM3 from raw .cvm and verify the full 61-stage chain (with verified cache):
python3 solve/cr_runner.py

# Or re-solve all 120 sub-puzzles from scratch (~26s):
python3 solve/cr_runner.py --no-cache
```

Output:
```text
ASMB fit: 43/48 matched, perm=(1, 0, 2), xor=['0x9e', '0x75', '0x3']
Recovered op_map: {0: 'SWAP', 1: 'ROL', 2: 'ADD', 3: 'MIX', 4: 'XORMIX', 5: 'MUL', 6: 'XOR'}
Dispatch: DISPATCH-9927B37413FDF6BD03939E75862524944384AA9E80D74667 (total items: 61)
...
========== SEQ 61 (TERMINAL) ==========
FLAG: BYPASS_CTF{clockwork_requiem_f38c7f1ac5e4b2e2c79f95b27d2120c6}
```
