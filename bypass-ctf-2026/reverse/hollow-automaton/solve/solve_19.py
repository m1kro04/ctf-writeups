import json, sys, zlib, itertools
from collections import defaultdict
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(19)

# --- Record 0: Fractional Press ---
def solve_rec0(data):
    j = data[0]["json"]
    alpha = j["alphabet"]
    weights = j["weights"]
    W = sum(weights)
    cum = [0]
    for w in weights:
        cum.append(cum[-1] + w)
    num = int(j["tag_hex"], 16)
    den = 1 << j["denominator_power"]
    out = []
    for _ in range(j["length"]):
        scaled = num * W
        q = scaled // den
        # find s with cum[s] <= q < cum[s+1]
        lo, hi = 0, len(alpha) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            if cum[mid + 1] <= q:
                lo = mid + 1
            elif cum[mid] > q:
                hi = mid - 1
            else:
                s = mid
                break
        out.append(alpha[s])
        num = scaled - cum[s] * den
        den = den * weights[s]
    ans = "".join(out)
    print("Rec0 ans:", ans)
    assert (zlib.crc32(ans.encode("ascii")) & 0xffffffff) == j["crc32"]
    return ans

# --- Record 1: Twofold Inventory ---
def solve_rec1(data):
    j = data[0]["json"]
    by_cls = defaultdict(list)
    for it in j["items"]:
        by_cls[it["class"]].append(it)
    cc = j["class_counts"]
    tm = j["total_mass"]
    tf = j["total_flux"]
    n_cls = len(cc)

    def gen_cls_combos(c):
        res = []
        for comb in itertools.combinations(by_cls[c], cc[c]):
            m = sum(x["mass"] for x in comb)
            f = sum(x["flux"] for x in comb)
            ids = tuple(x["id"] for x in comb)
            res.append((m, f, ids))
        return res

    per_cls = [gen_cls_combos(c) for c in range(n_cls)]
    print("Rec1 combos per class:", [len(x) for x in per_cls])

    # Meet in the middle: classes 0,1 vs 2,3,4
    left = {}
    for m0, f0, ids0 in per_cls[0]:
        for m1, f1, ids1 in per_cls[1]:
            key = (m0 + m1, f0 + f1)
            left.setdefault(key, []).append(ids0 + ids1)

    sols = []
    for m2, f2, ids2 in per_cls[2]:
        for m3, f3, ids3 in per_cls[3]:
            for m4, f4, ids4 in per_cls[4]:
                rem = (tm - (m2 + m3 + m4), tf - (f2 + f3 + f4))
                if rem in left:
                    for lids in left[rem]:
                        sols.append(sorted(lids + ids2 + ids3 + ids4))

    print("Rec1 solutions found:", len(sols))
    assert len(sols) == 1
    ans = ",".join(sols[0])
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(19, [a0, a1])
