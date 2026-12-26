# The Last Exposure

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 100 |
| **Author** | `4N5H-007` |
| **Challenge File** | [`challenge/The_Last_Exposure.zip`](challenge/The_Last_Exposure.zip) |
| **Solver** | [`solve/solve.py`](solve/solve.py) |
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

## Technical Analysis

1. **Container Inspection:**
   - Unzipping `The_Last_Exposure.zip` extracts `footage.avi` (124 MB, 960 uncompressed 8-bit grayscale `pal8` identity-palette `480×270` DIB frames at 24 fps, stored bottom-up in `00db` chunks starting at offset `1248`).
2. **DVR Recovery & Audit Slates (`frames 0–71` and `900–959`):**
   - **Opening slate (`frame_000.png`):**
     - `SAME CAP-ID = SAME EXPOSURE`
     - `START TAG: 9f07be62`
     - `ARCHIVE BLOCK COUNT: 05`
     - `TAG = SHA256(PREV|NN|DATA)[0:8]`
   - **Closing audit slate (`frame_920.png`):**
     - `EXPECTED END TAG: 61c61436`

   ![Opening DVR Slate](assets/frame_000.png)
   ![Closing Audit Slate](assets/frame_920.png)

3. **Duplicate `CAP-ID` Frame Differencing (`frames 72–899`):**
   - Cropping the bottom-HUD `CAP-ID` bitmap (`rows 245..268, cols 130..200`) across all 828 corridor frames reveals **exactly 20 pairs** of frames sharing an identical `CAP-ID`.
   - Subtracting `frame[b] - frame[a]` over the scene region (`rows 0..240`) cancels the corridor scene and lighting flicker completely, isolating a subtle `+4` pixel-intensity text overlay containing `SEQ`, `PREV`, `NEXT`, and `DATA` on every pair:

   ![Diff Sheet 0](assets/diff_sheet_0.png)
   ![Diff Sheet 1](assets/diff_sheet_1.png)

4. **SHA-256 Chain Verification (Filtering 15 Decoy Records):**
   - Walking the cryptographic hash chain `SHA256(f"{PREV}|{NN}|{DATA}")[:8] == NEXT` from `9f07be62` to `61c61436` uniquely identifies the 5 authentic records:

   | Seq | Frame Pair | `PREV` | `DATA` | `SHA256(PREV\|NN\|DATA)[0:8]` (`NEXT`) |
   | :-: | :-: | --- | --- | --- |
   | `01/05` | `(240, 249)` | `9f07be62` | `BYPASS_CTF{` | `693a93d0` |
   | `02/05` | `(551, 568)` | `693a93d0` | `th3_c4m3r4_` | `84437af6` |
   | `03/05` | `(118, 149)` | `84437af6` | `n3v3r_` | `8238ab5a` |
   | `04/05` | `(731, 762)` | `8238ab5a` | `bl1nk3d` | `d52a77bc` |
   | `05/05` | `(376, 414)` | `d52a77bc` | `}` | `61c61436` |

---

## Reproduction

```bash
python3 solve/solve.py
```

## Flag

```text
BYPASS_CTF{th3_c4m3r4_n3v3r_bl1nk3d}
```
