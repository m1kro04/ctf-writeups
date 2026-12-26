# Saint Mary's Circuit

| Field | Value |
| --- | --- |
| **Category** | Reverse Engineering |
| **Points** | 150 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/Saint_Marys_Circuit.vcd`](challenge/Saint_Marys_Circuit.vcd) (`677,231` B nested VCD container) |
| **Solvers** | [`solve/decode_outer.py`](solve/decode_outer.py), [`solve/decode_inner.py`](solve/decode_inner.py), [`solve/harness.py`](solve/harness.py), `solve/solve_01.py`–`solve_20.py`, [`solve/answers.json`](solve/answers.json) |
| **Flag** | `BYPASS_CTF{7h3_pul53_r3fu53d_70_d13}` |

---

## Challenge Description

> A signal recorder found beneath Saint Mary’s Hospital captured the last activity of an unfamiliar research circuit. The laboratory equipment was damaged during the evacuation, and several signal lines appear to have changed their behavior. The surviving trace includes repeated activity and readings from before the failure. Within those observations, the circuit may have preserved the results of its final operation.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **Python 3 (`numpy`, `hashlib`, `hmac`, `zlib`, `struct`, `base64`, `heapq`, `wave`, `itertools`, `random`)**: Used across [`solve/decode_outer.py`](solve/decode_outer.py) (Stage 1 VCD wire-permutation + Gray-code + Hamming(12,8) decoder), [`solve/decode_inner.py`](solve/decode_inner.py) (Stage 2 `FWR3` transport extractor), [`solve/harness.py`](solve/harness.py) (`SHAKE256("QC" ...)` archive engine), and `solve/solve_01.py`–`solve_20.py` (all 40 sub-puzzles).
- **Verified Answer Cache ([`solve/answers.json`](solve/answers.json))**: Stores every verified canonical stage answer from Stage 1 through Record 20 so any stage can be replayed or verified independently.

---

## Stage 1 — Outer VCD (`CONFIG9` & `SEALED9`): 12-Bit Wire Permutations, Gray Ordering & Hamming(12,8)

Parsing `$comment CONFIG9` in [`challenge/Saint_Marys_Circuit.vcd`](challenge/Saint_Marys_Circuit.vcd) reveals 16 damaged hardware modules whose outputs combine to decrypt `$comment SEALED9` (implemented in [`solve/decode_outer.py`](solve/decode_outer.py)):

1. **Active-Edge Sampling:** For each of the 16 modules, sample its 12-bit bus strictly on active clock edges where `valid == 1`.
2. **Calibration Wire Permutation & Polarity Recovery (`cal == 1`):** Because evacuation damage swapped and inverted signal lines, each module's calibration frames (`cal == 1`) transmit known test vectors. Comparing each observed bit column against every expected bit column (and its complement) uniquely determines each module's 12-bit permutation and XOR polarity mask.
3. **Gray-Code Reordering, Hamming(12,8) FEC & Cumulative-XOR Unwrapping:**
   - Unscrambling the 12 data captures (`cal == 0`) per module exposes Gray-coded sequence indices; de-Gray-coding (`g ^ (g >> 1) ^ ...`) restores canonical capture order.
   - Applying **Hamming(12,8)** single-error-correction fixes injected bit faults in every byte.
   - Reversing the cumulative XOR chain across all 16 modules assembles the exact 192-byte (384-hex-character) token.
4. **Decrypting `SEALED9`:** Computing `key = SHA256(token_ascii)` and XORing `SEALED9` with `HMAC-SHA256(key, nonce || ctr_u32be)` (`nonce = 3a4eb4ebf37bd800a10df9fc5ed81527`), then zlib-inflating, yields a `2,621,185`-byte inner VCD matching:
   ```text
   inner_vcd_sha256 = d13345dc2eaca65ec2ea2cfe321afbe9ded5d5f738e6dfda75ac71ee5c15ddc0
   ```

---

## Stage 2 — Inner VCD Transport (`CONTROL` / `FWR3`)

Parsing the inner VCD with [`solve/decode_inner.py`](solve/decode_inner.py) and sampling rising `CLK` transitions exposes a 3-mode hardware protocol:
- **`MODE 0` (Calibration):** Majority voting across `REF` vs. `BUS` bit columns recovers the exact 8-bit `BUS` wire permutation and XOR polarity mask despite 11 faulty probe bits.
- **`MODE 1` (Dispatch):** Unscrambling the 8-bit `BUS` yields the 57-byte dispatch anchor verified against `CRC32 = 387032387`:
  ```text
  DISPATCH-23C8802C1B0D8781FA036B3E47C39487102BAC16EC44EFC9
  ```
- **`MODE 2` (Archive Stream):** Reassembles 21 length-prefixed encrypted `FWR3` archive records totaling `283,735` bytes.

---

## Stage 3 — 21-Record Chained Archive (`domain = "QC"`)

Each record $i \in [1, 21]$ decrypts via:
$$\text{keystream}_i = \text{SHAKE256}(\text{"QC"} \parallel \text{u32be}(i) \parallel \text{prev\_answers\_utf8})$$
followed by `zlib.decompress` into two TLV sub-puzzles (`Sub-Puzzle 0`, `Sub-Puzzle 1`).

| Record | Solver | Sub-Puzzle 0 | Sub-Puzzle 1 |
| :---: | --- | --- | --- |
| 01 | `solve_01.py` | Postfix Scriptorium | Resonance Kernel |
| 02 | `solve_02.py` | Clockwork Oracle: Scrambled Register Bus | State Bus |
| 03 | `solve_03.py` | Halfword Machine | Binary Lattice |
| 04 | `solve_04.py` | Parity-Coupled Permutation | Predicate Machine |
| 05 | `solve_05.py` | Sheared Codebook | Latent Channel |
| 06 | `solve_06.py` | Integer Lifts | Composite Register |
| 07 | `solve_07.py` | Feedback Alphabet | Noncommuting Operations |
| 08 | `solve_08.py` | Reversible Loom | Prism Matrix |
| 09 | `solve_09.py` | Masked Parity Volume | Physical Instruction Bus |
| 10 | `solve_10.py` | Broken Telegraph: Lost Codebook | Feedback Cell |
| 11 | `solve_11.py` | Rational Refraction | Frozen Recurrence |
| 12 | `solve_12.py` | Trellis Echo | Black Pendulum: Phantom Clock |
| 13 | `solve_13.py` | Circular Multiplication | Rotated Bit Bus |
| 14 | `solve_14.py` | Locked Circuit: Clockwork Labyrinth | Unwritten Parities |
| 15 | `solve_15.py` | Projection Calc | Parity Cathedral: Twin Choirs |
| 16 | `solve_16.py` | Nonlinear Parity | Serial Operators |
| 17 | `solve_17.py` | Extension Field Bus | Phase Mesh |
| 18 | `solve_18.py` | Carry Cipher | Spectrum Card |
| 19 | `solve_19.py` | Network Projection | State Echo |
| 20 | `solve_20.py` | Field of Mirrors | Packed Oracle |

### Solver Methodology Across the 40 Sub-Puzzles
- **Reversible VMs & Instruction Buses (`Scrambled Register Bus`, `Halfword Machine`, `Physical Instruction Bus`, `Packed Oracle`, `State Bus`, `Predicate Machine`):** Majority voting isolates wire/register export permutations and opcode-to-semantics bijections from noisy compound traces, then reverses thousands of VM instructions from terminal state to initial frame.
- **Finite-Field & Extension-Field Algebra (`Binary Lattice`, `Composite Register`, `Prism Matrix`, `Extension Field Bus`, `Rational Refraction`, `Frozen Recurrence`, `Parity Cathedral`, `Field of Mirrors`, `Circular Multiplication`, `Nonlinear Parity`, `Carry Cipher`, `Rotated Bit Bus`):** Uses RANSAC over $\text{GF}(2)$, $\mathbb{F}_{31}$, $\mathbb{F}_{257}$, $\mathbb{F}_{65537}$, and $\text{GF}(2^k)$ polynomial rings, Welch–Berlekamp decoding, polynomial square roots, and degree-2 ANF inversion.
- **Automata, Cellular Automata & Graph Search (`Reversible Loom`, `State Echo`, `Locked Circuit`, `Black Pendulum`, `Phase Mesh`, `Network Projection`, `Projection Calc`):** Rewinds radius-1 reversible CA rules, infers Mealy automata via trusted-prefix state partitioning, runs state-space Dijkstra for periodic labyrinths, uses triangle-consensus phase sync, and solves $L_1$/exact-cover tomography & graph projections.
- **Coding Theory & DSP (`Broken Telegraph`, `Sheared Codebook`, `Trellis Echo`, `Latent Channel`, `Resonance Kernel`, `Spectrum Card`, `Masked Parity Volume`):** Kraft-sum Huffman search, Viterbi convolutional & HMM decoding, FIR deconvolution, 3D $\text{GF}(2)$ parity elimination, and clock-stretched dual-tone audio demodulation.

Submitting Record 20's canonical answers decrypted Record 21 directly to the flag.

---

## Reproduction

```bash
# Stage 1: Recover outer 384-hex token and decrypt inner VCD
python3 solve/decode_outer.py

# Stage 2: Extract inner VCD dispatch and 21-record FWR3 archive
python3 solve/decode_inner.py

# Stage 3: Verify/replay Records 1..21 using solve/harness.py and solve/answers.json
```

---

## Flag

```text
BYPASS_CTF{7h3_pul53_r3fu53d_70_d13}
```
