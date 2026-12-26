import json, sys, hashlib, random
from collections import Counter
import numpy as np
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(32)

# --- Record 0: Feedback Alphabet ---
def solve_rec0(data):
    j = data[0]["json"]
    p = 251
    probes = j["probes"]
    found = None
    for per in range(5, 11):
        # Estimate a by majority vote of pairs with same i%per (i >= 1)
        a_cnt = Counter()
        for r_mod in range(per):
            pts = []
            for ms, cs in probes:
                for i in range(1, len(ms)):
                    if i % per == r_mod:
                        pts.append((cs[i - 1], (cs[i] - ms[i]) % p))
            for idx in range(min(len(pts), 40)):
                x1, y1 = pts[idx]
                for jdx in range(idx + 1, min(len(pts), 40)):
                    x2, y2 = pts[jdx]
                    dx = (x1 - x2) % p
                    if dx != 0:
                        a_cnt[((y1 - y2) * pow(dx, -1, p)) % p] += 1
        a = a_cnt.most_common(1)[0][0]
        # Estimate k[0..per-1]
        ks = []
        for r_mod in range(per):
            k_cnt = Counter()
            for ms, cs in probes:
                for i in range(1, len(ms)):
                    if i % per == r_mod:
                        k_cnt[(cs[i] - ms[i] - a * cs[i - 1]) % p] += 1
            ks.append(k_cnt.most_common(1)[0][0])
        # Estimate IV from i==0: c[0] - m[0] - k[0] = a * IV
        iv_cnt = Counter()
        inv_a = pow(a, -1, p)
        for ms, cs in probes:
            iv_cnt[((cs[0] - ms[0] - ks[0]) * inv_a) % p] += 1
        iv = iv_cnt.most_common(1)[0][0]
        # Count total cell mismatches (note: if one calibration cell in c is wrong, it could affect 2 eqs or only 1 if m/c? Check both!)
        # Actually simulate forward from m with IV and count mismatches against c, AND check single-cell diff!
        mism_eq = 0
        for ms, cs in probes:
            prev = iv
            for i in range(len(ms)):
                pred = (ms[i] + ks[i % per] + a * prev) % p
                if pred != cs[i]:
                    mism_eq += 1
                prev = cs[i]
        print(f"Rec0 per={per}: a={a} iv={iv} mism_eq={mism_eq}")
        if mism_eq <= 2:
            found = (per, a, iv, ks)
            break

    assert found is not None
    per, a, iv, ks = found
    tgt = j["target"]
    out = []
    prev = iv
    for i, c in enumerate(tgt):
        m = (c - ks[i % per] - a * prev) % p
        out.append(chr(m))
        prev = c
    ans = "".join(out)
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Ghost Instrument: Coupled Sensors ---
def solve_rec1(data):
    by_name = {f["name"]: f["json"] for f in data}
    cal = by_name["calibration.json"]
    inst_a = by_name["instrument-a.json"]
    inst_b = by_name["instrument-b.json"]

    # 1. Permutation of B: perm[b_idx] = canonical_idx
    fpairs = cal["feature_pairs"]
    D = len(fpairs[0]["canonical"])
    perm = []
    for b_idx in range(D):
        cnt = Counter()
        for pair in fpairs:
            val = pair["sensor_b"][b_idx]
            for c_idx, cv in enumerate(pair["canonical"]):
                if cv == val:
                    cnt[c_idx] += 1
        c_idx, c = cnt.most_common(1)[0]
        assert c >= len(fpairs) - cal["feature_pair_faults"]
        perm.append(c_idx)
    assert sorted(perm) == list(range(D))
    print("Rec1 perm:", perm)

    # 2. Gain and bias
    q = cal["quantum"]
    b_lo, b_hi = cal["bias_bounds"]
    gcal = cal["gain_calibration"]
    gf = cal["gain_faults"]
    gb_cands = []
    for g in cal["gain_options"]:
        for b in range(b_lo, b_hi + 1):
            mism = 0
            for rec in gcal:
                pred = ((g * rec["level"] + b) // q) * q
                if pred != rec["reading"]:
                    mism += 1
                    if mism > gf:
                        break
            if mism == gf:
                gb_cands.append((g, b))
    assert len(gb_cands) == 1, gb_cands
    gain, bias = gb_cands[0]
    print(f"Rec1 gain={gain}, bias={bias}")

    # 3. Find all coherent linear models in instrument A (coeffs in [-27, 27])
    rows_a = inst_a["rows"]
    NA = len(rows_a)
    bad_a = inst_a["bad_count"]
    XA = np.array([[1] + r["features"] for r in rows_a], dtype=np.float64)
    YA = np.array([r["reading"] for r in rows_a], dtype=np.float64)

    # Convert B features to canonical order
    rows_b = inst_b["rows"]
    NB = len(rows_b)
    bad_b = inst_b["bad_count"]
    XB_list = []
    for r in rows_b:
        canon = [0] * D
        for b_idx, c_idx in enumerate(perm):
            canon[c_idx] = r["features"][b_idx]
        XB_list.append([1] + canon)
    XB = np.array(XB_list, dtype=np.int64)
    YB = np.array([r["reading"] for r in rows_b], dtype=np.int64)
    XA_int = np.array([[1] + r["features"] for r in rows_a], dtype=np.int64)
    YA_int = np.array([r["reading"] for r in rows_a], dtype=np.int64)

    rng = random.Random(42)
    found_models = set()
    # First peel any large coherent cluster, and also run RANSAC
    active = list(range(NA))
    while len(active) >= D + 1:
        hit = None
        for _ in range(15000):
            idxs = rng.sample(active, D + 1)
            try:
                w = np.linalg.solve(XA[idxs], YA[idxs])
            except np.linalg.LinAlgError:
                continue
            wi = np.rint(w).astype(np.int64)
            if np.all(np.abs(wi) <= 27):
                pred = XA_int @ wi
                inliers = np.where(pred == YA_int)[0]
                if len(inliers) >= 15:
                    hit = (tuple(wi.tolist()), set(inliers.tolist()))
                    break
        if hit is None:
            break
        w_tup, inliers = hit
        print(f"Rec1 found A model {w_tup} with {len(inliers)}/{NA} inliers")
        found_models.add(w_tup)
        active = [i for i in active if i not in inliers]

    # Check which model matches BOTH A's bad_count and B's bad_count!
    genuine = []
    for w_tup in found_models:
        wi = np.array(w_tup, dtype=np.int64)
        pred_a = XA_int @ wi
        rej_a = [rows_a[i]["id"] for i in range(NA) if pred_a[i] != YA_int[i]]
        pred_b_raw = XB @ wi
        pred_b = ((gain * pred_b_raw + bias) // q) * q
        rej_b = [rows_b[i]["id"] for i in range(NB) if pred_b[i] != YB[i]]
        print(f"  Model {w_tup}: rej_a={len(rej_a)} (want {bad_a}), rej_b={len(rej_b)} (want {bad_b})")
        if len(rej_a) == bad_a and len(rej_b) == bad_b:
            genuine.append((w_tup, sorted(rej_a + rej_b)))

    assert len(genuine) == 1, f"Expected 1 genuine model, got {len(genuine)}"
    w_tup, rej_all = genuine[0]
    ans = (
        ",".join(map(str, w_tup)) + "|" +
        ",".join(map(str, perm)) + "|" +
        f"{gain},{bias}|" +
        ",".join(rej_all)
    )
    print("Rec1 ans head:", ans[:120], "...")
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(32, [a0, a1])
