import json, sys, hashlib
from collections import defaultdict
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(16)

# --- Record 0: Serial Operators ---
def solve_rec0(data):
    j = data[0]["json"]
    p = j["p"]
    by_op = defaultdict(list)
    for op, x, y in j["probes"]:
        by_op[op].append((x, y))
    ops = {}
    for op, pts in by_op.items():
        (x1, y1), (x2, y2) = pts[0], pts[1]
        a = ((y1 - y2) * pow((x1 - x2) % p, -1, p)) % p
        b = (y1 - a * x1) % p
        for x, y in pts:
            assert (a * x + b) % p == y
        ops[op] = (a, b)
    val = j["terminal"]
    for op in reversed(j["program"]):
        a, b = ops[op]
        val = ((val - b) * pow(a, -1, p)) % p
    ans = str(val)
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Serpentine Film ---
def solve_rec1(data):
    j = data[0]["json"]
    W = j["width"]
    alpha = j["alphabet"]
    grid = [None] * W
    for y, pixels, mask_x17 in j["rows"]:
        mask = mask_x17 ^ 17
        row = [px ^ mask for px in pixels]
        if y % 2 == 1:
            row.reverse()
        grid[y] = row
    flat = [v for row in grid for v in row]
    ans = "".join(alpha[flat[i]] for i in j["indices"])
    print("Rec1 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(16, [a0, a1])
