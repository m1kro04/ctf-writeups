#!/usr/bin/env python3
"""
Stage 1 extractor for 'The Drawer Ledger' (Bypass CTF 2026 - Steganography, 150 pts).
Partitions 256 PLTE palette entries (64 unique RGB colors x 4 aliases) into 4 global inks
via Union-Find over 8x8 cells, solves the 208 row & 208 col S_4 permutations from the 16x16
SHA-256 anchor and 0:7 rails, unshuffles the 192x192 inner grid, and dumps inner_raw.bin
and drwr_payload.json.
"""
import hashlib, json, os, struct
from collections import defaultdict
from itertools import permutations
import numpy as np
from PIL import Image

CHALLENGE = os.path.join(os.path.dirname(__file__), "..", "challenge", "The_Drawer_Ledger.png")
OUT_DIR = os.path.dirname(__file__)

def inv_p(p):
    q = [0] * 4
    for i, v in enumerate(p):
        q[v] = i
    return tuple(q)

def main():
    arr = np.array(Image.open(CHALLENGE))
    cells = arr.reshape(288, 8, 288, 8).transpose(0, 2, 1, 3).reshape(288, 288, 64)

    parent = list(range(256))
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for r in range(288):
        for c in range(288):
            u = np.unique(cells[r, c])
            first = int(u[0])
            for x in u[1:]:
                union(first, int(x))

    roots = sorted(set(find(i) for i in range(256)))
    assert len(roots) == 4
    ink_of = np.array([roots.index(find(i)) for i in range(256)], dtype=np.uint8)
    grid_all = ink_of[cells[:, :, 0]]
    Z = grid_all[78:78+208, 40:40+208]

    X_anc = np.array([[hashlib.sha256(f"[{i},{j}]".encode()).digest()[0] % 4 for j in range(16)] for i in range(16)], dtype=np.uint8)
    S4 = list(permutations(range(4)))

    pair_eq = defaultdict(set)
    for i1 in range(16):
        for i2 in range(16):
            if i1 == i2: continue
            for j in range(16):
                if X_anc[i1, j] == X_anc[i2, j]:
                    pair_eq[(i1, i2)].add((int(Z[i1, j]), int(Z[i2, j])))

    R_cands = [set(S4) for _ in range(16)]
    R_cands[0] = {(0, 1, 2, 3)}
    changed = True
    while changed:
        changed = False
        for i1 in range(16):
            if len(R_cands[i1]) != 1: continue
            r1_inv = inv_p(next(iter(R_cands[i1])))
            for i2 in range(16):
                if i1 == i2 or len(R_cands[i2]) == 1: continue
                eqs = pair_eq[(i1, i2)]
                if not eqs: continue
                nc = {r2 for r2 in R_cands[i2] if all(r2[r1_inv[z1]] == z2 for z1, z2 in eqs)}
                if len(nc) < len(R_cands[i2]):
                    R_cands[i2] = nc
                    changed = True

    R = [next(iter(c)) for c in R_cands] + [None] * 192
    C = [None] * 208
    for j in range(16):
        m = {int(X_anc[i, j]): inv_p(R[i])[int(Z[i, j])] for i in range(16)}
        C[j] = tuple(m[k] for k in range(4))
    for i in range(16, 208):
        m = {C[j][j % 4]: int(Z[i, j]) for j in range(8)}
        R[i] = tuple(m[k] for k in range(4))
    for j in range(16, 208):
        m = {i % 4: inv_p(R[i])[int(Z[i, j])] for i in range(8)}
        C[j] = tuple(m[k] for k in range(4))

    X = np.zeros((208, 208), dtype=np.uint8)
    R_inv = [inv_p(p) for p in R]
    C_inv = [inv_p(p) for p in C]
    for i in range(208):
        for j in range(208):
            X[i, j] = C_inv[j][R_inv[i][int(Z[i, j])]]

    row_order = [i for _, i in sorted((int(X[i,8])*64+int(X[i,9])*16+int(X[i,10])*4+int(X[i,11]), i) for i in range(16, 208))]
    col_order = [j for _, j in sorted((int(X[8,j])*64+int(X[9,j])*16+int(X[10,j])*4+int(X[11,j]), j) for j in range(16, 208))]
    inner = X[np.ix_(row_order, col_order)].ravel()
    raw = bytes((int(inner[k])<<6)|(int(inner[k+1])<<4)|(int(inner[k+2])<<2)|int(inner[k+3]) for k in range(0, len(inner), 4))
    assert raw[:4] == b"DRWR"
    ln, = struct.unpack(">H", raw[4:6])
    open(os.path.join(OUT_DIR, "inner_raw.bin"), "wb").write(raw)
    open(os.path.join(OUT_DIR, "drwr_payload.json"), "wb").write(raw[6:6+ln])
    print(f"Extracted inner_raw.bin ({len(raw)}B) and drwr_payload.json ({ln}B)")

if __name__ == "__main__":
    main()
