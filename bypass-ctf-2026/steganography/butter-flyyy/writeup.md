# Butter+Flyyy

| Field | Value |
| --- | --- |
| **Category** | Steganography |
| **Points** | 150 |
| **Author** | `Jack Sparrow` |
| **Challenge File** | [`challenge/butterflyy.zip`](challenge/butterflyy.zip) (`1.3` MiB: 5 vertical PNG strips) |
| **Solver** | [`solve/solve_butterflyy.py`](solve/solve_butterflyy.py) |
| **Visual Evidence** | [`assets/reassembled.png`](assets/reassembled.png) (`1344 × 756` reassembled photograph) |
| **Flag** | `BYPASS_CTF{YOu_GOt_FlaG}` |

---

## Challenge Description

> The cities went quiet long ago, but the birds never left.
>
> Some say that wire once carried five voices, and each voice owned a single word. None of them ever spoke alone, and a thing said in the wrong order is only noise. Let them speak the way a man speaks when he vouches for himself, and the sky behind them will remember where each one stood.
>
> But what sat on that wire was never only what the eye can see.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **`unzip`, `file`, `exiftool`**: Inspected archive contents, PNG dimensions, and ruled out metadata / ancillary PNG chunks (`IHDR → IDAT → IEND` only).
- **Python 3 (`zipfile`, `Pillow` / `PIL`)**:
  - [`solve/solve_butterflyy.py`](solve/solve_butterflyy.py): Computes pixel edge-continuity scores across all strip boundaries, reassembles the full `1344 × 756` RGB image directly from [`challenge/butterflyy.zip`](challenge/butterflyy.zip), saves [`assets/reassembled.png`](assets/reassembled.png), and extracts the row-major RGB LSB bitstream.

---

## Step 1 — Inventory & Clue Analysis

Unpacking [`challenge/butterflyy.zip`](challenge/butterflyy.zip) yields five PNG strips of identical height (`756` px) whose widths sum to `1344` px (a standard 16:9 `1344 × 756` photograph):

| File | Dimensions | Size |
| --- | :---: | ---: |
| `handout/i.png` | `281 × 756` | `282,991` B |
| `handout/am.png` | `246 × 756` | `238,292` B |
| `handout/a.png` | `281 × 756` | `268,101` B |
| `handout/good.png` | `234 × 756` | `231,669` B |
| `handout/boy.png` | `302 × 756` | `300,766` B |

- *"five voices, each voice owned a single word ... the way a man speaks when he vouches for himself"* -> sentence order: **`i` → `am` → `a` → `good` → `boy`** (*"I am a good boy"*).
- *"the sky behind them will remember where each one stood"* -> verifying seam continuity between each strip's rightmost pixel column and every other strip's leftmost pixel column confirms the exact same order quantitatively:

| Right edge → Left edge | `am.png` | `a.png` | `boy.png` | `good.png` | `i.png` |
| --- | :---: | :---: | :---: | :---: | :---: |
| **`i.png`** | **3.40** | 15.08 | 27.65 | 20.46 | — |
| **`am.png`** | — | **2.42** | 22.59 | 14.33 | 48.62 |
| **`a.png`** | 19.95 | — | 20.32 | **2.92** | 52.96 |
| **`good.png`** | 25.64 | 21.52 | **2.76** | — | 52.73 |
| **`boy.png`** | 50.41 | 48.42 | — | 47.11 | 33.48 |

Every adjacent pair has mean absolute RGB channel difference `2.42–3.40`, whereas all non-adjacent pairs exceed `14.3`.

![Reassembled photograph](assets/reassembled.png)

---

## Step 2 — Reassemble First, Then Extract Row-Major RGB LSBs

- **Why per-strip LSB extraction fails:** Reading LSBs of each strip separately and concatenating them reads all 756 rows of `i.png` before `am.png` row 0, scrambling the payload because the steganographic bitstream was embedded across the full `1344 × 756` photograph *prior* to vertical slicing.
- **Correct extraction:** Paste the 5 strips left-to-right into a single `1344 × 756` RGB canvas, then read the LSB (`c & 1`) of `(R, G, B)` across pixels in row-major order and pack bits MSB-first into bytes.
- Searching the resulting byte stream locates `BYPASS_CTF` at byte offset **`151,302`** (bit offset `1,210,416`), NUL-terminated cleanly as:
  ```text
  BYPASS_CTF{YOu_GOt_FlaG}
  ```

---

## Reproduction

```bash
python3 solve/solve_butterflyy.py
```

Output:
```text
Edge diff i.png -> am.png: 3.40
Edge diff am.png -> a.png: 2.42
Edge diff a.png -> good.png: 2.92
Edge diff good.png -> boy.png: 2.76
Saved reassembled image: .../assets/reassembled.png (1344x756)
Offset: 151302 bytes (bit 1210416)
Flag  : BYPASS_CTF{YOu_GOt_FlaG}
```
