# The Last Witness

| Field | Value |
| --- | --- |
| **Category** | Hardware |
| **Points** | 250 |
| **Author** | `jasuskixd` |
| **Challenge File** | [`challenge/The_Last_Witness.zip`](challenge/The_Last_Witness.zip) (`94` KiB: `board.net`, `reader.bin`, `continuity.csv`, `code-probe.csv`, `scope-1.vcd`, `scope-2.vcd`, `submission.txt`, `SHA256SUMS.txt`) |
| **Solver** | [`solve/solve_last_witness.py`](solve/solve_last_witness.py) |
| **Flag** | `BYPASS_CTF{9a549df95f703b1ba88fcc1f1137edc48697ca629dc99dc12a2ce4c726b2729f}` |

---

## Challenge Description

> Twenty years after the outbreak, a recorder recovered from a sealed FEDRA research station still holds its final testimony. Its battered 8051 controller has outlasted its creators. Recover the last surviving record.
>
> `submission.txt`: Use only complete measurement groups from the latest recording generation, in chronological order. Concatenate the samples as six unsigned 16-bit little-endian words per sample: `serial, ADC0, ADC1, ADC2, ADC3, T1 total`. No separators or padding.
>
> Flag format: `BYPASS_CTF{sha256_digest}`

---

## Tools & Libraries Used

- **Python 3 (`zipfile`, `csv`, `struct`, `bisect`, `hashlib`)**:
  - Custom 8051 disassembler used during reverse engineering of the unscrambled 32 KiB 27C256 EPROM (`reader.bin`).
  - Bit-packed arbitrary-precision Python integer **GF(2) Gaussian elimination** (`8,192` variables = all `1,024` bytes of battery-backed SRAM `0x3000..0x33FF`) — Python `int` bitwise XOR reduces `8,192`-bit rows in microseconds.
  - Adaptive local bit-period tracking 9-bit UART decoder and I²C PCF8574 state machine inside [`solve/solve_last_witness.py`](solve/solve_last_witness.py).

---

## Step 1 — Hardware Netlist & 27C256 EPROM Pinout Unscrambling

From `board.net`, the board (`K19 / REV C`) uses an **8051 MCU (`U1`, 12 MHz XTAL)** with external code EPROM **`27C256` (`U3`, 32 KiB)**, **`1 KB` battery-backed SRAM (`U4`, `0x3000..0x33FF`)**, a 4-channel 16-bit ADC (`U5`), and two I²C I/O expanders (`U6`/`U7` PCF8574 at `0x40`/`0x42`) scanning an 8×8 diode matrix (`J6`).

The EPROM was dumped with a miswired adapter (`reader.bin`, `32,768` B). Partial continuity measurements (`continuity.csv`) leave 6 address pins (`A1, A3, A7, A12, A13, A14`) and 6 data pins (`D0, D2, D3, D4, D5, D7`) unknown:

1. **Low Address (`A1, A3, A7`) & Data Bus (`D0..D7`):** All 10 known code bytes in `code-probe.csv` sit below `0x1000` (`0x011C..0x0283`), independent of `A12..A14`. Searching the $3! \times 6! = 4,320$ assignments produces a **unique** match:
   - `A[1, 3, 7] -> reader[8, 1, 2]`
   - `D[0..7] -> reader[4, 2, 7, 0, 6, 1, 5, 3]`
   - Immediately verified by valid 8051 reset and Timer 0 interrupt vectors: `0x0000: LJMP 0x0100`, `0x000B: LJMP 0x0200`.
2. **High Address (`A12, A13, A14`):** Disassembling the code reveals:
   - At `0x0665`, `MOV DPTR, #0x3006` reads the slot commit marker `0x5C` at slot offset `+6`, which fixes the permutation table at `ROM[0x16A0]` so `P[0] = 6` -> uniquely forces **`A12 -> reader pin 13`**.
   - Checking linear consistency of the ROM lookup tables at `0x2000`/`0x2090` and paired-byte table at `0x2200` against the captured UART frames uniquely fixes **`A13 -> reader pin 10`** and **`A14 -> reader pin 14`**.

Complete verified pin mapping:
```text
A[0..14] -> [3, 8, 0, 1, 4, 11, 6, 2, 5, 9, 12, 7, 13, 10, 14]
D[0..7]  -> [4, 2, 7, 0, 6, 1, 5, 3]
```

---

## Step 2 — Reverse Engineering the 8051 Firmware

Disassembling the unscrambled EPROM reveals two modes selected by jumper `P1.0`:

