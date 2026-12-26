import hashlib
import json
import os
from collections import Counter, defaultdict
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_20.json")) as f:
    p20 = json.load(f)

data = p20["evidence"][0]["json"]
P = data["p"]
probes = data["probes"]
prog = data["program"]
term = data["terminal"]
ans_sha = data["answer_sha256"]

by_let = defaultdict(list)
for lbl, x, y in probes:
    by_let[lbl].append((x, y))

maps = {}
for lbl in sorted(by_let):
    pts = by_let[lbl]
    votes = Counter()
    for i in range(len(pts)):
        x1, y1 = pts[i]
        for j in range(i + 1, len(pts)):
            x2, y2 = pts[j]
            if x1 == x2:
                continue
            a = ((y2 - y1) * pow((x2 - x1) % P, -1, P)) % P
            b = (y1 - a * x1) % P
            votes[(a, b)] += 1
    (a, b), cnt = votes.most_common(1)[0]
    exact = sum(1 for x, y in pts if (a * x + b) % P == y)
    print(f"  {lbl}: a={a}, b={b} (exact {exact}/{len(pts)})")
    assert a != 0
    maps[lbl] = (a, b)

cur = term
for lbl in reversed(prog):
    a, b = maps[lbl]
    cur = ((cur - b) * pow(a, -1, P)) % P

# Forward verify
chk = cur
for lbl in prog:
    a, b = maps[lbl]
    chk = (a * chk + b) % P
assert chk == term

ans = str(cur)
print("Page 20 answer:", ans)
assert hashlib.sha256(ans.encode()).hexdigest() == ans_sha

flag = decrypt_page(notes, 21, ans)
print("\n=== PAGE 21 (FINAL FLAG) ===")
print(flag)
