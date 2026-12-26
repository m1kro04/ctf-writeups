import json
import os
import random
import zlib
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_10.json")) as f:
    p10 = json.load(f)

data = p10["evidence"][0]["json"]
examples = data["examples"]
ct = data["ciphertext"]
target_crc = data["crc32"]

def monomial_mask(x):
    bits = [(x >> i) & 1 for i in range(8)]
    m = 1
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

random.seed(7)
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
    bit_anfs.append(best_sol)

perm = []
for x in range(256):
    mx = all_masks[x]
    y = 0
    for bit in range(8):
        if (mx & bit_anfs[bit]).bit_count() & 1:
            y |= (1 << bit)
    perm.append(y)
assert len(set(perm)) == 256

inv_perm = [0] * 256
for x, y in enumerate(perm):
    inv_perm[y] = x

pt_bytes = bytes(inv_perm[c] for c in ct)
assert (zlib.crc32(pt_bytes) & 0xFFFFFFFF) == target_crc

ans = pt_bytes.decode("ascii") + "|" + bytes(perm).hex()
print("Page 10 answer:", ans[:100] + "...")
p11_str = decrypt_page(notebook, pages, 11, ans)
with open(os.path.join(PAGES_DIR, "page_11.json"), "w") as f:
    f.write(p11_str)
print("\n=== PAGE 11 ===")
print(p11_str[:4000])
