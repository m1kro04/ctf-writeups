import json
import os
import zlib
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_10.json")) as f:
    p10 = json.load(f)

data = p10["evidence"][0]["json"]
W = data["width"]
N = W * W
known = {int(k): v for k, v in data["known"].items()}
unknowns = [i for i in range(N) if i not in known]
unk_idx = {cell: i for i, cell in enumerate(unknowns)}
K = len(unknowns)
print(f"W={W}, N={N}, known={len(known)}, unknowns={K}, parities={len(data['parities'])}, keys={list(data.keys())}")

# Build GF(2) rows as bitmasks: bits 0..K-1 are coefficients, bit K is RHS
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

# Gaussian elimination
pivots = {}
for r in rows:
    while True:
        lhs = r & ((1 << K) - 1)
        if lhs == 0:
            assert (r >> K) == 0, "Inconsistent GF(2) system!"
            break
        p = lhs.bit_length() - 1
        if p in pivots:
            r ^= pivots[p]
        else:
            pivots[p] = r
            break

print(f"Rank: {len(pivots)} / {K}")
assert len(pivots) == K

# Back-substitute
sol = [0] * K
for p in range(K):
    r = pivots[p]
    val = (r >> K) & 1
    for j in range(p):
        if (r >> j) & 1:
            val ^= sol[j]
    sol[p] = val

grid = [known[i] if i in known else sol[unk_idx[i]] for i in range(N)]

# Verify all parities
for eq in data["parities"]:
    x = 0
    for c in eq["cells"]:
        x ^= grid[c]
    assert x == eq["parity"]

bits_str = "".join(str(b) for b in grid)
crc = zlib.crc32(bits_str.encode("ascii")) & 0xFFFFFFFF
print("CRC:", crc, "expected:", data.get("crc32"))
if "crc32" in data:
    assert crc == data["crc32"]

ans = bits_str
print("Page 10 answer:", ans)
p11_str = decrypt_page(notes, 11, ans)
with open(os.path.join(PAGES_DIR, "page_11.json"), "w") as f:
    f.write(p11_str)
print("\n=== PAGE 11 ===")
print(p11_str[:4000])
