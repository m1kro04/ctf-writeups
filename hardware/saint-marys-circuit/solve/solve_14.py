import heapq
import json
import os
import zlib
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_14")

# --- Puzzle 0: Clockwork Labyrinth ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0 = json.load(f)[0]["json"]

grid = p0["rows"]
H = len(grid)
W = len(grid[0])
TIME_LIMIT = p0["time_limit"]

start_pos = None
goal_pos = None
for r in range(H):
    for c in range(W):
        if grid[r][c] == "S":
            start_pos = (r, c)
        elif grid[r][c] == "X":
            goal_pos = (r, c)

# kd_state: 3 base-3 digits (a, b, c): 0=unpicked, 1=holding key, 2=door open
# Encode as a*9 + b*3 + c (0..26), goal kd_state = 26 (2,2,2)
KEY_IDX = {"a": 0, "b": 1, "c": 2}
DOOR_IDX = {"A": 0, "B": 1, "C": 2}
SW_BIT = {"1": 1, "2": 2, "3": 4, "4": 8}
POW3 = (9, 3, 1)

MOVES = [
    ("D", 1, 0),
    ("L", 0, -1),
    ("R", 0, 1),
    ("U", -1, 0),
]

# Dijkstra keyed by (time, path_str)
# State: (r, c, kd, sw, t_mod5)
# Actually, let's check if pushing strings into heapq is fast enough;
# we can keep dist[state] = (time, path_str) and prune if time > TIME_LIMIT
start_state = (start_pos[0], start_pos[1], 0, 0, 0)
best = {start_state: (0, "")}
pq = [(0, "", start_state)]

ans0 = None
while pq:
    t, path, st = heapq.heappop(pq)
    if (t, path) != best[st]:
        continue
    r, c, kd, sw, tm5 = st
    if (r, c) == goal_pos:
        ans0 = f"{t}|{path}"
        print(f"Found P0: time={t}, len={len(path)}, path={path}")
        break

    # Try W (wait)
    nt = t + 1
    if nt <= TIME_LIMIT:
        nst = (r, c, kd, sw, nt % 5)
        ncand = (nt, path + "W")
        prev = best.get(nst)
        if prev is None or ncand < prev:
            best[nst] = ncand
            heapq.heappush(pq, (nt, path + "W", nst))

    # Try orthogonal moves
    for ch_m, dr, dc in MOVES:
        nr, nc = r + dr, c + dc
        if not (0 <= nr < H and 0 <= nc < W):
            continue
        cell = grid[nr][nc]
        if cell == "#":
            continue
        cost = 3 if cell == "~" else 1
        nt = t + cost
        if nt > TIME_LIMIT:
            continue
        nkd = kd
        nsw = sw

        if cell == "!":
            if sw != 15:
                continue
        elif cell == "%":
            if (sw & 5) != 5:
                continue
        elif cell == "?":
            if (nt % 5) not in (0, 1):
                continue
        elif cell == "X":
            if kd != 26 or sw != 15:
                continue
        elif cell in KEY_IDX:
            idx = KEY_IDX[cell]
            digit = (kd // POW3[idx]) % 3
            if digit == 0:
                nkd = kd + POW3[idx]
        elif cell in DOOR_IDX:
            idx = DOOR_IDX[cell]
            digit = (kd // POW3[idx]) % 3
            if digit == 0:
                continue
            elif digit == 1:
                nkd = kd + POW3[idx]
        elif cell in SW_BIT:
            nsw = sw ^ SW_BIT[cell]

        nst = (nr, nc, nkd, nsw, nt % 5)
        npath = path + ch_m
        ncand = (nt, npath)
        prev = best.get(nst)
        if prev is None or ncand < prev:
            best[nst] = ncand
            heapq.heappush(pq, (nt, npath, nst))

assert ans0 is not None

# --- Puzzle 1: Unwritten Parities ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1 = json.load(f)[0]["json"]

W1 = p1["width"]
N1 = W1 * W1
known = {int(k): int(v) for k, v in p1["known"].items()}
unknowns = [i for i in range(N1) if i not in known]
unk_idx = {cell: i for i, cell in enumerate(unknowns)}
U = len(unknowns)
print(f"P1: total={N1}, known={len(known)}, unknowns={U}")

# Build GF(2) linear system for unknowns
pivots = {}
for eq in p1["parities"]:
    mask = 0
    rhs = eq["parity"]
    for cell in eq["cells"]:
        if cell in known:
            rhs ^= known[cell]
        else:
            mask |= (1 << unk_idx[cell])
    row = mask | (rhs << U)
    for col in range(U):
        if (row >> col) & 1:
            if col in pivots:
                row ^= pivots[col]
            else:
                pivots[col] = row
                break
    else:
        assert ((row >> U) & 1) == 0, "Inconsistent parity system!"

assert len(pivots) == U, f"Underdetermined: rank {len(pivots)} < {U}"
sol = 0
for col in range(U - 1, -1, -1):
    row = pivots[col]
    val = (row >> U) & 1
    higher = (row & ((1 << U) - 1)) ^ (1 << col)
    if (higher & sol).bit_count() & 1:
        val ^= 1
    if val:
        sol |= (1 << col)

img = []
for i in range(N1):
    if i in known:
        img.append(str(known[i]))
    else:
        img.append(str((sol >> unk_idx[i]) & 1))

ans1 = "".join(img)
crc1 = zlib.crc32(ans1.encode("ascii")) & 0xffffffff
print(f"P1 crc match: {crc1 == p1['checksum']} ({crc1} vs {p1['checksum']})")
assert crc1 == p1["checksum"]

submit_answer(14, f"{ans0}\n{ans1}")
