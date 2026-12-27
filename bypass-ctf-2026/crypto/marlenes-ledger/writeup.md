# Marlene's Ledger

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 100 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Marlenes_Ledger.json`](challenge/Marlenes_Ledger.json) (`67.5 KiB`) |
| **Solvers** | [`solve/answers.json`](solve/answers.json), [`solve/helper.py`](solve/helper.py) |
| **Flag** | `BYPASS_CTF{m3rcy_w45_n3v3r_4_num83r}` |

---

## Challenge Description

> A Firefly researcher left Marlene a notebook filled with field measurements and partially damaged mathematical records. Some observations are consistent while others seem to have been deliberately obscured. The last note was protected by the results of the earlier experiments, leaving its contents hidden after the laboratory was abandoned.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

### Flag
`BYPASS_CTF{m3rcy_w45_n3v3r_4_num83r}`

### Summary
[`challenge/Marlenes_Ledger.json`](challenge/Marlenes_Ledger.json) contains an initial 4-part calibration stage followed by a 24-page chained HMAC-SHA256 + zlib encrypted notebook where each note's canonical answer derives the decryption key for the next page (verified via per-page SHA-256 hashes):

- **Calibration (Token)**: Solved the 4 tasks (erased linear system over $\mathbb{F}_{257}$, Berlekamp–Welch decoding over $\mathbb{F}_{65537}$, 5-modulus CRT, and 6-of-12 subset power sums mod 257) to derive the native token `f7ddea4dabbab952353ab272d44057c3f9c67275041c56f4ec23fd01524f3cc2`.
- **Pages 1–23**: Chained through all 23 mathematical/cryptographic field notes (permuted/faulty affine maps over $\mathbb{F}_{31}$, $\mathrm{GF}(2)$, and $\mathrm{GF}(2^8)$; corrupted linear recurrences forward & backward; polynomial sum/product factorization over unknown prime $\mathbb{F}_{65539}$; modular phase synchronization over $\mathbb{F}_{257}$; faulty 24-channel CRT; weighted CYK parse tree; triangular quadratic cipher over $\mathrm{GF}(2)^{24}$; 34-bit meet-in-the-middle subset sum; periodic feedback stream mod 251; 2-round nibble Feistel; faulty multi-prime linear congruences; stateful affine cipher; Berlekamp–Welch root finding; prefix-free compound lexicon recovery; robust quadratic interaction regression; 13×13 parity reconstruction; discrete logs mod 65537; quadratic/cubic-tagged CRT; Cantor–Zassenhaus root finding mod 1000003; and 32-bit permuted common-parity affine cipher with single-bit probe faults).
- **Page 24**: Decrypted using Page 23's recovered message (`KRKP5X477YEB2SWGB23BYDUQUNY4TSU5RATZ6J5AZKXCDW4M`) to reveal the literal flag `BYPASS_CTF{m3rcy_w45_n3v3r_4_num83r}`.

---

## Reproduction

```bash
python3 solve/helper.py
```
