import json
import os
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_19.json")) as f:
    p19 = json.load(f)

data = p19["evidence"][0]["json"]
N = data["nodes"]
edges = data["edges"]
demand = data["demand"]

# Exact integer min-cost flow via successive shortest path (SPFA/Bellman-Ford)
# Graph edges: [to, cap, cost, rev_idx, orig_edge_idx]
adj = [[] for _ in range(N)]
orig_refs = []

for idx, (pid, u, v, cap, cost) in enumerate(edges):
    fwd = [v, cap, cost, len(adj[v]), idx]
    bwd = [u, 0, -cost, len(adj[u]), -1]
    adj[u].append(fwd)
    adj[v].append(bwd)
    orig_refs.append((pid, u, cap, cost, fwd))

S, T = 0, N - 1
INF = 10**30
flow = 0
total_cost = 0

while flow < demand:
    dist = [INF] * N
    parent = [None] * N
    dist[S] = 0
    in_q = [False] * N
    q = [S]
    in_q[S] = True
    head = 0
    while head < len(q):
        u = q[head]
        head += 1
        in_q[u] = False
        du = dist[u]
        for ei, e in enumerate(adj[u]):
            v, cap, cost, _, _ = e
            if cap > 0 and du + cost < dist[v]:
                dist[v] = du + cost
                parent[v] = (u, ei)
                if not in_q[v]:
                    q.append(v)
                    in_q[v] = True
    assert dist[T] < INF, "Insufficient flow capacity!"
    # Augment
    add = demand - flow
    v = T
    while v != S:
        u, ei = parent[v]
        add = min(add, adj[u][ei][1])
        v = u
    v = T
    while v != S:
        u, ei = parent[v]
        e = adj[u][ei]
        e[1] -= add
        adj[v][e[3]][1] += add
        v = u
    flow += add
    total_cost += add * dist[T]

# Verify flow conservation and compute positive flows
bal = [0] * N
pos_flows = []
chk_cost = 0
for pid, u, orig_cap, cost, fwd in orig_refs:
    used = orig_cap - fwd[1]
    assert 0 <= used <= orig_cap
    if used > 0:
        v = fwd[0]
        bal[u] -= used
        bal[v] += used
        chk_cost += used * cost
        pos_flows.append((pid, used))

assert bal[S] == -demand and bal[T] == demand
assert all(bal[i] == 0 for i in range(1, N - 1))
assert chk_cost == total_cost
pos_flows.sort()

ans = f"{total_cost}|" + ",".join(f"{pid}:{amt}" for pid, amt in pos_flows)
print("Page 19 answer:", ans)
p20_str = decrypt_page(notebook, pages, 20, ans)
with open(os.path.join(PAGES_DIR, "page_20.json"), "w") as f:
    f.write(p20_str)
print("\n=== PAGE 20 ===")
print(p20_str[:4000])
