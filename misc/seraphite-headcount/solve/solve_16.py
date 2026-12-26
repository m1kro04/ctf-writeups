import hashlib
import json
import os
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_16.json")) as f:
    p16 = json.load(f)

data = p16["evidence"][0]["json"]
W = data["weights"]
target_sum = data["sum"]
target_chk = data["check"]
ans_sha = data["answer_sha256"]
N = len(W)
assert N == 34
cubes = [(i + 1) ** 3 for i in range(N)]

HALF = N // 2  # 17

# Build left table using DP (1 << 17 = 131072 states)
# w_L[m], c_L[m], k_L[m]
size_L = 1 << HALF
w_L = [0] * size_L
c_L = [0] * size_L
k_L = [0] * size_L
for b in range(HALF):
    bit = 1 << b
    wb = W[b]
    cb = cubes[b]
    for m in range(bit):
        w_L[m | bit] = w_L[m] + wb
        c_L[m | bit] = c_L[m] + cb
        k_L[m | bit] = k_L[m] + 1

left_map = {}
for m in range(size_L):
    km = k_L[m]
    if km <= 15:
        key = (km, w_L[m], c_L[m])
        left_map[key] = m

# Right half
R_len = N - HALF
size_R = 1 << R_len
w_R = [0] * size_R
c_R = [0] * size_R
k_R = [0] * size_R
for b in range(R_len):
    bit = 1 << b
    wb = W[HALF + b]
    cb = cubes[HALF + b]
    for m in range(bit):
        w_R[m | bit] = w_R[m] + wb
        c_R[m | bit] = c_R[m] + cb
        k_R[m | bit] = k_R[m] + 1

sols = []
for m in range(size_R):
    need_k = 15 - k_R[m]
    if 0 <= need_k <= HALF:
        key = (need_k, target_sum - w_R[m], target_chk - c_R[m])
        if key in left_map:
            full_mask = left_map[key] | (m << HALF)
            idxs = [i for i in range(N) if (full_mask >> i) & 1]
            sols.append(idxs)

print("Solutions:", sols)
assert len(sols) == 1
idxs = sols[0]
assert len(idxs) == 15
assert sum(W[i] for i in idxs) == target_sum
assert sum((i + 1) ** 3 for i in idxs) == target_chk

ans = ",".join(str(i) for i in idxs)
print("Page 16 answer:", ans)
assert hashlib.sha256(ans.encode()).hexdigest() == ans_sha

p17_str = decrypt_page(notebook, pages, 17, ans)
with open(os.path.join(PAGES_DIR, "page_17.json"), "w") as f:
    f.write(p17_str)
print("\n=== PAGE 17 ===")
print(p17_str[:4000])
