# Dead Air Hymn

| Field | Value |
| --- | --- |
| **Category** | Steganography |
| **Points** | 200 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Dead_Air_Hymn.wav`](challenge/Dead_Air_Hymn.wav) (`6,391,070` B stereo 16-bit PCM WAV with custom RIFF chunks) |
| **Solvers** | [`solve/dah_solver.py`](solve/dah_solver.py) (`200 KB` unified DSP + 74-family solver), [`solve/dah_cache.json`](solve/dah_cache.json) |
| **Flag** | `BYPASS_CTF{dead_air_hymn_1d946854842a069aa56e4dec90da72fb}` |

---

## Challenge Description

> A damaged radio in an abandoned safehouse plays a final transmission from the night the evacuation failed.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`struct`, `wave`, `json`, `hashlib`, `zlib`, `collections`, `heapq`, `itertools`, `fractions`) + NumPy + SciPy (`scipy.optimize.milp`, `scipy.optimize.linprog`, `scipy.signal`)**:
  - Built as a single self-contained, resumable engine ([`solve/dah_solver.py`](solve/dah_solver.py), `199,942` bytes) backed by [`solve/dah_cache.json`](solve/dah_cache.json).
  - **Why SciPy + NumPy were essential:** Stage 1 requires precision fractional-sample DSP filtering and Goertzel/FFT dual-tone calibration; Stage 2 spans **74 distinct puzzle families** across 108 records, where `scipy.optimize.milp` (HiGHS) solves NP-hard QAP, balanced cut, 4-coloring, 3D knapsack, Killer Latin Square, and tomography problems cleanly to proven global optimality without writing separate C++ binaries for each one.

---

## Stage 1 — `NR2` Stereo Differential DTMF Dispatch & Custom RIFF Carving

Inspecting the RIFF structure of [`challenge/Dead_Air_Hymn.wav`](challenge/Dead_Air_Hymn.wav) (`6.39 MB`) exposes three custom chunks alongside standard `fmt ` and `data`:
- **`nrly`**: JSON physical-layer specification describing a stereo differential DTMF transmission with an alternating-duration symbol schedule, a 16-symbol reference pilot, and column-interleaved Hamming(7,4) FEC.
- **`nIDX`**: Archive index declaring `domain = "DH"`, `count = 55`, and the `SHAKE256` chaining rule:
  $$\text{keystream}_i = \text{SHAKE256}(\text{"DH"} \parallel \text{u32be}(i) \parallel \text{prev\_answers\_utf8})$$
- **`nARC`**: 55 `u32le` length-prefixed ciphertexts steganographically packed into the **low nibbles** (high nibble first) of little-endian `u16` audio-style words.

### Signal Recovery Steps (Why Each DSP Step Was Necessary)
1. **Common-Mode Jammer Cancellation:** Listening to either channel alone is overwhelmed by broadband jamming. Because the jammer is identical (common-mode) on `L` and `R` while the DTMF transmission is antipodal ($+s$ on `L`, $-s$ on `R`), computing $(L - R)/2$ cancels the jammer down to the quantization floor.
2. **Fractional Clock-Stretch Calibration ($41/40 = 1.025$):** Measuring the 16-symbol pilot burst yields `9,840` samples (`16 × 615` instead of nominal `16 × 600`), revealing an exact playback stretch factor of **$41/40$**. Rescaling the DTMF filter frequencies by $40/41$ aligns every dual-tone spectral peak cleanly and establishes the 16-symbol frequency-pair mapping.
3. **Alternating-Duration `DABCA1` Bursts, Hamming(7,4) FEC & CRC Selection:** Scanning for the 8 `DABCA1`-synchronized bursts (whose symbols alternate between `615` and `492` samples), deinterleaving column-major Hamming(7,4) codewords to correct single-bit errors, selecting the duplicate-packet combination matching `stream_crc = 0x1f235eaf`, and zlib-inflating recovers the Stage 2 dispatch:
   ```text
   DISPATCH-E02E116A84FBD5D1175F53FBC32DDDEB1A55AD55EF66B762
   ```

---

## Stage 2 — 55-Entry `nARC` (`NRC4`) Chained Gauntlet (74 Unique Puzzle Families)

Each decrypted and zlib-inflated entry `1..54` uses the `NRC4` binary framing (`b"NRC4"` followed by two `u32le len | JSON` records). Solving both records and joining their canonical answers with `\n` cryptographically unlocks and verifies the next entry (`Levels 48..54` repeat earlier puzzle families).

| Level | Record 0 | Record 1 |
| :---: | --- | --- |
| 01 | Polyform Foundry | Interaction Ghost |
| 02 | Numbered Shares | Rational Refraction |
| 03 | Serial Operators | Mosaic of Salt: Damaged Tesserae |
| 04 | Cipher Cages | Broken Telegraph: Lost Codebook |
| 05 | Serpentine Film | Column Cipher |
| 06 | Field of Mirrors | Lane Permutation |
| 07 | Coupled Placement | State Echo |
| 08 | Exponent Ledger | Interference Spectrum |
| 09 | Fractional Press | Matching Vault |
| 10 | Resonance Kernel | Ivory Mosaic: Missing Runs |
| 11 | Unwritten Parities | Mixed Radix |
| 12 | Integer Lifts | Root Register |
| 13 | Sequence Alignment | Masked Parity Volume |
| 14 | Split Codeword | Shifted Scanlines |
| 15 | Triangular Function | Phantom Choir: Detuned Pilot |
| 16 | Perspective Survey | Weighted Syntax |
| 17 | Projection Calc | Carry Cipher |
| 18 | Threefold Budget | Feedback Alphabet |
| 19 | Relative Datum | Spectrum Card |
| 20 | Eight-Lane Stegogram | Signed Road Register |
| 21 | Erased Stripes | Adjacent Powers |
| 22 | Two Half-Rounds | Projective Alphabet |
| 23 | Phase Mesh | Nonlinear Parity |
| 24 | Three-Plane Watermark | Textile Codec |
| 25 | Drifted Public Clocks | Rotated Bit Bus |
| 26 | Causal Order | Fragmented Seating |
| 27 | Black Pendulum: Phantom Clock | Sealed Cargo |
| 28 | Packed Oracle | Twofold Inventory |
| 29 | Quadrature Watermark | Archive of Echoes: Broken Directory |
| 30 | Frozen Recurrence | Cold Constellation: Twin Plates |
| 31 | Reversible Loom | Quiet Carrier: Overlapping Frames |
| 32 | Residue Chronicle | Balanced Severance |
| 33 | Clockwork Oracle: Scrambled Register Bus | Composite Register |
| 34 | Feedback Cell | Residue Mirror |
| 35 | Chirp Alphabet | Latent Channel |
| 36 | Reordered Alphabet | Subset Transcript |
| 37 | Prism Matrix | Sable Grammar: Fractured Dialects |
| 38 | Hidden Dendrite | Parity Cathedral: Twin Choirs |
| 39 | Circular Multiplication | Trellis Echo |
| 40 | Overlapping Export | Binary Lattice |
| 41 | Glass Orchard: False Plates | Unglossed Register |
| 42 | Circular Bloom: Repeated Islands | Scarred Inscription |
| 43 | Differential Phase | Drift Register |
| 44 | State Bus | Congruence Matrix |
| 45 | Network Projection | Sheared Codebook |
| 46 | Ghost Instrument: Coupled Sensors | Stripe Morgue |
| 47 | Anonymous Scans | Postfix Scriptorium |
| 48 | Drift Register | Cipher Cages |
| 49 | Eight-Lane Stegogram | Masked Parity Volume |
| 50 | State Echo | Frozen Recurrence |
| 51 | Stripe Morgue | Congruence Matrix |
| 52 | Residue Mirror | Unwritten Parities |
| 53 | Packed Oracle | Reversible Loom |
| 54 | Perspective Survey | Sequence Alignment |

### Technical Breakdown of Distinctive Puzzle Families in `dah_solver.py`
- **Audio, Radio & Steganographic Watermarks (`Three-Plane Watermark`, `Quadrature Watermark`, `Eight-Lane Stegogram`, `Differential Phase`, `Chirp Alphabet`, `Phantom Choir`, `Quiet Carrier`, `Spectrum Card`, `Shifted Scanlines`, `Serpentine Film`):**
  - `Differential Phase`: DQPSK phase-difference demodulation using calibrated differential constellation angles.
  - `Three-Plane Watermark` & `Quadrature Watermark`: Extracts hidden payloads embedded across orthogonal carrier/color planes via matched-filter projection and parity verification.
  - `Shifted Scanlines`: Recovers per-row circular horizontal shift offsets by minimizing adjacent-row vertical gradient/correlation energy before reading the unshifted image.
- **Bioinformatics / Sequence Assembly (`Circular Bloom: Repeated Islands`, `Sequence Alignment`, `Scarred Inscription`, `Hidden Dendrite`):**
  - `Circular Bloom: Repeated Islands`: Assembles a circular genome containing repeated substring islands from paired-end reads via De Bruijn graph Eulerian path resolution constrained by insert-size span distances.
- **Spatial Registration & Vision (`Mosaic of Salt`, `Cold Constellation`, `Relative Datum`, `Anonymous Scans`, `Perspective Survey`, `Glass Orchard`):**
  - 7×7 damaged PPM jigsaw assembly, 2D reflected-similarity star-plate matching, 3D octahedral/Procrustes survey alignment, and exact rational $\mathbb{Q}$ homography RANSAC.
- **Optimization & Exact Search (`Coupled Placement`, `Balanced Severance`, `Threefold Budget`, `Sealed Cargo`, `Interference Spectrum`, `Cipher Cages`, `Polyform Foundry`, `Ivory Mosaic`, `Twofold Inventory`, `Subset Transcript`):**
  - Formulated via `scipy.optimize.milp` (HiGHS), exact cover backtracking, bitmask nonogram line-DP, and Meet-in-the-Middle.
- **Algebra, Crypto & VMs (`Numbered Shares`, `Rational Refraction`, `Field of Mirrors`, `Parity Cathedral`, `Two Half-Rounds`, `Scrambled Register Bus`, `Packed Oracle`, `Reversible Loom`, `State Echo`, `Sable Grammar`, `Weighted Syntax`):**
  - Berlekamp–Welch, polynomial square roots, RANSAC over finite fields, reversible VM/CA inversion, Mealy inference, morphological grammar recovery, and weighted CYK parsing.

---

## Reproduction

```bash
# Runs Stage 1 stereo differential DTMF demodulation + Stage 2 cached/live 55-entry solver
python3 solve/dah_solver.py
```

Submitting Level 54's canonical answers decrypted and inflated terminal Entry 55 directly to the UTF-8 flag.

---

## Flag

```text
BYPASS_CTF{dead_air_hymn_1d946854842a069aa56e4dec90da72fb}
```
