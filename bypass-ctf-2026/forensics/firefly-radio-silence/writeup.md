# Firefly Radio Silence

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Firefly_Radio_Silence.wav`](challenge/Firefly_Radio_Silence.wav) (`5,055,484` B stereo 16-bit PCM WAV with custom RIFF chunks) |
| **Solvers** | [`solve/decode_outer_wav.py`](solve/decode_outer_wav.py), [`solve/narc_helper.py`](solve/narc_helper.py) |
| **Flag** | `BYPASS_CTF{7h3_57471c_l34rn3d_70_51n9}` |

---

## Challenge Description

> A radio recovered from an abandoned Firefly shelter still repeats a series of unfamiliar bursts. At first, the recording sounds like nothing more than interference and static, but someone carefully arranged the transmissions before leaving. Several brief signals recur throughout the recording, suggesting that the damaged audio preserves more of the original message than its appearance would suggest.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`struct`, `wave`, `json`, `zlib`, `hashlib`, `hmac`) + NumPy**: Used in [`solve/decode_outer_wav.py`](solve/decode_outer_wav.py) and [`solve/narc_helper.py`](solve/narc_helper.py) for RIFF chunk carving (`bCFG`, `bDAT`, `nrly`, `nIDX`, `nARC`), least-squares linear stereo demixing, matched-filter / L2 template demodulation across 8 physical-layer modulations, Goertzel / FFT dual-tone frequency estimation, and Hamming(7,4) FEC decoding.
- **Shared Multi-Domain Solvers**: Used to unlock the 17-entry `SHAKE256("QB" ...)` inner archive spanning DSP, coding theory, finite-field algebra, and image/codec forensics.

---

## Stage 1 — Outer RIFF Container (`bCFG` & `bDAT`): Stereo Demixing & 8-Modulation Burst Recovery

### 1. Discovering Hidden RIFF Chunks
Scanning RIFF chunks inside [`challenge/Firefly_Radio_Silence.wav`](challenge/Firefly_Radio_Silence.wav) reveals two custom chunks appended alongside standard `fmt ` and `data`:
- `bCFG`: JSON physical-layer specification describing a 2-channel mixed stereo audio stream, 96 calibration frames, 16 data bursts using 8 different 16-ary modulation schemes, and HMAC-SHA256 CTR decryption parameters for `bDAT`.
- `bDAT`: Encrypted, zlib-compressed inner stereo WAV file.

### 2. Why Least-Squares Stereo Unmixing Was Required
Listening to or analyzing either stereo channel directly sees heavy crosstalk because the transmitter linearly mixed two source waveforms $X \in \mathbb{R}^{N \times 2}$ via an unknown $2 \times 2$ mixing matrix $M$:
$$Y = X M^\top$$
Solving $\min_M \|Y_{\text{cal}} - X_{\text{cal}} M^\top\|_F$ on the 96 known calibration frames via `numpy.linalg.lstsq` recovers the **exact integer mixing matrix**:
$$M = \begin{pmatrix} 3 & -2 \\ 1 & 4 \end{pmatrix}, \quad \det(M) = 14$$
Applying $X = Y (M^{-1})^\top$ cleanly isolates channel 0 (`src = (Y @ np.linalg.inv(M).T)[:, 0]`) with near-zero residual noise.

### 3. Multi-Modulation Demodulation & Affine Nibble Calibration (`decode_outer_wav.py`)
The isolated channel carries 16 bursts spanning **8 distinct 16-ary modulation families**: `FSK`, `QAM`, `WALSH`, `PPM`, `MULTI`, `PWM`, `PSK`, and `CHIRP`.
- For every symbol window, we synthesize all 16 reference waveforms specified by `bCFG` and choose the index $k \in [0, 15]$ minimizing Euclidean ($L_2$) template distance — an optimal matched-filter receiver under additive white noise.
- Each burst scrambles its 16-ary nibble alphabet by an unknown invertible affine map $v = (a k + b) \bmod 16$ ($\gcd(a, 16) = 1$). Exhaustively checking all $8 \times 16 = 128$ valid `(a, b)` pairs against the 4 known training symbols `[0, 3, 5, 10]` uniquely identifies each burst's affine map and recovers 96 payload bytes (a 192-hex-character ASCII token).
- Deriving `key = SHA256(token_ascii)` and XORing `bDAT` with `HMAC-SHA256(key, nonce || ctr_u32be)`, then zlib-inflating, produces the verified inner stereo WAV (`Firefly_Radio_Silence_inner.wav`):
  ```text
  inner_wav_sha256 = 7e0c221a36ae7424140b37e1ab9b7aba8d944de5f988489180493370c37d7df1
  ```

---

## Stage 2 — Inner RIFF Container (`nrly`, `nIDX`, `nARC`): Differential DTMF & Clock-Stretch Calibration

The inner WAV carries three custom RIFF chunks:
- `nrly`: JSON physical-layer spec for a differential stereo DTMF transmission with common-mode jamming, clock drift, alternating symbol durations, and column-interleaved Hamming(7,4) FEC.
- `nIDX`: Archive index setting `domain = "QB"` and `count = 17`.
- `nARC`: 17 `u32le` length-prefixed ciphertexts packed into the low nibbles (high nibble first) of little-endian `u16` words.

### Signal Recovery Steps
1. **Common-Mode Jammer Cancellation:** Because identical high-power interference is injected onto both stereo channels while the signal is antipodal ($+s$ on $L$, $-s$ on $R$), computing $(L - R) / 2$ annihilates the jammer completely.
2. **Fractional Clock-Stretch Calibration:** Measuring the 16-symbol reference pilot (`9,840` samples = `16 × 615` instead of nominal `16 × 600`) reveals an exact clock-stretch ratio of **$41/40 = 1.025$**. Scaling the DTMF filterbank target frequencies by $40/41$ sharpens every dual-tone peak and recovers the 16-symbol DTMF frequency-pair table.
3. **Alternating-Duration Sync, Hamming(7,4) FEC & Packet Deduplication:** Detecting the 8 `DABCA1`-synchronized bursts (alternating `615` and `492` samples per symbol), deinterleaving column-major Hamming(7,4) codewords to correct single-bit errors, choosing the clean packet subset matching `stream_crc = 0x85c42dda`, and zlib-inflating yields the Stage 3 dispatch:
   ```text
   DISPATCH-6BF8878E29E77858F898C3F0A5BF922B5544684FA871AB5C
   ```

---

## Stage 3 — 17-Entry `nARC` Chained Archive (`domain = "QB"`)

Unpacking the low nibbles from `nARC` yields 17 length-prefixed ciphertexts chained via:
$$\text{keystream}_i = \text{SHAKE256}(\text{"QB"} \parallel \text{u32be}(i) \parallel \text{prev\_answers\_utf8})$$
Each inflated entry `1..16` contains two records (`Record 0`, `Record 1`) whose canonical answers join with `\n` to unlock the next level:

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

### Key Puzzle-Family Techniques Used Across Levels 1–16
- **DSP & Audio Forensics (`Phantom Choir`, `Quiet Carrier`, `Spectrum Card`, `Chirp Alphabet`, `Resonance Kernel`):** Pilot-based clock-drift estimation, matched-filter / chirp-slope correlation, Goertzel dual-tone detection, and causal FIR deconvolution via RANSAC.
- **Image & Bitplane Forensics (`Serpentine Film`, `Calibration Film`, `Transposed Bitplanes`, `Glass Orchard: False Plates`):** Undoing serpentine/transposed scanline transforms, template-calibrating grayscale distortion maps, and isolating clean glass-plate homographies/stencils from decoy plates.
- **Coding Theory & Finite-Field Algebra (`Parity Cathedral`, `Numbered Shares`, `Stripe Morgue`, `Erased Stripes`, `Circular Multiplication`, `Binary Lattice`, `Triangular Function`, `Sheared Codebook`, `Rotated Bit Bus`):** Berlekamp–Welch decoding over $\mathbb{F}_{257}/\mathbb{F}_{65537}$, polynomial square roots, $\text{GF}(2)$ per-bit RANSAC, and $L_1$ LP tomography (`Projection Calc`).
- **Compression, Codecs & Sequence Recovery (`Archive of Echoes`, `Textile Codec`, `Fractional Press`, `Broken Telegraph`, `Scarred Inscription`, `Latent Channel`, `Sequence Alignment`):** RLE/MTF/BWT inversion, arbitrary-precision arithmetic decoding, Kraft-sum Huffman search, Viterbi HMM, and Needleman–Wunsch DP.

Submitting Level 16's verified answers decrypted terminal Entry 17 directly to the flag.

---

## Reproduction

```bash
# Stage 1: Demix stereo WAV, demodulate 16 multi-modulation bursts, and decrypt inner WAV
python3 solve/decode_outer_wav.py
```

Stage 2 & 3 `nARC` unpacking and decryption utilities are provided in [`solve/narc_helper.py`](solve/narc_helper.py).

---

## Flag

```text
BYPASS_CTF{7h3_57471c_l34rn3d_70_51n9}
```
