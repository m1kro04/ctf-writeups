import json
import os
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_03.json")) as f:
    p3 = json.load(f)

data = p3["evidence"][0]["json"]
N = data["size"]
cages = data["cages"]
givens = data["givens"]

# Binary vars x[cell * N + (d - 1)] for cell in 0..N*N-1, d in 1..N
NV = N * N * N

def vid(cell, d):
    return cell * N + (d - 1)

A_rows = []
b_vals = []

# 1. Each cell has exactly one digit
for cell in range(N * N):
    row = np.zeros(NV)
    for d in range(1, N + 1):
        row[vid(cell, d)] = 1.0
    A_rows.append(row)
    b_vals.append(1.0)

# 2. Each row has each digit once
for r in range(N):
    for d in range(1, N + 1):
        row = np.zeros(NV)
        for c in range(N):
            row[vid(r * N + c, d)] = 1.0
        A_rows.append(row)
        b_vals.append(1.0)

# 3. Each col has each digit once
for c in range(N):
    for d in range(1, N + 1):
        row = np.zeros(NV)
        for r in range(N):
            row[vid(r * N + c, d)] = 1.0
        A_rows.append(row)
        b_vals.append(1.0)

# 4. Cages
for cg in cages:
    row = np.zeros(NV)
    for cell in cg["cells"]:
        for d in range(1, N + 1):
            row[vid(cell, d)] = float(d)
    A_rows.append(row)
    b_vals.append(float(cg["sum"]))

# 5. Givens
lb = np.zeros(NV)
ub = np.ones(NV)
for cell, d in givens:
    lb[vid(cell, d)] = 1.0

A = np.array(A_rows)
b = np.array(b_vals)

res = milp(
    c=np.zeros(NV),
    integrality=np.ones(NV, dtype=int),
    bounds=Bounds(lb, ub),
    constraints=LinearConstraint(A, b, b),
)
assert res.success
x = np.rint(res.x).astype(int)

# Check uniqueness with a no-good cut: sum(x_i for i where sol[i]==1) <= N*N - 1
cut = x.astype(float)
res2 = milp(
    c=np.zeros(NV),
    integrality=np.ones(NV, dtype=int),
    bounds=Bounds(lb, ub),
    constraints=[LinearConstraint(A, b, b), LinearConstraint(cut.reshape(1, -1), -np.inf, N * N - 1)],
)
print("Unique solution:", not res2.success)
assert not res2.success

digits = []
for cell in range(N * N):
    for d in range(1, N + 1):
        if x[vid(cell, d)] == 1:
            digits.append(str(d))
            break
ans = "".join(digits)
assert len(ans) == 64
print("Page 3 answer:", ans)
p4_str = decrypt_page(notebook, pages, 4, ans)
with open(os.path.join(PAGES_DIR, "page_04.json"), "w") as f:
    f.write(p4_str)
print("\n=== PAGE 4 ===")
print(p4_str[:4000])
