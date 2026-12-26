# Cordyceps Census

| Field | Value |
| --- | --- |
| **Category** | Miscellaneous |
| **Points** | 200 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Cordyceps_Census.csv`](challenge/Cordyceps_Census.csv) (`1,779,901` B multi-record CSV archive) |
| **Solvers** | [`solve/cc_harness.py`](solve/cc_harness.py), [`solve/cc_runner.py`](solve/cc_runner.py), [`solve/cc_solvers.py`](solve/cc_solvers.py) (`243 KB`), [`solve/answers.json`](solve/answers.json) |
| **Flag** | `BYPASS_CTF{cordyceps_census_d2cb6be32e9057854b43abc5ade69799}` |

---

## Challenge Description

> A handwritten quarantine register was transcribed shortly before its keeper disappeared. The final entries point to an account that was deliberately buried.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`csv`, `base64`, `hashlib`, `zlib`, `struct`, `json`, `heapq`, `wave`, `itertools`, `math`, `random`) + NumPy**:
  - [`solve/cc_harness.py`](solve/cc_harness.py): Parses the 1.78 MB CSV (increasing `csv.field_size_limit(10**7)` so large base64 archive rows never trigger Python's default 128 KB CSV field limit), solves the Stage 1 Sudoku dispatch, reassembles chunked `archive` rows, and handles `SHAKE256("CC" ...)` decryption.
  - [`solve/cc_solvers.py`](solve/cc_solvers.py) (`243,341` bytes): Self-contained solver library implementing every algorithmic, cryptographic, geometric, DSP, and forensic puzzle family encountered across all 108 sub-puzzles.
  - [`solve/cc_runner.py`](solve/cc_runner.py) & [`solve/answers.json`](solve/answers.json): Orchestrator and verified canonical answer cache covering all 55 chained records.

---

## Stage 1 — CSV Structure, 9×9 Sudoku Dispatch & Archive Reassembly

Inspecting [`challenge/Cordyceps_Census.csv`](challenge/Cordyceps_Census.csv) shows four typed record kinds:
1. **`control`:** Declares `domain = "CC"`, `count = 55`, and the `SHAKE256("CC" || u32be(seq) || prev_answers_utf8)` + `zlib` archive scheme.
2. **`grid`:** Encodes a classical 9×9 Sudoku puzzle. Solving it via MRV (minimum remaining values) bitmask backtracking in [`solve/cc_harness.py`](solve/cc_harness.py) yields the unique completed 9×9 digit grid in <1 ms.
3. **`glyph` (57 rows):** Each row maps a cell coordinate `(r, c)` and digit-indexed character table to one character of the dispatch string. Indexing each `glyph` row with the solved Sudoku digit at `(r, c)` produces the verified 57-byte initial dispatch:
   ```text
   DISPATCH-835D797EDFF39EC7FEA0C21742B17BCAF687E1686DB47A42
   ```
4. **`archive`:** Base64-encoded ciphertext fragments tagged `sequence:part:total`. Grouping by `sequence`, sorting by `part`, concatenating, and base64-decoding reconstructs all 55 encrypted records cleanly.

---

## Stage 2 — 55-Record Chained Archive (`domain = "CC"`)

Each record $i \in [1, 55]$ decrypts via `SHAKE256("CC" || u32be(i) || prev_answers_utf8)` + `zlib` into an inner CSV defining two sub-puzzles (`Sub-Puzzle 0`, `Sub-Puzzle 1`), totaling 108 sub-puzzles across Records `1..54` (with Records `48..54` repeating earlier families).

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

### Notable Spatial, Graph & Algorithmic Solvers Unique to `cc_solvers.py`
- **Survey, Geometry & Visibility Puzzles (`Line of Sight`, `Anonymous Landmarks`, `Walking Survey`, `Anisotropic Survey`, `Meridian Ash`, `Relative Datum`, `Cold Constellation`, `Perspective Survey`):**
  - `Line of Sight` & `Anonymous Landmarks`: Recovers observer coordinates / anonymous landmark correspondence from bearing angles and occlusion/visibility sets via geometric triangulation & invariant angle-difference matching.
  - `Walking Survey` & `Anisotropic Survey`: Calibrates unknown per-axis scaling/rotation/drift parameters across noisy odometry legs and range bearings using outlier-resistant RANSAC + exact least squares / rational solvers.
- **Constrained Curfew & Transit Routing (`Violet Transit: Curfew Network`, `Blackout Timetable`, `Locked Circuit`, `Single-Pass Itinerary`, `Reservoir Relay`):**
  - `Violet Transit: Curfew Network`: Time-expanded state-space Dijkstra honoring per-edge curfew intervals, transfer windows, and resource/voucher budgets with exact lexicographic tie-breaking.
- **Record Reconciliation & Entity Resolution (`Alias Notebooks`, `Copper Ledger`, `Last Logbook`, `Directory Rollback`, `Archive of Echoes`):**
  - `Alias Notebooks`: Resolves aliased entity identifiers across multiple noisy ledgers via bipartite signature matching and consistency propagation.
- **Coding, Crypto, DSP & Combinatorics:** Covers Berlekamp–Welch (`Stripe Morgue`, `Numbered Shares`), Cantor–Zassenhaus (`Root Register`), Pohlig–Hellman (`Exponent Ledger`), De Bruijn circular assembly (`Circular Bloom`), morphological dialect inference (`Sable Grammar`), weighted CYK (`Weighted Syntax`), 7×7 damaged jigsaw (`Mosaic of Salt`), 24×24 nonogram (`Ivory Mosaic`), Meet-in-the-Middle (`Twofold Inventory`, `Subset Transcript`), and pilot-calibrated radio DSP (`Quiet Carrier`, `Phantom Choir`, `Spectrum Card`).

---

## Reproduction

```bash
# Runs Stage 1 Sudoku dispatch + replays/verifies all 55 chained records
python3 solve/cc_runner.py
```

Submitting Record 54's canonical answers decrypted terminal Record 55 directly to the UTF-8 flag.

---

## Flag

```text
BYPASS_CTF{cordyceps_census_d2cb6be32e9057854b43abc5ade69799}
```
