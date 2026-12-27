#!/usr/bin/env python3
"""firefly pager (Bypass CTF 2026, 150 pts) — ARM Cortex-M Thumb firmware call-graph analysis."""
import os
import struct
import zipfile

MASK = 0xFFFFFFFF


def rotl32(x, n):
    n &= 31
    return ((x << n) | (x >> (32 - n))) & MASK


def qr(s):
    a, b, c, d = s
    a = (a + b) & MASK
    d = rotl32(d ^ a, 16)
    c = (c + d) & MASK
    b = rotl32(b ^ c, 12)
    a = (a + b) & MASK
    d = rotl32(d ^ a, 8)
    c = (c + d) & MASK
    b = rotl32(b ^ c, 7)
    s[0], s[1], s[2], s[3] = a, b, c, d


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    zpath = os.path.join(here, "..", "challenge", "handout.zip")
    with zipfile.ZipFile(zpath) as zf:
        rom = zf.read("handout/firefly_pager.bin")

    sp_init, reset_vec = struct.unpack_from("<II", rom, 0)
    print(f"ROM size={len(rom)} B, SP={sp_init:#x}, Reset={reset_vec:#x}")

    seed = 0xDEC0AD42
    decoy_key = (seed ^ 0x5A5A5A5A) & 0xFF
    decoy_pt = bytes(b ^ decoy_key for b in rom[0x164:0x180])
    print("Decoy routine (0x78, never transmitted):", decoy_pt.decode("ascii"))

    # Real routine at 0x98: 4-word ChaCha-like ARX quarter-round stream
    state = [
        seed,
        struct.unpack_from("<I", rom, 0xEC)[0],
        seed ^ struct.unpack_from("<I", rom, 0xF0)[0],
        struct.unpack_from("<I", rom, 0xF4)[0],
    ]
    for _ in range(4):
        qr(state)

    ks = bytearray()
    for i in range(0x21):
        w = state[i & 3]
        shift = ((i >> 2) & 3) * 8
        ks.append((w >> shift) & 0xFF)
        if (i & 3) == 3:
            qr(state)

    pt = bytes(a ^ b for a, b in zip(rom[0x180:0x1A1], ks))
    print("Real transmitted output (0x98 -> 0x40000000):", pt.decode("ascii"))


if __name__ == "__main__":
    main()
