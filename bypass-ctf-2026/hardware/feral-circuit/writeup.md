# Feral Circuit

| Field | Value |
| --- | --- |
| **Category** | Hardware / Digital Signals |
| **Points** | 200 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Feral_Circuit.vcd`](challenge/Feral_Circuit.vcd) |
| **Solvers** | [`solve/parse_vcd.py`](solve/parse_vcd.py), [`solve/harness.py`](solve/harness.py), [`solve/solve.py`](solve/solve.py), [`solve/qap_solver.cpp`](solve/qap_solver.cpp), [`solve/lab_solver.cpp`](solve/lab_solver.cpp), [`solve/state.json`](solve/state.json) |
| **Flag** | `BYPASS_CTF{feral_circuit_73fbfc602356d5cc79253748c5511ec1}` |

---

## Challenge Description

> A salvaged electronic recorder captured the final moments of an underground laboratory. Its last activity remains unexplained.
>
> Flag format: `BYPASS_CTF{...}`

---

## Stage 1 — VCD Transport Extraction (`CONTROL` / `FWR3`)

Parsing the `$comment CONTROL` header of `Feral_Circuit.vcd` and sampling bus signals on every rising edge of `CLK` (`A`) extracts three operating modes:

1. **MODE 0 (80 Calibration Samples):** Majority voting between `REF` and `BUS` recovers the fixed 8-bit wire permutation and polarity XOR mask despite 11 injected probe bit faults.
2. **MODE 1 (57 Dispatch Samples):** Unscrambling the 8-bit `BUS` recovers the initial dispatch string verified against `anchor_crc32 = 1085955926`:
   ```text
   DISPATCH-A0E25A9E8A60280987624EA7041BD051F20C1DBC90B6F84E
   ```
3. **MODE 2 (49,245 × 256-bit Words):** Concatenating big-endian 256-bit data words and truncating to `1,575,824` bytes yields 55 `u32be` length-prefixed encrypted `FWR3` records.

---

## Stage 2 — 55-Record `FWR3` Chained Gauntlet (`domain = "FC"`)

Each record $i \in [1, 55]$ is decrypted by XORing with `SHAKE256("FC" || u32be(i) || prev_answers_utf8)` and inflating with `zlib`. Records `1..54` each contain two `SPEC`/`DATA` TLV sub-puzzles (108 sub-puzzles total, with Records `48..54` repeating earlier puzzle families).

| Record | Sub-Puzzle 0 | Sub-Puzzle 1 |
| :---: | --- | --- |
| 01 | Coupled Placement | Frozen Recurrence |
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
| 29 | Overlapping Export | Locked Circuit: Clockwork Labyrinth |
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

Submitting Record 54's answers decrypted terminal Record 55 directly to the UTF-8 flag.

---

## Flag

```text
BYPASS_CTF{feral_circuit_73fbfc602356d5cc79253748c5511ec1}
```
