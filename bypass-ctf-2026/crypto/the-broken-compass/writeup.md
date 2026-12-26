# The Broken Compass

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 150 |
| **Author** | `4N5H-007` |
| **Challenge File** | [`challenge/The_Broken_Compass.html`](challenge/The_Broken_Compass.html) |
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

## Technical Analysis

Inspecting `The_Broken_Compass.html` reveals an embedded JSON payload inside `<script id="puzzle-data" type="application/json">` describing a classical **20×20 Fleissner turning grille cipher** split into three phases:

1. **Shattered Stencil Assembly (7 Polyomino Fragments):**
   - Seven rectangular/irregular stencil pieces (`REED`, `SILT`, `WREN`, `ASH`, `RUST`, `MOTH`, `FLINT`) must tile a `20×20` frame without overlap.
   - Each cell carries four directional seam descriptors (`e = [N, E, S, W]`), where `'F'` denotes an outer frame boundary edge and matching seam codes must agree across every shared internal cut (`a.e[d] == neighbor.e[(d + 2) % 4]`).
   - Piece `REED` includes a copper rivet (`mark: true`) anchoring it at coordinate `(0, 0)`.
   - Rotating a piece clockwise by 90° maps local `(r, c)` to `(c, h - 1 - r)` and cyclically shifts edges `[e[3], e[0], e[1], e[2]]`.
   - Backtracking over frame-valid placements produces a **unique** 20×20 assembly:

   | Piece ID | CW Quarter-Turns | Top-Left `(r0, c0)` |
   | --- | :-: | :-: |
   | `REED` | `1` | `(0, 0)` |
   | `WREN` | `1` | `(0, 7)` |
   | `RUST` | `3` | `(8, 0)` |
   | `FLINT` | `1` | `(8, 6)` |
   | `MOTH` | `2` | `(8, 14)` |
   | `ASH` | `1` | `(14, 0)` |
   | `SILT` | `2` | `(14, 11)` |

2. **Repairing the 25 Scars (Fleissner Orbit Invariant):**
   - Each cell on the assembled stencil is `'O'` (aperture), `'X'` (solid), or `'?'` (damaged scar).
   - In a valid `20×20` Fleissner turning grille, the 400 cells partition into `100` disjoint 4-cell rotation orbits under 90° clockwise rotation `(r, c) -> (c, 19 - r)`.
   - Every orbit must contain **exactly one** aperture (`'O'`) and three solid cells (`'X'`).
   - Checking all 100 orbits shows each orbit contains at most one `'?'`:
     - If an orbit already has an `'O'`, its `'?'` must be `'X'`.
     - If an orbit has zero `'O'`s, its `'?'` must be `'O'`.
   - This uniquely repairs all **25 scars**, yielding exactly **100 apertures**.

3. **Decoding the Three Transmissions:**
   - Two competing compasses exist: **Dial I / WREN** (first lift East `90°`, clockwise: rotations `[1, 2, 3, 0]`) vs. **Dial II / MOTH** (first lift West `270°`, counterclockwise: `[3, 2, 1, 0]`).
   - **Transmission I (`EMBER`)** — scan mode `row-snake-nw`, testing both dials:
     - **Dial I (`[1, 2, 3, 0]`)** immediately produces valid plaintext matching the handshake:
       > `CHECK/EMBER-27/ TRUE DIAL CONFIRMED. KEEP ITS SENSE FOR THE SECOND LEAF. START THE SECOND LEAF TWO QUARTERS CLOCKWISE FROM THIS LEAF'S FIRST LIFT. READ COLUMNS FROM THE EAST WALL; CLIMB THE FIRST FROM SOUTH TO NORTH, THEN DESCEND THE NEXT. ALTERNATE UNTIL THE WEST WALL. THE SECOND LEAF BEGINS ACK/QUARRY-41/. THE REST AFTER A HASH IS NOISE.`
   - **Transmission II (`QUARRY`)** — starts 2 quarters CW from East (`1 + 2 = 3`, West), same CW sense (`[3, 0, 1, 2]`), scan mode `col-snake-se`:
     > `ACK/QUARRY-41/ THE THIRD LEAF STARTS ONE QUARTER COUNTERCLOCKWISE FROM THIS LEAF'S FIRST LIFT. REVERSE THE TRUE DIAL'S SENSE. FOLLOW THE PERIMETER INWARD: NORTHWEST CORNER EAST, DOWN THE EAST WALL, WEST, THEN NORTH. REPEAT ON EACH INNER RING. THE LAST LEAF STARTS CACHE/9/. JOIN THE FOUR LABELLED WORD STRIPS IN NORTH EAST SOUTH WEST ORDER WITH UNDERSCORES.`
   - **Transmission III (`CACHE`)** — starts 1 quarter CCW from West (`3 - 1 = 2`, South), reversed CCW sense (`[2, 1, 0, 3]`), scan mode `spiral-nw`:
     > `CACHE/9/ THE LAST SUPPLY RECORD. THE STRIPS SURVIVED: WEST=007; EAST=TURNING_GRILLE; SOUTH=CIPHER; NORTH=IT_WAS. BEWARE FALSE SUPPLY IDS: GATE=STILL_ALIVE; RADIO=NO_SIGNAL; TUNNEL=ECHO_19. WRAP THE JOINED STRIPS IN THE EVENT FLAG FORMAT. IF YOU FOUND THIS, KEEP WALKING. WE LEFT THE LIGHTS ON AS LONG AS WE COULD.`

4. **Flag Assembly:**
   - Concatenating `NORTH`, `EAST`, `SOUTH`, `WEST` with underscores:
     `IT_WAS` + `_` + `TURNING_GRILLE` + `_` + `CIPHER` + `_` + `007` = `IT_WAS_TURNING_GRILLE_CIPHER_007`.

---

## Reproduction

```bash
python3 solve/solve.py
```

## Flag

```text
BYPASS_CTF{IT_WAS_TURNING_GRILLE_CIPHER_007}
```
