import heapq
import json
import os
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_02.json")) as f:
    p2 = json.load(f)

grid = p2["evidence"][0]["json"]["rows"]
time_limit = p2["evidence"][0]["json"]["time_limit"]
R = len(grid)
C = len(grid[0])

start = goal = None
for r in range(R):
    for c in range(C):
        if grid[r][c] == "S":
            start = (r, c)
        elif grid[r][c] == "X":
            goal = (r, c)

print(f"Grid {R}x{C}, start={start}, goal={goal}, time_limit={time_limit}")
# Verify all special chars
chars = set("".join(grid))
print("Chars in grid:", sorted(chars))

# Encode kd state as k0 + 3*k1 + 9*k2 (0..26), where 0=uncollected, 1=held, 2=door opened
# Goal requires kd == 26 (2+6+18) and sw == 15 (0b1111)
KEY_IDX = {"a": 0, "b": 1, "c": 2}
DOOR_IDX = {"A": 0, "B": 1, "C": 2}
SW_BIT = {"1": 1, "2": 2, "3": 4, "4": 8}
POW3 = (1, 3, 9)

# Moves in lexicographic order: D, L, R, U, W
MOVES = [
    ("D", 1, 0),
    ("L", 0, -1),
    ("R", 0, 1),
    ("U", -1, 0),
    ("W", 0, 0),
]

# State: (r, c, kd, sw, t_mod5) -> integer pack
# Pack: ((((r * C + c) * 27 + kd) * 16 + sw) * 5 + t_mod5)
def pack(r, c, kd, sw, tm):
    return ((((r * C + c) * 27 + kd) * 16 + sw) * 5 + tm)

sr, sc = start
start_state = pack(sr, sc, 0, 0, 0)
best_t = {}
best_p = {}
best_t[start_state] = 0
best_p[start_state] = ""

# Heap of (time, path_str, r, c, kd, sw)
pq = [(0, "", sr, sc, 0, 0)]
ans = None

while pq:
    t, path, r, c, kd, sw = heapq.heappop(pq)
    if t > time_limit:
        break
    st = pack(r, c, kd, sw, t % 5)
    if best_t.get(st, 10**9) < t or (best_t.get(st) == t and best_p[st] < path):
        continue
    if (r, c) == goal:
        ans = f"{t}|{path}"
        print("FOUND:", ans)
        break

    for ch, dr, dc in MOVES:
        if ch == "W":
            nt = t + 1
            if nt > time_limit:
                continue
            nst = pack(r, c, kd, sw, nt % 5)
            np = path + "W"
            bt = best_t.get(nst)
            if bt is None or nt < bt or (nt == bt and np < best_p[nst]):
                best_t[nst] = nt
                best_p[nst] = np
                heapq.heappush(pq, (nt, np, r, c, kd, sw))
            continue

        nr, nc = r + dr, c + dc
        cell = grid[nr][nc]
        if cell == "#":
            continue
        cost = 3 if cell == "~" else 1
        nt = t + cost
        if nt > time_limit:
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
            val = (kd // POW3[idx]) % 3
            if val == 0:
                nkd = kd + POW3[idx]
        elif cell in DOOR_IDX:
            idx = DOOR_IDX[cell]
            val = (kd // POW3[idx]) % 3
            if val == 0:
                continue
            elif val == 1:
                nkd = kd + POW3[idx]
        elif cell in SW_BIT:
            nsw = sw ^ SW_BIT[cell]

        nst = pack(nr, nc, nkd, nsw, nt % 5)
        np = path + ch
        bt = best_t.get(nst)
        if bt is None or nt < bt or (nt == bt and np < best_p[nst]):
            best_t[nst] = nt
            best_p[nst] = np
            heapq.heappush(pq, (nt, np, nr, nc, nkd, nsw))

assert ans is not None
p3_str = decrypt_page(notes, 3, ans)
with open(os.path.join(PAGES_DIR, "page_03.json"), "w") as f:
    f.write(p3_str)
print("\n=== PAGE 3 ===")
print(p3_str[:4000])
