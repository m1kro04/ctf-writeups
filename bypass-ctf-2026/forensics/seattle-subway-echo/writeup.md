# Seattle Subway Echo

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Seattle_Subway_Echo.wav`](challenge/Seattle_Subway_Echo.wav) (`415.4 KiB`) |
| **Solvers** | [`solve/sse_solver.py`](solve/sse_solver.py) |
| **Flag** | `BYPASS_CTF{7h3_w4ll5_wh15p3r_84ck}` |

---

## Challenge Description

> Beneath the ruined streets of Seattle, a recording device captured overlapping sounds from a deserted subway passage. The tunnel carried each sound along several paths, leaving echoes that obscure the sources of the original transmission. A few isolated sounds were recorded before the interference began. The message itself remains buried in the recording, waiting for someone to recover its original form.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

**Flag:** `BYPASS_CTF{7h3_w4ll5_wh15p3r_84ck}`

### Solution Summary

1. **Stage 1 — 2×2 MIMO Echo Deconvolution ([`challenge/Seattle_Subway_Echo.wav`](challenge/Seattle_Subway_Echo.wav))**
   - Parsed custom RIFF chunks `bCFG` and `bDAT`.
   - For each of the 14 stereo 112-frame segments, extracted the exact integer causal 2×2 impulse response `H[0..13]` from the two isolated calibration impulses (`[0, 0, 100]` and `[20, 1, 100]`), causally deconvolved `x[t] = H[0]⁻¹ (y[t] − ∑ H[d] x[t−d])`, and read out 14 byte pairs per segment (`v / 70 + 8`) to assemble the 392-hex-char token.
   - Decrypted and zlib-inflated `bDAT` using the `HMAC-SHA256(SHA256(token), nonce || ctr_be)` keystream to recover the inner WAV (`sha256: 9df08e898addb6499b80a567375f9656dfa08002516e3be275ea3f88a6ed2a62`).

2. **Stage 2 — Inner Dual-Tone Dispatch & 19-Entry `ecAR` Chain ([`solve/sse_solver.py`](solve/sse_solver.py))**
   - Demodulated the 384-sample mono FFT blocks (bins `12..19` × `32..39`) calibrated by the 32-block `A–Z2–7` pilot, Base32-decoded and CRC-verified the dispatch:
     `DISPATCH-056C3A5BCCB80AF4F448202B60023B0B7C2BD61C4EA6D1E6`.
   - Solved all 18 `LNP3` puzzle levels (`domain: "EC"`, adding `Differential Stream` alongside the reusable solver library in `dah_solver.py`) and decrypted terminal Entry 19:
     `BYPASS_CTF{7h3_w4ll5_wh15p3r_84ck}`.

---

## Reproduction

```bash
python3 solve/sse_solver.py
```
