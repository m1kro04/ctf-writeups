import json
import os
import random
import numpy as np
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_15")

# --- Puzzle 0: Projection Calc ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0 = json.load(f)[0]["json"]

W = p0["width"]
H = p0["height"]
N = W * H
row_tot = p0["row_totals"]
col_tot = p0["column_totals"]
meas = p0["measurements"]
faults0 = p0["faults"]

# Build 11 independent trusted equations (6 rows + first 5 cols)
A_trust = []
b_trust = []
for r in range(H):
    row = [0] * N
    for c in range(W):
        row[r * W + c] = 1
    A_trust.append(row)
    b_trust.append(row_tot[r])
for c in range(W - 1):
    row = [0] * N
    for r in range(H):
        row[r * W + c] = 1
    A_trust.append(row)
    b_trust.append(col_tot[c])

A_trust = np.array(A_trust, dtype=float)
b_trust = np.array(b_trust, dtype=float)
M_all = np.array([m["mask"] for m in meas], dtype=float)
y_all = np.array([m["reading"] for m in meas], dtype=float)

rng = random.Random(15)
sol0 = None
for attempt in range(5000):
    idxs = rng.sample(range(len(meas)), N - len(A_trust))  # 25
    A = np.vstack([A_trust, M_all[idxs]])
    b = np.concatenate([b_trust, y_all[idxs]])
    try:
        x = np.linalg.solve(A, b)
    except np.linalg.LinAlgError:
        continue
    xi = np.rint(x).astype(int)
    if np.max(np.abs(x - xi)) > 1e-4:
        continue
    if np.min(xi) < 0 or np.max(xi) > p0["max_cell"]:
        continue
    # Check row & col totals
    grid = xi.reshape((H, W))
    if list(grid.sum(axis=1)) != row_tot or list(grid.sum(axis=0)) != col_tot:
        continue
    preds = M_all @ xi
    bad_ids = sorted(meas[i]["id"] for i in range(len(meas)) if int(round(preds[i])) != meas[i]["reading"])
    if len(bad_ids) == faults0:
        sol0 = (xi, bad_ids)
        print(f"P0 found on attempt {attempt}! bad_ids={bad_ids}")
        break

assert sol0 is not None
xi, bad_ids = sol0
ans0 = f"{''.join(map(str, xi.tolist()))}|{','.join(bad_ids)}"
print("P0 ans:", ans0)

# --- Puzzle 1: Parity Cathedral: Twin Choirs ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1 = json.load(f)[0]["json"]

P = p1["modulus"]
deg = p1["degree_each"]
rows1 = p1["rows"]

# Separate surviving rows from erasures
surviving = [r for r in rows1 if r.get("unordered_pair") is not None]
print(f"P1 total rows={len(rows1)}, surviving={len(surviving)} (expected {len(rows1) - p1['erasures']})")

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

def eval_poly(coeffs, x, p):
    v = 0
    for c in reversed(coeffs):
        v = (v * x + c) % p
    return v

# Step 1: RANSAC for S(x) = P(x) + Q(x) of degree <= deg (deg+1 coeffs)
S_poly = None
good_rows = None
bad_rows = None
for _ in range(5000):
    sub = rng.sample(surviving, deg + 1)
    A = [[pow(r["x"], k, P) for k in range(deg + 1)] for r in sub]
    b = [(r["unordered_pair"][0] + r["unordered_pair"][1]) % P for r in sub]
    sol = solve_mod(A, b, P)
    if sol is None:
        continue
    good = []
    bad = []
    for r in surviving:
        s_val = (r["unordered_pair"][0] + r["unordered_pair"][1]) % P
        if eval_poly(sol, r["x"], P) == s_val:
            good.append(r)
        else:
            bad.append(r)
    if len(bad) == p1["bad_pairs"]:
        S_poly = sol
        good_rows = good
        bad_rows = bad
        break

assert S_poly is not None
print(f"P1 recovered S(x): {S_poly}, good={len(good_rows)}, bad={len(bad_rows)}")

