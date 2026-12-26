# Dead Air Hymn

| Field | Value |
| --- | --- |
| **Category** | Forensics / Radio DSP |
| **Points** | 200 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Dead_Air_Hymn.wav`](challenge/Dead_Air_Hymn.wav) |
| **Solvers** | [`solve/dah_solver.py`](solve/dah_solver.py), [`solve/dah_cache.json`](solve/dah_cache.json) |
| **Flag** | `BYPASS_CTF{dead_air_hymn_1d946854842a069aa56e4dec90da72fb}` |

---

## Challenge Description

> A damaged radio in an abandoned safehouse plays a final transmission from the night the evacuation failed.
>
> Flag format: `BYPASS_CTF{...}`

---

## Stage 1 — `NR2` Stereo Differential DTMF Dispatch

Inspecting `Dead_Air_Hymn.wav` reveals three custom RIFF chunks alongside standard `fmt ` and `data`:
- `nrly`: JSON physical-layer specification describing a stereo differential DTMF link with an alternating-duration symbol schedule and column-interleaved Hamming(7,4) FEC.
- `nIDX`: Archive index specifying `domain = "DH"`, `count = 55`, and the key-derivation rule:
  $$\text{keystream}_i = \text{SHAKE256}(\text{"DH"} \parallel \text{u32be}(i) \parallel \text{prev\_answers\_utf8})$$
- `nARC`: 55 `u32le` length-prefixed ciphertexts packed into the low nibbles (high nibble first) of little-endian `u16` audio-style words.

### Signal Recovery Steps
1. **Common-Mode Jammer Cancellation:** Taking the differential channel $(L - R)/2$ completely cancels the high-amplitude common-mode interference and reveals clean dual-tone bursts.
2. **Pilot Calibration:** Measuring the 16-symbol reference pilot (`9,840` samples = `16 × 615`) yields an exact clock-stretch factor of $41/40 = 1.025$ (scaling actual tone frequencies by $40/41$) and establishes the 16-symbol DTMF frequency-pair mapping.
3. **Burst Decoding & FEC:** Detecting the 8 alternating-duration (`615` / `492` samples) `DABCA1`-synchronized bursts, deinterleaving column-major Hamming(7,4) codewords, correcting single-bit errors, selecting the packet combination matching `stream_crc = 0x1f235eaf`, and zlib-inflating recovers the initial dispatch:
   ```text
   DISPATCH-E02E116A84FBD5D1175F53FBC32DDDEB1A55AD55EF66B762
   ```

---

## Stage 2 — 55-Entry `nARC` (`NRC4`) Chained Gauntlet

Each inflated entry `1..54` uses the `NRC4` framing (`NRC4` + repeated `u32le len | JSON`) containing two algorithmic/cryptographic/forensic records. Solving both records and joining their canonical answers with `\n` cryptographically verifies and unlocks the next entry via `SHAKE256` + `zlib`.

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

Submitting Level 54's canonical answers decrypted and inflated terminal Entry 55 directly to the UTF-8 flag.

---

## Flag

```text
BYPASS_CTF{dead_air_hymn_1d946854842a069aa56e4dec90da72fb}
```
