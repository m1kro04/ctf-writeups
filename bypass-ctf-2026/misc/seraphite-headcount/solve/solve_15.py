import json
import os
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_15.json")) as f:
    p15 = json.load(f)

data = p15["evidence"][0]["json"]
edges = data["edges"]
costs = data["costs"]
N = len(costs)
K = 4
NV = N * K

def vid(v, c):
    return v * K + c

c_obj = np.array([costs[v][c] for v in range(N) for c in range(K)], dtype=float)

# Equality: each vertex gets exactly 1 color
A_eq = np.zeros((N, NV))
b_eq = np.ones(N)
for v in range(N):
    for c in range(K):
        A_eq[v, vid(v, c)] = 1.0

# Inequality: for each edge (u, v) and color c, x[u,c] + x[v,c] <= 1
A_ub = np.zeros((len(edges) * K, NV))
b_ub = np.ones(len(edges) * K)
row = 0
for u, v in edges:
    for c in range(K):
        A_ub[row, vid(u, c)] = 1.0
        A_ub[row, vid(v, c)] = 1.0
        row += 1

cons = [
    LinearConstraint(A_eq, b_eq, b_eq),
    LinearConstraint(A_ub, -np.inf, b_ub),
]

res = milp(c=c_obj, integrality=np.ones(NV, dtype=int), bounds=Bounds(0, 1), constraints=cons)
assert res.success
opt_cost = int(round(res.fun))
x = np.rint(res.x).astype(int)
vec = [next(c for c in range(K) if x[vid(v, c)] == 1) for v in range(N)]
print(f"opt_cost={opt_cost}, initial vec={vec}")

# Check if another optimal coloring exists; if so, lexicographically minimize v=0..N-1
cons_opt = cons + [LinearConstraint(c_obj.reshape(1, -1), opt_cost, opt_cost)]
cut = x.astype(float).reshape(1, -1)
res2 = milp(c=np.zeros(NV), integrality=np.ones(NV, dtype=int), bounds=Bounds(0, 1), constraints=cons_opt + [LinearConstraint(cut, -np.inf, N - 1)])
print("Unique optimal coloring:", not res2.success)
if res2.success:
    lb = np.zeros(NV)
    ub = np.ones(NV)
    best_vec = []
    for v in range(N):
        for c in range(K):
            lb[vid(v, c)] = 1.0
            r_try = milp(c=np.zeros(NV), integrality=np.ones(NV, dtype=int), bounds=Bounds(lb, ub), constraints=cons_opt)
            if r_try.success:
                best_vec.append(c)
                break
            lb[vid(v, c)] = 0.0
            ub[vid(v, c)] = 0.0
    vec = best_vec

# Verify
for u, v in edges:
    assert vec[u] != vec[v]
assert sum(costs[v][vec[v]] for v in range(N)) == opt_cost

ans = f"{opt_cost}|" + "".join(str(c) for c in vec)
print("Page 15 answer:", ans)
p16_str = decrypt_page(notebook, pages, 16, ans)
with open(os.path.join(PAGES_DIR, "page_16.json"), "w") as f:
    f.write(p16_str)
print("\n=== PAGE 16 ===")
print(p16_str[:4000])
