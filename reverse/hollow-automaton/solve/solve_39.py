import json, sys, random, zlib, itertools
from collections import Counter
import numpy as np
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(39)

# --- Record 0: Resonance Kernel ---
def solve_rec0(data):
    by_name = {f["name"]: f["json"] for f in data}
    cal = by_name["impulse-calibration.json"]
    ring = by_name["shuffled-ring.json"]

    K = cal["kernel_length"]
    c_lo, c_hi = cal["coefficient_range"]
    b_lo, b_hi = cal["bias_range"]
    faults = cal["faults"]
    trials = cal["trials"]
    # y = 1 * x[0] + c_1*x[1] + ... + c_{K-1}*x[K-1] + bias
    X = np.array([xs[1:] + [1] for xs, y in trials], dtype=np.float64)
    Y = np.array([y - xs[0] for xs, y in trials], dtype=np.float64)
    X_int = np.array([xs[1:] + [1] for xs, y in trials], dtype=np.int64)
    Y_int = np.array([y - xs[0] for xs, y in trials], dtype=np.int64)

    rng = random.Random(42)
    found = None
    for _ in range(5000):
        idxs = rng.sample(range(len(trials)), K)
        try:
            w = np.linalg.solve(X[idxs], Y[idxs])
        except np.linalg.LinAlgError:
            continue
        wi = np.rint(w).astype(np.int64)
        cs = wi[:-1]
        bias = int(wi[-1])
        if np.all((cs >= c_lo) & (cs <= c_hi)) and (b_lo <= bias <= b_hi):
            mism = int(np.sum((X_int @ wi) != Y_int))
            if mism == faults:
                found = ([1] + cs.tolist(), bias)
                break
    assert found is not None
    coeffs, bias = found
    print("Rec0 coeffs:", coeffs, "bias:", bias)

    hist = list(ring["history_oldest_first"])
    samples = ring["samples"]
    L = len(samples)
    target_crc = ring["message_crc32"]

    matches = []
    for rot in range(L):
        buf = list(hist) # oldest first, newest at end
        ok = True
        msg_bytes = bytearray()
        for t in range(L):
            y = samples[(rot + t) % L]
            # y = x + sum_{k=1..K-1} coeffs[k] * buf[-k] + bias
            x = y - bias - sum(coeffs[k] * buf[-k] for k in range(1, K))
            if not (32 <= x <= 126):
                ok = False
                break
            buf.append(x)
            msg_bytes.append(x)
        if ok and (zlib.crc32(msg_bytes) & 0xffffffff) == target_crc:
            matches.append((rot, msg_bytes.decode("ascii")))
    assert len(matches) == 1, matches
    rot, msg = matches[0]
    print(f"Rec0 rot={rot} msg={msg}")
    ans = msg + "|" + ",".join(map(str, coeffs + [bias]))
    return ans

# --- Record 1: Anonymous Scans ---
def solve_rec1(data):
    j = data[0]["json"]
    glob = [tuple(p) for p in j["global"]]
    glob_set = set(glob)
    need = j["matching_points"]

    parts = []
    for scan in sorted(j["scans"], key=lambda s: s["id"]):
        pts = scan["points"]
        cands = []
        for axes in itertools.permutations((0, 1, 2)):
            for signs in itertools.product((1, -1), repeat=3):
                # Transform all scan points
                tpts = [(signs[0]*p[axes[0]], signs[1]*p[axes[1]], signs[2]*p[axes[2]]) for p in pts]
                cnt = Counter()
                for gx, gy, gz in glob:
                    for lx, ly, lz in tpts:
                        cnt[(gx - lx, gy - ly, gz - lz)] += 1
                trans, votes = cnt.most_common(1)[0]
                if votes == need:
                    # Double check distinct matched points
                    tx, ty, tz = trans
                    matched = sum(1 for lx, ly, lz in tpts if (lx + tx, ly + ty, lz + tz) in glob_set)
                    if matched == need:
                        cands.append((axes, signs, trans))
        assert len(cands) == 1, (scan["id"], cands)
        axes, signs, trans = cands[0]
        vals = list(axes) + list(signs) + list(trans)
        parts.append(f"{scan['id']}:{','.join(map(str, vals))}")
    ans = ";".join(parts)
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(39, [a0, a1])
