from collections import Counter
import hashlib
import json
import os
import random
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_17")

# --- GF(2^8) mod 0x11B arithmetic ---
GF_MUL = [[0] * 256 for _ in range(256)]
for a in range(256):
    for b in range(256):
        aa, bb, res = a, b, 0
        for _ in range(8):
            if bb & 1:
                res ^= aa
            hi = aa & 0x80
            aa = (aa << 1) & 0xFF
            if hi:
                aa ^= 0x1B
            bb >>= 1
        GF_MUL[a][b] = res

GF_INV = [0] * 256
for a in range(1, 256):
    for b in range(1, 256):
        if GF_MUL[a][b] == 1:
            GF_INV[a] = b
            break

def solve_gf256_multi(A_in, B_in):
    n = len(A_in)
    k = len(B_in[0])
    M = [list(A_in[r]) + list(B_in[r]) for r in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] != 0:
                piv = r
                break
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv = GF_INV[M[col][col]]
        M[col] = [GF_MUL[v][inv] for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                M[r] = [M[r][c] ^ GF_MUL[f][M[col][c]] for c in range(n + k)]
    return [M[r][n:] for r in range(n)]

# --- Puzzle 0: Extension Field Bus ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0 = json.load(f)[0]["json"]

probes0 = p0["probes"]
N0 = len(probes0)
D0 = len(probes0[0][0])

rng = random.Random(17)
A_rows = []
b_vec = []
for k in range(D0):
    found = None
    for _ in range(5000):
        idxs = rng.sample(range(N0), D0 + 1)
        mat = [probes0[i][0] + [1] for i in idxs]
        rhs = [[probes0[i][1][k]] for i in idxs]
        sol = solve_gf256_multi(mat, rhs)
        if sol is None:
            continue
        row = [sol[j][0] for j in range(D0)]
        bk = sol[D0][0]
        errs = 0
        for x, y in probes0:
            v = bk
            for a, xi in zip(row, x):
                v ^= GF_MUL[a][xi]
            if v != y[k]:
                errs += 1
        if errs <= 11:
            found = (row, bk, errs)
            break
    assert found is not None
    A_rows.append(found[0])
    b_vec.append(found[1])
    print(f"P0 coord {k}: errs={found[2]}")

I_mat = [[1 if r == c else 0 for c in range(D0)] for r in range(D0)]
A_inv = solve_gf256_multi(A_rows, I_mat)
assert A_inv is not None

raw0 = []
for y in p0["target"]:
    yb = [y[i] ^ b_vec[i] for i in range(D0)]
    for r in range(D0):
        v = 0
        for c in range(D0):
            v ^= GF_MUL[A_inv[r][c]][yb[c]]
        raw0.append(v)
while raw0 and raw0[-1] == 0:
    raw0.pop()
ans0 = bytes(raw0).decode("ascii")
h0 = hashlib.sha256(ans0.encode("utf-8")).hexdigest()
print("P0 ans:", ans0, "sha256 match:", h0 == p0["answer_sha256"])
assert h0 == p0["answer_sha256"]

# --- Puzzle 1: Phase Mesh ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1 = json.load(f)[0]["json"]

P1 = p1["modulus"]
anchor_node, anchor_val = p1["anchor"]
nodes = p1["nodes"]
readings = p1["readings"]

# Directed diff map: diff[(u, v)] = phase[v] - phase[u] mod P1
diff = {}
for r in readings:
    a, b, d = r["a"], r["b"], r["delta"] % P1
    diff[(a, b)] = d
    diff[(b, a)] = (-d) % P1

phase = {anchor_node: anchor_val % P1}
for v in nodes:
    if v == anchor_node:
        continue
    votes = Counter()
    # Direct edge
    if (anchor_node, v) in diff:
        votes[(anchor_val + diff[(anchor_node, v)]) % P1] += 1
    # 2-hop paths via u
    for u in nodes:
        if u == anchor_node or u == v:
            continue
        if (anchor_node, u) in diff and (u, v) in diff:
            votes[(anchor_val + diff[(anchor_node, u)] + diff[(u, v)]) % P1] += 1
    val, cnt = votes.most_common(1)[0]
    phase[v] = val

# Iterative neighbor majority polish
for _ in range(5):
    changed = 0
    for v in nodes:
        if v == anchor_node:
            continue
        votes = Counter((phase[u] + diff[(u, v)]) % P1 for u in nodes if u != v)
        val, cnt = votes.most_common(1)[0]
        if val != phase[v]:
            phase[v] = val
            changed += 1
    if not changed:
        break

bad_ids = sorted(
    r["id"] for r in readings
    if (phase[r["b"]] - phase[r["a"]]) % P1 != r["delta"] % P1
)
print(f"P1 bad edges count: {len(bad_ids)} (expected {p1['faults']})")
assert len(bad_ids) == p1["faults"]

phases_str = ",".join(str(phase[n]) for n in nodes)
ans1 = f"{phases_str}|{','.join(bad_ids)}"
print("P1 ans:", ans1[:100], "...")

submit_answer(17, f"{ans0}\n{ans1}")
