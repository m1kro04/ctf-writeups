import json
import os
import random
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_11")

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

# --- Puzzle 0: Rational Refraction ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0 = json.load(f)[0]["json"]

P0 = p0["prime"]
dn = p0["numerator_degree"]
dd = p0["denominator_degree"]
faults0 = p0["faults"]
rows0 = p0["rows"]
nvars0 = (dn + 1) + dd  # 10

rng = random.Random(11)
sol0 = None
for _ in range(10000):
    sub = rng.sample(rows0, nvars0)
    A = []
    b = []
    for x, y in sub:
        xp = [pow(x, k, P0) for k in range(max(dn, dd) + 1)]
        row = [xp[k] for k in range(dn + 1)] + [(-y * xp[k]) % P0 for k in range(dd)]
        A.append(row)
        b.append((y * xp[dd]) % P0)
    sol = solve_mod(A, b, P0)
    if sol is None:
        continue
    num_c = sol[:dn + 1]
    den_c = sol[dn + 1:] + [1]
    if num_c[-1] == 0:
        continue
    bad_xs = []
    ok_den = True
    for x, y in rows0:
        # evaluate poly
        nv = 0
        for c in reversed(num_c):
            nv = (nv * x + c) % P0
        dv = 0
        for c in reversed(den_c):
            dv = (dv * x + c) % P0
        if dv == 0:
            ok_den = False
            break
        if (nv * pow(dv, -1, P0)) % P0 != y:
            bad_xs.append(x)
    if ok_den and len(bad_xs) == faults0:
        sol0 = (num_c, den_c, sorted(bad_xs))
        break

assert sol0 is not None
num_c, den_c, bad_xs = sol0
ans0 = f"{','.join(map(str, num_c))}|{','.join(map(str, den_c))}|{','.join(map(str, bad_xs))}"
print("P0 ans:", ans0)

# --- Puzzle 1: Frozen Recurrence ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1 = json.load(f)[0]["json"]

P1 = p1["modulus"]
K = p1["order"]
traces1 = p1["traces"]
seed1 = p1["terminal_seed"]
fcnt = p1["forecast_count"]

sol1 = None
for _ in range(5000):
    sub = rng.sample(traces1, K)
    # newest-first coefficients: c[0]*s[10] + c[1]*s[9] + ... + c[10]*s[0] = s[11]
    A = [[tr[K - 1 - j] for j in range(K)] for tr in sub]
    b = [tr[K] for tr in sub]
    coeffs = solve_mod(A, b, P1)
    if coeffs is None:
        continue
    # Verify on all traces: each must have exactly 1 mismatch in post-seed values
    all_ok = True
    for tr in traces1:
        sim = list(tr[:K])
        mismatches = 0
        for t in range(K, len(tr)):
            nxt = sum(coeffs[j] * sim[t - 1 - j] for j in range(K)) % P1
            sim.append(nxt)
            if nxt != tr[t]:
                mismatches += 1
        if mismatches != 1:
            all_ok = False
            break
    if all_ok:
        sol1 = coeffs
        break

assert sol1 is not None
print("P1 coeffs:", sol1)

sim_term = list(seed1)
for _ in range(fcnt):
    nxt = sum(sol1[j] * sim_term[-1 - j] for j in range(K)) % P1
    sim_term.append(nxt)
forecast = sim_term[K:]
ans1 = f"{','.join(map(str, sol1))}|{','.join(map(str, forecast))}"
print("P1 ans:", ans1)

submit_answer(11, f"{ans0}\n{ans1}")
