#!/usr/bin/env python3
"""tweaked (Bypass CTF 2026, 200 pts) — Invert .init_array-unpacked S-box/ARX key check."""
import os


def ror8(v, r):
    r &= 7
    return ((v >> r) | (v << (8 - r))) & 0xFF


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    bin_path = os.path.join(here, "..", "challenge", "tweaked")
    data = open(bin_path, "rb").read()

    # Decoy table inside dead branch verify_license (opaque predicate ((x*x - x) & 1) != 0)
    dct = data[0x2060 : 0x2060 + 44]
    dkey = data[0x20A0 : 0x20A0 + 44]
    decoy = bytes(a ^ b for a, b in zip(dct, dkey)).decode("ascii")
    print("Decoy (verify_license):", decoy)

    # Real tables unpacked in .init_array constructor boot() when ptrace(PTRACE_TRACEME) == 0 -> XOR 0x3C
    key = 0x3C
    tgt = [b ^ key for b in data[0x20E0 : 0x20E0 + 50]]
    rot = [b ^ key for b in data[0x2120 : 0x2120 + 50]]
    k2 = [b ^ key for b in data[0x2160 : 0x2160 + 50]]
    k1 = [b ^ key for b in data[0x21A0 : 0x21A0 + 50]]
    sbox = [b ^ key for b in data[0x21E0 : 0x21E0 + 256]]

    assert len(set(sbox)) == 256
    inv_sbox = {v: i for i, v in enumerate(sbox)}

    flag_bytes = bytearray()
    for i in range(50):
        v = ror8(tgt[i] ^ k2[i], rot[i])
        s = (v - k1[i]) & 0xFF
        flag_bytes.append(inv_sbox[s])

    print("Real flag:", flag_bytes.decode("ascii"))


if __name__ == "__main__":
    main()
