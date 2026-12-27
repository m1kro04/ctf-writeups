# Joel's Tuning Fork

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 100 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Joels_Tuning_Fork.wav`](challenge/Joels_Tuning_Fork.wav) (`388.0 KiB`) |
| **Solvers** | [`solve/jtf_harness.py`](solve/jtf_harness.py), [`solve/jtf_solve.py`](solve/jtf_solve.py), [`solve/jtf_state.json`](solve/jtf_state.json) |
| **Flag** | `BYPASS_CTF{qu137_57r1n95_571ll_51n9}` |

---

## Challenge Description

> A portable recorder recovered from a deserted cabin contains a series of short tones interspersed with unfamiliar calibration sounds. Tommy suspects the recording was used to carry a message rather than music. The original transmission appears to have survived, even though its timing and channels no longer sound as expected.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

The flag for **Joel's Tuning Fork** is:

`BYPASS_CTF{qu137_57r1n95_571ll_51n9}`

### Solution Summary

1. **WAV Chunk & Audio Deconvolution** ([`challenge/Joels_Tuning_Fork.wav`](challenge/Joels_Tuning_Fork.wav), [`solve/jtf_harness.py`](solve/jtf_harness.py)):
   - Extracted the embedded `qCFG` RIFF chunk containing burst parameters, template formulas, and a 19-page sealed notebook.
   - Measured the causal 5-tap impulse response `h = [4, 0, -1, 0, 2]` from the first 32 calibration frames (`amplitude 100` at frame 0) and deconvolved all 6 audio bursts (`two-tone`, `phase`, `chirp`, `position`, `amplitude`, `parallel`).
   - Matched each symbol against its 16 templates, inverted each burst's affine label mapping `k = (a*x + b) mod 16` from its known prefix `[1, 4, 10]`, and packed the recovered nibbles into the 48-byte hex native token:
     `320f4b276528613953d8a6f4e8dd1b69a866d29fc01c840e24f1b6bacaeefd10cf3a8e4231bdbe262bddca1a0f8779b3`

2. **Chained Sealed Notebook Decryption** ([`solve/jtf_solve.py`](solve/jtf_solve.py)):
   - Decrypted each page `n = 1..19` with HMAC-SHA256 CTR stream cipher keyed by `SHA256(previous_answer || salt)` and `zlib` inflation (SHA-256 verified at each page).
   - Reused existing solvers from `solve.py` for pages 1–10 and 15–17, and added solvers for the 5 new page types (8-lane XOR/permuted archive on page 11, permuted Base32 on page 12, differential QPSK on page 13, chirp-slope modulation on page 14, and row-shifted PPM calibration film on page 18), unlocking terminal Page 19 with the flag.

---

## Reproduction

```bash
python3 solve/jtf_solve.py
```
