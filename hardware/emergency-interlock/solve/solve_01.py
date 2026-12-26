import json
import os
import random
import numpy as np
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_01.json")) as f:
    p1 = json.load(f)

ev = {e["name"]: e["json"] for e in p1["evidence"]}
cal = ev["calibration.json"]
perm = (6, 3, 4, 0, 7, 2, 5, 1)
gain, bias, q = 3, -10, cal["quantum"]

rows_a = ev["instrument-a.json"]["rows"]
bad_a_target = ev["instrument-a.json"]["bad_count"]
rows_b = ev["instrument-b.json"]["rows"]
bad_b_target = ev["instrument-b.json"]["bad_count"]

# Unpermute B features into canonical order
# perm[j] is which canonical index is stored at B index j -> b_feat[j] == can[perm[j]]
inv_perm = [0] * 8
for b_idx, can_idx in enumerate(perm):
    inv_perm[can_idx] = b_idx

XA = np.array([[1] + r["features"] for r in rows_a], dtype=np.float64)
yA = np.array([r["reading"] for r in rows_a], dtype=np.int64)

XB = np.array([[1] + [r["features"][inv_perm[c]] for c in range(8)] for r in rows_b], dtype=np.int64)
yB = np.array([r["reading"] for r in rows_b], dtype=np.int64)

XA_int = np.array([[1] + r["features"] for r in rows_a], dtype=np.int64)

random.seed(42)
seen = set()
found = None
for it in range(50000):
    idxs = random.sample(range(len(rows_a)), 9)
    M = XA[idxs]
    y = yA[idxs]
    try:
        sol = np.linalg.solve(M, y)
    except np.linalg.LinAlgError:
        continue
    c = np.rint(sol).astype(np.int64)
    if np.any(np.abs(sol - c) > 1e-4):
        continue
    if np.any(c < -27) or np.any(c > 27):
        continue
    ct = tuple(int(v) for v in c)
    if ct in seen:
        continue
    seen.add(ct)
    predA = XA_int @ c
    badA = int(np.sum(predA != yA))
    if badA <= 30:
        predB_model = XB @ c
        predB = ((gain * predB_model + bias) // q) * q
        badB = int(np.sum(predB != yB))
        print(f"iter {it}: c={ct}, badA={badA}/{bad_a_target}, badB={badB}/{bad_b_target}")
        if badA == bad_a_target and badB == bad_b_target:
            found = c
            break

assert found is not None
predA = XA_int @ found
rej_a = [r["id"] for r, p in zip(rows_a, predA) if p != r["reading"]]
predB = ((gain * (XB @ found) + bias) // q) * q
rej_b = [r["id"] for r, p in zip(rows_b, predB) if p != r["reading"]]
rej_all = sorted(rej_a + rej_b)
assert len(rej_a) == bad_a_target and len(rej_b) == bad_b_target

ans = (
    ",".join(str(int(v)) for v in found)
    + "|"
    + ",".join(str(v) for v in perm)
    + f"|{gain},{bias}|"
    + ",".join(rej_all)
)
print("Page 1 answer:", ans)
p2_str = decrypt_page(notes, 2, ans)
with open(os.path.join(PAGES_DIR, "page_02.json"), "w") as f:
    f.write(p2_str)
print("\n=== PAGE 2 ===")
print(p2_str[:4000])
