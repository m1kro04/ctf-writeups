# The Shifting Transmission

| Field | Value |
| --- | --- |
| **Category** | Steganography |
| **Points** | 150 |
| **Author** | `4N5H-007` |
| **Challenge File** | [`challenge/The_Shifting_Transmission.avi`](challenge/The_Shifting_Transmission.avi) (`43.59 MiB`) |
| **Solvers** | [`solve/solve.py`](solve/solve.py) |
| **Flag** | `BYPASS_CTF{ashes_remember_every_footstep_through_the_snow}` |

---

## Challenge Description

> After the outbreak, the relay operators abandoned their last communication station.
>
> Ten damaged transmission exposures remain in a recovered recording. Their order has been lost, some orientations are uncertain, and most of their symbols are missing.
>
> The archive preserves one final encrypted transmission. Reassemble the relay's changing key and recover what the survivors were trying to say.
>
> Everything you need is inside the video.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

### Solution — *The Shifting Transmission*

1. **Extract protocol and data from [`challenge/The_Shifting_Transmission.avi`](challenge/The_Shifting_Transmission.avi):**
   The 65-second, 12 fps video contains 15 static content slides:
   - **Recovery Protocol:** 10 damaged 5×5 exposure plates (`I/J` merged), of which **8 are genuine states** and **2 are corrupted**. An amber corner notch marks original top-left `(0, 0)`; plates without a notch have unknown 90° rotation.
   - **Row Sequence:** Starting from a master 5×5 grid `[R0, R1, R2, R3, R4]` (columns never move), `R0` swaps down 4 times, then the new top row `R1` swaps down 3 times, giving 8 states:
     - State 0: `[0, 1, 2, 3, 4]`
     - State 1: `[1, 0, 2, 3, 4]`
     - State 2: `[1, 2, 0, 3, 4]`
     - State 3: `[1, 2, 3, 0, 4]`
     - State 4: `[1, 2, 3, 4, 0]`
     - State 5: `[2, 1, 3, 4, 0]`
     - State 6: `[2, 3, 1, 4, 0]`
     - State 7: `[2, 3, 4, 1, 0]`
   - **Cipher & Final Transmission:** 5 letters per state across States 0–7; encipher moves 1 row down and 1 column right (mod 5), so deciphering moves **1 row up and 1 column left (mod 5)**.
     - Ciphertext (40 symbols): `QYUOY XOFOF ROXOG FXPSK NFYFO IFWCN KEUFU OVAKN`
     - Word lengths: `5-8-5-8-7-3-4`, lowercase, joined with `_`.

2. **Reassemble the 8-state cycle:**
   Solving the exact constraint satisfaction problem over all subsets of 8 exposures, state orderings, and valid 90° clockwise rotations yields a **unique** consistent solution (filling all 25/25 master cells):
   - **States 0–7 `(plate, CW rotation)`:** `('C3', 180°)`, `('K6', 270°)`, `('F2', 90°)`, `('W2', 180°)`, `('H5', 270°)`, `('M1', 270°)`, `('D8', 0°)`, `('G9', 90°)`
   - **Corrupted exposures discarded:** `Q3`, `B7`
   - **Recovered Master 5×5 Grid:**
     ```text
     N Y C I F
     K V X M W
     L A G H Z
     B D Q E U
     S R P T O
     ```

3. **Decrypt the transmission:**
   Shifting each ciphertext symbol 1 row up and 1 column left (mod 5) in its corresponding state grid gives:
   `ASHESREMEMBEREVERYFOOTSTEPTHROUGHTHESNOW`

   Splitting by `5-8-5-8-7-3-4`, lowercasing, and joining with `_`:

**Flag:**
```
BYPASS_CTF{ashes_remember_every_footstep_through_the_snow}
```

---

## Reproduction

```bash
python3 solve/solve.py
```
