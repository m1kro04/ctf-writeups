import hashlib
import json
import os
import struct
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_13")

def solve_mod_multi(A_in, B_in, p):
    n = len(A_in)
    k = len(B_in[0])
    M = [list(A_in[r]) + list(B_in[r]) for r in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] % p != 0:
                piv = r
                break
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, p)
        M[col] = [(v * inv) % p for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                M[r] = [(M[r][c] - f * M[col][c]) % p for c in range(n + k)]
    return [M[r][n:] for r in range(n)]

# --- Puzzle 0: Circular Multiplication ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0 = json.load(f)[0]["json"]

P = p0["p"]
probes0 = p0["probes"]
L = len(probes0[0][0])

# Solve for kernel k[0..L-1] from first invertible probe
kernel = None
for x, y in probes0:
    A = [[x[(i - j) % L] for j in range(L)] for i in range(L)]
    sol = solve_mod_multi(A, [[v] for v in y], P)
    if sol is not None:
        kernel = [s[0] for s in sol]
        break
assert kernel is not None

# Verify on all probes
for x, y in probes0:
    pred = [sum(kernel[j] * x[(i - j) % L] for j in range(L)) % P for i in range(L)]
    assert pred == y

# Build circulant matrix C and invert
C = [[kernel[(i - col) % L] for col in range(L)] for i in range(L)]
I_mat = [[1 if r == c else 0 for c in range(L)] for r in range(L)]
C_inv = solve_mod_multi(C, I_mat, P)
assert C_inv is not None

raw0 = []
for y in p0["target"]:
    x = [sum(C_inv[r][c] * y[c] for c in range(L)) % P for r in range(L)]
    raw0.extend(x)
while raw0 and raw0[-1] == 0:
    raw0.pop()
ans0 = bytes(raw0).decode("ascii")
h0 = hashlib.sha256(ans0.encode("utf-8")).hexdigest()
print("P0 ans:", ans0, "sha256 match:", h0 == p0["answer_sha256"])
assert h0 == p0["answer_sha256"]

# --- Puzzle 1: Rotated Bit Bus ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1 = json.load(f)[0]["json"]

probes1 = p1["probes"]
W = 32
perm1 = []
pol1 = []
total_err = 0
for e in range(W):
    best = None
    for c in range(W):
        for pol in (0, 1):
            errs = sum(1 for x, y in probes1 if ((y >> e) & 1) != (((x >> c) & 1) ^ pol))
            if best is None or errs < best[0]:
                best = (errs, c, pol)
    total_err += best[0]
    perm1.append(best[1])
    pol1.append(best[2])
assert len(set(perm1)) == W
print(f"P1 recovered perm & pol, total bit errs={total_err}")

raw1 = bytearray()
for y in p1["target"]:
    x = 0
    for e in range(W):
        if (((y >> e) & 1) ^ pol1[e]):
            x |= (1 << perm1[e])
    raw1.extend(struct.pack("<I", x))
ans1 = raw1.decode("ascii")
h1 = hashlib.sha256(ans1.encode("utf-8")).hexdigest()
print("P1 ans:", ans1, "sha256 match:", h1 == p1["answer_sha256"])
assert h1 == p1["answer_sha256"]

submit_answer(13, f"{ans0}\n{ans1}")
