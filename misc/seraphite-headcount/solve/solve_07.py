import heapq
import json
import os
from collections import defaultdict
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_07.json")) as f:
    p7 = json.load(f)

ev = {e["name"]: e["json"] for e in p7["evidence"]}
ge = ev["gate-experiments.json"]
net = ev["network.json"]

# 1. Infer gate schedules
p_lo, p_hi = ge["period_range"]
gate_sched = {}
for g in ge["gates"]:
    tag = g["gate"]
    obs = g["observations"]
    faults = g["faults"]
    matches = []
    for p in range(p_lo, p_hi + 1):
        for a in range(p):
            for s in range(1, p):
                bad = 0
                for t, val in obs:
                    pred = 1 if ((t - a) % p) < s else 0
                    if pred != val:
                        bad += 1
                        if bad > faults:
                            break
                if bad == faults:
                    matches.append((p, a, s))
    assert len(matches) == 1, f"Gate {tag}: matches={matches}"
    gate_sched[tag] = matches[0]
    print(f"  {tag}: p={matches[0][0]}, a={matches[0][1]}, s={matches[0][2]}")

def next_legal_dep(t, tag):
    p, a, s = gate_sched[tag]
    rem = (t - a) % p
    if rem < s:
        return t
    return t + (p - rem)

# 2. Check graph structure
nodes = net["nodes"]
edges = net["edges"]
start_node = nodes[0]
end_node = nodes[-1]
cp0, cp1 = net["checkpoints"]
max_e = net["energy"]
max_r = net["risk"]
deadline = net["deadline"]
permit_color = net["permit_color"]
permit_discount = net["permit_discount"]
change_fee = net["change_fee"]

adj = defaultdict(list)
for e in edges:
    eid, u, v, toll, dur, en, rk, col, gate = e
    adj[u].append((eid, v, toll, dur, en, rk, col, gate))

# Check if DAG
deg = {n: 0 for n in nodes}
for e in edges:
    deg[e[2]] += 1
q = [n for n in nodes if deg[n] == 0]
topo = []
while q:
    u = q.pop()
    topo.append(u)
    for eid, v, *_ in adj[u]:
        deg[v] -= 1
        if deg[v] == 0:
            q.append(v)
print(f"Nodes={len(nodes)}, Edges={len(edges)}, is_DAG={len(topo) == len(nodes)}, start={start_node}, end={end_node}, cps=({cp0}, {cp1})")

# Precompute min possible remaining (cost, dur, energy, risk) to end_node for A* / pruning!
# Simple reverse Dijkstra on each individual metric (lower bounds)
rev_adj = defaultdict(list)
for e in edges:
    eid, u, v, toll, dur, en, rk, col, gate = e
    rev_adj[v].append((u, dur, en, rk))

