import json, sys, hashlib
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(5)

# --- Record 0: Adjacent Powers ---
def solve_rec0(data):
    j = data[0]["json"]
    # row = [x, p^k(x), p^(k+1)(x)] => p(row[1]) = row[2], so preimage of row[2] is row[1]
    inv_p = {}
    fwd_p = {}
    for x, pk, pk1 in j["probes"]:
        fwd_p[pk] = pk1
        inv_p[pk1] = pk
    # Verify single cycle of length 43
    cur = 0
    seen = set()
    while cur not in seen:
        seen.add(cur)
        cur = fwd_p[cur]
    assert len(seen) == len(j["probes"])
    ans = ",".join(str(inv_p[y]) for y in j["target"])
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Reservoir Relay (Min-cost flow) ---
def solve_rec1(data):
    j = data[0]["json"]
    N = j["nodes"]
    demand = j["demand"]
    edges = j["edges"]
    print(f"Rec1 N={N} demand={demand} edges={len(edges)} sample={edges[:3]}")
    # Check parallel edges! Use MultiDiGraph or custom SPFA MCMF!
    # Custom SPFA MCMF handles parallel edges natively and cleanly with exact integer costs.
    # Edge format: [id, u, v, cap, cost]
    adj = [[] for _ in range(N)]
    edge_refs = []
    def add_edge(u, v, cap, cost, eid=None):
        fwd = [v, cap, cost, len(adj[v]), 0, eid] # [to, rem_cap, cost, rev_idx, flow, eid]
        rev = [u, 0, -cost, len(adj[u]), 0, None]
        adj[u].append(fwd)
        adj[v].append(rev)
        if eid is not None:
            edge_refs.append(fwd)

    for eid, u, v, cap, cost in edges:
        add_edge(u, v, cap, cost, eid)

    src, dst = 0, N - 1
    rem_demand = demand
    total_cost = 0
    INF = 10**30
    while rem_demand > 0:
        dist = [INF] * N
        parent = [None] * N
        in_q = [False] * N
        dist[src] = 0
        q = [src]
        in_q[src] = True
        head = 0
        while head < len(q):
            u = q[head]; head += 1
            in_q[u] = False
            du = dist[u]
            for ei, e in enumerate(adj[u]):
                if e[1] > 0:
                    nd = du + e[2]
                    v = e[0]
                    if nd < dist[v]:
                        dist[v] = nd
                        parent[v] = (u, ei)
                        if not in_q[v]:
                            in_q[v] = True
                            q.append(v)
        assert parent[dst] is not None, "Cannot route full demand!"
        # Find bottleneck
        push = rem_demand
        cur = dst
        while cur != src:
            u, ei = parent[cur]
            push = min(push, adj[u][ei][1])
            cur = u
        cur = dst
        while cur != src:
            u, ei = parent[cur]
            e = adj[u][ei]
            rev = adj[cur][e[3]]
            e[1] -= push
            e[4] += push
            rev[1] += push
            rev[4] -= push
            cur = u
        rem_demand -= push
        total_cost += push * dist[dst]

    pos_pipes = []
    for e in edge_refs:
        if e[4] > 0:
            pos_pipes.append((e[5], e[4]))
    pos_pipes.sort(key=lambda x: x[0])
    ans = f"{total_cost}|" + ",".join(f"{eid}:{amt}" for eid, amt in pos_pipes)
    print("Rec1 ans:", ans[:120], "...")
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(5, [a0, a1])
