import json, sys, random, zlib
from collections import Counter
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(47)

# --- Record 0: Matching Vault ---
def solve_rec0(data):
    by_name = {f["name"]: f["json"] for f in data}
    left = by_name["left-register.json"]["records"]
    right_j = by_name["right-register.json"]
    right = right_j["records"]
    cal = right_j["calibration"]
    cfaults = right_j["calibration_faults"]
    rfaults = right_j["record_faults_per_signature"]
    D = len(left[0]["signature"])

    # right[s] = sgn[s] * left[perm[s]] + off[s]
    params = []
    for s in range(D):
        cands = []
        for p in range(D):
            for sgn in (1, -1):
                cnt = Counter(r[s] - sgn * l[p] for l, r in cal)
                off, c = cnt.most_common(1)[0]
                if len(cal) - c <= cfaults:
                    cands.append((p, sgn, off))
        assert len(cands) == 1, (s, cands)
        params.append(cands[0])
    assert sorted(x[0] for x in params) == list(range(D))
    print("Rec0 params:", params)

    def xform(sig):
        return [sgn * sig[p] + off for p, sgn, off in params]

    matches = []
    used_r = set()
    for lrec in sorted(left, key=lambda r: r["id"]):
        xsig = xform(lrec["signature"])
        cands = []
        for rrec in right:
            mism = sum(1 for a, b in zip(xsig, rrec["signature"]) if a != b)
            if mism == rfaults:
                cands.append(rrec["id"])
        assert len(cands) == 1, (lrec["id"], cands)
        rid = cands[0]
        assert rid not in used_r
        used_r.add(rid)
        matches.append(f"{lrec['id']}:{rid}")
    ans = ",".join(matches)
    print("Rec0 ans head:", ans[:100], "...")
    return ans

# --- Record 1: Prism Matrix ---
def gauss_mod_p(A, b, p):
    n = len(A)
    M = [list(A[r]) + [b[r] % p] for r in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] % p != 0:
                piv = r
                break
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, p)
        M[col] = [(v * inv) % p for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                M[r] = [(M[r][c] - f * M[col][c]) % p for c in range(n + 1)]
    return [M[i][n] for i in range(n)]

def solve_rec1(data):
    by_name = {f["name"]: f["json"] for f in data}
    cal = by_name["calibration.json"]
    cap = by_name["capture.json"]
    p = cal["modulus"]
    cl = cal["channel_labels"]
    D = len(cl[0]["canonical"])

    # 1. Recover export permutation: exported[slot] == canonical[perm[slot]]
    perm = []
    for slot in range(D):
        cnt = Counter()
        for row in cl:
            val = row["exported"][slot]
            for ci, cv in enumerate(row["canonical"]):
                if cv == val:
                    cnt[ci] += 1
        ci, c = cnt.most_common(1)[0]
        assert c >= len(cl) - cal["label_faults"], (slot, cnt)
        perm.append(ci)
    assert sorted(perm) == list(range(D))
    print("Rec1 perm:", perm)

    def unexport(exp):
        out = [0] * D
        for slot, ci in enumerate(perm):
            out[ci] = exp[slot]
        return out

    # 2. RANSAC 6x6 affine map over F_p from samples (9 sample_faults out of 36)
    samples = [(s["id"], s["stimulus"], unexport(s["exported"])) for s in cal["samples"]]
    N = len(samples)
    sfaults = cal["sample_faults"]
    rng = random.Random(42)

    found = None
    for _ in range(5000):
        idxs = rng.sample(range(N), D + 1)
        M = [list(samples[i][1]) + [1] for i in idxs]
        # Solve all D output rows simultaneously
        A = []
        b_vec = []
        ok = True
        for coord in range(D):
            rhs = [samples[i][2][coord] for i in idxs]
            sol = gauss_mod_p(M, rhs, p)
            if sol is None:
                ok = False
                break
            A.append(sol[:D])
            b_vec.append(sol[D])
        if not ok:
            continue
        bad_ids = []
        for sid, x, y in samples:
            pred = [(sum(A[r][c] * x[c] for c in range(D)) + b_vec[r]) % p for r in range(D)]
            if pred != y:
                bad_ids.append(sid)
        if len(bad_ids) == sfaults:
            found = (A, b_vec, sorted(bad_ids))
            break
    assert found is not None
    A, b_vec, bad_ids = found
    print("Rec1 bad_ids:", bad_ids)

    # 3. Decrypt chained blocks
    alpha = cap["alphabet"]
    fb = list(cap["initial_feedback"])
    chars = []
    for blk in cap["blocks"]:
        y = unexport(blk)
        rhs = [(y[r] - b_vec[r]) % p for r in range(D)]
        z = gauss_mod_p(A, rhs, p)
        assert z is not None
        x = [(z[r] - fb[r]) % p for r in range(D)]
        for v in x:
            chars.append(alpha[v])
        fb = y
    msg = "".join(chars)
    assert (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == cap["crc32"]
    ans = f"{msg}|{','.join(bad_ids)}"
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(47, [a0, a1])
