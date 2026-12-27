#!/usr/bin/env python3
"""VANTAGE (Bypass CTF 2026, 200 pts) — Affine Block Cipher / Linear S-box CTR Recovery."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CHAL_DIR = os.path.join(HERE, "..", "challenge")
sys.path.insert(0, CHAL_DIR)
from cipher import SBOX, diffuse


def L10(v):
    s = list(v)
    for _ in range(10):
        s = diffuse([SBOX[b] for b in s])
    return bytes(s)


def main():
    text = open(os.path.join(CHAL_DIR, "output.txt")).read()
    nonce = bytes.fromhex(re.search(r"nonce\s*=\s*([0-9a-f]+)", text).group(1))
    ct = bytes.fromhex(re.search(r"cipher\s*=\s*([0-9a-f]+)", text).group(1))
    header = b"vantage-markets:"
    assert len(header) == 16

    ks0 = bytes(a ^ b for a, b in zip(ct[:16], header))
    in0 = nonce + (0).to_bytes(4, "big")

    out = bytearray()
    for i in range(0, len(ct), 16):
        ctr = i // 16
        inp = nonce + ctr.to_bytes(4, "big")
        ks = bytes(a ^ b for a, b in zip(ks0, L10(bytes(a ^ b for a, b in zip(inp, in0)))))
        chunk = ct[i : i + 16]
        out += bytes(a ^ b for a, b in zip(chunk, ks))

    print("nonce :", nonce.hex())
    print("cipher:", len(ct), "bytes")
    print("plain :", bytes(out).decode("ascii"))


if __name__ == "__main__":
    main()
