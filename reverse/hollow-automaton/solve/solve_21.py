import json, sys, hashlib
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(21)

# --- Record 0: Feedback Cell ---
def solve_rec0(data):
    j = data[0]["json"]
    p = j["p"]
    probes = j["probes"] # [S, inp, S_next]
    s1, i1, n1 = probes[0]
    s2, i2, n2 = probes[1]
    det = (s1 * i2 - s2 * i1) % p
    inv_det = pow(det, -1, p)
    a = ((n1 * i2 - n2 * i1) * inv_det) % p
    b = ((s1 * n2 - s2 * n1) * inv_det) % p
    for s, inp, nxt in probes:
        assert (a * s + b * inp) % p == nxt
    inv_a = pow(a, -1, p)
    cur = j["terminal"]
    for inp in reversed(j["inputs"]):
        cur = ((cur - b * inp) * inv_a) % p
    ans = str(cur)
    print("Rec0 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

# --- Record 1: Mutual Preference ---
def solve_rec1(data):
    j = data[0]["json"]
    lp = j["left_preferences"]
    rp = j["right_preferences"]
    costs = j["costs"]
    N = len(lp)
    lrank = [[0]*N for _ in range(N)]
    rrank = [[0]*N for _ in range(N)]
    for l in range(N):
        for rk, r in enumerate(lp[l]):
            lrank[l][r] = rk
    for r in range(N):
        for rk, l in enumerate(rp[r]):
            rrank[r][l] = rk

    match_l = [-1] * N
    match_r = [-1] * N
    stable_sols = []

    def dfs(l):
        if l == N:
            c = sum(costs[i][match_l[i]] for i in range(N))
            stable_sols.append((c, tuple(match_l)))
            return
        for r in range(N):
            if match_r[r] != -1:
                continue
            # Check stability against all already matched l' < l:
            # 1) Does l prefer r' = match_l[l'] over r, AND does r' prefer l over l'?
            # 2) Does l' prefer r over r' = match_l[l'], AND does r prefer l' over l?
            ok = True
            for lp_ in range(l):
                rp_ = match_l[lp_]
                if lrank[l][rp_] < lrank[l][r] and rrank[rp_][l] < rrank[rp_][lp_]:
                    ok = False
                    break
                if lrank[lp_][r] < lrank[lp_][rp_] and rrank[r][lp_] < rrank[r][l]:
                    ok = False
                    break
            if ok:
                match_l[l] = r
                match_r[r] = l
                dfs(l + 1)
                match_l[l] = -1
                match_r[r] = -1

    dfs(0)
    print(f"Rec1 stable matchings count: {len(stable_sols)}")
    stable_sols.sort()
    best_cost, best_vec = stable_sols[0]
    ans = f"{best_cost}|" + ",".join(map(str, best_vec))
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(21, [a0, a1])
