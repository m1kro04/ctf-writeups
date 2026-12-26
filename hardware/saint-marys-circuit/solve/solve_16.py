import hashlib
import json
import os
import random
import zlib
from harness import SCRATCH, submit_answer

REC_DIR = os.path.join(SCRATCH, "rec_16")

# --- Puzzle 0: Nonlinear Parity ---
with open(os.path.join(REC_DIR, "puzzle_0_data.json")) as f:
    p0 = json.load(f)[0]["json"]

W = p0["width"]
examples = p0["examples"]
N = len(examples)

# Build monomial feature vectors (37 bits): const, 8 linear, 28 quadratic
def feat_vec(x):
    bits = [(x >> i) & 1 for i in range(W)]
    v = 1  # bit 0 = constant 1
    idx = 1
    for i in range(W):
        if bits[i]:
            v |= (1 << idx)
        idx += 1
    for i in range(W):
        for j in range(i + 1, W):
            if bits[i] and bits[j]:
                v |= (1 << idx)
            idx += 1
    return v

NVARS = 1 + W + W * (W - 1) // 2
assert NVARS == 37
feats = [feat_vec(x) for x, _ in examples]

def solve_gf2(rows, rhs, nvars):
    mat = [r | (b << nvars) for r, b in zip(rows, rhs)]
    pivots = {}
    for row in mat:
        for col in range(nvars):
            if (row >> col) & 1:
                if col in pivots:
                    row ^= pivots[col]
                else:
                    pivots[col] = row
                    break
        else:
            if (row >> nvars) & 1:
                return None
    if len(pivots) < nvars:
        return None
    sol = 0
    for col in range(nvars - 1, -1, -1):
        row = pivots[col]
        val = (row >> nvars) & 1
        higher = (row & ((1 << nvars) - 1)) ^ (1 << col)
        if (higher & sol).bit_count() & 1:
            val ^= 1
        if val:
            sol |= (1 << col)
    return sol

rng = random.Random(16)
anf_masks = []
for k in range(W):
    yk = [(y >> k) & 1 for _, y in examples]
    best = None
    for _ in range(500):
        idxs = rng.sample(range(N), NVARS)
        sol = solve_gf2([feats[i] for i in idxs], [yk[i] for i in idxs], NVARS)
        if sol is None:
            continue
        errs = sum(1 for i in range(N) if ((feats[i] & sol).bit_count() & 1) != yk[i])
        if best is None or errs < best[0]:
            best = (errs, sol)
        if errs <= 10:
            break
    print(f"Bit {k}: errs={best[0]}/{N}")
    anf_masks.append(best[1])

# Build full 0..255 permutation table
perm_table = []
for x in range(256):
    fv = feat_vec(x)
    y = 0
    for k in range(W):
        if (fv & anf_masks[k]).bit_count() & 1:
            y |= (1 << k)
    perm_table.append(y)

assert len(set(perm_table)) == 256, "Not a bijection!"
inv_table = [0] * 256
for x, y in enumerate(perm_table):
    inv_table[y] = x

# Verify how many examples had 0, 1, or >1 bit errors
err_dist = {}
for x, y in examples:
    d = (perm_table[x] ^ y).bit_count()
    err_dist[d] = err_dist.get(d, 0) + 1
print("P0 example bit error distribution:", err_dist)

pt_bytes = bytes(inv_table[c] for c in p0["ciphertext"])
crc0 = zlib.crc32(pt_bytes) & 0xffffffff
print(f"P0 msg: {pt_bytes.decode('ascii')}, crc match: {crc0 == p0['crc32']}")
assert crc0 == p0["crc32"]

ans0 = f"{pt_bytes.decode('ascii')}|{bytes(perm_table).hex()}"

# --- Puzzle 1: Serial Operators ---
with open(os.path.join(REC_DIR, "puzzle_1_data.json")) as f:
    p1 = json.load(f)[0]["json"]

P1 = p1["p"]
by_ch = {}
for ch, x, y in p1["probes"]:
    by_ch.setdefault(ch, []).append((x, y))

ops = {}
for ch, plist in sorted(by_ch.items()):
    # Solve from first pair with distinct x
    x1, y1 = plist[0]
    x2, y2 = next((x, y) for x, y in plist[1:] if x != x1)
    a = ((y1 - y2) * pow((x1 - x2) % P1, -1, P1)) % P1
    b = (y1 - a * x1) % P1
    assert all((a * x + b) % P1 == y for x, y in plist)
    ops[ch] = (a, b)
    print(f"P1 {ch}: x -> {a}*x + {b}")

val = p1["terminal"]
for ch in reversed(p1["program"]):
    a, b = ops[ch]
    val = ((val - b) * pow(a, -1, P1)) % P1

# Verify forward
chk = val
for ch in p1["program"]:
    a, b = ops[ch]
    chk = (a * chk + b) % P1
assert chk == p1["terminal"]

ans1 = str(val)
h1 = hashlib.sha256(ans1.encode("utf-8")).hexdigest()
print("P1 ans:", ans1, "sha256 match:", h1 == p1["answer_sha256"])
assert h1 == p1["answer_sha256"]

submit_answer(16, f"{ans0}\n{ans1}")
