# Cordyceps Census

| Field | Value |
| --- | --- |
| **Category** | Misc / Algorithmic & Crypto Gauntlet |
| **Points** | 200 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Cordyceps_Census.csv`](challenge/Cordyceps_Census.csv) |
| **Solvers** | [`solve/cc_harness.py`](solve/cc_harness.py), [`solve/cc_runner.py`](solve/cc_runner.py), [`solve/cc_solvers.py`](solve/cc_solvers.py), [`solve/answers.json`](solve/answers.json) |
| **Flag** | `BYPASS_CTF{cordyceps_census_d2cb6be32e9057854b43abc5ade69799}` |

---

## Challenge Description

> A handwritten quarantine register was transcribed shortly before its keeper disappeared. The final entries point to an account that was deliberately buried.
>
> Flag format: `BYPASS_CTF{...}`

---

## Stage 1 — CSV Sudoku Dispatch & Archive Reassembly

`Cordyceps_Census.csv` contains typed rows (`control`, `grid`, `glyph`, `archive`):

1. **Control Header:** Specifies `domain = "CC"`, `count = 55`, and CSV-encoded chained records.
2. **9×9 Sudoku & Glyph Indexing:** Solving the exact 9×9 Sudoku encoded in `grid` rows and indexing the 57 `glyph` rows with the solved Sudoku digits yields the initial dispatch token:
   ```text
   DISPATCH-835D797EDFF39EC7FEA0C21742B17BCAF687E1686DB47A42
   ```
3. **Archive Reassembly:** Joining base64-fragmented `archive` rows keyed by `sequence:part:total` reconstructs all 55 encrypted records.

---

## Stage 2 — 55-Record Chained Archive (`domain = "CC"`)

Each record $i \in [1, 55]$ is decrypted by XORing with `SHAKE256("CC" || u32be(i) || prev_answers_utf8)` and zlib-inflating into a CSV containing two algorithmic/cryptographic/DSP/forensic sub-puzzles.

| Record | Sub-Puzzle 0 | Sub-Puzzle 1 |
| :---: | --- | --- |
| 01 | Glass Orchard: False Plates | Overlapping Export |
| 02 | Feedback Alphabet | Ivory Mosaic: Missing Runs |
| 03 | Blackout Timetable | Trajectory Forge |
| 04 | Unglossed Register | Root Register |
| 05 | Twofold Inventory | Quiet Carrier: Overlapping Frames |
| 06 | Reservoir Relay | Circular Multiplication |
| 07 | Shifted Scanlines | Erased Stripes |
| 08 | Adjacent Powers | Sequence Alignment |
| 09 | Stripe Morgue | Fracture Plane |
| 10 | Causal Order | Cold Constellation: Twin Plates |
| 11 | Column Cipher | Anonymous Scans |
| 12 | Drifted Public Clocks | Locked Circuit: Clockwork Labyrinth |
| 13 | Last Logbook: Anonymous Media | Latent Channel |
| 14 | Congruence Matrix | Resonance Kernel |
| 15 | Prism Matrix | Feedback Cell |
| 16 | Line of Sight | Factory Interlock |
| 17 | Weighted Syntax | Mutual Preference |
| 18 | Anonymous Landmarks | Unwritten Parities |
| 19 | Fractional Press | Circular Bloom: Repeated Islands |
| 20 | Exponent Ledger | Subset Transcript |
| 21 | Alias Notebooks | Differential Stream |
| 22 | Residue Mirror | Polyform Foundry |
| 23 | Projection Calc | Single-Pass Itinerary |
| 24 | Mixed Radix | Walking Survey |
| 25 | Trellis Echo | Black Pendulum: Phantom Clock |
| 26 | Relative Datum | Phase Mesh |
| 27 | Matching Vault | Scarred Inscription |
| 28 | Phantom Choir: Detuned Pilot | Rotated Bit Bus |
| 29 | Composite Register | Residue Chronicle |
| 30 | Meridian Ash: Broken Datum | Serial Operators |
| 31 | Fragmented Seating | Archive of Echoes: Broken Directory |
| 32 | Split Codeword | Coupled Placement |
| 33 | Threefold Budget | Violet Transit: Curfew Network |
| 34 | Spectrum Card | Drift Register |
| 35 | Lane Permutation | Cipher Cages |
| 36 | Mosaic of Salt: Damaged Tesserae | Sable Grammar: Fractured Dialects |
| 37 | Interference Spectrum | Numbered Shares |
| 38 | Signed Road Register | Two Half-Rounds |
| 39 | Hidden Dendrite | Carry Cipher |
| 40 | Projective Alphabet | Red Dispatch: Shared Rig |
| 41 | Balanced Severance | Triangular Function |
| 42 | Directory Rollback | State Bus |
| 43 | Copper Ledger: Split Settlement | Reordered Alphabet |
| 44 | Ghost Instrument: Coupled Sensors | State Echo |
| 45 | Interaction Ghost | Sealed Cargo |
| 46 | Serpentine Film | Network Projection |
| 47 | Anisotropic Survey | Perspective Survey |
| 48 | Spectrum Card | Phase Mesh |
| 49 | Factory Interlock | Mixed Radix |
| 50 | Latent Channel | Prism Matrix |
| 51 | Directory Rollback | Erased Stripes |
| 52 | Composite Register | Cold Constellation: Twin Plates |
| 53 | Fragmented Seating | Carry Cipher |
| 54 | Twofold Inventory | Drift Register |

Submitting Record 54's answers decrypted terminal Record 55 directly to the UTF-8 flag.

---

## Flag

```text
BYPASS_CTF{cordyceps_census_d2cb6be32e9057854b43abc5ade69799}
```