### Recording Mode (`P1.0 = 1`, Timer 0 ISR at `0x0200`)
- Maintains 64 slots of 16 bytes each in BBSRAM (`0x3000..0x33FF`), mapped from the sample serial number by:
  $$\text{slot} = (\text{serial\_lo} \cdot \text{0x1D} + \text{0x13}) \bmod 64$$
- Records are grouped in **8-sample blocks**: when `serial & 7 == 0`, `flag = 0x80` and the 4-channel ADC delta baseline resets to `[0, 0, 0, 0]`; otherwise `flag = serial & 7`.
- Computes **CRC-8** (`init = 0xA5`, polynomial `0x07`, MSB-first, subroutine `0x0480`) over the 13 plaintext bytes `<HB4HH` (`serial, flag, ADC0..3, T1`) plus the 8-bit `generation` byte.
- Encodes each 16-bit ADC delta `(d_lo, d_hi)` with channel offset `r4 = ch * 0x11` and substitution table `SBOX = ROM[0x1700..0x17FF]`:
  $$s = ((d_{\text{lo}} + \text{serial\_lo}) \bmod 256) + r_4, \quad \text{enc\_lo} = \text{SBOX}[s \bmod 256], \quad c = \lfloor s / 256 \rfloor$$
  $$\text{enc\_hi} = \text{SBOX}[((d_{\text{hi}} \oplus \text{enc\_lo} \oplus \text{serial\_hi}) + r_4 + c) \bmod 256]$$
- Writes the 16-byte record `[0x5C, ser_lo, ser_hi, flag, enc[0..7], t1_lo, t1_hi, crc8, gen]` into slot memory permuted by `P = ROM[0x16A0..0x16AF]` (putting the `0x5C` commit marker at offset `P[0] = 6`).

### Dump / Telemetry Mode (`P1.0 = 0`, `0x0600`)
1. Scans the 8×8 diode matrix `J6` over bit-banged I²C (`U6` write `0x40`, `U7` read `0x43`) into internal RAM `0x50..0x57` (8 matrix bytes $M_0..M_7$).
2. Transmits telemetry frames over **8051 UART Mode 2 (9-bit)** on `P3.1`: each frame starts with sync byte **`0xB7` with `TB8 = 1`**, followed by 13 data bytes (`TB8 = 0`) and a 2-byte little-endian **CRC-16/CCITT** (`init = 0xFFFF`, `poly = 0x1021`).
   - **Frame `0x4A` (`step = 0xFF`):** 64-bit commit bitmap marking which BBSRAM slots hold `0x5C` at offset `+6` (revealing **62 committed slots**).
   - **Frame `0x73` (mode 0, `scope-1.vcd`) & Frame `0xB6` (mode 1, `scope-2.vcd`):** Each step emits 8 bytes where every byte is the XOR of 3 rotated BBSRAM reads addressed via `ROM[0x2000]` / `ROM[0x2090]` and matrix bytes $M$. Crucially, subroutine `0x0B00`:
     - Returns `0` for 3 addresses per mode (`ROM[0x2240]` / `ROM[0x2246]`), and
     - For 6 address pairs `(pa, pb)` in `ROM[0x2200..0x2217]` (`12` bytes total), replaces reads of **either** `pa` or `pb` with the combined byte `mem[pa] ^ ROL1(mem[pb])`, creating a 48-bit kernel in the linear system.
   - **Frame `0xD2` (`step = 0xFE`):** Transmits 6 nonlinear 16-bit addition/carry checksum bytes (`0x34..0x39`) over those exact 12 paired bytes (`0x0C00` routine) to break the 48-bit linear ambiguity!

---

## Step 3 — VCD Signal Decoding (Inverted Wires & Smooth Clock Drift)

Decoding `scope-1.vcd` and `scope-2.vcd` required solving two physical-layer obstacles:

1. **Channel Wiring & Polarity:**
   - `scope-1.vcd`: `ch0 (a) = TX (inverted)`, `ch1 (b) = SCL`, `ch2 (c) = SDA (inverted)` -> I²C matrix:
     `M1 = [0xd1, 0xb9, 0x4b, 0x53, 0x23, 0x3d, 0xd7, 0x2c]`
   - `scope-2.vcd`: `ch0 (a) = SDA`, `ch1 (b) = TX (inverted)`, `ch2 (c) = SCL` -> I²C matrix:
     `M2 = [0xd8, 0xd4, 0x6f, 0xa2, 0x35, 0x93, 0xbf, 0x91]`
