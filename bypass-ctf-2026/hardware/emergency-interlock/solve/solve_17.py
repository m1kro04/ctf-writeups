import json
import os
import random
from collections import Counter
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_17.json")) as f:
    p17 = json.load(f)

print("Evidence:", [e["name"] for e in p17["evidence"]])
ev = {e["name"]: e["json"] for e in p17["evidence"]}
for k, v in ev.items():
    print(k, list(v.keys()))

cal = ev["calibration.json"]
P = cal["modulus"]

# 1. Export perm: export_perm[slot] = canonical index
perm_counts = Counter()
for cl in cal["channel_labels"]:
    can = cl["canonical"]
    exp = cl["exported"]
    if len(set(can)) == 6 and set(can) == set(exp):
        perm_counts[tuple(can.index(v) for v in exp)] += 1
export_perm = perm_counts.most_common(1)[0][0]
label_faults = sum(1 for cl in cal["channel_labels"] if [cl["canonical"][i] for i in export_perm] != cl["exported"])
print("export_perm:", export_perm, "label_faults:", label_faults, "expected:", cal["label_faults"])
assert label_faults == cal["label_faults"]

inv_perm = [0] * 6
for slot, can in enumerate(export_perm):
    inv_perm[can] = slot

def unpermute(vec):
    return [vec[inv_perm[c]] for c in range(6)]

samples = cal["samples"]
print("Num samples:", len(samples), "sample_faults:", cal.get("sample_faults", cal.get("faults")))
faults_target = cal.get("sample_faults", cal.get("faults", 9))

# Solve linear system mod P
def solve_mod(A, b, mod):
    n = len(b)
    M = [list(A[i]) + [b[i] % mod] for i in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] % mod != 0:
                piv = r
                break
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, mod)
        rc = M[col]
        for j in range(col, n + 1):
            rc[j] = (rc[j] * inv) % mod
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                rr = M[r]
                for j in range(col, n + 1):
                    rr[j] = (rr[j] - f * rc[j]) % mod
    return [M[i][n] for i in range(n)]

# Invert n x n matrix mod P
def inv_matrix_mod(mat, mod):
    n = len(mat)
    M = [list(mat[i]) + [1 if i == j else 0 for j in range(n)] for i in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] % mod != 0:
                piv = r
                break
        assert piv is not None, "Matrix not invertible!"
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, mod)
        for j in range(2 * n):
            M[col][j] = (M[col][j] * inv) % mod
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                for j in range(2 * n):
                    M[r][j] = (M[r][j] - f * M[col][j]) % mod
    return [M[i][n:] for i in range(n)]

# Unpermute all sample outputs
X = [s["stimulus"] + [1] for s in samples]
Y = [unpermute(s["exported"]) for s in samples]

# RANSAC: sample 7 samples, solve all 6 rows of (M | b) simultaneously
random.seed(42)
found = None
for it in range(5000):
    idxs = random.sample(range(len(samples)), 7)
    A7 = [X[i] for i in idxs]
    rows_Mb = []
    ok = True
    for ch in range(6):
        sol = solve_mod(A7, [Y[i][ch] for i in idxs], P)
        if sol is None:
            ok = False
            break
        rows_Mb.append(sol)
    if not ok:
        continue
    bad_ids = []
    for s_idx, s in enumerate(samples):
        xv = X[s_idx]
        pred = [sum(rows_Mb[ch][k] * xv[k] for k in range(7)) % P for ch in range(6)]
        if pred != Y[s_idx]:
            bad_ids.append(s["id"])
    if len(bad_ids) == faults_target:
        M_mat = [r[:6] for r in rows_Mb]
        b_vec = [r[6] for r in rows_Mb]
        found = (M_mat, b_vec, sorted(bad_ids))
        print(f"Found at iter {it}: bad_ids={sorted(bad_ids)}")
        break

assert found is not None
M_mat, b_vec, bad_ids = found
M_inv = inv_matrix_mod(M_mat, P)

# Inspect capture evidence
cap_name = [k for k in ev if k != "calibration.json"][0]
cap = ev[cap_name]
print("Capture:", cap_name, {k: (v if not isinstance(v, list) else f"list(len={len(v)}, head={v[:3]})") for k, v in cap.items()})

alphabet = cap["alphabet"]
prev_can = cap["initial_feedback"]
blocks = cap["exported_blocks"] if "exported_blocks" in cap else cap["blocks"]

chars = []
for blk in blocks:
    can_out = unpermute(blk)
    diff = [(can_out[i] - b_vec[i]) % P for i in range(6)]
    inp = [sum(M_inv[i][j] * diff[j] for j in range(6)) % P for i in range(6)]
    pt_blk = [(inp[i] - prev_can[i]) % P for i in range(6)]
    for v in pt_blk:
        chars.append(alphabet[v])
    prev_can = can_out

plaintext = "".join(chars)
print("Plaintext:", plaintext)
if "crc32" in cap:
    import zlib
    assert (zlib.crc32(plaintext.encode()) & 0xFFFFFFFF) == cap["crc32"]

ans = f"{plaintext}|" + ",".join(bad_ids)
print("Page 17 answer:", ans)
p18_str = decrypt_page(notes, 18, ans)
with open(os.path.join(PAGES_DIR, "page_18.json"), "w") as f:
    f.write(p18_str)
print("\n=== PAGE 18 ===")
print(p18_str[:4000])
