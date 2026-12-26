import hashlib
import json
import os
import random
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_06")

# --- Puzzle 0: Integer Lifts ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0 = json.load(f)[0]["json"]

ops = p0["operations"]
cells = [int(x) for x in p0["terminal"]]
for i, j, c in reversed(ops):
    assert i != j
    cells[i] -= c * (cells[j] ** 2)

# Verify forward
chk = list(cells)
for i, j, c in ops:
    chk[i] += c * (chk[j] ** 2)
assert [str(x) for x in chk] == p0["terminal"]

ans0 = ",".join(map(str, cells))
h0 = hashlib.sha256(ans0.encode("utf-8")).hexdigest()
print("P0 ans:", ans0, "sha256 match:", h0 == p0["answer_sha256"])
assert h0 == p0["answer_sha256"]

# --- Puzzle 1: Composite Register ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1 = json.load(f)[0]["json"]

P = p1["p"]
probes = p1["probes"]
N = len(probes)
D = len(probes[0][0])

def solve_mod(A_in, b_in, p):
    n = len(b_in)
    M = [list(A_in[r]) + [b_in[r] % p] for r in range(n)]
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
                M[r] = [(M[r][c] - f * M[col][c]) % p for c in range(n + 1)]
    return [M[r][n] for r in range(n)]

rng = random.Random(77)
A_rows = []
b_vec = []
for k in range(D):
    found = None
    for _ in range(5000):
        idxs = rng.sample(range(N), D + 1)
        mat = [probes[i][0] + [1] for i in idxs]
        rhs = [probes[i][1][k] for i in idxs]
        sol = solve_mod(mat, rhs, P)
        if sol is None:
            continue
        errs = sum(
            1 for x, y in probes
            if (sum(a * xi for a, xi in zip(sol[:D], x)) + sol[D]) % P != y[k]
        )
        if errs <= 5:
            found = (sol[:D], sol[D], errs)
            break
    assert found is not None, f"Failed coord {k}"
    A_rows.append(found[0])
    b_vec.append(found[1])
    print(f"Coord {k}: row={found[0]} b={found[1]} errs={found[2]}")

# Invert A_rows mod P
def inv_mod(A_in, p):
    n = len(A_in)
    M = [list(A_in[r]) + [1 if r == c else 0 for c in range(n)] for r in range(n)]
    for col in range(n):
        piv = next(r for r in range(col, n) if M[r][col] % p != 0)
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, p)
        M[col] = [(v * inv) % p for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                M[r] = [(M[r][c] - f * M[col][c]) % p for c in range(2 * n)]
    return [M[r][n:] for r in range(n)]

A_inv = inv_mod(A_rows, P)
raw_cells = []
for y in p1["target"]:
    yb = [(y[i] - b_vec[i]) % P for i in range(D)]
    x = [sum(A_inv[r][c] * yb[c] for c in range(D)) % P for r in range(D)]
    raw_cells.extend(x)

while raw_cells and raw_cells[-1] == 0:
    raw_cells.pop()
ans1 = bytes(raw_cells).decode("ascii")
h1 = hashlib.sha256(ans1.encode("utf-8")).hexdigest()
print("P1 ans:", ans1, "sha256 match:", h1 == p1["answer_sha256"])
assert h1 == p1["answer_sha256"]

submit_answer(6, f"{ans0}\n{ans1}")
