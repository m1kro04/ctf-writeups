import json, struct, hashlib, hmac
import numpy as np
from scipy.sparse import csc_matrix
from scipy.optimize import milp, LinearConstraint, Bounds

out_dir = "/home/mikro/.gemini/antigravity/brain/cd0299d2-f577-44b5-ba70-6946f83a4d0b/scratch/drawer"

with open(f"{out_dir}/drwr_payload.json") as f:
    meta = json.load(f)
with open(f"{out_dir}/grids.json") as f:
    grids = json.load(f)
with open(f"{out_dir}/inner_raw.bin", "rb") as f:
    raw = f.read()

A, B, C = grids
# 1. Verify grid_sha256
s_grids = json.dumps(grids, separators=(",", ":"), ensure_ascii=True)
h_grids = hashlib.sha256(s_grids.encode("ascii")).hexdigest()
print(f"grid_sha256: {h_grids} match={h_grids == meta['grid_sha256']}")
assert h_grids == meta["grid_sha256"], "grid_sha256 mismatch!"

# 2. Load original gA, gB, gC, mA, mB, mC, rel
ln, = struct.unpack(">H", raw[4:6])
rest = raw[6+ln:]
gA = [[0]*16 for _ in range(16)]
gB = [[0]*16 for _ in range(16)]
gC = [[0]*16 for _ in range(16)]
mA = [[0]*16 for _ in range(16)]
mB = [[0]*16 for _ in range(16)]
mC = [[0]*16 for _ in range(16)]
RL = [[0]*16 for _ in range(16)]
for k in range(256):
    r, c = divmod(k, 16)
    gp, ma, mb, mc, rl = struct.unpack_from(">HHHHB", rest, k * 9)
    gA[r][c] = (gp >> 8) & 15
    gB[r][c] = (gp >> 4) & 15
    gC[r][c] = gp & 15
    mA[r][c], mB[r][c], mC[r][c], RL[r][c] = ma, mb, mc, rl

# Verify orthogonality & mod-13
for name, X, Y in [("AB", A, B), ("BC", B, C), ("AC", A, C)]:
    assert len({(X[r][c], Y[r][c]) for r in range(16) for c in range(16)}) == 256, f"Not ortho {name}"
for r in range(16):
    for c in range(16):
        a, b, cv = A[r][c], B[r][c], C[r][c]
        assert (3*a + 5*b + 7*cv + a*b + b*cv + cv*a) % 13 == RL[r][c]
print("All MOLS-3 + mod-13 constraints verified!")

# 3. Solve minimum-cost transversal via HiGHS MILP (256 binary vars, 128 exact-1 constraints)
costs = np.zeros(256, dtype=np.float64)
rows_sp = []
cols_sp = []
for r in range(16):
    for c in range(16):
        k = r * 16 + c
        a, b, cv = A[r][c], B[r][c], C[r][c]
        ga, gb, gc = gA[r][c], gB[r][c], gC[r][c]
        ma, mb, mc = mA[r][c], mB[r][c], mC[r][c]
        cost = ((ma*131 + mb*137 + mc*149 + ga*73 + gb*193 + gc*211) ^ (r*257 + c*19 + a*37 + b*41 + cv*43)) % 65521
        costs[k] = cost
        cons = [
            0*16 + r,
            1*16 + c,
            2*16 + ga,
            3*16 + gb,
            4*16 + gc,
            5*16 + a,
            6*16 + b,
            7*16 + cv,
        ]
        for con in cons:
            rows_sp.append(con)
            cols_sp.append(k)

A_mat = csc_matrix((np.ones(len(rows_sp)), (rows_sp, cols_sp)), shape=(128, 256))
ones = np.ones(128)
res = milp(
    c=costs,
    integrality=np.ones(256),
    bounds=Bounds(0, 1),
    constraints=LinearConstraint(A_mat, ones, ones),
)
print("Transversal MILP:", res.status, res.message, "obj:", res.fun, "expected:", meta["minimum_cost"])
assert res.success
sel_k = [k for k in range(256) if res.x[k] > 0.5]
assert len(sel_k) == 16
tot = sum(int(costs[k]) for k in sel_k)
print("Exact integer total cost:", tot)
assert tot == meta["minimum_cost"]

trans = []
for k in sorted(sel_k): # ascending row order since k = r*16 + c and 1 cell per row!
    r, c = divmod(k, 16)
    trans.append([r, c, A[r][c], B[r][c], C[r][c], gA[r][c], gB[r][c], gC[r][c]])

print("Transversal:", trans)

# 4. Decrypt sealed envelope!
material = [A, B, C, trans]
mat_bytes = json.dumps(material, separators=(",", ":"), ensure_ascii=True).encode("ascii")
key = hashlib.sha256(mat_bytes).digest()
ct = bytes.fromhex(meta["sealed"]["ciphertext"])
ks = bytearray()
ctr = 0
while len(ks) < len(ct):
    ks.extend(hmac.new(key, struct.pack(">I", ctr), hashlib.sha256).digest())
    ctr += 1
pt = bytes(a ^ b for a, b in zip(ct, ks))
h_pt = hashlib.sha256(pt).hexdigest()
print(f"Plaintext sha256: {h_pt} match={h_pt == meta['sealed']['sha256']}")
assert h_pt == meta["sealed"]["sha256"]

with open(f"{out_dir}/sealed_decrypted.txt", "wb") as f:
    f.write(pt)
print("\n=== DECRYPTED SEALED PAYLOAD ===")
print(pt.decode("utf-8", errors="replace"))
