import os
import hashlib
import json
import struct
import numpy as np
from collections import defaultdict

base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brick")
c = np.load(f"{base}/comb.npy")
y0, x0 = 72, 56
raw_stones = [c[y0+24*r:y0+24*(r+1), x0+24*col:x0+24*(col+1)] for r in range(10) for col in range(10)]

def d4_transforms(arr):
    res = []
    for k in range(4):
        r = np.rot90(arr, k)
        res.append(r)
        res.append(np.fliplr(r))
    return res

def hamming_encode(val11):
    bits = [0] * 16
    data_pos = [3,5,6,7,9,10,11,12,13,14,15]
    for i, pos in enumerate(data_pos):
        bits[pos] = (val11 >> i) & 1
    for p in [1, 2, 4, 8]:
        par = 0
        for pos in range(1, 16):
            if pos != p and (pos & p):
                par ^= bits[pos]
        bits[p] = par
    return np.array(bits[1:], dtype=np.int16)

codebook = [0, 3, 5, 6, 8, 11, 13, 14, 17]
cb_cws = {v: hamming_encode(v) for v in codebook}

stones = []
for idx, st in enumerate(raw_stones):
    frame = np.concatenate([st[2, 2:22], st[21, 2:22], st[2:22, 2], st[2:22, 21]])
    bg = int(np.bincount(frame).argmax())
    edges_all = np.concatenate([st[0, :], st[23, :], st[:, 0], st[:, 23]])
    dot = [int(v) for v in np.unique(edges_all) if v != bg][0]
    tr = [t for t in d4_transforms(st) if t[22, 1] == bg and t[22, 22] == dot][0]
    c3, c2, c1, c0 = int(tr[1,1]), int(tr[1,22]), int(tr[22,22]), int(tr[22,1])
    inv_map = np.zeros(4, dtype=np.int16)
    inv_map[c0] = 0; inv_map[c1] = 1; inv_map[c2] = 2; inv_map[c3] = 3
    can = inv_map[tr]

    edge_vecs = [can[0, 4:19], can[4:19, 0], can[23, 4:19], can[4:19, 23]] # N=0, W=1, S=2, E=3
    cands = []
    for ev in edge_vecs:
        cs = frozenset(v for v, cw in cb_cws.items() if int(np.sum(ev != cw)) <= 2)
        cands.append(cs)

    core = can[4:20, 4:20].flatten()
    b = bytearray()
    for i in range(0, 256, 4):
        b.append((int(core[i]) << 6) | (int(core[i+1]) << 4) | (int(core[i+2]) << 2) | int(core[i+3]))
    ser = struct.unpack(">H", b[:2])[0]
    costs = struct.unpack(">4H", b[2:10])
    receipt = bytes(b[10:])
    stones.append({"idx": idx, "cands": cands, "ser": ser, "costs": costs, "receipt": receipt})

# Check duplicate signatures
by_sig = defaultdict(list)
for s in stones:
    by_sig[tuple(s["cands"])].append(s["idx"])
dups = {k: v for k, v in by_sig.items() if len(v) > 1}
print("Duplicate exact-cand signatures:", len(dups))
for k, v in dups.items():
    print(" ", [[sorted(x) for x in k]], "->", v)

# Classify stones: pos 0 = stone 99, pos 1..62 = 54/54 ASCII, pos 63 = partial ASCII (35 bytes ending in '}}'), pos 64..99 = binary
pure_ascii = set()
partial_ascii = set()
binary_stones = set()
for s in stones:
    idx = s["idx"]
    rec = s["receipt"]
    if idx == 99:
        continue
    pr_all = sum(32 <= b < 127 for b in rec)
    pr_35 = sum(32 <= b < 127 for b in rec[:35])
    if pr_all == 54:
        pure_ascii.add(idx)
    elif pr_35 == 35:
        partial_ascii.add(idx)
        print("Partial ASCII stone:", idx, "cands:", [sorted(x) for x in s["cands"]], "rec[:40]:", repr(rec[:40]))
    else:
        binary_stones.add(idx)
print(f"pure_ascii={len(pure_ascii)}, partial_ascii={len(partial_ascii)}, binary={len(binary_stones)}")

int_cands = [[s["cands"][d] - {0} for d in range(4)] for s in stones]
can_WE = [set() for _ in range(100)]
can_NS = [set() for _ in range(100)]
for i in range(100):
    for j in range(100):
        if i == j: continue
        if int_cands[i][3] & int_cands[j][1]: can_WE[i].add(j)
        if int_cands[i][2] & int_cands[j][0]: can_NS[i].add(j)

