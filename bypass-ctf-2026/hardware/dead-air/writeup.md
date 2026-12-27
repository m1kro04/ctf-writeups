# dead air

| Field | Value |
| --- | --- |
| **Category** | Hardware |
| **Points** | 150 |
| **Author** | `Jack Sparrow` |
| **Challenge File** | [`challenge/handout.zip`](challenge/handout.zip) (`29.0 KiB`) |
| **Solvers** | [`solve/solve.py`](solve/solve.py) |
| **Flag** | `BYPASS_CTF{B4UD_R4T3_1S_NOT_G1V3N}` |

---

## Challenge Description

> A dead drop radio was left recording on a rooftop antenna for one night. What came through was not voice. Someone -- or something -- was clocking out bits on a wire, in bursts, with long silences between them, the way a courier taps a line when they are not sure who else is listening.
>
> The capture has two channels. One of them is the wire that matters. The other is just the city at night.
>
> Nobody told you the speed of the line, the size of a packet, or how the bytes are scrambled. You have the raw transitions and nothing else. Figure out the rest from the shape of the signal itself.
> handout(1).zip
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

### Flag
`BYPASS_CTF{B4UD_R4T3_1S_NOT_G1V3N}`

### Solution Summary
1. **Channel & Baud Rate Recovery**:
   - Extracting `handout(1).zip`.zip) yields `handout/capture.vcd` (timescale `1ps`) with two channels: `DATA` (`d`) and `NOISE` (`n`).
   - All transition intervals on `DATA` are exact integer multiples of `42633015 ps` (`42.633 µs`), corresponding to a non-standard UART rate of **23,456 baud**.
2. **UART Framing & Packet Extraction**:
   - Sampling `DATA` at `42633015 ps` per bit and decoding standard **8N1 LSB-first** UART (`0` start bit, 8 data bits, `1` stop bit, idle HIGH) produces **144 bytes** grouped by idle gaps (`3–7` bit periods) into **48 three-byte packets** `[seq, payload, checksum]`.
   - Filtering out the 14 decoy/corrupted packets where `seq ^ payload != checksum` leaves exactly **34 valid packets** covering sequence numbers `0` through `33`.
3. **Descrambling**:
   - Sorting the valid payloads by `seq` and aligning with the known prefix `BYPASS_CTF{` and suffix `}` reveals each byte was scrambled via nibble swap followed by XOR with `(0x37 + seq)`:
     $$\text{payload} = \text{ROL}_4(\text{plaintext}) \oplus (\text{0x37} + \text{seq})$$
   - Inverting with `swap_nibbles(payload ^ ((0x37 + seq) & 0xff))` across `seq = 0..33` recovers `BYPASS_CTF{B4UD_R4T3_1S_NOT_G1V3N}`.

---

## Reproduction

```bash
python3 solve/solve.py
```
