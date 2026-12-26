# Saint Mary's Circuit

| Field | Value |
| --- | --- |
| **Category** | Hardware / Digital Signals |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Saint_Marys_Circuit.vcd`](challenge/Saint_Marys_Circuit.vcd) |
| **Solvers** | [`solve/decode_outer.py`](solve/decode_outer.py), [`solve/decode_inner.py`](solve/decode_inner.py), [`solve/harness.py`](solve/harness.py), `solve/solve_01.py`–`solve_20.py`, [`solve/answers.json`](solve/answers.json) |
| **Flag** | `BYPASS_CTF{7h3_pul53_r3fu53d_70_d13}` |

---

## Challenge Description

> A signal recorder found beneath Saint Mary’s Hospital captured the last activity of an unfamiliar research circuit. The laboratory equipment was damaged during the evacuation, and several signal lines appear to have changed their behavior. The surviving trace includes repeated activity and readings from before the failure. Within those observations, the circuit may have preserved the results of its final operation.
>
> Flag format: `BYPASS_CTF{...}`

---

## Stage 1 — Outer VCD (`CONFIG9` & `SEALED9`)

1. Parsed `$comment CONFIG9` and sampled active clock edges (`valid = 1`) across all 16 hardware modules.
2. Recovered each module's 12-bit wiring permutation and XOR mask from its calibration captures (`cal = 1`).
3. De-Gray-coded and ordered the 12 data captures per module, corrected single-bit errors via Hamming(12,8), and reversed the cumulative XOR to form the 384-hex-character token.
4. Derived the HMAC-SHA256 CTR keystream from `SHA256(token)` and nonce `3a4eb4ebf37bd800a10df9fc5ed81527`, decrypted `$comment SEALED9`, and zlib-inflated the `2,621,185`-byte inner VCD (SHA-256 `d13345dc2eaca65ec2ea2cfe321afbe9ded5d5f738e6dfda75ac71ee5c15ddc0`).

---

## Stage 2 — Inner VCD Transport (`CONTROL` / `FWR3`)

Sampling rising `CLK` transitions on the inner VCD:
- **MODE 0:** Majority voting recovered the 8-bit `BUS` wire permutation and polarity mask despite 11 faulty probe bits.
- **MODE 1:** Decoded the dispatch anchor verified against `CRC32 = 387032387`:
  ```text
  DISPATCH-23C8802C1B0D8781FA036B3E47C39487102BAC16EC44EFC9
  ```
- **MODE 2:** Assembled 21 length-prefixed encrypted archive records (`283,735` bytes total).

---

## Stage 3 — 21-Record Chained Archive (`domain = "QC"`)

Each record unlocks the next via `SHAKE256("QC" || seq_u32be || prev_answers_utf8)` + `zlib`.

| Record | Sub-Puzzle 0 | Sub-Puzzle 1 |
| :---: | --- | --- |
| 01 | Postfix Scriptorium | Resonance Kernel |
| 02 | Clockwork Oracle: Scrambled Register Bus | State Bus |
| 03 | Halfword Machine | Binary Lattice |
| 04 | Parity-Coupled Permutation | Predicate Machine |
| 05 | Sheared Codebook | Latent Channel |
| 06 | Integer Lifts | Composite Register |
| 07 | Feedback Alphabet | Noncommuting Operations |
| 08 | Reversible Loom | Prism Matrix |
| 09 | Masked Parity Volume | Physical Instruction Bus |
| 10 | Broken Telegraph: Lost Codebook | Feedback Cell |
| 11 | Rational Refraction | Frozen Recurrence |
| 12 | Trellis Echo | Black Pendulum: Phantom Clock |
| 13 | Circular Multiplication | Rotated Bit Bus |
| 14 | Locked Circuit: Clockwork Labyrinth | Unwritten Parities |
| 15 | Projection Calc | Parity Cathedral: Twin Choirs |
| 16 | Nonlinear Parity | Serial Operators |
| 17 | Extension Field Bus | Phase Mesh |
| 18 | Carry Cipher | Spectrum Card |
| 19 | Network Projection | State Echo |
| 20 | Field of Mirrors | Packed Oracle |

Submitting Record 20's canonical answers decrypted Record 21 directly to the flag.

---

## Flag

```text
BYPASS_CTF{7h3_pul53_r3fu53d_70_d13}
```
