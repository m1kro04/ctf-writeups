import itertools
import json
import os
import random
from collections import Counter, defaultdict
import numpy as np
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_17.json")) as f:
    p17 = json.load(f)

ev = {e["name"]: e["json"] for e in p17["evidence"]}
cp = ev["control-points.json"]
sv = ev["surveys.json"]
print("surveys keys:", list(sv.keys()), "n_stations:", len(sv["stations"]))

# All 8 signed 2D axis permutations
D4 = []
for perm in itertools.permutations([0, 1]):
    for sx, sy in itertools.product([-1, 1], repeat=2):
        D4.append((perm, (sx, sy)))

ties_by_frame = defaultdict(list)
for t in cp["ties"]:
    ties_by_frame[t["frame"]].append(t)

frame_tf = {}
bad_ctrl = []
for fr, tlist in sorted(ties_by_frame.items()):
    matches = []
    for perm, (sx, sy) in D4:
        for sc in cp["scales"]:
            votes = Counter()
            for t in tlist:
                lx, ly = t["local"]
                gx, gy = t["global"]
                rx = sc * sx * t["local"][perm[0]]
                ry = sc * sy * t["local"][perm[1]]
                votes[(gx - rx, gy - ry)] += 1
            best_t, cnt = votes.most_common(1)[0]
            if cnt == cp["valid_per_frame"]:
                matches.append((perm, (sx, sy), sc, best_t))
    print(f"  Frame {fr}: matches={matches}")
    assert len(matches) == 1
    perm, (sx, sy), sc, (tx, ty) = matches[0]
    frame_tf[fr] = (perm, (sx, sy), sc, (tx, ty))
    for t in tlist:
        rx = sc * sx * t["local"][perm[0]] + tx
        ry = sc * sy * t["local"][perm[1]] + ty
        if [rx, ry] != t["global"]:
            bad_ctrl.append(t["id"])

bad_ctrl.sort()
print("Corrupted control IDs:", len(bad_ctrl), bad_ctrl)

stations = []
for st in sv["stations"]:
    perm, (sx, sy), sc, (tx, ty) = frame_tf[st["frame"]]
    gx = sc * sx * st["local"][perm[0]] + tx
    gy = sc * sy * st["local"][perm[1]] + ty
    stations.append((st["id"], gx, gy, st["square_range"]))

# 2D trilateration RANSAC: 3 stations -> 2x2 linear system
beacons = {}
random.seed(1)
for it in range(50000):
    s0, s1, s2 = random.sample(stations, 3)
    _, x0, y0, d0 = s0
    _, x1, y1, d1 = s1
    _, x2, y2, d2 = s2
    A = np.array([[2 * (x0 - x1), 2 * (y0 - y1)], [2 * (x0 - x2), 2 * (y0 - y2)]], dtype=float)
    rhs = np.array([
        d1 - d0 - (x1*x1 + y1*y1) + (x0*x0 + y0*y0),
        d2 - d0 - (x2*x2 + y2*y2) + (x0*x0 + y0*y0),
    ], dtype=float)
    det = A[0, 0] * A[1, 1] - A[0, 1] * A[1, 0]
    if abs(det) < 1e-6:
        continue
    px = (rhs[0] * A[1, 1] - rhs[1] * A[0, 1]) / det
    py = (A[0, 0] * rhs[1] - A[1, 0] * rhs[0]) / det
    ix, iy = int(round(px)), int(round(py))
    if abs(px - ix) > 1e-3 or abs(py - iy) > 1e-3:
        continue
    if not (-2048 <= ix <= 2048 and -2048 <= iy <= 2048):
        continue
    if (ix, iy) in beacons:
        continue
    matched = [sid for sid, gx, gy, d2 in stations if (ix - gx)**2 + (iy - gy)**2 == d2]
    if len(matched) >= 10:
        beacons[(ix, iy)] = matched
        print(f"  Beacon {(ix, iy)}: matches={len(matched)}")

target_n = sv.get("genuine_ranges", sv.get("valid_ranges", 19))
true_bs = [(p, m) for p, m in beacons.items() if len(m) == target_n]
assert len(true_bs) == 1, f"true_bs={[(p, len(m)) for p, m in true_bs]}"
(bx, by), good_ids = true_bs[0]
bad_ranges = sorted(set(s[0] for s in stations) - set(good_ids))
print("True beacon:", (bx, by), "good:", len(good_ids), "bad:", len(bad_ranges))

ans = f"{bx},{by}|" + ",".join(bad_ctrl) + "|" + ",".join(bad_ranges)
print("Page 17 answer:", ans[:120] + "...")
p18_str = decrypt_page(notebook, pages, 18, ans)
with open(os.path.join(PAGES_DIR, "page_18.json"), "w") as f:
    f.write(p18_str)
print("\n=== PAGE 18 ===")
print(p18_str[:4000])
