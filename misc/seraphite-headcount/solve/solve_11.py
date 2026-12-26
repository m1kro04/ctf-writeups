import json
import os
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_11.json")) as f:
    p11 = json.load(f)

data = p11["evidence"][0]["json"]
N = data["vertices"]
L = data["left_size"]
edges = data["edges"]
quotas = data["quotas"]

# Build adjacency weights for fast incremental cut cost!
# When assigning vertex v in 1..N-1 (v=0 fixed to 1):
# Only edges (u, v, w) with u < v determine incremental cut cost!
prev_edges = [[] for _ in range(N)]
for u, v, w in edges:
    if u > v:
        u, v = v, u
    prev_edges[v].append((u, w))

# Quotas: for each quota q, track needed count and remaining vertices >= idx
q_masks = []
q_needs = []
for q in quotas:
    m = 0
    for v in q["vertices"]:
        m |= (1 << v)
    need = q["left_count"]
    if m & 1:
        need -= 1  # vertex 0 is fixed on left
    q_masks.append(m)
    q_needs.append(need)

# Precompute suffix popcounts for each quota
NQ = len(quotas)
rem_q = [[0] * (N + 1) for _ in range(NQ)]
for qi in range(NQ):
    for v in range(N - 1, -1, -1):
        rem_q[qi][v] = rem_q[qi][v + 1] + ((q_masks[qi] >> v) & 1)

best_cost = 10**18
best_vecs = []

# Branch v = 1..N-1, choosing left (1) BEFORE right (0) -> ascending left vertex vector is visited in lexicographic order?
# Wait: compare [0, 1, ...] vs [0, 2, ...]: 1 < 2, so choosing 1 first visits lexicographically smaller vectors first!
# Still we'll collect all ties and sort explicitly to be 100% certain.
def dfs(v, mask, left_need, cur_cost, q_rem_needs):
    global best_cost, best_vecs
    if cur_cost > best_cost:
        return
    if v == N:
        if left_need == 0 and all(x == 0 for x in q_rem_needs):
            vec = tuple(i for i in range(N) if (mask >> i) & 1)
            if cur_cost < best_cost:
                best_cost = cur_cost
                best_vecs = [vec]
            elif cur_cost == best_cost:
                best_vecs.append(vec)
        return

    rem_verts = N - v
    if left_need < 0 or left_need > rem_verts:
        return
    for qi in range(NQ):
        qn = q_rem_needs[qi]
        if qn < 0 or qn > rem_q[qi][v]:
            return

    # Compute incremental cut cost for placing v on left (1) vs right (0)
    cost_if_1 = cur_cost
    cost_if_0 = cur_cost
    for u, w in prev_edges[v]:
        if (mask >> u) & 1:
            cost_if_0 += w
        else:
            cost_if_1 += w

    # Try left (1)
    if left_need > 0:
        nq1 = [q_rem_needs[qi] - ((q_masks[qi] >> v) & 1) for qi in range(NQ)]
        dfs(v + 1, mask | (1 << v), left_need - 1, cost_if_1, nq1)

    # Try right (0)
    if left_need <= rem_verts - 1:
        dfs(v + 1, mask, left_need, cost_if_0, q_rem_needs)

dfs(1, 1, L - 1, 0, q_needs)
best_vecs.sort()
print(f"best_cost={best_cost}, num_ties={len(best_vecs)}, best_vec={best_vecs[0]}")

# Independently verify cut cost & quotas
left_set = set(best_vecs[0])
assert 0 in left_set and len(left_set) == L
chk_cost = sum(w for u, v, w in edges if (u in left_set) != (v in left_set))
assert chk_cost == best_cost
for q in quotas:
    assert sum(1 for v in q["vertices"] if v in left_set) == q["left_count"]

ans = f"{best_cost}|" + ",".join(str(x) for x in best_vecs[0])
print("Page 11 answer:", ans)
p12_str = decrypt_page(notebook, pages, 12, ans)
with open(os.path.join(PAGES_DIR, "page_12.json"), "w") as f:
    f.write(p12_str)
print("\n=== PAGE 12 ===")
print(p12_str[:4000])
