import json
import os
from functools import lru_cache
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_14.json")) as f:
    p14 = json.load(f)

data = p14["evidence"][0]["json"]
costs = data["costs"]
prec = data["precedence"]
N = len(costs)  # 15: start=0, end=14

# prereq[v] = bitmask of nodes that must be visited BEFORE v
prereq = [0] * N
for a, b in prec:
    prereq[b] |= (1 << a)

FULL_MID = ((1 << N) - 1) ^ (1 << (N - 1))  # all nodes 0..13 visited
INF = 10**15

# Backward Held-Karp memoized DP: min cost from (mask, u) to finish at node N-1
@lru_cache(maxsize=None)
def dp(mask, u):
    if mask == FULL_MID:
        c = costs[u][N - 1]
        return c if c is not None else INF
    best = INF
    row = costs[u]
    for v in range(1, N - 1):
        bit = 1 << v
        if not (mask & bit) and row[v] is not None and (mask & prereq[v]) == prereq[v]:
            cand = row[v] + dp(mask | bit, v)
            if cand < best:
                best = cand
    return best

opt = dp(1, 0)
print("Optimal cost:", opt)
assert opt < INF

# Reconstruct lexicographically smallest numeric node sequence
seq = [0]
mask = 1
u = 0
while mask != FULL_MID:
    cur_opt = dp(mask, u)
    row = costs[u]
    chosen = None
    for v in range(1, N - 1):
        bit = 1 << v
        if not (mask & bit) and row[v] is not None and (mask & prereq[v]) == prereq[v]:
            if row[v] + dp(mask | bit, v) == cur_opt:
                chosen = v
                break
    assert chosen is not None
    seq.append(chosen)
    mask |= (1 << chosen)
    u = chosen
seq.append(N - 1)

# Verify path
assert len(seq) == N and set(seq) == set(range(N)) and seq[0] == 0 and seq[-1] == N - 1
pos = {v: i for i, v in enumerate(seq)}
for a, b in prec:
    assert pos[a] < pos[b]
tot = sum(costs[seq[i]][seq[i + 1]] for i in range(N - 1))
assert tot == opt

ans = f"{opt}|" + ",".join(str(x) for x in seq)
print("Page 14 answer:", ans)
p15_str = decrypt_page(notebook, pages, 15, ans)
with open(os.path.join(PAGES_DIR, "page_15.json"), "w") as f:
    f.write(p15_str)
print("\n=== PAGE 15 ===")
print(p15_str[:4000])
