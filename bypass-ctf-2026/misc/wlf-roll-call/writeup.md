# WLF Roll Call

| Field | Value |
| --- | --- |
| **Category** | Miscellaneous |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/WLF_Roll_Call.csv`](challenge/WLF_Roll_Call.csv) (`365` KiB chained CSV archive) |
| **Solvers** | [`solve/helper.py`](solve/helper.py), [`solve/wlfrc_layer2.py`](solve/wlfrc_layer2.py), [`solve/layer1_cache.json`](solve/layer1_cache.json), [`solve/layer2_answers.json`](solve/layer2_answers.json) (reusing [`cc_solvers.py`](../cordyceps-census/solve/cc_solvers.py), [`dah_solver.py`](../../steganography/dead-air-hymn/solve/dah_solver.py), [`fbl_runner.py`](../../forensics/fedra-blackout-logs/solve/fbl_runner.py)) |
| **Flag** | `BYPASS_CTF{3v3ry_m1551n9_f4c3_m4773r3d}` |

---

## Challenge Description

> The remains of a WLF settlement contain a fragmented roll call that was never completed. Different districts preserved their own observations about residents, assignments and living arrangements, but much of the original register is missing. The surviving entries sometimes appear inconsistent when considered alone. Bringing the district records together may reveal the identities and arrangements that someone deliberately concealed.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`z3-solver`, `csv`, `json`, `hashlib`, `hmac`, `zlib`, `base64`, `struct`)**:
  - **`z3` SMT Solver & Targeted Backtracking/DFS:** Used to solve all 35 Layer 1 combinatorial/logic puzzles (`C01`–`C35`), where each verified answer cryptographically unlocks the next page.
  - [`solve/helper.py`](solve/helper.py): Verifies all 35 Layer 1 answers in [`solve/layer1_cache.json`](solve/layer1_cache.json) via `BLAKE2b` CTR decryption + `SHA-256` page digests, recovers the Page 36 archive token, and unpacks `inner_archive.csv` via `HMAC-SHA256` CTR + `zlib`.
  - [`solve/wlfrc_layer2.py`](solve/wlfrc_layer2.py): Solves the 9×9 Sudoku dispatch inside `inner_archive.csv` and sweeps all 18 chained `SHAKE256("WC" ...)` records (`36` sub-puzzles) using our unified solver library.

---

## Layer 1 — 35 Chained District Puzzles (`C01`–`C35` -> Page 36 Token)

[`challenge/WLF_Roll_Call.csv`](challenge/WLF_Roll_Call.csv) contains four row types:
- `district` (`1`): Plaintext JSON for `C01`.
- `sealed` (`2..36`): Encrypted JSON records holding `nonce`, `ciphertext`, and expected `digest` (`SHA-256` of plaintext). Page $k+1$ decrypts via XOR with `BLAKE2b(data=nonce || u32be(ctr), key=SHA256(canonical_json(answer_k)), digest_size=32)`.
- `archive` & `archive_data` (`7` base64 chunks): Inner archive encrypted with `HMAC-SHA256(SHA256(token), nonce || u32be(ctr))` + `zlib`.

| ID | District | Puzzle Type | Method |
| :---: | --- | --- | --- |
| `C01` | Watchtower census | 6×6 Skyscrapers | Z3 permutation + visibility constraints |
| `C02` | Ranked bunkrooms | 6×6 Futoshiki | Z3 Latin square + inequality constraints |
| `C03` | Alternating dormitory | 8×8 Binairo / Takuzu | Z3 balanced rows/cols, no triples, unique lines |
| `C04` | Isolation rooms | 8×8 Star Battle (1-star) | Z3 row/col/region count + king-distance spacing |
| `C05` | Rectangular inspection zones | 8×8 Shikaku | Candidate rectangle generation + exact cover |
| `C06` | Minefield census | 7×7 Minesweeper (11 mines) | Z3 8-neighbor mine sums |
| `C07` | Shelter camps | 7×7 Tents & Trees | Z3 tree-tent bijection + non-touching tents |
| `C08` | Witness census | 18-person Knights & Knaves | Z3 biconditional truth-count constraints |
| `C09` | Locker sequence | 9-digit permutation Mastermind | Z3 exact-match count per guess |
| `C10` | Ration arithmetic | Base-8 alphametic | Z3 distinct digits `0..7` + base-8 equations |
| `C11` | Cross-file identifiers | 6×6 Word Square | Backtracking over row/column identifier lists |
| `C12` | Flooded dock | 7×7 Battleship (`[3,2,2,1,1]`) | Z3 ship placement + diagonal separation |
| `C13` | Footbridge census | 16-node Hashiwokakero | Z3 edge multiplicity `0..2`, no crossings + connectivity |
| `C14` | Mirror survey | 14-mirror ray tracing | Z3/backtracking mirror orientations (`/` vs `\`) |
| `C15` | Ration sums | 6×6 Kakuro | Z3 distinct `1..9` run sums |
| `C16` | Quarantine boundary | 5×5 Slitherlink | Z3 degree `0/2` edges + single-loop blocking |
| `C17` | Watch positions | 11×11 N-Queens (blocked cells) | Z3 permutation + diagonal distinctness |
| `C18` | Warehouse domino register | 6×7 Double-Five Dominosa | Z3 edge matching covering all 21 domino pairs |
| `C19` | Evacuation path | 5×5 Hidato | King-adjacent DFS with Chebyshev reachability pruning |
| `C20` | Allocation cages | 5×5 KenKen / Calcudoku | Z3 Latin square + cage arithmetic (`+`, `-`, `*`, `=`) |
| `C21` | Paired identities | 7-person paired bijection | Z3 `sum` and `cross` (`first[i] - second[j]`) clues |
| `C22` | Shift-color registry | 18-person mod-5 linear system | Z3 `(a*c[i] + b*c[j]) mod 5` + exact color totals |
| `C23` | Diagonal register | 9×9 Sudoku X | Z3 standard Sudoku + both main diagonals |
| `C24` | Damaged shelter blueprint | 8×8 Nonogram | Exact line candidate enumeration + Z3 |
| `C25` | Marked wall register | 5×5 Kropki | Z3 Latin square + bit0 (diff 1) / bit1 (double) flags |
| `C26` | Torn adjacency totals | 6×6 Latin square pair sums | Z3 Latin square + adjacent sum clues |
| `C27` | Interlocking identity registry | 5-person, 4-attribute Zebra | Z3 attribute-linking biconditionals |
| `C28` | Three-color census mosaic | 5×5 ternary mosaic | Z3 row/col/2×2 color counts |
| `C29` | Watch order comparisons | 8-resident total order | Z3 strict inequalities |
| `C30` | Emergency lamp placement | 5×5 Akari / Light Up | Z3 wall-neighbor counts + segment uniqueness + lighting |
| `C31` | Duplicate-name quarantine | 5×5 Hitori (6 shaded) | Z3 non-adjacent shading + BFS connectivity loop |
| `C32` | Confiscated locker sums | 8-locker subset sums | Z3 permutation `1..8` + subset sum clues |
| `C33` | Neighborhood tally image | 5×5 Fill-a-Pix | Z3 clipped 3×3 neighborhood sums |
| `C34` | Evacuation line offsets | 8-person offset ordering | Z3 `pos[b] - pos[a] == d` |
| `C35` | Parity witness census | 7-bit GF(2) parity check | Exhaustive `2^7 = 128` verification |

Unlocking Page 36 yields the 64-hex-character archive key:
```text
f100ed2f81cdd4ee66b0ff44fa386ae2e4d5b94ae5de6074bc848ed94c0e2ba3
```
Decrypting and inflating the 7 `archive_data` chunks (`nonce = 7cb3d697e41ee27af82521b82f991761`) yields `inner_archive.csv` (`315,421` bytes, verified `SHA-256 = 1b62c5723efbe7348f21d23a2250474c903d23918d25b2bb03fe9fca263f24bf`).

---

## Layer 2 — Sudoku Dispatch & 19-Record `SHAKE256("WC")` Chain

Inside `inner_archive.csv`:
1. **Sudoku Dispatch:** Solving the 9×9 Sudoku (`grid` rows `0..8`) with MRV backtracking and indexing each of the 57 `glyph` strings by its solved digit recovers the Stage 1 dispatch:
   ```text
   DISPATCH-401A2A1E84018525306FDEF2CA79570BDF68DC09BB695500
   ```
2. **18 Chained Batches (`36` Sub-Puzzles):** Reassembling the `39` base64 `archive` fragments into `19` encrypted records and decrypting each stage via `SHAKE256("WC" || u32be(seq) || prev_answers_utf8)` + `zlib` unlocks all 18 CSV puzzle batches and the terminal flag on Record 19 — every single one solved automatically on the first pass by our existing library:

| Record | Puzzle 0 | Puzzle 1 |
| :---: | --- | --- |
| 01 | State Bus | Scarred Inscription |
| 02 | Sealed Cargo | Cipher Cages |
| 03 | Fragmented Seating | Single-Pass Itinerary |
| 04 | Walking Survey | Blackout Timetable |
| 05 | Twofold Inventory | Alias Notebooks |
| 06 | Interference Spectrum | Balanced Severance |
| 07 | Factory Interlock | Matching Vault |
| 08 | Ivory Mosaic: Missing Runs | Mosaic of Salt: Damaged Tesserae |
| 09 | Copper Ledger: Split Settlement | Threefold Budget |
| 10 | Unglossed Register | Drift Register |
| 11 | Cold Constellation: Twin Plates | Sable Grammar: Fractured Dialects |
| 12 | Mutual Preference | Causal Order |
| 13 | Locked Circuit: Clockwork Labyrinth | Red Dispatch: Shared Rig |
| 14 | Hidden Dendrite | Meridian Ash: Broken Datum |
| 15 | Adjacent Powers | Anisotropic Survey |
| 16 | Reservoir Relay | Coupled Placement |
| 17 | Polyform Foundry | Weighted Syntax |
| 18 | Relative Datum | Sequence Alignment |
| **19** | **Terminal Record** | **`BYPASS_CTF{3v3ry_m1551n9_f4c3_m4773r3d}`** |

---

## Reproduction

```bash
# Cryptographically verify all 35 Layer 1 pages, unpack inner_archive.csv in memory,
# solve Sudoku dispatch, and unlock Terminal Record 19:
python3 solve/wlfrc_layer2.py

# Or re-solve all 36 Layer 2 sub-puzzles from scratch:
python3 solve/wlfrc_layer2.py --no-cache
```

Output:
```text
Layer 1 (C01..C35) verified -> Page 36 token: f100ed2f81cdd4ee66b0ff44fa386ae2e4d5b94ae5de6074bc848ed94c0e2ba3
Solved Sudoku dispatch: DISPATCH-401A2A1E84018525306FDEF2CA79570BDF68DC09BB695500
...
================ TERMINAL RECORD 19 ================
FLAG: BYPASS_CTF{3v3ry_m1551n9_f4c3_m4773r3d}
```
