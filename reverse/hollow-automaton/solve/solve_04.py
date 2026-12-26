import json, sys, hashlib, random
from collections import Counter, defaultdict
import numpy as np
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(4)

# --- Record 0 ---
def solve_rec0(data):
    by_name = {f["name"]: f["json"] for f in data}
    amb = by_name["amber.json"]["fragments"]
    obs = by_name["obsidian.json"]["fragments"]
    hdr = by_name["headers.json"]

    offs = defaultdict(Counter)
    for rec in hdr["clock_calibration"]:
        offs[rec["medium"]][rec["raw"] - rec["trusted"]] += 1
    off_amb, cnt_a = offs["amber"].most_common(1)[0]
    off_obs, cnt_o = offs["obsidian"].most_common(1)[0]
    assert cnt_a == 12 and cnt_o == 12
    print(f"Rec0 offsets: amber={off_amb}, obsidian={off_obs}")

    amb_by_t = defaultdict(list)
    for x in amb:
        amb_by_t[x["raw_time"] - off_amb].append(x["fragment"])
    obs_by_t = defaultdict(list)
    for x in obs:
        obs_by_t[x["raw_time"] - off_obs].append(x["fragment"])

    valid_by_digest = {}
    for h in hdr["headers"]:
        t = h["time"]
        a_cands = []
        o_cands = []
        for dt in range(-2, 3):
            a_cands.extend(amb_by_t[t + dt])
            o_cands.extend(obs_by_t[t + dt])
        prefix = f"{h['id']}|{h['sequence']}|{h['time']}|"
        suffix = f"|{h['parent']}"
        target = h["digest"]
        matched = None
        for af in a_cands:
            for of in o_cands:
                pl = af + of
                dig = hashlib.sha256((prefix + pl + suffix).encode("utf-8")).hexdigest()
                if dig == target:
                    matched = pl
                    break
            if matched is not None:
                break
        if matched is not None:
            valid_by_digest[target] = (h, matched)

    print(f"Rec0 valid headers: {len(valid_by_digest)}/{len(hdr['headers'])}")
    chain = []
    cur = hdr["terminal"]
    while cur != hdr["genesis"]:
        h, pl = valid_by_digest[cur]
        chain.append((h, pl))
        cur = h["parent"]
    chain.reverse()
    assert len(chain) == hdr["records"]
    for i, (h, pl) in enumerate(chain):
        assert h["sequence"] == i
    ids = ",".join(h["id"] for h, _ in chain)
    cat_hash = hashlib.sha256("".join(pl for _, pl in chain).encode("utf-8")).hexdigest()
    ans = f"{ids}|{cat_hash}"
    print("Rec0 ans:", ans[:100], "...")
    return ans

# --- Record 1 ---
def solve_rec1(data):
    j = data[0]["json"]
    nodes = j["nodes"]
    N = len(nodes)
    cal = j["label_calibration"]
    perm = []
    for slot in range(N):
        cnt = Counter()
        for inp, out in cal:
            val = out[slot]
            for idx, v in enumerate(inp):
                if v == val:
                    cnt[idx] += 1
        idx, c = cnt.most_common(1)[0]
        assert c >= len(cal) - 2, (slot, cnt)
        perm.append(idx)
    assert sorted(perm) == list(range(N))
    print("Rec1 perm:", perm)

    tests = j["probe_tests"]
    M = len(tests)
    max_corr = j["max_corrupt_per_channel"]
    X = np.array([t["probe"] for t in tests], dtype=np.float64)
    Y = np.array([t["measured"] for t in tests], dtype=np.float64)

    adj = np.zeros((N, N), dtype=int)
    rng = random.Random(42)
    for slot in range(N):
        u = perm[slot]
        y = Y[:, slot]
        cols = [v for v in range(N) if v != u]
        X_sub = X[:, cols]
        found = None
        for _ in range(5000):
            idxs = rng.sample(range(M), N - 1)
            A = X_sub[idxs]
            b = y[idxs]
            try:
                w = np.linalg.solve(A, b)
            except np.linalg.LinAlgError:
                continue
            wr = np.rint(w).astype(int)
            if np.all((wr == 0) | (wr == 1)):
                pred = X_sub @ wr
                mism = int(np.sum(np.abs(pred - y) > 1e-6))
                if mism <= max_corr:
                    found = wr
                    break
        assert found is not None, f"Failed for u={u}"
        for idx, v in enumerate(cols):
            adj[u, v] = found[idx]

    assert np.array_equal(adj, adj.T), "Adjacency matrix not symmetric!"
    edges = []
    for u in range(N):
        for v in range(u + 1, N):
            if adj[u, v]:
                edges.append(f"{nodes[u]}>{nodes[v]}")
    edges.sort()
    ans = ",".join(edges) + "|" + ",".join(map(str, perm))
    print(f"Rec1 edges={len(edges)}, ans head={ans[:100]}...")
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(4, [a0, a1])
