# Cordyceps Transmission

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Cordyceps_Transmission.dat`](challenge/Cordyceps_Transmission.dat) (`90.6 KiB`) |
| **Solvers** | [`solve/decode_cordyceps.py`](solve/decode_cordyceps.py), [`solve/run_cordyceps.py`](solve/run_cordyceps.py) |
| **Flag** | `BYPASS_CTF{4_wh15p3r_5urv1v3d_7h3_5p0r35}` |

---

## Challenge Description

> A terminal recovered from an abandoned Cordyceps research site contains fragments of a Firefly dispatch that never reached its destination. The communication channel suffered repeated failures, leaving damaged symbols and incomplete records throughout the transmission. The sender anticipated some of these failures and built protective measures into the dispatch. Enough of the original information may still survive to recover the report.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

**Flag:** `BYPASS_CTF{4_wh15p3r_5urv1v3d_7h3_5p0r35}`

### Summary
1. **Outer `SPC9` Channel Tape:** Decoded all 11 error-correcting code records in [`challenge/Cordyceps_Transmission.dat`](challenge/Cordyceps_Transmission.dat) (Extended Hamming, BCH-like cyclic, Binary Golay, first-order Reed-Muller, unstructured linear code, Viterbi convolutional code, $\mathbb{F}_{257}$ Reed-Solomon via Berlekamp-Welch, quaternary majority, 5×5 product parity tiles, canonical Huffman prefix stream, and punctured parity projection) to reconstruct the 258-hex-char token and decrypt/inflate the 109,567-byte inner archive (SHA-256 verified).
2. **Inner Transport Dispatch:** Decoded the 8 blocks of degree-$\le 7$ $\mathbb{F}_{257}$ evaluations with erasures and 5 errors per block via Berlekamp-Welch to recover the 57-byte seed dispatch (`DISPATCH-A836A0D8EB07744711BE21F4D29E8EC2E191732CFEA89A7B`, CRC32 verified).
3. **19-Record Cryptogram Chain:** Solved all 38 chained sub-challenges across Records 1–19 (including new *Affine Transport*, *Feedback Alphabet*, *Column Cipher*, *Carry Cipher*, *Extension Field Bus* over $\text{GF}(2^8)$, *Fractional Press*, *Resonance Kernel*, *Frozen Recurrence*, and *Mixed Radix* tasks alongside recurring solvers) to decrypt Record 20 (`domain = "SC"`) and obtain the flag.

---

## Reproduction

```bash
python3 solve/decode_cordyceps.py && python3 solve/run_cordyceps.py
```
