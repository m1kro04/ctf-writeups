#!/usr/bin/env python3
"""Forbidden Signal (Bypass CTF 2026, 150 pts) — AES-GCM Nonce-Reuse GHASH Forgery."""
import json
import os
from Crypto.Cipher import AES

R = 0xE1000000000000000000000000000000
IDENTITY = 1 << 127  # multiplicative identity in GCM's bit-reflected representation


def gf_mul(x, y):
    z = 0
    v = y
    for i in range(128):
        if (x >> (127 - i)) & 1:
            z ^= v
        if v & 1:
            v = (v >> 1) ^ R
        else:
            v >>= 1
    return z


def gf_pow(a, e):
    r = IDENTITY
    while e:
        if e & 1:
            r = gf_mul(r, a)
        a = gf_mul(a, a)
        e >>= 1
    return r


def gf_inv(a):
    assert a != 0
    return gf_pow(a, (1 << 128) - 2)


def ghash(H, aad, ct):
    y = 0

    def blocks(data):
        for i in range(0, len(data), 16):
            chunk = data[i : i + 16]
            chunk = chunk + b"\x00" * (16 - len(chunk))
            yield int.from_bytes(chunk, "big")

    for blk in blocks(aad):
        y = gf_mul(y ^ blk, H)
    for blk in blocks(ct):
        y = gf_mul(y ^ blk, H)
    len_blk = (len(aad) * 8).to_bytes(8, "big") + (len(ct) * 8).to_bytes(8, "big")
    y = gf_mul(y ^ int.from_bytes(len_blk, "big"), H)
    return y


def main():
    # Validate GF(2^128) and GHASH against PyCryptodome
    key = bytes.fromhex("00112233445566778899aabbccddeeff")
    nonce = bytes.fromhex("0102030405060708090a0b0c")
    pt = b"hello gcm world, this is a test!!"
    aad = b"header-data"
    cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
    cipher.update(aad)
    ct, tag = cipher.encrypt_and_digest(pt)

    H_test = int.from_bytes(AES.new(key, AES.MODE_ECB).encrypt(b"\x00" * 16), "big")
    S_test = int.from_bytes(AES.new(key, AES.MODE_ECB).encrypt(nonce + b"\x00\x00\x00\x01"), "big")
    calc_tag = ghash(H_test, aad, ct) ^ S_test
    assert calc_tag == int.from_bytes(tag, "big")

    # Solve challenge
    here = os.path.dirname(os.path.abspath(__file__))
    chal_path = os.path.join(here, "..", "challenge", "transmissions.json")
    with open(chal_path) as f:
        d = json.load(f)

    def hx(k):
        return bytes.fromhex(d[k])

    aad1, ct1, tag1 = hx("aad1"), hx("ct1"), hx("tag1")
    aad2, ct2, tag2 = hx("aad2"), hx("ct2"), hx("tag2")
    t_aad, t_ct = hx("target_aad"), hx("target_ct")

    diff_tag = int.from_bytes(tag1, "big") ^ int.from_bytes(tag2, "big")
    diff_ct = int.from_bytes(ct1, "big") ^ int.from_bytes(ct2, "big")
    H2 = gf_mul(diff_tag, gf_inv(diff_ct))

    # Frobenius square root in GF(2^128): H = (H^2)^(2^127)
    H = H2
    for _ in range(127):
        H = gf_mul(H, H)
    assert gf_mul(H, H) == H2

    S1 = int.from_bytes(tag1, "big") ^ ghash(H, aad1, ct1)
    S2 = int.from_bytes(tag2, "big") ^ ghash(H, aad2, ct2)
    assert S1 == S2

    forged = ghash(H, t_aad, t_ct) ^ S1
    forged_hex = forged.to_bytes(16, "big").hex()
    print(f"H          = 0x{H:032x}")
    print(f"S = E(J0)  = 0x{S1:032x}")
    print(f"target_aad = {t_aad.decode('ascii')}")
    print(f"FLAG       = BYPASS_CTF{{{forged_hex}}}")


if __name__ == "__main__":
    main()
