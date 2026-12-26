import json, sys, hashlib
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(18)

# --- Record 0: Residue Mirror ---
def solve_rec0(data):
    j = data[0]["json"]
    residues = []
    for row in j["rows"]:
        p, s, prod, a, b, qtag, ctag = row
        # Find roots of r^2 - s*r + prod = 0 mod p (p is tiny, ~1000, just scan!)
        roots = [v for v in range(p) if (v * v - s * v + prod) % p == 0]
        good = [v for v in roots if (a * v * v + b * v) % p == qtag and (v * v * v + 3 * v + 5) % p == ctag]
        assert len(good) >= 1, (row, roots)
        residues.append((p, good))

    print("Rec0 roots per prime:", [(p, len(g)) for p, g in residues])
    # DFS over choices (usually all len 1!) and CRT
    sols = []
    target_sha = j["answer_sha256"]
    def dfs(idx, x, M):
        if idx == len(residues):
            if x < (1 << 105):
                s_x = str(x)
                if hashlib.sha256(s_x.encode()).hexdigest() == target_sha:
                    sols.append(s_x)
            return
        p, gs = residues[idx]
        invM = pow(M, -1, p)
        for r in gs:
            t = ((r - x) * invM) % p
            dfs(idx + 1, x + M * t, M * p)

    dfs(0, 0, 1)
    assert len(sols) == 1
    print("Rec0 ans:", sols[0])
    return sols[0]

# --- Record 1: Trajectory Forge ---
def solve_rec1(data):
    j = data[0]["json"]
    x0, y0 = j["anchored_position"]
    v_lo, v_hi = j["velocity_bounds"]
    a_lo, a_hi = j["acceleration_bounds"]
    frames = sorted(j["frames"], key=lambda f: f["tick"])
    fsets = [(f["tick"], set(tuple(pt) for pt in f["points"])) for f in frames]
    fxsets = [(f["tick"], set(pt[0] for pt in f["points"])) for f in frames]
    fysets = [(f["tick"], set(pt[1] for pt in f["points"])) for f in frames]

    x_cands = []
    for vx in range(v_lo, v_hi + 1):
        for ax in range(a_lo, a_hi + 1):
            if all((x0 + vx * t + ax * t * (t - 1) // 2) in xs for t, xs in fxsets):
                x_cands.append((vx, ax))
    y_cands = []
    for vy in range(v_lo, v_hi + 1):
        for ay in range(a_lo, a_hi + 1):
            if all((y0 + vy * t + ay * t * (t - 1) // 2) in ys for t, ys in fysets):
                y_cands.append((vy, ay))

    print(f"Rec1 x_cands={len(x_cands)}, y_cands={len(y_cands)}")
    sols = []
    for vx, ax in x_cands:
        for vy, ay in y_cands:
            pts = []
            ok = True
            for t, pset in fsets:
                pt = (x0 + vx * t + ax * t * (t - 1) // 2, y0 + vy * t + ay * t * (t - 1) // 2)
                if pt not in pset:
                    ok = False
                    break
                pts.append(pt)
            if ok:
                sols.append((vx, vy, ax, ay, pts))
    assert len(sols) == 1, f"Found {len(sols)} sols: {sols}"
    vx, vy, ax, ay, pts = sols[0]
    pstr = ";".join(f"{x},{y}" for x, y in pts)
    ans = f"{x0},{y0},{vx},{vy},{ax},{ay}|{pstr}"
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(18, [a0, a1])
