import json, sys, hashlib
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(7)

# --- Record 0: Polyform Foundry ---
def get_symmetries(cells):
    # All 8 dihedral transformations, normalized to min_x=0, min_y=0
    syms = set()
    pts = [tuple(c) for c in cells]
    for flip in (1, -1):
        cur = [(x * flip, y) for x, y in pts]
        for _ in range(4):
            mx = min(x for x, y in cur)
            my = min(y for x, y in cur)
            norm = tuple(sorted((x - mx, y - my) for x, y in cur))
            syms.add(norm)
            cur = [(-y, x) for x, y in cur]
    return list(syms)

def solve_rec0(data):
    j = data[0]["json"]
    W, H = j["width"], j["height"]
    holes = set(tuple(h) for h in j["holes"])
    valid_cells = [(x, y) for y in range(H) for x in range(W) if (x, y) not in holes]
    cell_bit = {c: (1 << i) for i, c in enumerate(valid_cells)}
    full_mask = (1 << len(valid_cells)) - 1

    pieces = j["pieces"]
    anchors = j["anchors"]
    pids = sorted(pieces.keys())
    placements = []
    for pid in pids:
        anc = tuple(anchors[pid]) if pid in anchors else None
        syms = get_symmetries(pieces[pid])
        p_list = []
        seen_masks = set()
        for sym in syms:
            max_x = max(x for x, y in sym)
            max_y = max(y for x, y in sym)
            for ox in range(W - max_x):
                for oy in range(H - max_y):
                    placed = [(x + ox, y + oy) for x, y in sym]
                    if anc is not None and anc not in placed:
                        continue
                    if any(c in holes for c in placed):
                        continue
                    mask = 0
                    for c in placed:
                        mask |= cell_bit[c]
                    if mask not in seen_masks:
                        seen_masks.add(mask)
                        p_list.append((mask, sorted(placed, key=lambda c: (c[1], c[0]))))
        placements.append(p_list)
    print("Rec0 placement counts:", [len(x) for x in placements])

    # Exact cover via MRV backtracking on uncovered cells + pieces
    # Actually only 20 pieces, each with few placements; branch on piece with fewest valid placements!
    sols = []
    chosen = [None] * len(pids)
    used_p = [False] * len(pids)

    def dfs(occ_mask, rem_count):
        if rem_count == 0:
            if occ_mask == full_mask:
                sols.append(chosen[:])
            return
        # Check MRV over remaining pieces AND over uncovered cells!
        best_p = None
        best_opts = None
        for pi in range(len(pids)):
            if not used_p[pi]:
                opts = [pl for pl in placements[pi] if (pl[0] & occ_mask) == 0]
                if not opts:
                    return
                if best_opts is None or len(opts) < len(best_opts):
                    best_opts = opts
                    best_p = pi
                    if len(opts) == 1:
                        break
        used_p[best_p] = True
        for mask, cells in best_opts:
            chosen[best_p] = cells
            dfs(occ_mask | mask, rem_count - 1)
        used_p[best_p] = False

    dfs(0, len(pids))
    print("Rec0 solutions found:", len(sols))
    assert len(sols) == 1
    sol = sols[0]
    parts = []
    for pid, cells in zip(pids, sol):
        cstr = ",".join(f"{x}.{y}" for x, y in cells)
        parts.append(f"{pid}:{cstr}")
    ans = "|".join(parts)
    print("Rec0 ans head:", ans[:120], "...")
    return ans

# --- Record 1: Overlapping Export ---
def solve_rec1(data):
    j = data[0]["json"]
    arr = [None] * 101
    for start, rot, frag in j["records"]:
        L = len(frag)
        for idx in range(L):
            val = frag[(idx - rot) % L]
            g = (start + idx) % 101
            if arr[g] is not None:
                assert arr[g] == val, f"Mismatch at {g}: {arr[g]} vs {val}"
            arr[g] = val
    ans = ",".join(str(arr[i]) for i in j["indices"])
    print("Rec1 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(7, [a0, a1])
