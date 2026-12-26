# The Broken Compass

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 150 |
| **Author** | `4N5H-007` |
| **Challenge File** | [`challenge/The_Broken_Compass.html`](challenge/The_Broken_Compass.html) (`44,815` B interactive HTML + embedded JSON) |
| **Solver** | [`solve/solve.py`](solve/solve.py) |
| **Flag** | `BYPASS_CTF{IT_WAS_TURNING_GRILLE_CIPHER_007}` |

---

## Challenge Description

> Beyond the quarantine zone, a missing survivor left behind three intercepted transmissions, a shattered stencil, and two compasses that disagree.
>
> His journal is all that remains. Somewhere between the damaged fragments and the distorted signals lies his final message.
>
> Not every direction leads to the truth.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Methodology Used

- **Python 3 Standard Library (`re`, `json`)** ([`solve/solve.py`](solve/solve.py)): Used to extract the embedded `<script id="puzzle-data" type="application/json">` payload directly from the HTML rather than manually manipulating the browser UI, guaranteeing zero human transcription errors across a 400-cell grille.
- **Exact Backtracking with Seam/Frame Pruning**: Chosen for assembling the 7 polyomino stencil fragments because the rigid copper-rivet anchor at `(0, 0)` and edge-matching invariants prune the search space to a single unique tiling in milliseconds.
- **Group-Orbit Invariant Deduction ($C_4$ Action)**: Used to mathematically repair all 25 damaged `'?'` cells without brute force by exploiting the defining property of a Fleissner turning grille.

---

## Step-by-Step Technical Analysis

### 1. Extracting the Embedded Puzzle Specification

Inspecting the source of [`challenge/The_Broken_Compass.html`](challenge/The_Broken_Compass.html) reveals a self-contained JSON blob inside `<script id="puzzle-data" type="application/json">` containing:
- `pieces`: 7 shattered stencil fragments (`REED`, `SILT`, `WREN`, `ASH`, `RUST`, `MOTH`, `FLINT`), where each cell stores its cell value (`'O'` aperture, `'X'` solid, `'?'` damaged scar), optional `mark: true` rivet flag, and a 4-element directional edge array `e = [N, E, S, W]`.
- `transmissions`: 3 ciphertext 20×20 character grids (`EMBER`, `QUARRY`, `CACHE`).
- Journal metadata describing two competing compasses (**Dial I / WREN** vs. **Dial II / MOTH**).

### 2. Reassembling the Shattered 20×20 Stencil

Why edge-matching backtracking works immediately:
- Every cell edge labeled `'F'` must lie on the outer border of the `20×20` frame (`r = 0` for North, `c = 19` for East, `r = 19` for South, `c = 0` for West), and conversely no non-`'F'` edge may touch the frame boundary.
- Every internal edge between adjacent cells belonging to different pieces must carry **identical seam codes** across opposite directions: `cell_a.e[d] == neighbor.e[(d + 2) % 4]`.
- Rotating a piece clockwise by $90^\circ$ transforms local cell coordinates $(r, c) \mapsto (c, H - 1 - r)$ and cyclically shifts its edge array $[N, E, S, W] \mapsto [W, N, E, S]$.
- Piece `REED` carries a copper rivet (`mark: true`) fixed at `(0, 0)`, immediately locking `REED` to top-left orientation `rot = 1` and eliminating global rotational symmetry.

Running constraint-pruned backtracking in [`solve/solve.py`](solve/solve.py) yields a **unique** 400-cell assembly:

| Piece ID | CW Quarter-Turns | Top-Left `(r0, c0)` |
| --- | :-: | :-: |
| `REED` | `1` | `(0, 0)` |
| `WREN` | `1` | `(0, 7)` |
| `RUST` | `3` | `(8, 0)` |
| `FLINT` | `1` | `(8, 6)` |
| `MOTH` | `2` | `(8, 14)` |
| `ASH` | `1` | `(14, 0)` |
| `SILT` | `2` | `(14, 11)` |

### 3. Repairing the 25 Scars via Fleissner $C_4$ Orbit Partition

In a classical **Fleissner turning grille** of even order $N = 20$, rotating the stencil $90^\circ$ clockwise maps cell $(r, c) \mapsto (c, 19 - r)$. This $C_4$ rotation group partitions all $20 \times 20 = 400$ cells into exactly **$100$ disjoint 4-cell orbits**:
$$\{(r, c),\ (c, 19 - r),\ (19 - r, 19 - c),\ (19 - c, r)\}$$

For the grille to visit every cell in the 400-character ciphertext grid **once and only once** across four quarter-turns, each 4-cell orbit must contain **exactly one aperture (`'O'`)** and **three solid cells (`'X'`)**.

