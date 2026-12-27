# Nocturne Relay

| Field | Value |
| --- | --- |
| **Category** | Steganography |
| **Points** | 250 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Nocturne_Relay.wav`](challenge/Nocturne_Relay.wav) (`8.15 MiB`) |
| **Solvers** | [`solve/runner.py`](solve/runner.py), [`solve/solvers.py`](solve/solvers.py) |
| **Flag** | `BYPASS_CTF{nocturne_relay_155faf4e66694bf62f8d6094d2c275e6}` |

---

## Challenge Description

> An abandoned radio station breaks years of silence. Its final transmission carries a message from someone long presumed dead.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

Solved **Nocturne Relay** from [`challenge/Nocturne_Relay.wav`](challenge/Nocturne_Relay.wav).

### Flag
```
BYPASS_CTF{nocturne_relay_155faf4e66694bf62f8d6094d2c275e6}
```

### Summary of Solution

1. **RIFF structure & stereo DTMF demodulation:**
   - Parsed custom RIFF chunks `nrly` (NR2 DTMF + FEC framing spec), `nIDX` (61-stage chained archive spec), and `nARC` (low nibbles of little-endian `u16` samples holding 61 length-prefixed ciphertexts).
   - Unmixed the stereo `data` channel (`Ch0 - Ch1` cancels the stronger common-mode decoy stream) and resampled by $1 / 1.025$ to correct the 2.5% clock stretch.
   - Calibrated the permuted 16-symbol DTMF frequency mapping from the initial `0123456789ABCDEF` pilot burst, demodulated the 8 alternating `600/480`-sample `DABCA1`-synced bursts, decoded column-interleaved Hamming(7,4) FEC, filtered out the two CRC-valid spoofed duplicate packets using `stream_crc = 0x3ce58395`, and inflated the `zlib` payload to recover the initial dispatch:
     `DISPATCH-8BCA4C20891185CEC89E713653528083E810976A49B54148`.

2. **Chained 61-stage `nARC` archive ([`solve/runner.py`](solve/runner.py), [`solve/solvers.py`](solve/solvers.py)):**
   - Implemented automated solvers for all 73 distinct challenge types spanning Stages 1–60 (120 total records covering GF(2)/$\mathbb{F}_p$ linear & algebraic systems, RANSAC CRT/polynomial/rational/mirror-polynomial recovery, Viterbi/convolutional & Hamming/Reed-Solomon decoding, MILP exact covers/nonograms/cages, Mealy machine inference, stereo/spread-spectrum DSP, 2D/3D registration, reversible CAs/physics, and linguistic morphology).
   - Chained the canonical answers via `SHAKE256("NR" || u32be(seq) || prev_answers)` through all 60 verified stages to decrypt the Stage 61 terminal flag.

---

## Reproduction

```bash
python3 solve/runner.py
```
