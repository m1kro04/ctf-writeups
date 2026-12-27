# WLF Midnight Dispatch

| Field | Value |
| --- | --- |
| **Category** | Forensics |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/WLF_Midnight_Dispatch.pcap`](challenge/WLF_Midnight_Dispatch.pcap) (`855.1 KiB`) |
| **Solvers** | [`solve/chain.py`](solve/chain.py) |
| **Flag** | `BYPASS_CTF{4_fr3qu3ncy_c4rr13d_h0p3}` |

---

## Challenge Description

> A WLF field recorder recovered from an abandoned Seattle outpost captured the final exchange between two isolated stations. The transmissions arrived in fragments, and the record contains traces of earlier exchanges mixed with the last conversation. Everything stopped shortly after midnight. The surviving capture may reveal what the stations were trying to communicate before contact was lost.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

### Flag

`BYPASS_CTF{4_fr3qu3ncy_c4rr13d_h0p3}`

### Solution Summary

1. **Outer PCAP ([`challenge/WLF_Midnight_Dispatch.pcap`](challenge/WLF_Midnight_Dispatch.pcap)):**
   - Reassembled the 26 fragmented IPv4 packets from `192.0.2.1:41000` to `198.51.100.10:43119` to recover the `SRCTRL9` JSON control manifest.
   - Reassembled all IPv4 fragments across streams `0..6` (`192.0.2.20..26`), filtered valid `SR9` frames by CRC32 and stream epoch, derived each stream's 8-byte calibrated XOR mask, unmasked and ordered chunks with `uint16` wraparound, verified every stream's SHA-256, round-robin interleaved the 7 streams, and `zlib`-inflated the inner PCAP (matching `archive_sha256`).
2. **Inner PCAP (`LDC3` / `LDP3` / `LDA3`):**
   - Reassembled the fragmented UDP datagrams (`192.0.2.11:53001 -> 198.51.100.31:54001`), parsed the `LDC3` manifest, selected the `LDP3` fragment combination matching `anchor_sha256`, and inflated the initial dispatch key: `DISPATCH-E5B241C50A25B46745FF3982A11009449B701063650A22E0`.
3. **17-Stage SHAKE256 + Zlib Chain (`LDA3` sequences 1–18):**
   - Solved all 17 chained `LNP3` record pairs in sequence (clock drift & polynomial recovery, convolutional Viterbi & differential stream, latent HMM & delta log, F257 circular convolution & detuned dual-tone stereo audio, anonymous logbook & erasure coding, dual-tone codebook & lane permutation, RAID stripes & broken RLE/delta directory, Hamming(7,4) stegogram & sequence alignment, BWT+MTF+RLE textile codec & noisy CRT, FIR resonance kernel & canonical Huffman burst repair, postfix operator inference & cycle preimages, sheared Hamming bitplanes & BLAKE2s fragment pool, RLE bitplanes & Vieta twin-polynomial separation, carved SHA-256 trail & affine transport, GF(2) binary lattice & polynomial stripe morgue, overlapping cyclic export & quadratic clocks, Z3 causal order & feedback alphabet).
   - Decrypting and inflating sequence 18 with the Stage 17 canonical answer yielded `BYPASS_CTF{4_fr3qu3ncy_c4rr13d_h0p3}`.

---

## Reproduction

```bash
python3 solve/chain.py
```