Checking all 100 orbits in the assembled stencil shows every orbit has at most one `'?'` scar:
- If the other 3 known cells in the orbit already contain an `'O'`, the `'?'` **must be `'X'`**.
- If the other 3 known cells are all `'X'`, the `'?'` **must be `'O'`**.

This deterministically repairs all **25 scars** with zero ambiguity, producing a valid stencil with exactly **100 apertures**.

### 4. Resolving the Competing Compasses & Decoding All 3 Transmissions

For each leaf, the grille is placed in 4 consecutive quarter-turn orientations, and at each orientation the 100 visible ciphertext characters are read according to the leaf's scan order:

1. **Transmission I (`EMBER`) — Choosing the True Compass:**
   - Scan mode: `row-snake-nw` (boustrophedon row scan starting NW: left-to-right on even rows, right-to-left on odd rows).
   - Testing **Dial I / WREN** (first lift East = `1`, clockwise `[1, 2, 3, 0]`) vs. **Dial II / MOTH** (first lift West = `3`, counterclockwise `[3, 2, 1, 0]`): Dial II yields gibberish, while **Dial I (`[1, 2, 3, 0]`)** produces clean English plaintext containing the expected handshake:
     > `CHECK/EMBER-27/ TRUE DIAL CONFIRMED. KEEP ITS SENSE FOR THE SECOND LEAF. START THE SECOND LEAF TWO QUARTERS CLOCKWISE FROM THIS LEAF'S FIRST LIFT. READ COLUMNS FROM THE EAST WALL; CLIMB THE FIRST FROM SOUTH TO NORTH, THEN DESCEND THE NEXT. ALTERNATE UNTIL THE WEST WALL. THE SECOND LEAF BEGINS ACK/QUARRY-41/. THE REST AFTER A HASH IS NOISE.`

2. **Transmission II (`QUARRY`) — Following Leaf I's Instructions:**
   - First lift: 2 quarters CW from East (`(1 + 2) % 4 = 3`, West), keeping CW sense $\Rightarrow$ `[3, 0, 1, 2]`.
   - Scan mode: `col-snake-se` (columns from East wall `c = 19` down to `c = 0`, alternating South-to-North on `c = 19, 17, ...` and North-to-South on `c = 18, 16, ...`).
   - Decrypted plaintext:
     > `ACK/QUARRY-41/ THE THIRD LEAF STARTS ONE QUARTER COUNTERCLOCKWISE FROM THIS LEAF'S FIRST LIFT. REVERSE THE TRUE DIAL'S SENSE. FOLLOW THE PERIMETER INWARD: NORTHWEST CORNER EAST, DOWN THE EAST WALL, WEST, THEN NORTH. REPEAT ON EACH INNER RING. THE LAST LEAF STARTS CACHE/9/. JOIN THE FOUR LABELLED WORD STRIPS IN NORTH EAST SOUTH WEST ORDER WITH UNDERSCORES.`

3. **Transmission III (`CACHE`) — Following Leaf II's Instructions:**
   - First lift: 1 quarter CCW from West (`(3 - 1) % 4 = 2`, South), **reversing** the true dial's sense (now CCW) $\Rightarrow$ `[2, 1, 0, 3]`.
   - Scan mode: `spiral-nw` (clockwise inward perimeter spiral starting from `(0, 0)` heading East).
   - Decrypted plaintext:
     > `CACHE/9/ THE LAST SUPPLY RECORD. THE STRIPS SURVIVED: WEST=007; EAST=TURNING_GRILLE; SOUTH=CIPHER; NORTH=IT_WAS. BEWARE FALSE SUPPLY IDS: GATE=STILL_ALIVE; RADIO=NO_SIGNAL; TUNNEL=ECHO_19. WRAP THE JOINED STRIPS IN THE EVENT FLAG FORMAT. IF YOU FOUND THIS, KEEP WALKING. WE LEFT THE LIGHTS ON AS LONG AS WE COULD.`

### 5. Flag Assembly (Filtering False Supply IDs)

Ignoring the three decoy IDs (`GATE`, `RADIO`, `TUNNEL`) and joining the four cardinal strips in `NORTH_EAST_SOUTH_WEST` order yields:
`IT_WAS` + `_` + `TURNING_GRILLE` + `_` + `CIPHER` + `_` + `007` = `IT_WAS_TURNING_GRILLE_CIPHER_007`.

---

## Reproduction

```bash
python3 solve/solve.py
```

---

## Flag

```text
BYPASS_CTF{IT_WAS_TURNING_GRILLE_CIPHER_007}
```