2. **Smooth RC/Thermal Clock Drift:** A fixed nominal baud decoder (`187.5 kbps` / `375 kbps`) missed frames because the bit period drifted smoothly across each capture (`4.86 → 5.76 µs/bit` in `scope-1`, `2.44 → 2.90 µs/bit` in `scope-2`). Measuring the exact local bit period from the 7-bit edge pattern of each frame's `0xB7 (TB8=1)` sync preamble (`1-3-1-2-1` pulses) decoded **100% of CRC-16-valid frames** across both captures.

---

## Step 4 — Spoofed Duplicate Rejection, GF(2) Solve & Joint CRC-8 / Frame `0xD2`

1. **Filtering Spoofed Duplicate Frames:** Initial GF(2) elimination on all decoded frames yielded ~1,375 contradictions. Auditing frame keys `(ftype, step)` revealed that **both captures contained exactly 7 duplicate `(ftype, step)` pairs**, where one copy was genuine and the other was a CRC-16-valid spoof!
   - Eliminating first on the **156 unique frames + 62 known `0x5C` commit bytes** gave **0 contradictions** and rank `8,144 / 8,192`.
   - Testing each of the 14 duplicate pairs against that consistent basis cleanly rejected all 14 spoofed frames (`1/2` consistent in every pair) with **zero contradictions**, directly recovering `1,012 / 1,024` BBSRAM bytes plus all 6 linear pair invariants $V_k = \text{mem}[p_a] \oplus \text{ROL}_1(\text{mem}[p_b])$:
     ```text
     V[0..5] = [0xc6, 0x71, 0x15, 0xf1, 0x50, 0xb4]
     ```
2. **Solving the 12 Paired Bytes (`slots 0x36, 0x1E, 0x06`):** The 6 pairs fall neatly into 3 Gen 0 slots (`serial 65535`, `7`, and `15`), 2 ADC channels per slot:
   - Each pair has only $256$ possibilities satisfying $m_{2k} = V_k \oplus \text{ROL}_1(m_{2k+1})$, so checking $256 \times 256 = 65,536$ combinations per slot against each slot's **CRC-8** narrows the 3 slots to `249`, `256`, and `235` candidates respectively.
   - Intersecting those candidates with the 6 nonlinear carry-coupled bytes of **Frame `0xD2`** (`f6 14 a8 2b e0 3d`) yields a **strictly unique** 12-byte solution:
     ```text
     M[0..11] = [0x23, 0xf2, 0xd5, 0x52, 0xbd, 0x54, 0x20, 0xe8, 0xcd, 0xce, 0x0e, 0x5d]
     ```

---

## Step 5 — Latest Generation & Chronological Stream Verification

Auditing all 62 committed slots reveals 8-bit generation wraparound (`254 → 255 → 0`), making **Generation `0`** (35 slots) the latest recording generation, with 16-bit serial wraparound across `65535 → 0`:
- **4 complete 8-sample groups (`32` samples = `384` bytes):**
  - `65528..65535` (Group 8191)
  - `0..7` (Group 0)
  - `8..15` (Group 1)
  - `16..23` (Group 2)
- **1 incomplete trailing group (`24..26`, 3 samples):** Excluded per `submission.txt`.

Forward re-encoding all **35/35 Generation 0 slots** reproduces all `560 / 560` BBSRAM bytes identically, confirming 100% fidelity. Hashing the 384-byte `<6H` stream yields the flag.

---

## Reproduction

```bash
python3 solve/solve_last_witness.py
```

Output:
```text
[1] 27C256 EPROM unscrambled & verified against all 10 code-probe entries.
[2] Decoded I2C matrices: M1=['0xd1', '0xb9', '0x4b', '0x53', '0x23', '0x3d', '0xd7', '0x2c'], M2=['0xd8', '0xd4', '0x6f', '0xa2', '0x35', '0x93', '0xbf', '0x91']
[3] Decoded UART9 frames: scope-1=94, scope-2=94
[4] GF(2) rank=8144/8192 (0 contradictions; 14 spoofed duplicates rejected).
[5] Solved 12 paired bytes uniquely via CRC-8 + Frame 0xD2: ['0x23', '0xf2', '0xd5', '0x52', '0xbd', '0x54', '0x20', '0xe8', '0xcd', '0xce', '0xe', '0x5d']
[6] Verified all 35/35 Gen 0 slots byte-for-byte (560/560 B); stream=384 B (32 samples).
FLAG: BYPASS_CTF{9a549df95f703b1ba88fcc1f1137edc48697ca629dc99dc12a2ce4c726b2729f}
```