# Step 2: Interpolate M(x) = P(x) * Q(x) of degree 2*deg using exact good_rows
m_deg = 2 * deg
sub_m = good_rows[:m_deg + 1]
A_m = [[pow(r["x"], k, P) for k in range(m_deg + 1)] for r in sub_m]
b_m = [(r["unordered_pair"][0] * r["unordered_pair"][1]) % P for r in sub_m]
M_poly = solve_mod(A_m, b_m, P)
assert M_poly is not None

# Verify M_poly on all good_rows and check it fails on all bad_rows
for r in good_rows:
    assert eval_poly(M_poly, r["x"], P) == (r["unordered_pair"][0] * r["unordered_pair"][1]) % P
for r in bad_rows:
    assert eval_poly(M_poly, r["x"], P) != (r["unordered_pair"][0] * r["unordered_pair"][1]) % P

# Step 3: Discriminant Delta(x) = S(x)^2 - 4*M(x) = D(x)^2
def poly_mul(a, b, p):
    res = [0] * (len(a) + len(b) - 1)
    for i, ai in enumerate(a):
        for j, bj in enumerate(b):
            res[i + j] = (res[i + j] + ai * bj) % p
    return res

S2 = poly_mul(S_poly, S_poly, P)
Delta = [(S2[i] - 4 * M_poly[i]) % P for i in range(m_deg + 1)]

# Tonelli-Shanks for sqrt mod P (P = 65537 = 2^16 + 1)
def mod_sqrt(a, p):
    a %= p
    if a == 0:
        return 0
    assert pow(a, (p - 1) // 2, p) == 1, "Not a QR!"
    q = p - 1
    s = 0
    while q % 2 == 0:
        q //= 2
        s += 1
    z = 2
    while pow(z, (p - 1) // 2, p) != p - 1:
        z += 1
    m = s
    c = pow(z, q, p)
    t = pow(a, q, p)
    r = pow(a, (q + 1) // 2, p)
    while t != 1:
        i = 1
        tmp = (t * t) % p
        while tmp != 1:
            tmp = (tmp * tmp) % p
            i += 1
        b = pow(c, 1 << (m - i - 1), p)
        m = i
        c = (b * b) % p
        t = (t * c) % p
        r = (r * b) % p
    return r

# Recover D(x) of degree deg from highest coeff down
assert Delta[m_deg] != 0
D_poly = [0] * (deg + 1)
D_poly[deg] = mod_sqrt(Delta[m_deg], P)
inv_2d = pow((2 * D_poly[deg]) % P, -1, P)
for k in range(deg - 1, -1, -1):
    # Coefficient of x^(deg + k) in D(x)^2 is 2*D[deg]*D[k] + sum_{i=k+1..deg-1} D[i]*D[deg+k-i]
    acc = 0
    for i in range(k + 1, deg):
        j = deg + k - i
        acc = (acc + D_poly[i] * D_poly[j]) % P
    D_poly[k] = ((Delta[deg + k] - acc) * inv_2d) % P

assert poly_mul(D_poly, D_poly, P) == Delta, "Polynomial square root check failed!"

inv2 = pow(2, -1, P)
P_poly = [((S_poly[i] + D_poly[i]) * inv2) % P for i in range(deg + 1)]
Q_poly = [((S_poly[i] - D_poly[i]) * inv2) % P for i in range(deg + 1)]

# Verify exact degree 7 and all good_rows
assert P_poly[deg] != 0 and Q_poly[deg] != 0 and P_poly[deg] != Q_poly[deg]
for r in good_rows:
    x = r["x"]
    got = sorted([eval_poly(P_poly, x, P), eval_poly(Q_poly, x, P)])
    exp = sorted(r["unordered_pair"])
    assert got == exp

small_poly, large_poly = sorted([P_poly, Q_poly])
bad_xs = sorted(r["x"] for r in bad_rows)
ans1 = (
    ",".join(map(str, small_poly))
    + "|"
    + ",".join(map(str, large_poly))
    + "|"
    + ",".join(map(str, bad_xs))
)
print("P1 ans:", ans1)

submit_answer(15, f"{ans0}\n{ans1}")
