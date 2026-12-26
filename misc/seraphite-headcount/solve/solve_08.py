import json
import os
import zlib
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_08.json")) as f:
    p8 = json.load(f)

data = p8["evidence"][0]["json"]
W = data["width"]
N = W * W
known = {int(k): v for k, v in data["known"].items()}
unknowns = [i for i in range(N) if i not in known]
unk_idx = {cell: i for i, cell in enumerate(unknowns)}
K = len(unknowns)

rows = []
for eq in data["parities"]:
    mask = 0
    rhs = eq["parity"]
    for c in eq["cells"]:
        if c in known:
            rhs ^= known[c]
        else:
            mask |= (1 << unk_idx[c])
    rows.append(mask | (rhs << K))

pivots = {}
for r in rows:
    while True:
        lhs = r & ((1 << K) - 1)
        if lhs == 0:
            assert (r >> K) == 0
            break
        p = lhs.bit_length() - 1
        if p in pivots:
            r ^= pivots[p]
        else:
            pivots[p] = r
            break

assert len(pivots) == K
sol = [0] * K
for p in range(K):
    r = pivots[p]
    val = (r >> K) & 1
    for j in range(p):
        if (r >> j) & 1:
            val ^= sol[j]
    sol[p] = val

grid = [known[i] if i in known else sol[unk_idx[i]] for i in range(N)]
ans = "".join(str(b) for b in grid)
print("Page 8 answer:", ans)

p9_str = decrypt_page(notebook, pages, 9, ans)
with open(os.path.join(PAGES_DIR, "page_09.json"), "w") as f:
    f.write(p9_str)
print("\n=== PAGE 9 ===")
print(p9_str[:4000])
