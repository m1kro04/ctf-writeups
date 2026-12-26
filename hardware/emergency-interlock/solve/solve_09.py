import json
import os
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds, linprog
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_09.json")) as f:
    p9 = json.load(f)

data = p9["evidence"][0]["json"]
W, H = data["width"], data["height"]
N = W * H
max_cell = data["max_cell"]
row_totals = data["row_totals"]
col_totals = data["column_totals"]
meas = data["measurements"]
M = len(meas)
print(f"Grid {H}x{W}, M={M}, keys={list(data.keys())}")
faults_target = data.get("faults", 7)
print("faults_target:", faults_target)

# Build trusted row/col equality matrix (H + W rows)
A_eq_rc = []
b_eq_rc = []
for r in range(H):
    row = [0] * N
    for c in range(W):
        row[r * W + c] = 1
    A_eq_rc.append(row)
    b_eq_rc.append(row_totals[r])
for c in range(W):
    row = [0] * N
    for r in range(H):
        row[r * W + c] = 1
    A_eq_rc.append(row)
    b_eq_rc.append(col_totals[c])

A_eq_rc = np.array(A_eq_rc, dtype=float)
b_eq_rc = np.array(b_eq_rc, dtype=float)
A_m = np.array([m["mask"] for m in meas], dtype=float)
y_m = np.array([m["reading"] for m in meas], dtype=float)

# Try L1 LP relaxation first (variables: x[0..N-1], u[0..M-1] where -u <= A_m x - y_m <= u)
c_lp = np.concatenate([np.zeros(N), np.ones(M)])
A_ub = np.vstack([
    np.hstack([A_m, -np.eye(M)]),
    np.hstack([-A_m, -np.eye(M)]),
])
b_ub = np.concatenate([y_m, -y_m])
A_eq = np.hstack([A_eq_rc, np.zeros((H + W, M))])
bounds = [(0, max_cell)] * N + [(0, None)] * M
res = linprog(c_lp, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq_rc, bounds=bounds, method="highs")
print("LP success:", res.success, "obj:", res.fun)
x_lp = res.x[:N]
x_rnd = np.rint(x_lp).astype(int)
print("Max rounding diff:", np.max(np.abs(x_lp - x_rnd)))

def check_sol(x):
    if np.any(x < 0) or np.any(x > max_cell):
        return None
    if not np.all(A_eq_rc.astype(int) @ x == b_eq_rc.astype(int)):
        return None
    preds = A_m.astype(int) @ x
    bad_ids = [meas[i]["id"] for i in range(M) if preds[i] != meas[i]["reading"]]
    return bad_ids

bad_lp = check_sol(x_rnd)
print("LP rounded bad_ids:", bad_lp, "count:", len(bad_lp) if bad_lp is not None else None)

if bad_lp is not None and len(bad_lp) == faults_target:
    x_sol = x_rnd
    bad_ids = sorted(bad_lp)
else:
    # Solve exact MILP with HiGHS: variables x[0..N-1] (int 0..max_cell), z[0..M-1] (bin)
    # If z_i == 0, A_m[i] . x == y_m[i]; big-M = 300
    BIGM = 300.0
    c_mip = np.concatenate([np.zeros(N), np.ones(M)])
    integrality = np.ones(N + M, dtype=int)
    lb = np.concatenate([np.zeros(N), np.zeros(M)])
    ub = np.concatenate([np.full(N, max_cell), np.ones(M)])
    # Constraints:
    # 1. A_eq_rc x == b_eq_rc
    # 2. A_m x - BIGM z <= y_m  ->  -inf <= A_m x - BIGM z <= y_m
    # 3. A_m x + BIGM z >= y_m  ->  y_m <= A_m x + BIGM z <= +inf
    # 4. sum(z) == faults_target
    A_cons = np.vstack([
        np.hstack([A_eq_rc, np.zeros((H + W, M))]),
        np.hstack([A_m, -BIGM * np.eye(M)]),
        np.hstack([A_m, BIGM * np.eye(M)]),
        np.hstack([np.zeros((1, N)), np.ones((1, M))]),
    ])
    c_lb = np.concatenate([b_eq_rc, np.full(M, -np.inf), y_m, [faults_target]])
    c_ub = np.concatenate([b_eq_rc, y_m, np.full(M, np.inf), [faults_target]])
    mres = milp(c=c_mip, integrality=integrality, bounds=Bounds(lb, ub), constraints=LinearConstraint(A_cons, c_lb, c_ub))
    print("MILP success:", mres.success)
    assert mres.success
    x_sol = np.rint(mres.x[:N]).astype(int)
    bad_ids = sorted(check_sol(x_sol))
    print("MILP bad_ids:", bad_ids)

assert len(bad_ids) == faults_target
digits = "".join(str(int(v)) for v in x_sol)
ans = f"{digits}|" + ",".join(bad_ids)
print("Page 9 answer:", ans)
p10_str = decrypt_page(notes, 10, ans)
with open(os.path.join(PAGES_DIR, "page_10.json"), "w") as f:
    f.write(p10_str)
print("\n=== PAGE 10 ===")
print(p10_str[:4000])
