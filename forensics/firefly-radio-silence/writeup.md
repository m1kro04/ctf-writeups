# Firefly Radio Silence

| Field | Value |
| --- | --- |
| **Category** | Forensics / Radio DSP |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Firefly_Radio_Silence.wav`](challenge/Firefly_Radio_Silence.wav) |
| **Solvers** | [`solve/decode_outer_wav.py`](solve/decode_outer_wav.py), [`solve/narc_helper.py`](solve/narc_helper.py) |
| **Flag** | `BYPASS_CTF{7h3_57471c_l34rn3d_70_51n9}` |

---

## Challenge Description

> A radio recovered from an abandoned Firefly shelter still repeats a series of unfamiliar bursts. At first, the recording sounds like nothing more than interference and static, but someone carefully arranged the transmissions before leaving. Several brief signals recur throughout the recording, suggesting that the damaged audio preserves more of the original message than its appearance would suggest.
>
> Flag format: `BYPASS_CTF{...}`

---

## Stage 1 — Outer RIFF Container (`bCFG` & `bDAT`)

`Firefly_Radio_Silence.wav` embeds custom RIFF chunks `bCFG` (JSON spec) and `bDAT` (encrypted/zlib-compressed inner WAV).

1. **Stereo Demixing:** Fitting the 96 calibration frames $Y = X M^\top$ via least squares yields the exact integer mixing matrix:
   $$M = \begin{pmatrix} 3 & -2 \\ 1 & 4 \end{pmatrix}, \quad \det(M) = 14$$
   Inverting $M$ isolates the clean single-channel signal (`src = (Y @ inv(M).T)[:, 0]`).
2. **Multi-Modulation Burst Demodulation:** The signal carries 16 bursts spanning 8 distinct modulation schemes (`FSK`, `QAM`, `WALSH`, `PPM`, `MULTI`, `PWM`, `PSK`, `CHIRP`), each carrying 16-ary symbols (`0..15`). Matching minimum-L2 template distance for every symbol and fitting each burst's invertible affine nibble map $(a k + b) \bmod 16$ against its 4 training symbols `[0, 3, 5, 10]` recovers 96 data bytes (192-hex-character token).
3. **Inner WAV Decryption:** Deriving `key = SHA256(token_ascii)` and generating an `HMAC-SHA256(key, nonce || ctr_u32be)` XOR stream decrypts `bDAT` and zlib-inflates the inner stereo WAV (`sha256: 7e0c221a36ae7424140b37e1ab9b7aba8d944de5f988489180493370c37d7df1`).

---

## Stage 2 — Inner RIFF Container (`nrly`, `nIDX`, `nARC`)

1. Taking the differential channel $(L - R)/2$ cancels the common-mode jammer.
2. Calibrating against the 16-symbol pilot (`9,840` samples = `16 × 615`, clock stretch `41/40 = 1.025`) recovers the 16-symbol DTMF frequency map.
3. Demodulating the 8 alternating-duration (`615`/`492` samples) `DABCA1`-synced bursts, deinterleaving column-major Hamming(7,4) codewords, resolving duplicate packet indices against `stream_crc = 0x85c42dda`, and zlib-inflating produces the initial dispatch:
   ```text
   DISPATCH-6BF8878E29E77858F898C3F0A5BF922B5544684FA871AB5C
   ```

---

## Stage 3 — 17-Entry `nARC` Chained Archive (`domain = "QB"`)

Unpacking low nibbles of the `u16le` words in `nARC` yields 17 length-prefixed ciphertexts chained via `SHAKE256("QB" || seq_u32be || prev_answers_utf8)` + `zlib`.

| Level | Record 0 | Record 1 |
| :---: | --- | --- |
| 01 | Unglossed Register | Serpentine Film |
| 02 | Binary Lattice | Reordered Alphabet |
| 03 | Lane Permutation | Latent Channel |
| 04 | Projection Calc | Archive of Echoes: Broken Directory |
| 05 | Phantom Choir: Detuned Pilot | Resonance Kernel |
| 06 | Feedback Alphabet | Broken Telegraph: Lost Codebook |
| 07 | Quiet Carrier: Overlapping Frames | Sequence Alignment |
| 08 | Unwritten Parities | Fractional Press |
| 09 | Sheared Codebook | Triangular Function |
| 10 | Erased Stripes | Stripe Morgue |
| 11 | Circular Multiplication | Spectrum Card |
| 12 | Calibration Film | Numbered Shares |
| 13 | Column Cipher | Scarred Inscription |
| 14 | Transposed Bitplanes | Glass Orchard: False Plates |
| 15 | Rotated Bit Bus | Chirp Alphabet |
| 16 | Parity Cathedral: Twin Choirs | Textile Codec |

Decrypting terminal Entry 17 with Level 16's verified answers yields the flag.

---

## Flag

```text
BYPASS_CTF{7h3_57471c_l34rn3d_70_51n9}
```
