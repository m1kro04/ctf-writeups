import hashlib
import json
import os
import numpy as np
from scipy.optimize import linprog
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_20.json")) as f:
    p20 = json.load(f)

data = p20["evidence"][0]["json"]
cons = data["constraints"]
ans_sha = data["answer_sha256"]

stations = sorted({x for a, b, _ in cons for x in (a, b)})
st_idx = {s: i for i, s in enumerate(stations)}
N = len(stations)
M = len(cons)
print(f"Stations: {N}, Constraints: {M}")

# Variables: p[0..N-1], u[0..M-1] with p[0] == 0
# For constraint k=(a, b, d): -u_k <= p[b] - p[a] - d <= u_k
A_ub = np.zeros((2 * M, N + M))
b_ub = np.zeros(2 * M)
for k, (a, b, d) in enumerate(cons):
    ia, ib = st_idx[a], st_idx[b]
    # p[b] - p[a] - u_k <= d
    A_ub[k, ib] = 1.0
    A_ub[k, ia] = -1.0
    A_ub[k, N + k] = -1.0
    b_ub[k] = float(d)
    # -p[b] + p[a] - u_k <= -d
    A_ub[M + k, ib] = -1.0
    A_ub[M + k, ia] = 1.0
    A_ub[M + k, N + k] = -1.0
    b_ub[M + k] = float(-d)

c_lp = np.concatenate([np.zeros(N), np.ones(M)])
bounds = [(0, 0)] + [(None, None)] * (N - 1) + [(0, None)] * M
res = linprog(c_lp, A_ub=A_ub, b_ub=b_ub, bounds=bounds, method="highs")
assert res.success
p = np.rint(res.x[:N]).astype(int)
print("Max rounding diff:", np.max(np.abs(res.x[:N] - p)))

bad = [(a, b, d, int(p[st_idx[b]] - p[st_idx[a]])) for a, b, d in cons if p[st_idx[b]] - p[st_idx[a]] != d]
print("False constraints:", len(bad), bad)
assert len(bad) == 6
assert len(set(p)) == N

order_asc = [stations[i] for i in np.argsort(p)]
order_desc = list(reversed(order_asc))

ans = None
for label, ord_list in [("p[b]-p[a]=d (asc)", order_asc), ("p[a]-p[b]=d (desc)", order_desc)]:
    cand = ",".join(ord_list)
    if hashlib.sha256(cand.encode()).hexdigest() == ans_sha:
        print(f"MATCHED SHA256 with {label}: {cand}")
        ans = cand
        break

assert ans is not None
flag = decrypt_page(notebook, pages, 21, ans)
print("\n=== PAGE 21 (FINAL FLAG) ===")
print(flag)
