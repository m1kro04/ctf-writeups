import json
import os
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_04.json")) as f:
    p4 = json.load(f)

data = p4["evidence"][0]["json"]
W, H = data["width"], data["height"]
holes = {tuple(h) for h in data["holes"]}
pieces = data["pieces"]
anchors = {k: tuple(v) for k, v in data["anchors"].items()}

print(f"Board {W}x{H}, holes={len(holes)}, pieces={len(pieces)}, sum_piece_cells={sum(len(v) for v in pieces.values())}, non_holes={W*H - len(holes)}")
assert sum(len(v) for v in pieces.values()) == W * H - len(holes)

# Generate all 8 dihedral orientations of a piece
def orientations(cells):
    orients = set()
    pts = [tuple(c) for c in cells]
    for refl in (1, -1):
        cur = [(x, y * refl) for x, y in pts]
        for _ in range(4):
            mnx = min(x for x, _ in cur)
            mny = min(y for _, y in cur)
            norm = tuple(sorted((x - mnx, y - mny) for x, y in cur))
            orients.add(norm)
            cur = [(-y, x) for x, y in cur]
    return sorted(orients)

# Cell index helper (0..W*H-1)
def cbit(x, y):
    return 1 << (y * W + x)

valid_cells = {(x, y) for x in range(W) for y in range(H)} - holes
full_mask = 0
for x, y in valid_cells:
    full_mask |= cbit(x, y)

# For each piece, generate all valid placements that contain its anchor and don't hit holes or other anchors
other_anchors_map = {}
for pid in pieces:
    other_anchors_map[pid] = {anchors[q] for q in pieces if q != pid}

placements = {}  # pid -> list of (mask, tuple_of_cells)
for pid, cells in pieces.items():
    ax, ay = anchors[pid]
    others = other_anchors_map[pid]
    seen_masks = set()
    plist = []
    for ori in orientations(cells):
        for ox, oy in ori:
            dx, dy = ax - ox, ay - oy
            placed = [(x + dx, y + dy) for x, y in ori]
            if all((px, py) in valid_cells and (px, py) not in others for px, py in placed):
                m = 0
                for px, py in placed:
                    m |= cbit(px, py)
                if m not in seen_masks:
                    seen_masks.add(m)
                    plist.append((m, tuple(placed)))
    placements[pid] = plist

print("Placement counts per piece:", {k: len(v) for k, v in sorted(placements.items())})

# Backtracking exact cover (choose piece or uncovered cell with fewest options)
pids = sorted(pieces.keys())
# Represent state as remaining pids & covered_mask
sols = []

def backtrack(rem_pids, covered, chosen):
    if not rem_pids:
        if covered == full_mask:
            sols.append(dict(chosen))
        return
    # Filter available placements for each remaining piece
    best_pid = None
    best_opts = None
    avail = {}
    for pid in rem_pids:
        opts = [pl for pl in placements[pid] if (pl[0] & covered) == 0]
        if not opts:
            return
        avail[pid] = opts
        if best_opts is None or len(opts) < len(best_opts):
            best_opts = opts
            best_pid = pid

    # Also check cell coverage: every uncovered valid cell must be coverable by at least one remaining placement
    union_cov = covered
    for opts in avail.values():
        for m, _ in opts:
            union_cov |= m
    if union_cov != full_mask:
        return

    # Check if any uncovered cell can be covered by only 1 placement (unit propagation)
    # Branch on best_pid
    next_rem = [p for p in rem_pids if p != best_pid]
    for m, cells in best_opts:
        chosen[best_pid] = cells
        backtrack(next_rem, covered | m, chosen)
        del chosen[best_pid]

backtrack(pids, 0, {})
print("Solutions found:", len(sols))
assert len(sols) == 1
sol = sols[0]

# Test both sort orders: (y, x) ["row then column" where x=col, y=row] and (x, y) ["row then column" where x=row, y=col]
for label, keyfn in [("sort_yx (x=col,y=row)", lambda p: (p[1], p[0])), ("sort_xy (x=row,y=col)", lambda p: (p[0], p[1]))]:
    parts = []
    for pid in pids:
        scells = sorted(sol[pid], key=keyfn)
        parts.append(pid + ":" + ",".join(f"{x}.{y}" for x, y in scells))
    ans = "|".join(parts)
    try:
        p5_str = decrypt_page(notebook, pages, 5, ans)
        print(f"SUCCESS with {label}!")
        print("Page 4 answer:", ans[:120] + "...")
        with open(os.path.join(PAGES_DIR, "page_05.json"), "w") as f:
            f.write(p5_str)
        print("\n=== PAGE 5 ===")
        print(p5_str[:4000])
        break
    except Exception as e:
        print(f"Failed with {label}: {e}")
