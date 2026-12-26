import json
import os
from sh_helper import load_csv, decrypt_page, PAGES_DIR

census, notebook, pages = load_csv()
with open(os.path.join(PAGES_DIR, "page_13.json")) as f:
    p13 = json.load(f)

data = p13["evidence"][0]["json"]
L_pref = data["left_preferences"]
R_pref = data["right_preferences"]
costs = data["costs"]
N = len(L_pref)

rank_L = [[0] * N for _ in range(N)]
rank_R = [[0] * N for _ in range(N)]
for i in range(N):
    for rk, j in enumerate(L_pref[i]):
        rank_L[i][j] = rk
    for rk, j in enumerate(R_pref[i]):
        rank_R[i][j] = rk

# Find all stable matchings via backtracking with pruning
# When assigning left i -> right j:
# 1. For every previously assigned left i' < i with partner j' = match_L[i']:
#    - Can (i', j) block? Only if rank_L[i'][j] < rank_L[i'][j'] AND rank_R[j][i'] < rank_R[j][i]
#    - Can (i, j') block? Only if rank_L[i][j'] < rank_L[i][j] AND rank_R[j'][i] < rank_R[j'][i']
match_L = [-1] * N
match_R = [-1] * N
stable_sols = []

def backtrack(i, used_r):
    if i == N:
        cost = sum(costs[l][match_L[l]] for l in range(N))
        stable_sols.append((cost, tuple(match_L)))
        return
    for j in range(N):
        if (used_r >> j) & 1:
            continue
        ok = True
        rL_ij = rank_L[i][j]
        rR_ji = rank_R[j][i]
        for i2 in range(i):
            j2 = match_L[i2]
            # Check blocking pair (i2, j)
            if rank_L[i2][j] < rank_L[i2][j2] and rank_R[j][i2] < rR_ji:
                ok = False
                break
            # Check blocking pair (i, j2)
            if rank_L[i][j2] < rL_ij and rank_R[j2][i] < rank_R[j2][i2]:
                ok = False
                break
        if ok:
            match_L[i] = j
            match_R[j] = i
            backtrack(i + 1, used_r | (1 << j))
            match_L[i] = -1
            match_R[j] = -1

backtrack(0, 0)
print(f"Found {len(stable_sols)} stable matchings")
stable_sols.sort()
for s in stable_sols[:5]:
    print(" ", s)

best_cost, best_vec = stable_sols[0]
# Full independent stability verification
inv = [0] * N
for i, j in enumerate(best_vec):
    inv[j] = i
for i in range(N):
    for j in range(N):
        if best_vec[i] != j:
            assert not (rank_L[i][j] < rank_L[i][best_vec[i]] and rank_R[j][i] < rank_R[j][inv[j]])

ans = f"{best_cost}|" + ",".join(str(x) for x in best_vec)
print("Page 13 answer:", ans)
p14_str = decrypt_page(notebook, pages, 14, ans)
with open(os.path.join(PAGES_DIR, "page_14.json"), "w") as f:
    f.write(p14_str)
print("\n=== PAGE 14 ===")
print(p14_str[:4000])
