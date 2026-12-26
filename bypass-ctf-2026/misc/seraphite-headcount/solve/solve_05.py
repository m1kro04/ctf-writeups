import itertools
import json
import os
import random
from collections import Counter, defaultdict, deque
from fractions import Fraction
import numpy as np
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_05.json")) as f:
    p5 = json.load(f)

ev = {e["name"]: e["json"] for e in p5["evidence"]}
rc = ev["relative-control.json"]
br = ev["beacon-ranges.json"]

# All 48 signed axis permutations as 3x3 integer matrices
OCT = []
for perm in itertools.permutations([0, 1, 2]):
    for signs in itertools.product([-1, 1], repeat=3):
        M = np.zeros((3, 3), dtype=np.int64)
        for r in range(3):
            M[r, perm[r]] = signs[r]
        OCT.append(M)

# Group ties by unordered pair (a, b)
ties_by_pair = defaultdict(list)
for t in rc["ties"]:
    ties_by_pair[(t["a"], t["b"])].append(t)

print("Pairs in relative-control:", {k: len(v) for k, v in ties_by_pair.items()})

# For each pair (a, b), find relative transform:
# a_local = (s_b / s_a) * R_ab @ b_local + d_ab
# i.e. num * a_local - den * (R_ab @ b_local) = const_vec (in reduced fraction s_b/s_a = den/num)
ratios = sorted({Fraction(sb, sa) for sa in rc["scales"] for sb in rc["scales"]})
rel_transforms = {}  # (a, b) -> (ratio Fraction(sb/sa), R_ab (3x3), d_ab (3 Fraction), bad_ids)

for (fa, fb), tlist in ties_by_pair.items():
    found = None
    for R in OCT:
        for rat in ratios:
            # d_ab = a_local - rat * (R @ b_local)
            # multiply by rat.denominator to keep integer keys
            den = rat.denominator
            num = rat.numerator
            votes = Counter()
            for t in tlist:
                al = np.array(t["a_local"], dtype=np.int64)
                bl = np.array(t["b_local"], dtype=np.int64)
                diff = den * al - num * (R @ bl)
                votes[tuple(int(x) for x in diff)] += 1
            best_diff, cnt = votes.most_common(1)[0]
            if cnt == rc["genuine_per_pair"]:
                bad = [t["id"] for t in tlist if tuple(int(x) for x in (den * np.array(t["a_local"]) - num * (R @ np.array(t["b_local"])))) != best_diff]
                found = (rat, R, [Fraction(x, den) for x in best_diff], bad)
                break
        if found:
            break
    assert found is not None, f"No transform for {(fa, fb)}"
    rel_transforms[(fa, fb)] = found
    print(f"  {fa}<-{fb}: s_b/s_a={found[0]}, bad={sorted(found[3])}")

# Build adjacency graph of relative transforms (a <- b AND b <- a)
adj = defaultdict(list)
corrupted_ctrl = []
for (fa, fb), (rat, R, d_ab, bad) in rel_transforms.items():
    corrupted_ctrl.extend(bad)
    # a_local = rat * R @ b_local + d_ab
    adj[fa].append((fb, rat, R, d_ab))
    # invert: b_local = (1/rat) * R^T @ (a_local - d_ab)
    R_inv = R.T
    rat_inv = Fraction(1, 1) / rat
    # d_ba = -rat_inv * (R_inv @ d_ab)
    d_ba = [sum(Fraction(-int(R_inv[i, j])) * d_ab[j] for j in range(3)) * rat_inv for i in range(3)]
    adj[fb].append((fa, rat_inv, R_inv, d_ba))

corrupted_ctrl = sorted(corrupted_ctrl)
print("Total corrupted control IDs:", len(corrupted_ctrl), corrupted_ctrl)

