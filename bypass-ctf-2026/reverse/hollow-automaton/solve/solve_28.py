import json, sys
from collections import Counter
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(28)

# --- Record 0: Weighted Syntax (CYK) ---
def solve_rec0(data):
    j = data[0]["json"]
    syms = j["symbols"]
    terms = j["terminals"]
    N = len(terms)
    leaf_costs = j["leaf_costs"]
    rules = j["rules"]
    root = j["root"]

    # dp[i][length][sym] = (cost, tree_str)
    dp = [[{} for _ in range(N + 1)] for _ in range(N)]
    for i, t in enumerate(terms):
        for s in syms:
            dp[i][1][s] = (leaf_costs[s][t], f"{s}({t})")

    for ln in range(2, N + 1):
        for i in range(N - ln + 1):
            cell = dp[i][ln]
            for split in range(1, ln):
                left_d = dp[i][split]
                right_d = dp[i + split][ln - split]
                for p, l, r, rc in rules:
                    if l in left_d and r in right_d:
                        lc, ls = left_d[l]
                        rc2, rs = right_d[r]
                        cand = (lc + rc2 + rc, f"{p}({ls},{rs})")
                        prev = cell.get(p)
                        if prev is None or cand < prev:
                            cell[p] = cand

    cost, tree = dp[0][N][root]
    ans = f"{cost}|{tree}"
    print("Rec0 ans:", ans)
    return ans

# --- Record 1: Phase Mesh ---
def solve_rec1(data):
    j = data[0]["json"]
    p = j["modulus"]
    anc_node, anc_val = j["anchor"]
    nodes = j["nodes"]
    N = len(nodes)
    nidx = {n: i for i, n in enumerate(nodes)}
    # diff[u][v] = phase[v] - phase[u] mod p
    diff = [[None] * N for _ in range(N)]
    for rec in j["readings"]:
        u, v, d = nidx[rec["a"]], nidx[rec["b"]], rec["delta"] % p
        diff[u][v] = d
        diff[v][u] = (-d) % p

    a0 = nidx[anc_node]
    phase = [None] * N
    phase[a0] = anc_val % p
    for u in range(N):
        if u == a0:
            continue
        cnt = Counter()
        cnt[(anc_val + diff[a0][u]) % p] += 1
        for w in range(N):
            if w != a0 and w != u:
                cnt[(anc_val + diff[a0][w] + diff[w][u]) % p] += 1
        val, votes = cnt.most_common(1)[0]
        phase[u] = val

    # Refine with majority vote against all neighbors just in case
    for _ in range(3):
        for u in range(N):
            if u == a0: continue
            cnt = Counter((phase[w] + diff[w][u]) % p for w in range(N) if w != u)
            phase[u] = cnt.most_common(1)[0][0]

    bad_ids = []
    for rec in j["readings"]:
        u, v, d = nidx[rec["a"]], nidx[rec["b"]], rec["delta"] % p
        if (phase[v] - phase[u]) % p != d:
            bad_ids.append(rec["id"])
    bad_ids.sort()
    print(f"Rec1 bad edges: {len(bad_ids)} (expected {j['faults']})")
    assert len(bad_ids) == j["faults"]
    ans = ",".join(map(str, phase)) + "|" + ",".join(bad_ids)
    print("Rec1 ans head:", ans[:100], "...")
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(28, [a0, a1])
