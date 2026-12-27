# Firefly Darkroom

| Field | Value |
| --- | --- |
| **Category** | Steganography |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Firefly_Darkroom.bmp`](challenge/Firefly_Darkroom.bmp) (`626.8 KiB`) |
| **Solvers** | [`solve/run_darkroom.py`](solve/run_darkroom.py) |
| **Flag** | `BYPASS_CTF{wh47_7h3_l19h7_l3f7_83h1nd}` |

---

## Challenge Description

> A hidden Firefly laboratory yielded two sets of photographic exposures from shortly before its evacuation. Both appear to depict the same scenes, yet the images differ in orientation, color and certain unexpectedly small details. Someone may have used the second exposure to preserve information that could not safely be written down. The surviving photographs hold enough evidence to investigate what was changed.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

**Flag:** `BYPASS_CTF{wh47_7h3_l19h7_l3f7_83h1nd}`

### Summary
1. **Outer BMP (`SNTRAIL1`):** In [`challenge/Firefly_Darkroom.bmp`](challenge/Firefly_Darkroom.bmp) (576×23, 12 paired 23×23 exposures), aligned each transformed negative to its reference exposure (dihedral symmetry, cyclic shift, channel permutation, and mod-256 additive offsets from the anchor card), extracted the `±1` readout bits at `(r+c)%3` to recover the 120-hex-character key, and decrypted + inflated the trailing 653,271-byte inner archive.
2. **Inner BMP (`BMF3`):** Extracted the 456-bit (57-byte) dispatch (`DISPATCH-90D59F51732F85855AFB79EC7795D639ABC293BECE11DE3D`, CRC32 verified) from blue-channel differences across the two 128×128 halves of the inner BMP to seed the 19-record SHAKE-256 + zlib chain (`domain = "SN"`).
3. **18-Record Chained Survey Bulletins:** Solved all 36 sub-challenges across Records 1–18 (including *Calibration Film*, *Walking Survey*, *Anonymous Scans*, *Overlapping Export*, *Meridian Ash: Broken Datum*, *Relative Datum*, *Mosaic of Salt: Damaged Tesserae*, *Matching Vault*, *Anonymous Landmarks*, *Serpentine Film*, *Glass Orchard: False Plates*, *Interaction Ghost*, *Trajectory Forge*, *Cold Constellation: Twin Plates*, *Three-Plane Watermark*, *Hidden Dendrite*, and recurring coding/algebra/combinatorial tasks) to decrypt Record 19 and recover the flag.

---

## Reproduction

```bash
python3 solve/run_darkroom.py
```
