import json, sys, base64, zlib, itertools
import numpy as np
import z3
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(6)

# --- Record 0: Causal Order ---
def solve_rec0(data):
    j = data[0]["json"]
    events = j["events"]
    N = len(events)
    ev_idx = {e: i for i, e in enumerate(events)}
    s = z3.Solver()
    pos = [z3.Int(f"p_{i}") for i in range(N)]
    for p in pos:
        s.add(p >= 0, p < N)
    s.add(z3.Distinct(pos))
    for u, v in j["precedence"]:
        s.add(pos[ev_idx[u]] < pos[ev_idx[v]])
    for g in j["groups"]:
        ms = sorted(g["members"])
        s.add(sum(pos[ev_idx[m]] for m in ms) == g["slot_sum"])
        s.add(sum((rank + 1) * pos[ev_idx[m]] for rank, m in enumerate(ms)) == g["weighted"])

    target_crc = j["order_crc32"]
    sols = []
    while s.check() == z3.sat:
        m = s.model()
        vals = [m[p].as_long() for p in pos]
        order = [None] * N
        for i, v in enumerate(vals):
            order[v] = events[i]
        ans = ",".join(order)
        crc = zlib.crc32(ans.encode("utf-8")) & 0xffffffff
        if crc == target_crc:
            sols.append(ans)
        s.add(z3.Or([pos[i] != vals[i] for i in range(N)]))
    print(f"Rec0 CRC-matching solutions: {len(sols)}")
    assert len(sols) == 1
    print("Rec0 ans:", sols[0])
    return sols[0]

# --- Record 1: Mosaic of Salt: Damaged Tesserae ---
def parse_ppm(raw):
    # P6\n24 24\n255\n...
    parts = raw.split(b"\n", 3)
    assert parts[0] == b"P6"
    w, h = map(int, parts[1].split())
    assert int(parts[2]) == 255
    img = np.frombuffer(parts[3], dtype=np.uint8).reshape((h, w, 3)).astype(np.int32)
    return img

def get_edges(img):
    # 22 non-corner pixels clockwise: N, E, S, W
    h, w, _ = img.shape
    N = img[0, 1:w-1]            # left to right
    E = img[1:h-1, w-1]          # top to bottom
    S = img[h-1, w-2:0:-1]       # right to left
    W = img[h-2:0:-1, 0]         # bottom to top
    return [N, E, S, W]

