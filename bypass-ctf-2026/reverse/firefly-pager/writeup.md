# firefly pager

| Field | Value |
| --- | --- |
| **Category** | Reverse Engineering |
| **Points** | 150 |
| **Author** | `Jack Sparrow` |
| **Challenge File** | [`challenge/handout.zip`](challenge/handout.zip) (`767 B`) |
| **Solvers** | [`solve/solve.py`](solve/solve.py) |
| **Flag** | `BYPASS_CTF{F0LLOW_THE_C4LL_GR4PH}` |

---

## Challenge Description

> A courier's pager was pulled off a body at a checkpoint. Its firmware still boots, still "transmits", and the Fireflies clearly trusted it with something. One routine inside produces the device's one-time code. Another routine, sitting right next to it and just as polished, produces nothing that is ever sent anywhere -- but it looks exactly like the real thing if you stop reading too early.
>
> Find the code that is actually reached from reset, not the code that merely compiles.
>
> Target: handout/firefly_pager.bin -- a raw ARM Cortex-M0 (Thumb) firmware image, no OS, no symbols. Load address 0x0. There is no real hardware for this: reverse it statically, or emulate it (Ghidra + emulator of your choice, or Unicorn). If you emulate: the device "sends" its output by writing one byte at a time to address 0x40000000.
> handout.zip
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

### Flag

`BYPASS_CTF{F0LLOW_THE_C4LL_GR4PH}`

---

### Analysis of `handout/firefly_pager.bin` (in [`challenge/handout.zip`](challenge/handout.zip))

1. **Vector Table & Reset Entry (`0x000`–`0x00d`)**
   - Initial SP at `0x000`: `0x20004000`
   - Reset vector at `0x004`: `0x00000009` (Thumb execution starts at `0x008`)
   - `0x008`: `bl 0x0f8` (calls `main`), followed by an infinite loop `b .` at `0x00c`.

2. **Seed Construction & Call Graph in `0x0f8`**
   - Constructs the 32-bit seed `0xdec0ad42` on the stack (`0xde`, `0xc0`, `0xad`, `0x42`).
   - **Decoy path (`0x078`, via `0x06e`)**: Called with `(0xdec0ad42, sp + 4)`. XORs the 28-byte buffer at `0x164`–`0x17f` with `(0xdec0ad42 ^ 0x5a5a5a5a) & 0xff = 0x18`, writing `BYPASS_CTF{WR0NG_D3C0Y_PATH}` to `sp + 4`. That stack buffer is never read again or transmitted.
   - **Real keystream routine (`0x098`, using quarter-round `0x018` and `rotl32` at `0x010`)**: Called with `(0xdec0ad42, sp + 32)`.
     - Initializes a 4-word state: `[0xdec0ad42, 0x6f707265, 0xdec0ad42 ^ 0x9e3779b9, 0x61746f72]`.
     - Runs 4 iterations of the ChaCha-style ARX quarter-round (`0x018`, rotations `16, 12, 8, 7`).
     - Emits 33 (`0x21`) keystream bytes into `sp + 32`, taking byte `(i >> 2) & 3` of `state[i & 3]` and applying another quarter-round whenever `(i & 3) == 3`.
   - **Decryption & Transmission (`0x138`–`0x15e`)**:
     - XORs the 33-byte keystream at `sp + 32` with the 33-byte ciphertext at `0x180`–`0x1a0` into `sp + 68`.
     - Writes each of those 33 decrypted bytes to MMIO address `0x40000000` (`0x80 << 23`), yielding `BYPASS_CTF{F0LLOW_THE_C4LL_GR4PH}`, then enters a `wfi` loop (`0x15c`).

---

## Reproduction

```bash
python3 solve/solve.py
```