def rev_dijkstra(idx):
    dist = {end_node: 0}
    pq = [(0, end_node)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue
        for prev, dur, en, rk in rev_adj[u]:
            w = (dur, en, rk)[idx]
            nd = d + w
            if nd < dist.get(prev, 10**9):
                dist[prev] = nd
                heapq.heappush(pq, (nd, prev))
    return dist

min_rem_t = rev_dijkstra(0)
min_rem_e = rev_dijkstra(1)
min_rem_r = rev_dijkstra(2)

# Dijkstra over state:
# Priority key: (cost, t, path_tuple, v_edge)
# Discrete state for Pareto pruning: (node, cp_mask, col_mask, last_col, v_used)
# Keep list of non-dominated (t, e, r) tuples? Wait: remember tie-break safety!
# If a previously popped entry at the SAME discrete state had (cost0, t0, e0, r0, path0):
#   - if cost0 < cost and t0 <= t and e0 <= e and r0 <= r: STRICTLY dominates!
#   - if cost0 == cost and t0 == t and e0 <= e and r0 <= r: since popped in (cost, t, path, v_edge) order, path0 <= path (and if equal, v_edge0 <= v_edge), so dominates!
#   - if cost0 == cost and t0 < t and e0 <= e and r0 <= r: wait, could arrival tie later? Only keep if we want 100% safety, or check if pruning (cost0 <= cost and t0 <= t and e0 <= e and r0 <= r) finds same answer. Let's be 100% exact: only dominate when (cost0 < cost and t0 <= t and e0 <= e and r0 <= r) OR (cost0 == cost and t0 == t and e0 <= e and r0 <= r)!

init_cp = (1 if start_node == cp0 else 0) | (2 if start_node == cp1 else 0)
# Priority queue elements: (cost, t, path_tuple, v_edge, node, cp_mask, col_mask, last_col, v_used, e, r)
pq = [(0, 0, (start_node,), "", start_node, init_cp, 0, -1, 0, 0, 0)]
pareto = defaultdict(list)  # key -> list of (cost, t, e, r)

best_sol = None
pops = 0

while pq:
    cost, t, path, v_edge, u, cp_mask, col_mask, last_col, v_used, en, rk = heapq.heappop(pq)
    if best_sol is not None:
        if cost > best_sol[0] or (cost == best_sol[0] and t > best_sol[1]):
            break
    pops += 1

    key = (u, cp_mask, col_mask, last_col, v_used)
    # Check dominance
    dom = False
    for c0, t0, e0, r0 in pareto[key]:
        if e0 <= en and r0 <= rk:
            if (c0 < cost and t0 <= t) or (c0 == cost and t0 == t):
                dom = True
                break
    if dom:
        continue
    pareto[key].append((cost, t, en, rk))

    if u == end_node and cp_mask == 3 and col_mask == 15 and v_used == 1:
        cand = (cost, t, path, v_edge)
        if best_sol is None or cand < best_sol:
            best_sol = cand
        continue

    for eid, v, toll, dur, de, dr, col, gate in adj[u]:
        ne = en + de
        nr = rk + dr
        if ne + min_rem_e.get(v, 10**9) > max_e:
            continue
        if nr + min_rem_r.get(v, 10**9) > max_r:
            continue
        dep = next_legal_dep(t, gate)
        nt = dep + dur
        if nt + min_rem_t.get(v, 10**9) > deadline:
            continue
        fee = change_fee if (last_col != -1 and col != last_col) else 0
        ncp = cp_mask | (1 if v == cp0 else 0) | (2 if v == cp1 else 0)
        ncol_mask = col_mask | (1 << col)
        npath = path + (v,)

        # Option 1: do not use voucher on this edge
        ncost = cost + toll + fee
        if best_sol is None or ncost <= best_sol[0]:
            heapq.heappush(pq, (ncost, nt, npath, v_edge, v, ncp, ncol_mask, col, v_used, ne, nr))

        # Option 2: use voucher on this edge (only if we ALREADY visited cp0 BEFORE this edge, haven't used voucher, and col == permit_color)
        if (cp_mask & 1) and v_used == 0 and col == permit_color:
            disc_toll = max(0, toll - permit_discount)
            ncost2 = cost + disc_toll + fee
            if best_sol is None or ncost2 <= best_sol[0]:
                heapq.heappush(pq, (ncost2, nt, npath, eid, v, ncp, ncol_mask, col, 1, ne, nr))

print(f"Done in {pops} pops! best_sol={best_sol}")
assert best_sol is not None
cost, arr, path, v_edge = best_sol

sched_str = ";".join(f"{tag}:{gate_sched[tag][0]},{gate_sched[tag][1]},{gate_sched[tag][2]}" for tag in sorted(gate_sched))
route_str = ">".join(path)
ans = f"{sched_str}|{route_str}|{v_edge}|{cost}|{arr}"
print("Page 7 answer:", ans)

p8_str = decrypt_page(notebook, pages, 8, ans)
with open(os.path.join(PAGES_DIR, "page_08.json"), "w") as f:
    f.write(p8_str)
print("\n=== PAGE 8 ===")
print(p8_str[:4000])
