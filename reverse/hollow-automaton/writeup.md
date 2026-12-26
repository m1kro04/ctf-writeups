# Hollow Automaton

| Field | Value |
| --- | --- |
| **Category** | Reverse Engineering |
| **Points** | 200 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Hollow_Automaton.cvm`](challenge/Hollow_Automaton.cvm) |
| **Solvers** | [`solve/decode_cvm3.py`](solve/decode_cvm3.py), [`solve/cvm.py`](solve/cvm.py), `solve/solve_01.py`–`solve_47.py`, [`solve/auto_finish.py`](solve/auto_finish.py), `solve/cpp/*.cpp`, [`solve/answers.json`](solve/answers.json) |
| **Flag** | `BYPASS_CTF{hollow_automaton_02be89f94ee7acaa85671ca7c3b50e9f}` |

---

## Challenge Description

> An abandoned FEDRA controller still holds the remnants of its final operation. Its operator disappeared before the system could be shut down.
>
> Flag format: `BYPASS_CTF{...}`

---

## Stage 0 — Outer `CVM3` Reversible Virtual Machine

`Hollow_Automaton.cvm` (`1,652,222` bytes) is a big-endian TLV container with magic `CVM3` and seven chunks:
- `HEAD` (`383` B): Architecture specification — 80 unsigned byte cells mod 256, 7 reversible ops (`XOR`, `ADD`, `ROL`, `SWAP`, `MIX`, `MUL`, `XORMIX`), initial frame format `CV|length:u8|data|crc32be|padding`.
- `ASMB` (`288` B): 48 `(logical[3], physical[3])` assembler pairs. Comparing bytewise XOR reveals that 43/48 rows (all except corrupted indices `0, 11, 22, 33, 44`) obey:
  $$p_0 = b \oplus \text{0x9f}, \quad p_1 = a \oplus \text{0xa3}, \quad p_2 = \text{op} \oplus \text{0x5c}$$
- `TRCE` (`17,165` B): 100 compound execution traces (`count:u8, before[80], physical[3*count], export[80]`).
  - For each export slot $j \in [0, 79]$, majority XOR voting against untouched cells in `before` recovers the exact bijective export transform `export[j] = after[perm[j]] ^ mask[j]`.
  - Testing isolated instructions across the un-exported traces uniquely identifies all 7 opcodes (`100/100` traces matched):
    - `0: ROL`, `1: ADD`, `2: MUL (a *= 2*b + 1)`, `3: MIX (a += cell[b])`, `4: XOR`, `5: XORMIX (a ^= cell[b])`, `6: SWAP`.
- `PROG` (`19,500` B = `6,500` physical instructions) & `TERM` (`80` B): Un-exporting `TERM` and inverting all 6,500 instructions in reverse order recovers the 80-byte initial frame (`CV`, length `57`, CRC32 verified):
  ```text
  DISPATCH-152035707A662EA746BBDF89044EC6E2688DB81D7845FC40
  ```
- `ARCI` (`418` B) & `ARCV` (`1,614,328` B): 55 `u32be` length-prefixed ciphertexts chained via `SHAKE256("HA" || seq_u32be || prev_answers_utf8)` + `zlib` (`CVM4` containers with `SPEC`/`DATA` TLVs).

---

## Stages 1–54 — Chained `CVM4` Gauntlet (108 Sub-Puzzles)

Each stage unlocks and cryptographically verifies the next; Stages `48..54` repeat earlier puzzle families handled automatically by [`solve/auto_finish.py`](solve/auto_finish.py).

| Stage | Record 0 | Record 1 |
| :---: | --- | --- |
| 01 | Ivory Mosaic: Missing Runs | Blackout Timetable |
| 02 | Copper Ledger: Split Settlement | Exponent Ledger |
| 03 | Physical Instruction Bus | Sparse Quadratic Instrument |
| 04 | Last Logbook: Anonymous Media | Network Projection |
| 05 | Adjacent Powers | Reservoir Relay |
| 06 | Causal Order | Mosaic of Salt: Damaged Tesserae |
| 07 | Polyform Foundry | Overlapping Export |
| 08 | Hidden Dendrite | Residue Chronicle |
| 09 | Textile Codec | Projection Calc |
| 10 | Two Half-Rounds | Rational Refraction |
| 11 | Quiet Carrier: Overlapping Frames | Black Pendulum: Phantom Clock |
| 12 | Broken Telegraph: Lost Codebook | Trellis Echo |
| 13 | Unwritten Parities | Triangular Function |
| 14 | Circular Multiplication | Postfix Scriptorium |
| 15 | Drift Register | State Bus |
| 16 | Serial Operators | Serpentine Film |
| 17 | Root Register | Frozen Recurrence |
| 18 | Residue Mirror | Trajectory Forge |
| 19 | Fractional Press | Twofold Inventory |
| 20 | Glass Orchard: False Plates | Sable Grammar: Fractured Dialects |
| 21 | Feedback Cell | Mutual Preference |
| 22 | Coupled Placement | Parity Cathedral: Twin Choirs |
| 23 | Scarred Inscription | Binary Lattice |
| 24 | Carry Cipher | Nonlinear Parity |
| 25 | Integer Lifts | Archive of Echoes: Broken Directory |
| 26 | Composite Register | Congruence Matrix |
| 27 | Mixed Radix | Single-Pass Itinerary |
| 28 | Weighted Syntax | Phase Mesh |
| 29 | Unglossed Register | Split Codeword |
| 30 | Threefold Budget | Fracture Plane |
| 31 | Column Cipher | Predicate Machine |
| 32 | Feedback Alphabet | Ghost Instrument: Coupled Sensors |
| 33 | Sequence Alignment | Clockwork Oracle: Scrambled Register Bus |
| 34 | Sheared Codebook | Balanced Severance |
| 35 | Subset Transcript | State Echo |
| 36 | Cipher Cages | Interference Spectrum |
| 37 | Spectrum Card | Halfword Machine |
| 38 | Factory Interlock | Noncommuting Operations |
| 39 | Resonance Kernel | Anonymous Scans |
| 40 | Numbered Shares | Packed Oracle |
| 41 | Rotated Bit Bus | Stripe Morgue |
| 42 | Projective Alphabet | Field of Mirrors |
| 43 | Latent Channel | Reversible Loom |
| 44 | Fragmented Seating | Red Dispatch: Shared Rig |
| 45 | Relative Datum | Locked Circuit: Clockwork Labyrinth |
| 46 | Phantom Choir: Detuned Pilot | Interaction Ghost |
| 47 | Matching Vault | Prism Matrix |
| 48 | Causal Order | Circular Multiplication |
| 49 | Ghost Instrument: Coupled Sensors | Stripe Morgue |
| 50 | Balanced Severance | Two Half-Rounds |
| 51 | Parity Cathedral: Twin Choirs | Factory Interlock |
| 52 | Projective Alphabet | Glass Orchard: False Plates |
| 53 | Split Codeword | Overlapping Export |
| 54 | Copper Ledger: Split Settlement | Fractional Press |

---

## Stage 55 — Terminal Flag

Submitting Stage 54's canonical answers decrypted and inflated the 69-byte final `ARCV` ciphertext directly to the UTF-8 flag:

```text
BYPASS_CTF{hollow_automaton_02be89f94ee7acaa85671ca7c3b50e9f}
```
