#!/usr/bin/env python3
"""
Stage 3 decoder for 'The Drawer Ledger': RM(4, 10) Reed majority-logic decoding
and final HMAC-SHA256 envelope decryption.
"""
import hashlib, hmac, json, os, struct
import numpy as np

OUT_DIR = os.path.dirname(__file__)

def main():
    with open(os.path.join(OUT_DIR, "sealed_decrypted.txt")) as f:
        obj = json.load(f)

    views = []
    for v in obj["views"]:
        a, b = v["a"], v["b"]
        raw = bytes.fromhex(v["data"])
        tt = np.zeros(1024, dtype=np.uint8)
        for j in range(1024):
            bit = (raw[j >> 3] >> (7 - (j & 7))) & 1
            tt[(a * j + b) % 1024] = bit
        views.append(tt)

    maj = ((views[0] + views[1] + views[2]) >= 2).astype(np.uint8)
    res = maj.copy()
    coeffs = {}
    xs = np.arange(1024, dtype=np.uint16)

    for deg in range(4, -1, -1):
        res_t = res.reshape((2,) * 10, order="F")
        masks = [m for m in range(1024) if bin(m).count("1") == deg]
        for m in masks:
            axes = tuple(k for k in range(10) if (m >> k) & 1)
            parities = (res_t.sum(axis=axes) & 1) if axes else (res_t & 1)
            ones = int(parities.sum())
            coeffs[m] = 1 if ones * 2 > parities.size else 0
        for m in masks:
            if coeffs[m]:
                res ^= ((xs & m) == m).astype(np.uint8)

    F = np.zeros(1024, dtype=np.uint8)
    for m, c in coeffs.items():
        if c:
            F ^= ((xs & m) == m).astype(np.uint8)
    assert int((F != maj).sum()) == 28

    material = [[m, coeffs[m]] for m in range(1024) if bin(m).count("1") <= 4]
    key = hashlib.sha256(json.dumps(material, separators=(",", ":"), ensure_ascii=True).encode("ascii")).digest()
    ct = bytes.fromhex(obj["sealed"]["ciphertext"])
    ks = bytearray()
    ctr = 0
    while len(ks) < len(ct):
        ks.extend(hmac.new(key, struct.pack(">I", ctr), hashlib.sha256).digest())
        ctr += 1
    pt = bytes(a ^ b for a, b in zip(ct, ks))
    assert hashlib.sha256(pt).hexdigest() == obj["sealed"]["sha256"]
    print("Flag:", pt.decode("utf-8"))

if __name__ == "__main__":
    main()
