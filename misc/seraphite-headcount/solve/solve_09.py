import json
import os
from collections import Counter
import numpy as np
from scipy.optimize import linprog
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_09.json")) as f:
    p9 = json.load(f)

data = p9["evidence"][0]["json"]
nodes = data["nodes"]
N = len(nodes)
lcal = data["label_calibration"]
probes = data["probe_tests"]
print(f"N={N}, label_cal={len(lcal)}, probes={len(probes)}")

# 1. Infer export_perm: export_perm[slot] = canonical_idx
perm_counts = Counter()
for can, exp in lcal:
    if len(set(can)) == N and set(can) == set(exp):
        perm_counts[tuple(can.index(v) for v in exp)] += 1
export_perm, cnt = perm_counts.most_common(1)[0]
print("Export perm count:", cnt, "/", len(lcal))
assert cnt == len(lcal) - 2

inv_perm = [0] * N
for slot, can in enumerate(export_perm):
    inv_perm[can] = slot

X = np.array([p["probe"] for p in probes], dtype=float)
Y = np.array([[p["measured"][inv_perm[c]] for c in range(N)] for p in probes], dtype=float)
M = len(probes)

# Solve L1 LP per vertex i: min sum u_k s.t. -u <= X a - y <= u, 0 <= a <= 1, a[i] == 0
adj = np.zeros((N, N), dtype=int)
errs_per_ch = []
c_lp = np.concatenate([np.zeros(N), np.ones(M)])
A_ub = np.vstack([
    np.hstack([X, -np.eye(M)]),
    np.hstack([-X, -np.eye(M)]),
])

for i in range(N):
    yi = Y[:, i]
    b_ub = np.concatenate([yi, -yi])
    bounds = [(0, 0) if j == i else (0, 1) for j in range(N)] + [(0, None)] * M
    res = linprog(c_lp, A_ub=A_ub, b_ub=b_ub, bounds=bounds, method="highs")
    assert res.success
    ai = res.x[:N]
    ai_r = np.rint(ai).astype(int)
    max_diff = np.max(np.abs(ai - ai_r))
    assert max_diff < 1e-6, f"Vertex {i}: non-integer LP sol max_diff={max_diff}"
    adj[i] = ai_r
    pred = X.astype(int) @ ai_r
    errs = int(np.sum(pred != Y[:, i].astype(int)))
    errs_per_ch.append(errs)

print("Symmetric:", np.array_equal(adj, adj.T))
print("Zero diag:", np.all(np.diag(adj) == 0))
print("Errors per channel:", errs_per_ch, "total:", sum(errs_per_ch))
assert np.array_equal(adj, adj.T)
assert np.all(np.diag(adj) == 0)

edges = []
for i in range(N):
    for j in range(i + 1, N):
        if adj[i, j] == 1:
            edges.append(f"{nodes[i]}>{nodes[j]}")
edges.sort()
print("Total edges:", len(edges))

ans = ",".join(edges) + "|" + ",".join(str(x) for x in export_perm)
print("Page 9 answer:", ans[:120] + "...")
p10_str = decrypt_page(notebook, pages, 10, ans)
with open(os.path.join(PAGES_DIR, "page_10.json"), "w") as f:
    f.write(p10_str)
print("\n=== PAGE 10 ===")
print(p10_str[:4000])
