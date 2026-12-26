import json
import os
import random
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_12.json")) as f:
    p12 = json.load(f)

data = p12["evidence"][0]["json"]
P = data["prime"]
dp = data["numerator_degree"]
dq = data["denominator_degree"]
faults_target = data["faults"]
rows = data["rows"]
K = (dp + 1) + dq  # 6 + 4 = 10

def solve_mod(A, b, mod):
    n = len(b)
    M = [list(A[i]) + [b[i] % mod] for i in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] % mod != 0:
                piv = r
                break
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, mod)
        row_c = M[col]
        for j in range(col, n + 1):
            row_c[j] = (row_c[j] * inv) % mod
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                row_r = M[r]
                for j in range(col, n + 1):
                    row_r[j] = (row_r[j] - f * row_c[j]) % mod
    return [M[i][n] for i in range(n)]

# Precompute linear rows
lin_A = []
lin_b = []
for x, y in rows:
    xp = [pow(x, i, P) for i in range(max(dp, dq) + 1)]
    eq = xp[:dp + 1] + [(-y * xp[j]) % P for j in range(dq)]
    rhs = (y * xp[dq]) % P
    lin_A.append(eq)
    lin_b.append(rhs)

def eval_poly(coeffs, x, mod):
    res = 0
    for c in reversed(coeffs):
        res = (res * x + c) % mod
    return res

random.seed(7)
found = None
for it in range(5000):
    idxs = random.sample(range(len(rows)), K)
    sol = solve_mod([lin_A[i] for i in idxs], [lin_b[i] for i in idxs], P)
    if sol is None:
        continue
    num = sol[:dp + 1]
    den = sol[dp + 1:] + [1]
    if num[-1] == 0:
        continue
    bad_x = []
    den_zero = False
    for x, y in rows:
        qv = eval_poly(den, x, P)
        if qv == 0:
            den_zero = True
            break
        pv = eval_poly(num, x, P)
        if (pv * pow(qv, -1, P)) % P != y:
            bad_x.append(x)
    if den_zero:
        continue
    if len(bad_x) == faults_target:
        found = (num, den, sorted(bad_x))
        print(f"Found at iter {it}: num={num}, den={den}, bad_x={sorted(bad_x)}")
        break

assert found is not None
num, den, bad_x = found
ans = (
    ",".join(str(c) for c in num)
    + "|"
    + ",".join(str(c) for c in den)
    + "|"
    + ",".join(str(x) for x in bad_x)
)
print("Page 12 answer:", ans)
p13_str = decrypt_page(notes, 13, ans)
with open(os.path.join(PAGES_DIR, "page_13.json"), "w") as f:
    f.write(p13_str)
print("\n=== PAGE 13 ===")
print(p13_str[:4000])
