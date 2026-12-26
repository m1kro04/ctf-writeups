import json, sys, hashlib, random, math
from collections import Counter, defaultdict
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(8)

# --- Record 0: Hidden Dendrite ---
def solve_rec0(data):
    j = data[0]["json"]
    leaves = j["leaves"]
    pair_cnt = defaultdict(Counter)
    for u, v, h in j["replicates"]:
        a, b = (u, v) if u < v else (v, u)
        pair_cnt[(a, b)][h] += 1

    dist = {}
    for pair, c in pair_cnt.items():
        val, cnt = c.most_common(1)[0]
        assert cnt == 5, (pair, c)
        dist[pair] = val

    # Verify ultrametric and reconstruct binary tree by merging pairs in increasing height order
    parent = {l: l for l in leaves}
    cluster = {l: {l} for l in leaves}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    by_h = defaultdict(list)
    for (u, v), h in dist.items():
        by_h[h].append((u, v))

    merges = []
    for h in sorted(by_h.keys()):
        roots = set()
        for u, v in by_h[h]:
            roots.add(find(u))
            roots.add(find(v))
        assert len(roots) == 2, f"Expected binary merge at height {h}, got {roots}"
        r1, r2 = sorted(roots)
        # Verify all cross pairs between cluster[r1] and cluster[r2] have dist == h
        for a in cluster[r1]:
            for b in cluster[r2]:
                p = (a, b) if a < b else (b, a)
                assert dist[p] == h
        parent[r2] = r1
        cluster[r1] = cluster[r1] | cluster[r2]
        merges.append((h, sorted(cluster[r1])))

    assert len(merges) == len(leaves) - 1
    ans = ";".join(f"{h}:{','.join(ls)}" for h, ls in merges)
    print("Rec0 merges:", len(merges), "head:", ans[:100])
    return ans

# --- Record 1: Residue Chronicle ---
def solve_rec1(data):
    by_name = {f["name"]: f["json"] for f in data}
    cal = by_name["channel-calibration.json"]
    cap = by_name["captures.json"]
    fpc = cal["faults_per_channel"]

    ch_params = {}
    for ch in cal["channels"]:
        cid = ch["channel"]
        p = ch["modulus"]
        tvs = ch["test_vectors"]
        cnt = Counter()
        for i in range(len(tvs)):
            x1, y1 = tvs[i]
            for j in range(i + 1, len(tvs)):
                x2, y2 = tvs[j]
                dx = (x1 - x2) % p
                if dx == 0:
                    continue
                gain = ((y1 - y2) * pow(dx, -1, p)) % p
                bias = (y1 - gain * x1) % p
                cnt[(gain, bias)] += 1
        (gain, bias), _ = cnt.most_common(1)[0]
        mism = sum(1 for x, y in tvs if (gain * x + bias) % p != y)
        assert mism == fpc and gain != 0, (cid, mism, gain, bias)
        ch_params[cid] = (p, gain, bias)

    residues = []
    for rec in cap["records"]:
        cid = rec["channel"]
        p, gain, bias = ch_params[cid]
        r = ((rec["captured"] - bias) * pow(gain, -1, p)) % p
        residues.append((cid, p, r))

    limit = 1 << cap["bit_limit"]
    target_sha = cap["sha256"]
    faults = cap["faults"]

    # Determine how many primes needed to exceed 2^150
    ps_sorted = sorted(r[1] for r in residues)
    prod = 1
    k = 0
    while prod <= limit:
        prod *= ps_sorted[k]
        k += 1
    print(f"Rec1 need k={k} primes out of {len(residues)} (faults={faults})")

    rng = random.Random(42)
    found = None
    for trial in range(50000):
        sub = rng.sample(residues, k)
        # CRT
        x = 0
        M = 1
        for _, p, r in sub:
            t = ((r - x) * pow(M, -1, p)) % p
            x += M * t
            M *= p
        if x >= limit:
            continue
        bad = [cid for cid, p, r in residues if x % p != r]
        if len(bad) == faults:
            h = hashlib.sha256(x.to_bytes(19, "big")).hexdigest()
            if h == target_sha:
                found = (x, sorted(bad), trial)
                break
    assert found is not None
    x, bad, trial = found
    print(f"Rec1 found at trial {trial}: x={x}, bad={bad}")
    ans = f"{x}|{','.join(bad)}"
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(8, [a0, a1])
