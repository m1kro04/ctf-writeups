import hashlib
import json
import os
import random
import struct
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_14.json")) as f:
    p14 = json.load(f)

data = p14["evidence"][0]["json"]
probes = data["probes"]
target = data["target"]
ans_sha = data["answer_sha256"]
print(f"Probes: {len(probes)}, target words: {len(target)}")

K = 33
# Each probe input as 33-bit mask: bit 0..31 = x bits, bit 32 = 1
x_masks = [x | (1 << 32) for x, _ in probes]

def solve_gf2(row_masks, rhs_bits):
    pivots = {}
    for m, b in zip(row_masks, rhs_bits):
        r = m | (b << K)
        while True:
            lhs = r & ((1 << K) - 1)
            if lhs == 0:
                if (r >> K) != 0:
                    return None
                break
            p = lhs.bit_length() - 1
            if p in pivots:
                r ^= pivots[p]
            else:
                pivots[p] = r
                break
    if len(pivots) < K:
        return None
    sol = 0
    for p in range(K):
        r = pivots[p]
        val = (r >> K) & 1
        val ^= ((r & ((1 << p) - 1)) & sol).bit_count() & 1
        if val:
            sol |= (1 << p)
    return sol

random.seed(99)
rows_M = []
c_bits = 0
for bit in range(32):
    ys = [(y >> bit) & 1 for _, y in probes]
    best_sol = None
    best_err = 10**9
    for it in range(500):
        idxs = random.sample(range(len(probes)), K)
        sol = solve_gf2([x_masks[i] for i in idxs], [ys[i] for i in idxs])
        if sol is None:
            continue
        err = sum(1 for i in range(len(probes)) if ((x_masks[i] & sol).bit_count() & 1) != ys[i])
        if err < best_err:
            best_err = err
            best_sol = sol
            if err <= 3:
                break
    assert best_sol is not None and best_err <= 5, f"bit {bit}: best_err={best_err}"
    rows_M.append(best_sol & ((1 << 32) - 1))
    if (best_sol >> 32) & 1:
        c_bits |= (1 << bit)

# Verify total probe errors == 17 (each 1 bit)
ham = {}
for x, y in probes:
    pred = c_bits
    for j in range(32):
        if (rows_M[j] & x).bit_count() & 1:
            pred ^= (1 << j)
    d = (pred ^ y).bit_count()
    ham[d] = ham.get(d, 0) + 1
print("Probe Hamming distances:", ham)
assert ham.get(1, 0) == 17 and set(ham.keys()) <= {0, 1}

# Invert 32x32 GF(2) matrix rows_M
aug = [rows_M[r] | (1 << (32 + r)) for r in range(32)]
for col in range(32):
    piv = None
    for r in range(col, 32):
        if (aug[r] >> col) & 1:
            piv = r
            break
    assert piv is not None, "Matrix singular!"
    aug[col], aug[piv] = aug[piv], aug[col]
    for r in range(32):
        if r != col and ((aug[r] >> col) & 1):
            aug[r] ^= aug[col]
inv_M = [aug[r] >> 32 for r in range(32)]

# Decode target words
out_bytes = bytearray()
for y in target:
    yc = y ^ c_bits
    x = 0
    for i in range(32):
        if (inv_M[i] & yc).bit_count() & 1:
            x |= (1 << i)
    # Forward check
    chk = c_bits
    for j in range(32):
        if (rows_M[j] & x).bit_count() & 1:
            chk ^= (1 << j)
    assert chk == y
    out_bytes.extend(struct.pack("<I", x))

msg = out_bytes.decode("ascii")
print("Message:", msg)
assert hashlib.sha256(msg.encode("utf-8")).hexdigest() == ans_sha

p15_str = decrypt_page(notes, 15, msg)
with open(os.path.join(PAGES_DIR, "page_15.json"), "w") as f:
    f.write(p15_str)
print("\n=== PAGE 15 ===")
print(p15_str[:4000])