def solve_rec1(data):
    card = [f["json"] for f in data if f["name"] == "mural-card.json"][0]
    S = card["size"]
    anchor = card["anchor"]
    thresh = card["threshold"]

    tiles = {}
    for f in data:
        if f["name"].startswith("tiles/"):
            tid = f["name"].split("/")[-1].replace(".ppm", "")
            img = parse_ppm(base64.b64decode(f["base64"]))
            edges = get_edges(img)
            dark = [bool(np.all(e <= 6)) for e in edges]
            tiles[tid] = (edges, dark)

    tids = sorted(tiles.keys())
    T = len(tids)
    assert T == S * S
    tid_idx = {tid: i for i, tid in enumerate(tids)}

    # For each tile i and rotation k in 0..3:
    # rot_edge(i, k, d) = tiles[tids[i]][0][(d - k) % 4]
    # rot_dark(i, k, d) = tiles[tids[i]][1][(d - k) % 4]
    # Precompute dark counts -> classify corners (2 dark), border (1 dark), interior (0 dark)
    rot_edges = [[None]*4 for _ in range(T)]
    rot_dark = [[None]*4 for _ in range(T)]
    for i, tid in enumerate(tids):
        e, d = tiles[tid]
        for k in range(4):
            rot_edges[i][k] = [e[(dir_ - k) % 4] for dir_ in range(4)]
            rot_dark[i][k] = [d[(dir_ - k) % 4] for dir_ in range(4)]

    # Precompute valid right-neighbors and down-neighbors for each (i, k)
    # Two adjoining edges: left's E (dir 1) and right's W (dir 3); both must be non-dark
    # distance = sum |a - b[::-1]| <= thresh
    # Collect all non-dark edges: (i, orig_dir)
    # Wait: E of (i, k) is orig_dir (1-k)%4; W of (j, k2) is orig_dir (3-k2)%4.
    # Let's precompute edge_dist[(i, d1), (j, d2)] for all non-dark edges
    non_dark = []
    for i, tid in enumerate(tids):
        e, d = tiles[tid]
        for dir_ in range(4):
            if not d[dir_]:
                non_dark.append((i, dir_, e[dir_], e[dir_][::-1]))

    # Vectorized pairwise edge distance
    arr_fwd = np.array([x[2].reshape(-1) for x in non_dark], dtype=np.int32)
    arr_rev = np.array([x[3].reshape(-1) for x in non_dark], dtype=np.int32)
    # dist(a, b) = sum(|arr_fwd[a] - arr_rev[b]|)
    compat_edge = {}
    for idx_a, (i, d1, _, _) in enumerate(non_dark):
        dists = np.sum(np.abs(arr_rev - arr_fwd[idx_a]), axis=1)
        matches = np.where(dists <= thresh)[0]
        lst = []
        for idx_b in matches:
            j, d2, _, _ = non_dark[idx_b]
            if j != i:
                lst.append((j, d2, int(dists[idx_b])))
        compat_edge[(i, d1)] = lst

    avg_deg = sum(len(v) for v in compat_edge.values()) / len(compat_edge)
    print(f"Rec1 non-dark edges={len(non_dark)}, avg compat degree={avg_deg:.2f}")

    # Organize states by (dark_N, dark_E, dark_S, dark_W) pattern
    by_dark_pat = {}
    for i in range(T):
        for k in range(4):
            pat = tuple(rot_dark[i][k])
            by_dark_pat.setdefault(pat, []).append((i, k))

    # Build fast adjacency:
    # right_compat[(i, k)] = set of (j, k2) compatible to the right
    # down_compat[(i, k)] = set of (j, k2) compatible below
    right_compat = {}
    down_compat = {}
    for i in range(T):
        for k in range(4):
            d_e = (1 - k) % 4
            if not tiles[tids[i]][1][d_e]:
                rc = []
                for j, d_w, dist in compat_edge[(i, d_e)]:
                    # we need (3 - k2) % 4 == d_w => k2 = (3 - d_w) % 4
                    k2 = (3 - d_w) % 4
                    rc.append((j, k2))
                right_compat[(i, k)] = rc
            else:
                right_compat[(i, k)] = []
            d_s = (2 - k) % 4
            if not tiles[tids[i]][1][d_s]:
                dc = []
                for j, d_n, dist in compat_edge[(i, d_s)]:
                    # (0 - k2) % 4 == d_n => k2 = (-d_n) % 4
                    k2 = (-d_n) % 4
                    dc.append((j, k2))
                down_compat[(i, k)] = dc
            else:
                down_compat[(i, k)] = []

    # Filter by border dark requirements at each cell (r, c)
    def req_pat(r, c):
        return (r == 0, c == S - 1, r == S - 1, c == 0)

    # Pre-filter right_compat and down_compat into dicts keyed by required dark pattern of neighbor
    right_by_pat = {}
    down_by_pat = {}
    for st, lst in right_compat.items():
        d = {}
        for j, k2 in lst:
            pat = tuple(rot_dark[j][k2])
            d.setdefault(pat, []).append((j, k2))
        right_by_pat[st] = d
    for st, lst in down_compat.items():
        d = {}
        for j, k2 in lst:
            pat = tuple(rot_dark[j][k2])
            d.setdefault(pat, set()).add((j, k2))
        down_by_pat[st] = d

    grid = [[None]*S for _ in range(S)]
    used = [False]*T
    sols = []

    # Fix anchor at (0, 0)
    anc_i = tid_idx[anchor]
    anc_rots = [k for k in range(4) if tuple(rot_dark[anc_i][k]) == req_pat(0, 0)]
    print("Rec1 anchor valid rots:", anc_rots)

    def dfs(idx):
        if idx == S * S:
            sols.append([row[:] for row in grid])
            return
        r, c = divmod(idx, S)
        pat = req_pat(r, c)
        if r == 0 and c == 0:
            cands = [(anc_i, k) for k in anc_rots]
        elif r == 0:
            cands = right_by_pat[grid[0][c-1]].get(pat, [])
        elif c == 0:
            cands = down_by_pat[grid[r-1][0]].get(pat, ())
        else:
            cands_r = right_by_pat[grid[r][c-1]].get(pat, [])
            cands_d = down_by_pat[grid[r-1][c]].get(pat, set())
            cands = [st for st in cands_r if st in cands_d]
        for j, k2 in cands:
            if not used[j]:
                used[j] = True
                grid[r][c] = (j, k2)
                dfs(idx + 1)
                used[j] = False

    dfs(0)
    print("Rec1 solutions found:", len(sols))
    assert len(sols) == 1
    sol = sols[0]
    ans = ",".join(f"{tids[sol[r][c][0]]}:{sol[r][c][1]}" for r in range(S) for c in range(S))
    print("Rec1 ans head:", ans[:100], "...")
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(6, [a0, a1])
