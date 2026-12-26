# The Last Exposure

| Field | Value |
| --- | --- |
| **Category** | Steganography |
| **Points** | 100 |
| **Author** | `4N5H-007` |
| **Challenge File** | [`challenge/The_Last_Exposure.zip`](challenge/The_Last_Exposure.zip) (`77,310,243` B → `footage.avi`, `124 MB`, 960 uncompressed frames) |
| **Solver** | [`solve/solve.py`](solve/solve.py) |
| **Visual Evidence** | [`assets/`](assets/) (`frame_000.png`, `frame_920.png`, `diff_sheet_0.png`, `diff_sheet_1.png`) |
| **Flag** | `BYPASS_CTF{th3_c4m3r4_n3v3r_bl1nk3d}` |

---

## Challenge Description

> Long after the infected breached the quarantine zone, Camera 07 was still recording.
>
> Forty seconds of footage survived the collapse. An empty corridor, flickering lights, and a silence broken only by the failing recorder.
>
> The archived transmission is fragmented, corrupted, and contaminated with false records. Somewhere within the footage, the original message remains intact.
>
> The camera never blinked. But something between its memories changed.
>
> Recover the authentic transmission.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`zipfile`, `struct`, `hashlib`, `collections`)** + **NumPy** + **Pillow (`PIL.Image`)** ([`solve/solve.py`](solve/solve.py)): Used to parse raw RIFF/AVI `00db` DIB chunks directly without re-encoding or lossy video decoding (critical because lossy frame extraction could distort a `+4` pixel-intensity steganographic watermark!).
- **Exact Frame-to-Frame Pixel Differencing**: Chosen because the opening slate hints *"SAME CAP-ID = SAME EXPOSURE"* and the prompt says *"something between its memories changed"* — subtracting two frames captured under the same `CAP-ID` cancels the complex corridor scene and lighting flicker identically to zero everywhere except the hidden message pixels.

---

## Step-by-Step Technical Analysis

### 1. Direct Binary AVI Inspection (Why Raw `00db` Parsing Was Used)

Unzipping [`challenge/The_Last_Exposure.zip`](challenge/The_Last_Exposure.zip) produces `footage.avi` (`124,424,960` bytes):
- Stream format: **960 uncompressed 8-bit grayscale (`pal8` identity palette)** frames at `480×270` resolution, 24 fps (40 seconds total).
- Each frame is stored bottom-up in a `00db` chunk of `480 × 270 = 129,600` raw bytes starting inside the `movi` list at byte offset `1248`.
- Parsing raw `00db` chunks directly with Python + NumPy (flipping vertically with `[::-1, :]`) is both lossless and finishes scanning all 960 frames in under 1 second without invoking `ffmpeg`.

### 2. Reading the Opening & Closing DVR Audit Slates

Rendering the beginning (`frames 0–71`) and ending (`frames 900–959`) reveals explicit protocol documentation embedded into the footage itself:

- **Opening DVR Recovery Slate (`frame_000.png`):**
  - `SAME CAP-ID = SAME EXPOSURE`
  - `START TAG: 9f07be62`
  - `ARCHIVE BLOCK COUNT: 05`
  - `TAG = SHA256(PREV|NN|DATA)[0:8]`
- **Closing Audit Slate (`frame_920.png`):**
  - `EXPECTED END TAG: 61c61436`

| Opening DVR Slate (`frame 0`) | Closing Audit Slate (`frame 920`) |
| :---: | :---: |
| ![Opening DVR Slate](assets/frame_000.png) | ![Closing Audit Slate](assets/frame_920.png) |

### 3. Finding Duplicate `CAP-ID` Exposures & Extracting the `+4` Watermark

Between the slates (`frames 72–899`, 828 corridor frames), each frame displays a HUD overlay along the bottom containing a `CAP-ID` identifier at `rows 245..268, cols 130..200`.

- **Why hashing the cropped HUD bitmap works:** Because the `CAP-ID` text is rendered cleanly onto a static HUD bar, hashing `frame[245:268, 130:200].tobytes()` groups all 828 frames by exact `CAP-ID` without needing fragile OCR.
- Grouping reveals **exactly 20 duplicate pairs** `(frame_a, frame_b)` sharing an identical `CAP-ID`.
- Taking the signed difference `diff = frame_b.astype(int16) - frame_a.astype(int16)` over the scene region (`rows 0..240`) cancels the corridor walls, noise, and flicker completely, exposing a **faint `+4` luminance text overlay** (invisible to the naked eye on a single frame!) that becomes razor-sharp when thresholded (`diff > 0` scaled to `255`):

![Contact Sheet 0 of Duplicate CAP-ID Frame Differences](assets/diff_sheet_0.png)
![Contact Sheet 1 of Duplicate CAP-ID Frame Differences](assets/diff_sheet_1.png)

Each of the 20 difference images carries a structured record with four fields: `SEQ`, `PREV`, `NEXT`, and `DATA`.

### 4. Cryptographic Hash-Chain Verification (Rejecting 15 Decoy Records)

As warned in the description (*"contaminated with false records"*), 15 of the 20 extracted records are decoys (forged chunks or broken links). Walking the deterministic SHA-256 chain:
$$\text{NEXT} = \text{SHA256}(\texttt{"\{PREV\}|\{NN\}|\{DATA\}"})\text{[:8]}$$
from `START TAG = 9f07be62` to `EXPECTED END TAG = 61c61436` across `05` blocks uniquely selects the 5 authentic segments:

| Seq (`NN`) | Duplicate Frame Pair | `PREV` | `DATA` | `SHA256(PREV\|NN\|DATA)[0:8]` (`NEXT`) |
| :-: | :-: | --- | --- | --- |
| `01/05` | `(240, 249)` | `9f07be62` | `BYPASS_CTF{` | `693a93d0` |
| `02/05` | `(551, 568)` | `693a93d0` | `th3_c4m3r4_` | `84437af6` |
| `03/05` | `(118, 149)` | `84437af6` | `n3v3r_` | `8238ab5a` |
| `04/05` | `(731, 762)` | `8238ab5a` | `bl1nk3d` | `d52a77bc` |
| `05/05` | `(376, 414)` | `d52a77bc` | `}` | `61c61436` |

Concatenating the verified `DATA` fields reproduces the flag, and the final digest `61c61436` matches the closing audit slate exactly.

---

## Reproduction

```bash
python3 solve/solve.py
```

The script automatically extracts `footage.avi` from `challenge/The_Last_Exposure.zip`, locates all 20 duplicate `CAP-ID` frame pairs, saves the difference contact sheets, and cryptographically verifies the 5-link SHA-256 chain.

---

## Flag

```text
BYPASS_CTF{th3_c4m3r4_n3v3r_bl1nk3d}
```