def is_compat_cell(s_idx, r, col):
    pos = r * 10 + col
    if pos == 0:
        if s_idx != 99: return False
    elif 1 <= pos <= 62:
        if s_idx not in pure_ascii: return False
    elif pos == 63:
        if s_idx not in partial_ascii: return False
    else:
        if s_idx not in binary_stones: return False
    cs = stones[s_idx]["cands"]
    if r == 0:
        if 0 not in cs[0]: return False
    else:
        if cs[0] == {0}: return False
    if col == 0:
        if 0 not in cs[1]: return False
    else:
        if cs[1] == {0}: return False
    if r == 9:
        if 0 not in cs[2]: return False
    else:
        if cs[2] == {0}: return False
    if col == 9:
        if 0 not in cs[3]: return False
    else:
        if cs[3] == {0}: return False
    return True

cell_domain = [[set(i for i in range(100) if is_compat_cell(i, r, col)) for col in range(10)] for r in range(10)]
print("Filtered cell domain sizes:")
for r in range(10):
    print(" ", [len(cell_domain[r][col]) for col in range(10)])

# Find ALL seam-valid solutions!
grid = [[-1] * 10 for _ in range(10)]
used = [False] * 100
solutions = []
nodes = 0

def solve_all(placed):
    global nodes
    nodes += 1
    if placed == 100:
        solutions.append([row[:] for row in grid])
        return
    best_rc = None
    best_cands = None
    for r in range(10):
        for col in range(10):
            if grid[r][col] != -1: continue
            cand_set = cell_domain[r][col]
            if r > 0 and grid[r-1][col] != -1: cand_set = cand_set & can_NS[grid[r-1][col]]
            if col > 0 and grid[r][col-1] != -1: cand_set = cand_set & can_WE[grid[r][col-1]]
            dn = grid[r+1][col] if r < 9 else -1
            rt = grid[r][col+1] if col < 9 else -1
            cands = [s for s in cand_set if not used[s] and (dn == -1 or dn in can_NS[s]) and (rt == -1 or rt in can_WE[s])]
            if not cands: return
            if best_cands is None or len(cands) < len(best_cands):
                best_cands = cands
                best_rc = (r, col)
                if len(best_cands) == 1: break
        if best_cands is not None and len(best_cands) == 1: break
    r, col = best_rc
    for s in best_cands:
        grid[r][col] = s
        used[s] = True
        solve_all(placed + 1)
        used[s] = False
        grid[r][col] = -1

solve_all(0)
print(f"Total seam+ASCII solutions: {len(solutions)} (nodes={nodes})")

valid_walls = []
for sol_idx, sol in enumerate(solutions):
    raw_rec = b"".join(stones[sol[r][col]]["receipt"] for r in range(10) for col in range(10))
    rec_len = struct.unpack(">H", raw_rec[:2])[0]
    rec_text = raw_rec[2:2+rec_len].decode("ascii")
    try:
        rec_obj = json.loads(rec_text)
    except Exception:
        continue
    serials = [stones[sol[r][col]]["ser"] for r in range(10) for col in range(10)]
    ser_json = json.dumps(serials, separators=(",", ":")).encode("ascii")
    sha = hashlib.sha256(ser_json).hexdigest()
    if sha == rec_obj.get("wall_sha256"):
        print(f"EXACT WALL_SHA256 MATCH at solution {sol_idx}!")
        valid_walls.append((sol, rec_obj, rec_text))

print(f"Total exact wall_sha256 matches: {len(valid_walls)}")
if valid_walls:
    sol, rec_obj, rec_text = valid_walls[0]
    for r in range(10):
        print(" ", [f"{sol[r][col]:2d}" for col in range(10)])
    print("\nFULL RECEIPT JSON:")
    print(json.dumps(rec_obj, indent=2))
    with open(f"{base}/wall_solution.json", "w") as f:
        json.dump({"grid": sol, "receipt": rec_obj}, f, indent=2)
elif solutions:
    print("No sha match yet; printing first valid JSON solution:")
    for sol_idx, sol in enumerate(solutions):
        raw_rec = b"".join(stones[sol[r][col]]["receipt"] for r in range(10) for col in range(10))
        rec_len = struct.unpack(">H", raw_rec[:2])[0]
        rec_text = raw_rec[2:2+rec_len].decode("ascii")
        try:
            rec_obj = json.loads(rec_text)
            print(f"Solution {sol_idx} parsed as JSON! wall_sha256={rec_obj.get('wall_sha256')}")
            print(rec_text)
            break
        except Exception:
            pass
