import json
import os
import random
import zlib
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_11.json")) as f:
    p11 = json.load(f)

data = p11["evidence"][0]["json"]
examples = data["examples"]
ct = data["ciphertext"]
target_crc = data["crc32"]
print(f"Examples: {len(examples)}, ct len: {len(ct)}")

# Monomials of degree <= 2 on 8 bits: [1, x0..x7, x_i*x_j for i<j] -> 37 monomials
def monomial_mask(x):
    bits = [(x >> i) & 1 for i in range(8)]
    m = 1  # bit 0 is constant 1
    idx = 1
    for i in range(8):
        if bits[i]:
            m |= (1 << idx)
        idx += 1
    for i in range(8):
        for j in range(i + 1, 8):
            if bits[i] and bits[j]:
                m |= (1 << idx)
            idx += 1
    return m

K = 37
all_masks = [monomial_mask(x) for x in range(256)]
ex_masks = [all_masks[x] for x, _ in examples]

def solve_gf2(row_masks, rhs_bits):
    # row_masks: list of K-bit ints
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
        # XOR with already-solved lower bits
        val ^= ((r & ((1 << p) - 1)) & sol).bit_count() & 1
        if val:
            sol |= (1 << p)
    return sol

random.seed(123)
bit_anfs = []
for bit in range(8):
    ys = [(y >> bit) & 1 for _, y in examples]
    best_sol = None
    best_err = 10**9
    for it in range(500):
        idxs = random.sample(range(len(examples)), K)
        sol = solve_gf2([ex_masks[i] for i in idxs], [ys[i] for i in idxs])
        if sol is None:
            continue
        err = sum(1 for i in range(len(examples)) if ((ex_masks[i] & sol).bit_count() & 1) != ys[i])
        if err < best_err:
            best_err = err
            best_sol = sol
            if err <= 10:
                break
    print(f"bit {bit}: best_err={best_err}/{len(examples)}")
    assert best_sol is not None
    bit_anfs.append(best_sol)

# Build permutation table 0..255
perm = []
for x in range(256):
    mx = all_masks[x]
    y = 0
    for bit in range(8):
        if (mx & bit_anfs[bit]).bit_count() & 1:
            y |= (1 << bit)
    perm.append(y)

assert len(set(perm)) == 256, f"Not a permutation! unique={len(set(perm))}"

# Check Hamming errors on examples
ham_counts = {}
for x, y in examples:
    d = (perm[x] ^ y).bit_count()
    ham_counts[d] = ham_counts.get(d, 0) + 1
print("Example Hamming distances:", ham_counts)

inv_perm = [0] * 256
for x, y in enumerate(perm):
    inv_perm[y] = x

pt_bytes = bytes(inv_perm[c] for c in ct)
crc = zlib.crc32(pt_bytes) & 0xFFFFFFFF
print("Plaintext:", pt_bytes, "CRC:", crc, "target:", target_crc)
assert crc == target_crc

ans = pt_bytes.decode("ascii") + "|" + bytes(perm).hex()
print("Page 11 answer:", ans[:120] + "...")
p12_str = decrypt_page(notes, 12, ans)
with open(os.path.join(PAGES_DIR, "page_12.json"), "w") as f:
    f.write(p12_str)
print("\n=== PAGE 12 ===")
print(p12_str[:4000])