# BFS from F0 to get global = s_k * R_k @ local_k + t_k
# We have: g = s_a * R_a @ a_local + t_a
# and a_local = (s_b/s_a) * R_ab @ b_local + d_ab
# => g = (s_a * rat) * (R_a @ R_ab) @ b_local + (t_a + s_a * R_a @ d_ab)
frames_tf = {"F0": (Fraction(1), np.eye(3, dtype=np.int64), [Fraction(0), Fraction(0), Fraction(0)])}
q = deque(["F0"])
while q:
    fa = q.popleft()
    sa, Ra, ta = frames_tf[fa]
    for fb, rat, Rab, dab in adj[fa]:
        sb = sa * rat
        Rb = Ra @ Rab
        tb = [ta[i] + sa * sum(Fraction(int(Ra[i, j])) * dab[j] for j in range(3)) for i in range(3)]
        if fb not in frames_tf:
            frames_tf[fb] = (sb, Rb, tb)
            q.append(fb)
        else:
            sb0, Rb0, tb0 = frames_tf[fb]
            assert sb == sb0 and np.array_equal(Rb, Rb0) and tb == tb0, f"Cycle mismatch at {fb}!"

for f in sorted(frames_tf):
    s, R, t = frames_tf[f]
    assert s.denominator == 1 and int(s) in rc["scales"]
    assert all(x.denominator == 1 for x in t)
    print(f"  Frame {f}: scale={int(s)}, offset={[int(x) for x in t]}")

# Transform all beacon stations to global frame
stations = []
for st in br["stations"]:
    s, R, t = frames_tf[st["frame"]]
    loc = np.array(st["local"], dtype=np.int64)
    g = int(s) * (R @ loc) + np.array([int(x) for x in t], dtype=np.int64)
    stations.append((st["id"], g, st["squared_range"]))

# Trilateration RANSAC: find all integer beacons in bounds matching >= 10 stations
bmin, bmax = br["bounds"]
beacons = {}  # (x,y,z) -> list of matching station ids
random.seed(42)
for it in range(20000):
    s0, s1, s2, s3 = random.sample(stations, 4)
    p0, d0 = s0[1], s0[2]
    A = np.zeros((3, 3), dtype=np.float64)
    rhs = np.zeros(3, dtype=np.float64)
    for idx, sk in enumerate((s1, s2, s3)):
        pk, dk = sk[1], sk[2]
        A[idx] = 2.0 * (p0 - pk)
        rhs[idx] = float(dk - d0 - int(np.dot(pk, pk)) + int(np.dot(p0, p0)))
    try:
        sol = np.linalg.solve(A, rhs)
    except np.linalg.LinAlgError:
        continue
    p = tuple(int(round(v)) for v in sol)
    if any(abs(sol[i] - p[i]) > 1e-3 for i in range(3)):
        continue
    if p in beacons:
        continue
    pv = np.array(p, dtype=np.int64)
    matched = [sid for sid, g, d2 in stations if int(np.sum((pv - g) ** 2)) == d2]
    if len(matched) >= 10:
        beacons[p] = matched
        print(f"  Beacon candidate {p}: matches={len(matched)} in_bounds={all(bmin<=v<=bmax for v in p)}")
        if len(beacons) >= 2:
            break

true_beacons = [(p, m) for p, m in beacons.items() if len(m) == br["genuine_ranges"]]
false_beacons = [(p, m) for p, m in beacons.items() if len(m) != br["genuine_ranges"]]
assert len(true_beacons) == 1
tp, tm = true_beacons[0]
all_sids = {s[0] for s in stations}
non_true = sorted(all_sids - set(tm))
altered_only = sorted(all_sids - set(tm) - (set(false_beacons[0][1]) if false_beacons else set()))
print("True beacon:", tp, "count:", len(tm))
print("Non-true count:", len(non_true), non_true)
print("Altered-only count:", len(altered_only), altered_only)

for label, bad_ranges in [("all_non_true (18)", non_true), ("altered_only (3)", altered_only)]:
    ans = f"{tp[0]},{tp[1]},{tp[2]}|" + ",".join(corrupted_ctrl) + "|" + ",".join(bad_ranges)
    try:
        p6_str = decrypt_page(notebook, pages, 6, ans)
        print(f"SUCCESS with {label}!")
        print("Page 5 answer:", ans)
        with open(os.path.join(PAGES_DIR, "page_06.json"), "w") as f:
            f.write(p6_str)
        print("\n=== PAGE 6 ===")
        print(p6_str[:4000])
        break
    except Exception as e:
        print(f"Failed with {label}: {e}")
