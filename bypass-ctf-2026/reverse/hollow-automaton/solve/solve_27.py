import json, sys, hashlib
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(27)

# --- Record 0: Mixed Radix ---
def to_mixed_radix(n, bases):
    digits = []
    for b in bases:
        digits.append(n % b)
        n //= b
    assert n == 0
    return digits

def from_mixed_radix(digits, bases):
    n = 0
    mult = 1
    for d, b in zip(digits, bases):
        n += d * mult
        mult *= b
    return n

def solve_rec0(data):
    j = data[0]["json"]
    bases = j["bases"]
    K = len(bases)
    probes = [(to_mixed_radix(n, bases), vec) for n, vec in j["probes"]]
    # Find perm[slot] = orig_digit_idx such that vec[slot] == digits[perm[slot]] for all probes
    perm = []
    for slot in range(K):
        cands = [orig for orig in range(K) if all(vec[slot] == dig[orig] for dig, vec in probes)]
        assert len(cands) == 1, (slot, cands)
        perm.append(cands[0])
    assert sorted(perm) == list(range(K))
    orig_target = [0] * K
    for slot, orig in enumerate(perm):
        orig_target[orig] = j["target"][slot]
    ans = str(from_mixed_radix(orig_target, bases))
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Single-Pass Itinerary ---
def solve_rec1(data):
    j = data[0]["json"]
    costs = j["costs"]
    N = len(costs) # 15, start=0, end=14, mid=1..13 (M=13)
    M = N - 2
    req = [0] * N # bitmask of intermediate nodes (bits 0..M-1 for nodes 1..M) that must precede v
    for a, b in j["precedence"]:
        if a == 0 or b == N - 1:
            continue
        assert 1 <= a <= M and 1 <= b <= M
        req[b] |= (1 << (a - 1))

    # Forward Held-Karp DP storing (cost, path_tuple)
    # Wait: if path1 < path2 for same (mask, u), appending the same suffix preserves path1 + suf < path2 + suf!
    # Because both paths have the EXACT SAME length popcount(mask)+1!
    dp = [{} for _ in range(1 << M)] # dp[mask][u] = (cost, path_tuple) for u in 1..M
    for u in range(1, M + 1):
        if costs[0][u] is not None and req[u] == 0:
            dp[1 << (u - 1)][u] = (costs[0][u], (0, u))

    full = (1 << M) - 1
    for mask in range(1, full):
        cur_dict = dp[mask]
        if not cur_dict:
            continue
        for u, (c, path) in cur_dict.items():
            row = costs[u]
            for v in range(1, M + 1):
                bit = 1 << (v - 1)
                if not (mask & bit) and row[v] is not None and (mask & req[v]) == req[v]:
                    nmask = mask | bit
                    nc = c + row[v]
                    npath = path + (v,)
                    prev = dp[nmask].get(v)
                    if prev is None or (nc, npath) < prev:
                        dp[nmask][v] = (nc, npath)

    best = None
    for u, (c, path) in dp[full].items():
        if costs[u][N - 1] is not None:
            cand = (c + costs[u][N - 1], path + (N - 1,))
            if best is None or cand < best:
                best = cand
    assert best is not None
    cost, path = best
    ans = f"{cost}|" + ",".join(map(str, path))
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(27, [a0, a1])
