import json
import os
import numpy as np
from sarah_helper import load_meta, decrypt_page, PAGES_DIR

meta, nb, pages = load_meta()
with open(os.path.join(PAGES_DIR, "page_02.json")) as f:
    p2 = json.load(f)

ev = {e["name"]: e["json"] for e in p2["evidence"]}
cat_stars = ev["catalog.json"]["stars"]
plate = ev["plate.json"]

star_map = {sid: np.array([x, y], dtype=np.float64) for sid, x, y in cat_stars}
all_ids = [s[0] for s in cat_stars]
all_pts = np.array([[s[1], s[2]] for s in cat_stars], dtype=np.float64)

det = np.array(plate["detected_stars"], dtype=np.float64)
fids = np.array(plate["fiducials"], dtype=np.float64)
cand_ids = plate["possible_fiducial_ids"]
cand_pts = np.array([star_map[sid] for sid in cand_ids], dtype=np.float64)
s_lo, s_hi = plate["scale_bounds"]
tol = plate["matching_tolerance"]
n_gen = plate["genuine_stars"]

d01_vec = fids[1] - fids[0]
d01_len = np.linalg.norm(d01_vec)
diff = cand_pts[:, None, :] - cand_pts[None, :, :]
cdist = np.linalg.norm(diff, axis=2)

def fit_similarity(src, dst, reflect):
    X = src.copy()
    X[:, 1] *= reflect
    k = len(X)
    M = np.zeros((2 * k, 4), dtype=np.float64)
    y = np.zeros(2 * k, dtype=np.float64)
    M[0::2, 0] = X[:, 0]
    M[0::2, 1] = -X[:, 1]
    M[0::2, 2] = 1.0
    y[0::2] = dst[:, 0]
    M[1::2, 0] = X[:, 1]
    M[1::2, 1] = X[:, 0]
    M[1::2, 3] = 1.0
    y[1::2] = dst[:, 1]
    params, _, _, _ = np.linalg.lstsq(M, y, rcond=None)
    return params

def apply_sim(pts, params, reflect):
    a, b, tx, ty = params
    x = pts[:, 0]
    y = pts[:, 1] * reflect
    return np.column_stack([a * x - b * y + tx, b * x + a * y + ty])

hits = []
for i in range(len(cand_ids)):
    for j in range(len(cand_ids)):
        if i == j:
            continue
        L = cdist[i, j]
        if L < 1e-6:
            continue
        sc = d01_len / L
        if not (s_lo * 0.98 <= sc <= s_hi * 1.02):
            continue
        for reflect in (1.0, -1.0):
            p0 = np.array([cand_pts[i, 0], cand_pts[i, 1] * reflect])
            p1 = np.array([cand_pts[j, 0], cand_pts[j, 1] * reflect])
            v = p1 - p0
            denom = v[0]**2 + v[1]**2
            a = (v[0] * d01_vec[0] + v[1] * d01_vec[1]) / denom
            b = (v[0] * d01_vec[1] - v[1] * d01_vec[0]) / denom
            tx = fids[0, 0] - (a * p0[0] - b * p0[1])
            ty = fids[0, 1] - (b * p0[0] + a * p0[1])
            trans = apply_sim(cand_pts, (a, b, tx, ty), reflect)
            matched = [i, j]
            ok = True
            for fi in (2, 3, 4):
                dists = np.linalg.norm(trans - fids[fi], axis=1)
                best_k = int(np.argmin(dists))
                if dists[best_k] > 12.0 or best_k in matched:
                    ok = False
                    break
                matched.append(best_k)
            if ok:
                params = fit_similarity(cand_pts[matched], fids, reflect)
                pred_f = apply_sim(cand_pts[matched], params, reflect)
                max_err = np.max(np.linalg.norm(pred_f - fids, axis=1))
                scale = np.hypot(params[0], params[1])
                if max_err <= tol and s_lo <= scale <= s_hi:
                    hits.append((reflect, params, matched, max_err, scale))

print("Fiducial hits:", len(hits))
reflect, params, matched, max_err, scale = hits[0]
fid_ids = [cand_ids[k] for k in matched]
pred_all = apply_sim(all_pts, params, reflect)
dmat = np.linalg.norm(pred_all[:, None, :] - det[None, :, :], axis=2)
good = []
for di in range(len(det)):
    si = int(np.argmin(dmat[:, di]))
    if dmat[si, di] <= tol:
        good.append((si, di))
src_comb = np.vstack([cand_pts[matched], all_pts[[si for si, _ in good]]])
dst_comb = np.vstack([fids, det[[di for _, di in good]]])
params2 = fit_similarity(src_comb, dst_comb, reflect)
pred_all2 = apply_sim(all_pts, params2, reflect)
dmat2 = np.linalg.norm(pred_all2[:, None, :] - det[None, :, :], axis=2)
final_matches = []
for di in range(len(det)):
    si = int(np.argmin(dmat2[:, di]))
    if dmat2[si, di] <= tol:
        final_matches.append(all_ids[si])

gen_ids = sorted(final_matches)
assert len(gen_ids) == len(set(gen_ids)) == n_gen
ans = ",".join(gen_ids) + "|" + ",".join(sorted(fid_ids))
print("Page 2 answer:", ans)

p3_str = decrypt_page(nb, pages, 3, ans)
with open(os.path.join(PAGES_DIR, "page_03.json"), "w") as f:
    f.write(p3_str)
p3 = json.loads(p3_str)
print("\n=== PAGE 3 ===")
print("Description:", p3["description"])
for e in p3["evidence"]:
    print("Evidence:", e["name"], list(e.keys()), (len(e["base64"]) if "base64" in e else str(e.get("json"))[:500]))
