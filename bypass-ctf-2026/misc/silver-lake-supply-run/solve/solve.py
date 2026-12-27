import base64
import hashlib
import heapq
import hmac
import itertools
import json
import os
import re
import struct
import zlib
from collections import defaultdict, deque
from fractions import Fraction

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Silver_Lake_Supply_Run.txt")
BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "silver_lake")
DOCKETS_DIR = os.path.join(BASE, "dockets")
os.makedirs(DOCKETS_DIR, exist_ok=True)

MOD = 1000000007

def load_src():
    with open(SRC, "r") as f:
        return json.load(f)

def canonical_json(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=True)

def decrypt_docket(entry, prev_result):
    key = hashlib.sha256(canonical_json(prev_result).encode("ascii")).digest()
    nonce = bytes.fromhex(entry["nonce"])
    ct = bytes.fromhex(entry["ciphertext"])
    stream = bytearray()
    ctr = 0
    while len(stream) < len(ct):
        blk = hashlib.blake2s(nonce + struct.pack(">I", ctr), key=key, digest_size=32).digest()
        stream.extend(blk)
        ctr += 1
    pt = bytes(a ^ b for a, b in zip(ct, stream[:len(ct)]))
    got_digest = hashlib.sha256(pt).hexdigest()
    if got_digest != entry["digest"]:
        raise ValueError(f"Digest mismatch on docket {entry['number']}: got {got_digest}, expected {entry['digest']}")
    return pt.decode("utf-8")

def decrypt_archive(sealed, token):
    desc = sealed["descriptor"]
    key = hashlib.sha256(token.encode("ascii")).digest()
    nonce = bytes.fromhex(desc["nonce"])
    ct = base64.b64decode(sealed["data"])
    stream = bytearray()
    ctr = 0
    while len(stream) < len(ct):
        stream.extend(hmac.new(key, nonce + struct.pack(">I", ctr), hashlib.sha256).digest())
        ctr += 1
    raw = zlib.decompress(bytes(a ^ b for a, b in zip(ct, stream[:len(ct)])))
    assert hashlib.sha256(raw).hexdigest() == desc["sha256"]
    return raw

# --- SOLVERS ---

def solve_two_couriers(data):
    grid = data["grid"]
    R, C = len(grid), len(grid[0])
    T = R + C - 2
    # dp[(r1, r2)] = (max_val, count)
    dp = {(0, 0): (grid[0][0], 1)}
    for t in range(1, T + 1):
        ndp = {}
        r_lo = max(0, t - (C - 1))
        r_hi = min(R - 1, t)
        for r1 in range(r_lo, r_hi + 1):
            c1 = t - r1
            if grid[r1][c1] is None:
                continue
            for r2 in range(r_lo, r_hi + 1):
                c2 = t - r2
                if grid[r2][c2] is None:
                    continue
                if t < T and r1 == r2:
                    continue
                best = -1
                cnt = 0
                for pr1 in (r1 - 1, r1):
                    for pr2 in (r2 - 1, r2):
                        st = dp.get((pr1, pr2))
                        if st is None:
                            continue
                        v, k = st
                        if v > best:
                            best, cnt = v, k
                        elif v == best:
                            cnt = (cnt + k) % MOD
                if best >= 0:
                    add = grid[r1][c1] if r1 == r2 else (grid[r1][c1] + grid[r2][c2])
                    ndp[(r1, r2)] = (best + add, cnt)
        dp = ndp
    ans_val, ans_cnt = dp[(R - 1, R - 1)]
    return [ans_val, ans_cnt]

def solve_rooted_stores(data):
    parent = data["parent"]
    cost = data["cost"]
    value = data["value"]
    B = data["budget"]
    n = len(parent)
    ch = [[] for _ in range(n)]
    for i in range(1, n):
        ch[parent[i]].append(i)
    NEG = -10**18
    def dfs(u):
        dp = [NEG] * (B + 1)
        if cost[u] <= B:
            dp[cost[u]] = value[u]
        for v in ch[u]:
            cv_dp = dfs(v)
            ndp = list(dp)
            for cu in range(B + 1):
                if dp[cu] == NEG:
                    continue
                du = dp[cu]
                for cv in range(B + 1 - cu):
                    if cv_dp[cv] != NEG:
                        nv = du + cv_dp[cv]
                        if nv > ndp[cu + cv]:
                            ndp[cu + cv] = nv
            dp = ndp
        return dp
    dp0 = dfs(0)
    best_v = max(dp0)
    best_c = next(c for c, v in enumerate(dp0) if v == best_v)
    return [best_v, best_c]

def solve_fuel_voucher(data, spec):
    tank = data["tank"]
    stations = {int(k): v for k, v in data["stations"].items()}
    adj = defaultdict(list)
    max_node = 0
    for u, v, dt, df in data["edges"]:
        adj[u].append((v, dt, df))
        max_node = max(max_node, u, v)
    m = re.search(r"node (\d+) is the destination", spec)
    dest = int(m.group(1)) if m else max_node

    INF = 10**18
    dist = {}
    pq = [(0, 0, tank, 0)]
    dist[(0, tank, 0)] = 0
    while pq:
        t, u, f, used = heapq.heappop(pq)
        if t > dist[(u, f, used)]:
            continue
        for v, dt, df in adj[u]:
            if f >= df:
                st = (v, f - df, used)
                nt = t + dt
                if nt < dist.get(st, INF):
                    dist[st] = nt
                    heapq.heappush(pq, (nt, v, f - df, used))
        if u in stations and f < tank:
            r = stations[u]
            st = (u, f + 1, used)
            nt = t + r
            if nt < dist.get(st, INF):
                dist[st] = nt
                heapq.heappush(pq, (nt, u, f + 1, used))
            if used == 0:
                st2 = (u, tank, 1)
                nt2 = t + 1
                if nt2 < dist.get(st2, INF):
                    dist[st2] = nt2
                    heapq.heappush(pq, (nt2, u, tank, 1))

    best_t = min(t for (u, f, used), t in dist.items() if u == dest)
    best_f = max(f for (u, f, used), t in dist.items() if u == dest and t == best_t)
    return [best_t, best_f]

def solve_departures(data, spec):
    m = re.search(r"Start at node (\d+) at minute (\d+), destination (\d+)", spec)
    start, t0, dest = int(m.group(1)), int(m.group(2)), int(m.group(3))
    adj = defaultdict(list)
    for u, v, dur, phase, period in data["edges"]:
        adj[u].append((v, dur, phase, period))
    INF = 10**18
    dist = {(start, 0): t0}
    pq = [(t0, start, 0)]
    while pq:
        t, u, used = heapq.heappop(pq)
        if t > dist[(u, used)]:
            continue
        for v, dur, phase, period in adj[u]:
            w = (phase - t) % period
            nt = t + w + dur
            if nt < dist.get((v, used), INF):
                dist[(v, used)] = nt
                heapq.heappush(pq, (nt, v, used))
            if used == 0:
                nt2 = t + dur
                if nt2 < dist.get((v, 1), INF):
                    dist[(v, 1)] = nt2
                    heapq.heappush(pq, (nt2, v, 1))
    d0 = dist.get((dest, 0), INF)
    d1 = dist.get((dest, 1), INF)
    best = min(d0, d1)
    return [best, 0 if d0 == best else 1]

def solve_alternating_checkpoints(data, spec):
    m = re.search(r"Start (\d+), finish (\d+)", spec)
    start, finish = int(m.group(1)), int(m.group(2))
    req = data["required"]
    req_bit = {v: (1 << i) for i, v in enumerate(req)}
    full = (1 << len(req)) - 1
    adj = defaultdict(list)
    for u, v, cost, color in data["edges"]:
        adj[u].append((v, cost, color))
    INF = 10**18
    init_mask = req_bit.get(start, 0)
    dist = {(start, init_mask, -1): 0}
    pq = [(0, start, init_mask, -1)]
    while pq:
        d, u, mask, lc = heapq.heappop(pq)
        if d > dist[(u, mask, lc)]:
            continue
        if u == finish and mask == full:
            return d
        for v, cost, color in adj[u]:
            if color == lc:
                continue
            nmask = mask | req_bit.get(v, 0)
            st = (v, nmask, color)
            nd = d + cost
            if nd < dist.get(st, INF):
                dist[st] = nd
                heapq.heappush(pq, (nd, v, nmask, color))
    raise RuntimeError("No path found")

def solve_packing_list(data, spec):
    A, B = data["A"], data["B"]
    n, m = len(A), len(B)
    INF = 10**18
    cost = [[INF] * (m + 1) for _ in range(n + 1)]
    cnt = [[0] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0
    cnt[0][0] = 1
    for i in range(n + 1):
        for j in range(m + 1):
            c = cost[i][j]
            k = cnt[i][j]
            if c == INF:
                continue
            def upd(ni, nj, nc):
                if nc < cost[ni][nj]:
                    cost[ni][nj] = nc
                    cnt[ni][nj] = k
                elif nc == cost[ni][nj]:
                    cnt[ni][nj] = (cnt[ni][nj] + k) % MOD
            if i + 1 <= n:
                upd(i + 1, j, c + 3)
            if j + 1 <= m:
                upd(i, j + 1, c + 3)
            if i + 2 <= n:
                upd(i + 2, j, c + 5)
            if j + 2 <= m:
                upd(i, j + 2, c + 5)
            if i + 1 <= n and j + 1 <= m:
                upd(i + 1, j + 1, c + (0 if A[i] == B[j] else 4))
            if i + 2 <= n and j + 2 <= m and A[i] != A[i + 1] and A[i] == B[j + 1] and A[i + 1] == B[j]:
                upd(i + 2, j + 2, c + 2)
    return [cost[n][m], cnt[n][m]]

def solve_weekly_inventory(data, spec):
    cap = data["capacity"]
    demand = data["demand"]
    price = data["unit_price"]
    setup = data["setup"]
    hold = data["holding"]
    limit = data["limit"]
    T = len(demand)
    dp = [None] * (cap + 1)
    dp[0] = (0, ())
    for t in range(T - 1, -1, -1):
        ndp = [None] * (cap + 1)
        for s in range(cap + 1):
            best = None
            for q in range(limit[t] + 1):
                s1 = s + q
                if s1 > cap:
                    break
                s2 = s1 - demand[t]
                if s2 < 0 or s2 > cap or dp[s2] is None:
                    continue
                c = (setup[t] if q > 0 else 0) + q * price[t] + s2 * hold[t] + dp[s2][0]
                cand = (c, (q,) + dp[s2][1])
                if best is None or cand < best:
                    best = cand
            ndp[s] = best
        dp = ndp
    return [dp[0][0], list(dp[0][1])]

def solve_marked_bridge(data, spec):
    edges = data["edges"]
    red_req = data["red_required"]
    n = max(max(u, v) for u, v, _, _ in edges) + 1
    reds = [i for i, e in enumerate(edges) if e[3] == 1]
    blues = [i for i, e in enumerate(edges) if e[3] == 0]
    need_b = (n - 1) - red_req
    best = None
    for rc in itertools.combinations(reds, red_req):
        # Quick cycle check on red subset
        p = list(range(n))
        def find(x):
            while p[x] != x:
                p[x] = p[p[x]]
                x = p[x]
            return x
        ok = True
        rcost = 0
        for ei in rc:
            u, v, c, _ = edges[ei]
            ru, rv = find(u), find(v)
            if ru == rv:
                ok = False
                break
            p[ru] = rv
            rcost += c
        if not ok:
            continue
        p0 = tuple(p)
        for bc in itertools.combinations(blues, need_b):
            p2 = list(p0)
            def find2(x):
                while p2[x] != x:
                    p2[x] = p2[p2[x]]
                    x = p2[x]
                return x
            ok2 = True
            tot = rcost
            for ei in bc:
                u, v, c, _ = edges[ei]
                ru, rv = find2(u), find2(v)
                if ru == rv:
                    ok2 = False
                    break
                p2[ru] = rv
                tot += c
            if not ok2:
                continue
            cand = (tot, tuple(sorted(rc + bc)))
            if best is None or cand < best:
                best = cand
    return [best[0], list(best[1])]

def solve_crew_assignment(data, spec):
    scores = data["scores"]
    cg = data["crew_group"]
    jt = data["job_type"]
    quota = data["quota"]
    n = len(scores)
    # Backwards DP: mask = jobs used by crews 0..i-1 (popcount(mask) == i), m = matches used by crews 0..i-1
    # Wait: even cleaner, iterate i from n-1 down to 0, where mask = set of jobs STILL AVAILABLE for crews i..n-1 (size n-i)
    # and rem = matches still needed among crews i..n-1.
    by_pc = [[] for _ in range(n + 1)]
    for mask in range(1 << n):
        by_pc[mask.bit_count()].append(mask)
    dp = {0: {0: (0, ())}}
    for sz in range(1, n + 1):
        i = n - sz
        ndp = {}
        row = scores[i]
        cgi = cg[i]
        for mask in by_pc[sz]:
            cur_map = {}
            mm = mask
            while mm:
                lsb = mm & -mm
                j = lsb.bit_length() - 1
                mm ^= lsb
                sc = row[j]
                if sc is None:
                    continue
                is_m = 1 if cgi == jt[j] else 0
                sub = dp.get(mask ^ lsb)
                if not sub:
                    continue
                for rem_sub, (v_sub, tup_sub) in sub.items():
                    rem = rem_sub + is_m
                    if rem > quota:
                        continue
                    v = sc + v_sub
                    tup = (j,) + tup_sub
                    prev = cur_map.get(rem)
                    if prev is None or v > prev[0] or (v == prev[0] and tup < prev[1]):
                        cur_map[rem] = (v, tup)
            if cur_map:
                ndp[mask] = cur_map
        dp = ndp
    ans_v, ans_tup = dp[(1 << n) - 1][quota]
    return [ans_v, list(ans_tup)]

def solve_crate_order(data, spec):
    init = tuple(data["initial"])
    target = tuple(sorted(init))
    pc = data["position_cost"]
    pen = data["penalty"]
    n = len(init)
    dist = {init: (0, ())}
    pq = [(0, (), init)]
    while pq:
        c, path, st = heapq.heappop(pq)
        if (c, path) > dist[st]:
            continue
        if st == target:
            return [c, list(path)]
        lst = list(st)
        for i in range(n - 1):
            a, b = lst[i], lst[i + 1]
            nc = c + pc[i] + pen[a][b]
            lst[i], lst[i + 1] = b, a
            nst = tuple(lst)
            lst[i], lst[i + 1] = a, b
            nkey = (nc, path + (i,))
            old = dist.get(nst)
            if old is None or nkey < old:
                dist[nst] = nkey
                heapq.heappush(pq, (nc, nkey[1], nst))
    raise RuntimeError("No sort path")

def solve_quarantine_camps(data, spec):
    grid = data["grid"]
    R, C = len(grid), len(grid[0])
    valid_masks = [m for m in range(1 << C) if (m & (m >> 1)) == 0]
    dp = {0: (0, 1)}
    for r in range(R):
        row = grid[r]
        avail = 0
        for c in range(C):
            if row[c] is not None:
                avail |= (1 << c)
        ndp = {}
        for m in valid_masks:
            if (m & ~avail) != 0:
                continue
            rs = sum(row[c] for c in range(C) if (m >> c) & 1)
            best = -1
            cnt = 0
            for pm, (pv, pk) in dp.items():
                if (pm & m) == 0:
                    if pv > best:
                        best, cnt = pv, pk
                    elif pv == best:
                        cnt = (cnt + pk) % MOD
            if best >= 0:
                ndp[m] = (best + rs, cnt)
        dp = ndp
    best = max(v for v, _ in dp.values())
    tot_cnt = sum(k for v, k in dp.values() if v == best) % MOD
    return [best, tot_cnt]

def solve_secure_perimeter(data, spec):
    edges = data["edges"]
    sa = set(data["side_a"])
    sb = set(data["side_b"])
    n = max(max(u, v) for u, v, _ in edges) + 1
    half = n // 2
    free = [i for i in range(n) if i not in sa and i not in sb]
    need = half - len(sa)
    best = None
    for comb in itertools.combinations(free, need):
        A = sa | set(comb)
        cost = sum(w for u, v, w in edges if (u in A) != (v in A))
        cand = (cost, tuple(sorted(A)))
        if best is None or cand < best:
            best = cand
    return [best[0], list(best[1])]

def solve_inventory_ledger(data, spec):
    arr = [x % MOD for x in data["initial"]]
    out = []
    for op in data["operations"]:
        if op[0] == "affine":
            _, l, r, a, b = op
            for i in range(l, r):
                arr[i] = (a * arr[i] + b) % MOD
        else:
            _, l, r = op
            s1 = 0
            s2 = 0
            for i in range(l, r):
                v = arr[i]
                s1 = (s1 + v) % MOD
                s2 = (s2 + v * v) % MOD
            out.append([s1, s2])
    return out

def solve_repair_crews(data, spec):
    jobs = data["jobs"]
    cooldown = data["cooldown"]
    by_crew = defaultdict(list)
    for s, e, v, c in jobs:
        by_crew[c].append((s, e, v))
    total = 0
    for c, jlist in by_crew.items():
        cd = cooldown[c]
        jlist.sort(key=lambda x: (x[1], x[0]))
        m = len(jlist)
        dp = [0] * (m + 1)
        for i in range(1, m + 1):
            s, e, v = jlist[i - 1]
            # find last j < i with jlist[j-1][1] + cd <= s
            p = 0
            for j in range(i - 1, 0, -1):
                if jlist[j - 1][1] + cd <= s:
                    p = j
                    break
            dp[i] = max(dp[i - 1], dp[p] + v)
        total += dp[m]
    return total

def solve_sparse_alignment(data, spec):
    A, B, mat = data["A"], data["B"], data["matrix"]
    n, m = len(A), len(B)
    words = {"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12}
    K = 9
    mk = re.search(r"exactly (\w+) ordered", spec)
    if mk:
        w = mk.group(1).lower()
        K = int(w) if w.isdigit() else words[w]
    NEG = -10**18
    # dp[k][i][j] = max score picking k pairs from A[i:] and B[j:]
    dp = [[[0] * (m + 3) for _ in range(n + 3)] for _ in range(K + 1)]
    for k in range(1, K + 1):
        for i in range(n + 3):
            for j in range(m + 3):
                dp[k][i][j] = NEG
        cur = dp[k]
        prv = dp[k - 1]
        for i in range(n - 1, -1, -1):
            ai = mat[A[i]]
            ci = cur[i]
            ci1 = cur[i + 1]
            pi2 = prv[i + 2]
            for j in range(m - 1, -1, -1):
                best = ci1[j]
                if ci[j + 1] > best:
                    best = ci[j + 1]
                if pi2[j + 2] != NEG:
                    v = ai[B[j]] + pi2[j + 2]
                    if v > best:
                        best = v
                ci[j] = best
    best_score = dp[K][0][0]
    pairs = []
    ci, cj, rem, tgt = 0, 0, K, best_score
    while rem > 0:
        found = False
        for i in range(ci, n):
            ai = mat[A[i]]
            pi2 = dp[rem - 1][i + 2]
            for j in range(cj, m):
                if pi2[j + 2] != NEG and ai[B[j]] + pi2[j + 2] == tgt:
                    pairs.append([i, j])
                    tgt -= ai[B[j]]
                    ci, cj = i + 2, j + 2
                    rem -= 1
                    found = True
                    break
            if found:
                break
        assert found
    return [best_score, pairs]

def solve_dormant_register(data, spec):
    p = data["p"]
    A = data["A"]
    b = data["b"]
    S = data["initial"]
    steps = data["steps"]
    n = len(S)
    m = n + 1
    M = [[0] * m for _ in range(m)]
    for i in range(n):
        for j in range(n):
            M[i][j] = A[i][j] % p
        M[i][n] = b[i] % p
    M[n][n] = 1

    def mat_mul(X, Y):
        Z = [[0] * m for _ in range(m)]
        for i in range(m):
            xi = X[i]
            zi = Z[i]
            for k in range(m):
                xik = xi[k]
                if xik:
                    yk = Y[k]
                    for j in range(m):
                        zi[j] = (zi[j] + xik * yk[j]) % p
        return Z

    R = [[1 if i == j else 0 for j in range(m)] for i in range(m)]
    base = M
    e = steps
    while e > 0:
        if e & 1:
            R = mat_mul(R, base)
        base = mat_mul(base, base)
        e >>= 1
    v = [x % p for x in S] + [1]
    res = [sum(R[i][j] * v[j] for j in range(m)) % p for i in range(n)]
    return res

def solve_alternating_departures(data, spec):
    cls = data["classes"]
    n = len(cls)
    pre = [0] * n
    for u, v in data["precedence"]:
        pre[v] |= (1 << u)
    # dp maps (mask, last_class) -> count
    dp = {(0, -1): 1}
    for _ in range(n):
        ndp = defaultdict(int)
        for (mask, lc), cnt in dp.items():
            for v in range(n):
                if not ((mask >> v) & 1) and cls[v] != lc and (mask & pre[v]) == pre[v]:
                    key = (mask | (1 << v), cls[v])
                    ndp[key] = (ndp[key] + cnt) % MOD
        dp = ndp
    return sum(dp.values()) % MOD

def solve_convoy_grouping(data, spec):
    w = data["weights"]
    tp = data["types"]
    G = data["groups"]
    n = len(w)
    gcost = [[0] * (n + 1) for _ in range(n)]
    for l in range(n):
        s = 0
        mx = 0
        seen = set()
        for r in range(l + 1, n + 1):
            s += w[r - 1]
            if w[r - 1] > mx:
                mx = w[r - 1]
            seen.add(tp[r - 1])
            gcost[l][r] = s + 4 * len(seen) + mx
    INF = 10**18
    dp = [INF] * (n + 1)
    for i in range(n):
        dp[i] = gcost[i][n]
    for k in range(2, G + 1):
        ndp = [INF] * (n + 1)
        for i in range(n - k + 1):
            best = INF
            for r in range(i + 1, n - k + 2):
                v = gcost[i][r] if gcost[i][r] > dp[r] else dp[r]
                if v < best:
                    best = v
            ndp[i] = best
        dp = ndp
    M = dp[0]
    # Now build boolean reachability with threshold M and greedily pick lex-smallest ends
    can = [[False] * (n + 1) for _ in range(G + 1)]
    can[0][n] = True
    for k in range(1, G + 1):
        for i in range(n - k + 1):
            for r in range(i + 1, n - k + 2):
                if gcost[i][r] <= M and can[k - 1][r]:
                    can[k][i] = True
                    break
    ends = []
    cur = 0
    for rem in range(G, 0, -1):
        for r in range(cur + 1, n - rem + 2):
            if gcost[cur][r] <= M and can[rem - 1][r]:
                ends.append(r)
                cur = r
                break
    return [M, ends]

def solve_fifteen_day_watch(data, spec):
    ivs = data["intervals"]
    n = len(ivs)
    m_days = re.search(r"every day 0\.\.(\d+)", spec)
    max_day = int(m_days.group(1)) if m_days else max(e for _, e, _ in ivs) - 1
    full = (1 << (max_day + 1)) - 1
    words = {"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8}
    mk = re.search(r"exactly (\w+) distinct", spec)
    K = 5
    if mk:
        w = mk.group(1).lower()
        K = int(w) if w.isdigit() else words[w]
    masks = [((1 << (e - s)) - 1) << s for s, e, _ in ivs]
    costs = [c for _, _, c in ivs]
    suf = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        suf[i] = suf[i + 1] | masks[i]
    best = [10**18, None]
    chosen = []
    def dfs(idx, rem, cov, cur_c):
        if cur_c > best[0]:
            return
        if rem == 0:
            if cov == full:
                tup = tuple(chosen)
                if cur_c < best[0] or (cur_c == best[0] and tup < best[1]):
                    best[0] = cur_c
                    best[1] = tup
            return
        if idx + rem > n:
            return
        if (cov | suf[idx]) != full:
            return
        # Include idx
        chosen.append(idx)
        dfs(idx + 1, rem - 1, cov | masks[idx], cur_c + costs[idx])
        chosen.pop()
        # Exclude idx
        dfs(idx + 1, rem, cov, cur_c)
    dfs(0, K, 0, 0)
    return [best[0], list(best[1])]

def solve_tree_registers(data, spec):
    par = data["parent"]
    vals = list(data["values"])
    n = len(par)
    depth = [0] * n
    for i in range(n):
        d, cur = 0, i
        while par[cur] != -1:
            cur = par[cur]
            d += 1
        depth[i] = d
    out = []
    for op in data["operations"]:
        if op[0] == "set":
            _, u, v = op
            vals[u] = v
        else:
            _, u, v = op
            nodes = []
            while depth[u] > depth[v]:
                nodes.append(u); u = par[u]
            while depth[v] > depth[u]:
                nodes.append(v); v = par[v]
            while u != v:
                nodes.append(u); nodes.append(v)
                u = par[u]; v = par[v]
            nodes.append(u)
            vs = [vals[x] for x in nodes]
            out.append([sum(vs), max(vs)])
    return out

def solve_shelter_approach(data, spec):
    grid = data["grid"]
    T = data["turns"]
    R, C = len(grid), len(grid[0])
    NEG = -10**18
    # dp[r][c][d][t] = (val, cnt)
    dp_v = [[[[NEG] * (T + 1) for _ in range(2)] for _ in range(C)] for _ in range(R)]
    dp_c = [[[[0] * (T + 1) for _ in range(2)] for _ in range(C)] for _ in range(R)]
    if R > 1 and grid[1][0] is not None:
        dp_v[1][0][0][0] = grid[0][0] + grid[1][0]
        dp_c[1][0][0][0] = 1
    if C > 1 and grid[0][1] is not None:
        dp_v[0][1][1][0] = grid[0][0] + grid[0][1]
        dp_c[0][1][1][0] = 1
    for r in range(R):
        for c in range(C):
            if grid[r][c] is None:
                continue
            for d in range(2):
                for t in range(T + 1):
                    v = dp_v[r][c][d][t]
                    k = dp_c[r][c][d][t]
                    if v == NEG:
                        continue
                    for nd, dr, dc in ((0, 1, 0), (1, 0, 1)):
                        nr, nc = r + dr, c + dc
                        if nr >= R or nc >= C or grid[nr][nc] is None:
                            continue
                        nt = t + (1 if nd != d else 0)
                        if nt > T:
                            continue
                        nv = v + grid[nr][nc]
                        if nv > dp_v[nr][nc][nd][nt]:
                            dp_v[nr][nc][nd][nt] = nv
                            dp_c[nr][nc][nd][nt] = k
                        elif nv == dp_v[nr][nc][nd][nt]:
                            dp_c[nr][nc][nd][nt] = (dp_c[nr][nc][nd][nt] + k) % MOD
    best = NEG
    cnt = 0
    for d in range(2):
        v = dp_v[R - 1][C - 1][d][T]
        k = dp_c[R - 1][C - 1][d][T]
        if v > best:
            best, cnt = v, k
        elif v == best:
            cnt = (cnt + k) % MOD
    return [best, cnt]

def solve_resource_allocations(data, spec):
    MB = data["material_budget"]
    SB = data["staff_budget"]
    choices = data["choices"]
    n = len(choices)
    # dp[i][m][s] = max benefit for districts i..n-1 within (m, s)
    dp = [[[0] * (SB + 1) for _ in range(MB + 1)] for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        ch = choices[i]
        nxt = dp[i + 1]
        cur = dp[i]
        for m in range(MB + 1):
            cm = cur[m]
            for s in range(SB + 1):
                best = -10**18
                for dm, ds, b in ch:
                    if dm <= m and ds <= s:
                        v = b + nxt[m - dm][s - ds]
                        if v > best:
                            best = v
                cm[s] = best
    best_b = dp[0][MB][SB]
    ans = []
    m, s, tgt = MB, SB, best_b
    for i in range(n):
        for ci, (dm, ds, b) in enumerate(choices[i]):
            if dm <= m and ds <= s and b + dp[i + 1][m - dm][s - ds] == tgt:
                ans.append(ci)
                m -= dm
                s -= ds
                tgt -= b
                break
    return [best_b, ans]

def solve_supply_game(data, spec):
    games = data["games"]
    max_n = max(max(gm) for gm in games)
    g = [0] * (max_n + 1)
    for n in range(1, max_n + 1):
        s = set()
        for k in (1, 4, 7):
            if n >= k:
                s.add(g[n - k])
        for a in range(1, n - 1):
            b = n - 1 - a
            s.add(g[a] ^ g[b])
        mex = 0
        while mex in s:
            mex += 1
        g[n] = mex
    out = []
    for gm in games:
        X = 0
        for h in gm:
            X ^= g[h]
        wins = 0
        for h in gm:
            tgt = X ^ g[h]
            for k in (1, 4, 7):
                if h >= k and g[h - k] == tgt:
                    wins += 1
            for a in range(1, h - 1):
                b = h - 1 - a
                if (g[a] ^ g[b]) == tgt:
                    wins += 1
        out.append([X, wins])
    return out

def solve_circular_manifest(data, spec):
    w = data["weights"]
    G = data["groups"]
    n = len(w)
    best_all = None
    for st in range(n):
        arr = w[st:] + w[:st]
        gcost = [[0] * (n + 1) for _ in range(n)]
        for l in range(n):
            s = 0
            mn = 10**18
            mx = -10**18
            for r in range(l + 1, n + 1):
                x = arr[r - 1]
                s += x
                if x < mn: mn = x
                if x > mx: mx = x
                gcost[l][r] = (s - 30) ** 2 + 4 * (mx - mn)
        dp = [(gcost[i][n], (n,)) for i in range(n)] + [None]
        for k in range(2, G + 1):
            ndp = [None] * (n + 1)
            for i in range(n - k + 1):
                best = None
                for r in range(i + 1, n - k + 2):
                    sub = dp[r]
                    if sub is None:
                        continue
                    cand = (gcost[i][r] + sub[0], (r,) + sub[1])
                    if best is None or cand < best:
                        best = cand
                ndp[i] = best
            dp = ndp
        cand_all = (dp[0][0], st, dp[0][1])
        if best_all is None or cand_all < best_all:
            best_all = cand_all
    return [best_all[0], best_all[1], list(best_all[2])]

def solve_marked_tour(data, spec):
    n = data["nodes"]
    M = data["marked"]
    adj = [[] for _ in range(n)]
    to0 = [[] for _ in range(n)]
    for u, v, c, mk in data["edges"]:
        if v == 0:
            to0[u].append((c, mk))
        else:
            adj[u].append((v, c, mk))
    for u in range(n):
        adj[u].sort()
    INF = 10**18
    # Backwards DP: mask = bitmask of UNVISITED nodes among 1..n-1 (bit v-1 for node v)
    # dp[mask][u][rem] = min cost to visit all nodes in mask from u and return to 0 with exactly rem marked edges
    full = (1 << (n - 1)) - 1
    dp = [[[INF] * (M + 1) for _ in range(n)] for _ in range(full + 1)]
    for u in range(1, n):
        for c, mk in to0[u]:
            if mk <= M and c < dp[0][u][mk]:
                dp[0][u][mk] = c
    by_pc = [[] for _ in range(n)]
    for mask in range(1, full + 1):
        by_pc[mask.bit_count()].append(mask)
    for sz in range(1, n):
        for mask in by_pc[sz]:
            # u can be 0 only if mask == full, else any node not in mask (1..n-1)
            u_list = [0] if mask == full else [u for u in range(1, n) if not ((mask >> (u - 1)) & 1)]
            cur_m = dp[mask]
            for u in u_list:
                cu = cur_m[u]
                for v, c, mk in adj[u]:
                    bit = 1 << (v - 1)
                    if not (mask & bit):
                        continue
                    sub = dp[mask ^ bit][v]
                    for rem in range(mk, M + 1):
                        sv = sub[rem - mk]
                        if sv != INF:
                            nv = c + sv
                            if nv < cu[rem]:
                                cu[rem] = nv
    best_cost = dp[full][0][M]
    assert best_cost < INF
    # Reconstruct lex-smallest route
    route = [0]
    u = 0
    mask = full
    rem = M
    tgt = best_cost
    while mask:
        found = False
        for v, c, mk in adj[u]:
            bit = 1 << (v - 1)
            if not (mask & bit) or mk > rem:
                continue
            if c + dp[mask ^ bit][v][rem - mk] == tgt:
                route.append(v)
                tgt -= c
                rem -= mk
                mask ^= bit
                u = v
                found = True
                break
        assert found
    route.append(0)
    return [best_cost, route]

def solve_ration_distribution(data, spec):
    n = data["nodes"]
    req = data["requested"]
    S, T = 0, n - 1
    adj = [[] for _ in range(n)]
    def add_edge(u, v, cap, cost):
        adj[u].append([v, cap, cost, len(adj[v])])
        adj[v].append([u, 0, -cost, len(adj[u]) - 1])
    for u, v, cap, cost in data["arcs"]:
        add_edge(u, v, cap, cost)
    INF = 10**18
    total_cost = 0
    flow = 0
    while flow < req:
        dist = [INF] * n
        in_q = [False] * n
        par_u = [-1] * n
        par_e = [-1] * n
        dist[S] = 0
        q = deque([S])
        in_q[S] = True
        while q:
            u = q.popleft()
            in_q[u] = False
            for ei, (v, cap, cost, rev) in enumerate(adj[u]):
                if cap > 0 and dist[u] + cost < dist[v]:
                    dist[v] = dist[u] + cost
                    par_u[v] = u
                    par_e[v] = ei
                    if not in_q[v]:
                        q.append(v)
                        in_q[v] = True
        assert dist[T] < INF
        push = req - flow
        v = T
        while v != S:
            u = par_u[v]
            e = adj[u][par_e[v]]
            if e[1] < push:
                push = e[1]
            v = u
        v = T
        while v != S:
            u = par_u[v]
            e = adj[u][par_e[v]]
            e[1] -= push
            adj[v][e[3]][1] += push
            v = u
        flow += push
        total_cost += push * dist[T]
    return total_cost

def solve_uncertain_radio(data, spec):
    W = data["transition_weights"]
    sc = data["step_cost"]
    n = len(sc)
    M = []
    for i in range(n):
        tot = sum(W[i])
        row = [Fraction(-W[i][j], tot) for j in range(n)]
        row[i] += Fraction(1)
        row.append(Fraction(sc[i]))
        M.append(row)
    for col in range(n):
        piv = next(r for r in range(col, n) if M[r][col] != 0)
        M[col], M[piv] = M[piv], M[col]
        pv = M[col][col]
        for j in range(col, n + 1):
            M[col][j] /= pv
        for r in range(n):
            if r != col and M[r][col] != 0:
                f = M[r][col]
                for j in range(col, n + 1):
                    M[r][j] -= f * M[col][j]
    return [[M[i][n].numerator, M[i][n].denominator] for i in range(n)]

def solve_forbidden_strings(data, spec):
    alpha = data["alphabet"]
    forb = data["forbidden"]
    L = data["length"]
    # Build Aho-Corasick trie
    nxt = [{}]
    bad = [False]
    for s in forb:
        cur = 0
        for ch in s:
            if ch not in nxt[cur]:
                nxt[cur][ch] = len(nxt)
                nxt.append({})
                bad.append(False)
            cur = nxt[cur][ch]
        bad[cur] = True
    fail = [0] * len(nxt)
    q = deque()
    for ch in alpha:
        if ch in nxt[0]:
            q.append(nxt[0][ch])
        else:
            nxt[0][ch] = 0
    while q:
        u = q.popleft()
        if bad[fail[u]]:
            bad[u] = True
        for ch in alpha:
            if ch in nxt[u]:
                v = nxt[u][ch]
                fail[v] = nxt[fail[u]][ch]
                q.append(v)
            else:
                nxt[u][ch] = nxt[fail[u]][ch]
    safe = [i for i in range(len(nxt)) if not bad[i]]
    sid = {u: i for i, u in enumerate(safe)}
    m = len(safe)
    T = [[0] * m for _ in range(m)]
    for u in safe:
        iu = sid[u]
        for ch in alpha:
            v = nxt[u][ch]
            if not bad[v]:
                T[iu][sid[v]] = (T[iu][sid[v]] + 1) % MOD
    def mat_mul(X, Y):
        Z = [[0] * m for _ in range(m)]
        for i in range(m):
            xi = X[i]; zi = Z[i]
            for k in range(m):
                xik = xi[k]
                if xik:
                    yk = Y[k]
                    for j in range(m):
                        zi[j] = (zi[j] + xik * yk[j]) % MOD
        return Z
    R = [[1 if i == j else 0 for j in range(m)] for i in range(m)]
    base = T
    e = L
    while e > 0:
        if e & 1:
            R = mat_mul(R, base)
        base = mat_mul(base, base)
        e >>= 1
    return sum(R[sid[0]]) % MOD

def solve_gate_network(data, spec):
    n = data["nodes"]
    B = data["fuel_budget"]
    portals = data["portals"]
    pset = set(portals)
    mt = re.search(r"for time (\d+)", spec)
    ptime = int(mt.group(1)) if mt else 3
    adj = [[] for _ in range(n)]
    for u, v, dt, df in data["edges"]:
        adj[u].append((v, dt, df))
    INF = 10**18
    dist = {(0, 0, 0): 0}
    pq = [(0, 0, 0, 0)]  # (time, fuel, portal_used, node)
    while pq:
        t, f, p, u = heapq.heappop(pq)
        if t > dist[(u, f, p)]:
            continue
        for v, dt, df in adj[u]:
            nf = f + df
            if nf <= B:
                st = (v, nf, p)
                nt = t + dt
                if nt < dist.get(st, INF):
                    dist[st] = nt
                    heapq.heappush(pq, (nt, nf, p, v))
        if p == 0 and u in pset:
            for v in portals:
                if v != u:
                    st = (v, f, 1)
                    nt = t + ptime
                    if nt < dist.get(st, INF):
                        dist[st] = nt
                        heapq.heappush(pq, (nt, f, 1, v))
    best = min((t, f, p) for (u, f, p), t in dist.items() if u == n - 1)
    return list(best)

def solve_drainage_tree(data, spec):
    par = data["parent"]
    w = data["weights"]
    K = data["k"]
    n = len(w)
    ch = [[] for _ in range(n)]
    for i in range(1, n):
        ch[par[i - 1]].append(i)
    NEG = -10**18
    # dfs(u) -> (dp0, dp1) where dp[c] = (max_w, -mask) or None
    def dfs(u):
        dp0 = [None] * (K + 1)
        dp1 = [None] * (K + 1)
        dp0[0] = (0, 0)
        if K >= 1:
            dp1[1] = (w[u], -(1 << u))
        for v in ch[u]:
            v0, v1 = dfs(v)
            # v_any[c] = best of v0[c], v1[c]
            v_any = [None] * (K + 1)
            for c in range(K + 1):
                if v0[c] is not None and (v1[c] is None or v0[c] > v1[c]):
                    v_any[c] = v0[c]
                else:
                    v_any[c] = v1[c]
            ndp0 = [None] * (K + 1)
            ndp1 = [None] * (K + 1)
            for cu in range(K + 1):
                if dp0[cu] is not None:
                    wu, mu = dp0[cu]
                    for cv in range(K + 1 - cu):
                        if v_any[cv] is not None:
                            cand = (wu + v_any[cv][0], mu + v_any[cv][1])
                            if ndp0[cu + cv] is None or cand > ndp0[cu + cv]:
                                ndp0[cu + cv] = cand
                if dp1[cu] is not None:
                    wu, mu = dp1[cu]
                    for cv in range(K + 1 - cu):
                        if v0[cv] is not None:
                            cand = (wu + v0[cv][0], mu + v0[cv][1])
                            if ndp1[cu + cv] is None or cand > ndp1[cu + cv]:
                                ndp1[cu + cv] = cand
            dp0, dp1 = ndp0, ndp1
        return dp0, dp1
    r0, r1 = dfs(0)
    best = r0[K]
    if r1[K] is not None and (best is None or r1[K] > best):
        best = r1[K]
    return [best[0], -best[1]]

def solve_radio_scc(data, spec):
    n = data["nodes"]
    edges = data["edges"]
    adj = [[] for _ in range(n)]
    radj = [[] for _ in range(n)]
    for u, v in edges:
        adj[u].append(v)
        radj[v].append(u)
    vis = [False] * n
    order = []
    def dfs1(u):
        vis[u] = True
        for v in adj[u]:
            if not vis[v]:
                dfs1(v)
        order.append(u)
    for i in range(n):
        if not vis[i]:
            dfs1(i)
    vis = [False] * n
    sccs = []
    def dfs2(u, comp):
        vis[u] = True
        comp.append(u)
        for v in radj[u]:
            if not vis[v]:
                dfs2(v, comp)
    for u in reversed(order):
        if not vis[u]:
            comp = []
            dfs2(u, comp)
            comp.sort()
            sccs.append(comp)
    sccs.sort(key=lambda c: c[0])
    cid = {}
    for idx, comp in enumerate(sccs):
        for u in comp:
            cid[u] = idx
    arcs = sorted({(cid[u], cid[v]) for u, v in edges if cid[u] != cid[v]})
    return [sccs, [list(a) for a in arcs]]

def solve_checksum_windows(data, spec):
    vals = data["values"]
    m = data["m"]
    rem = data["remainder"] % m
    n = len(vals)
    cnt = 0
    best = None
    for l in range(n):
        s = 0
        for r in range(l + 1, n + 1):
            s += vals[r - 1]
            if s % m == rem:
                cnt += 1
                cand = (r - l, l, r)
                if best is None or cand < best:
                    best = cand
    return [cnt, best[0], best[1], best[2]]

def solve_dispatch_deadlines(data, spec):
    dur = data["duration"]
    ddl = data["deadline"]
    val = data["value"]
    n = len(dur)
    order = sorted(range(n), key=lambda i: (ddl[i], i))
    best = None
    for mask in range(1 << n):
        t = 0
        prof = 0
        ok = True
        for i in order:
            if (mask >> i) & 1:
                t += dur[i]
                if t > ddl[i]:
                    ok = False
                    break
                prof += val[i]
        if ok:
            cand = (prof, -t, -mask)
            if best is None or cand > best:
                best = cand
    return [best[0], -best[1], -best[2]]

def solve_crate_dominoes(data, spec):
    w = data["weights"]
    blocked = {tuple(x) for x in data["blocked"]}
    K = data["dominoes"]
    R, C = len(w), len(w[0])
    # dp maps (profile, k) -> (max_score, cnt)
    dp = {(0, 0): (0, 1)}
    top_bit = 1 << (C - 1)
    for r in range(R):
        for c in range(C):
            ndp = {}
            is_blk = (r, c) in blocked
            can_h = (not is_blk) and (c + 1 < C) and ((r, c + 1) not in blocked)
            can_v = (not is_blk) and (r + 1 < R) and ((r + 1, c) not in blocked)
            wh = (w[r][c] + w[r][c + 1]) if can_h else 0
            wv = (w[r][c] + w[r + 1][c]) if can_v else 0
            for (prof, k), (val, cnt) in dp.items():
                nprof0 = prof >> 1
                # Option 0: leave empty / already covered
                key = (nprof0, k)
                old = ndp.get(key)
                if old is None or val > old[0]:
                    ndp[key] = (val, cnt)
                elif val == old[0]:
                    ndp[key] = (val, (old[1] + cnt) % MOD)
                if not is_blk and (prof & 1) == 0 and k < K:
                    if can_h and (prof & 2) == 0:
                        key = (nprof0 | 1, k + 1)
                        nv = val + wh
                        old = ndp.get(key)
                        if old is None or nv > old[0]:
                            ndp[key] = (nv, cnt)
                        elif nv == old[0]:
                            ndp[key] = (nv, (old[1] + cnt) % MOD)
                    if can_v:
                        key = (nprof0 | top_bit, k + 1)
                        nv = val + wv
                        old = ndp.get(key)
                        if old is None or nv > old[0]:
                            ndp[key] = (nv, cnt)
                        elif nv == old[0]:
                            ndp[key] = (nv, (old[1] + cnt) % MOD)
            dp = ndp
    ans_v, ans_c = dp[(0, K)]
    return [ans_v, ans_c]

def solve_balanced_cargo(data, spec):
    vals = data["values"]
    K = data["k"]
    n = len(vals)
    pref = [0] * (n + 1)
    for i, x in enumerate(vals):
        pref[i + 1] = pref[i] + x
    dp = [((pref[n] - pref[i]) ** 2, (n,)) for i in range(n)] + [None]
    for k in range(2, K + 1):
        ndp = [None] * (n + 1)
        for i in range(n - k + 1):
            best = None
            for r in range(i + 1, n - k + 2):
                sub = dp[r]
                if sub is None:
                    continue
                s = pref[r] - pref[i]
                cand = (s * s + sub[0], (r,) + sub[1])
                if best is None or cand < best:
                    best = cand
            ndp[i] = best
        dp = ndp
    return [dp[0][0], list(dp[0][1])]

def solve_three_depots(data, spec):
    par = data["parent"]
    elen = data["edge_lengths"]
    dem = data["demand"]
    n = len(dem)
    INF = 10**18
    dist = [[INF] * n for _ in range(n)]
    for i in range(n):
        dist[i][i] = 0
    for i in range(1, n):
        p = par[i - 1]
        w = elen[i - 1]
        dist[i][p] = dist[p][i] = w
    for k in range(n):
        for i in range(n):
            for j in range(n):
                if dist[i][k] + dist[k][j] < dist[i][j]:
                    dist[i][j] = dist[i][k] + dist[k][j]
    best = None
    for a, b, c in itertools.combinations(range(n), 3):
        cost = sum(dem[v] * min(dist[v][a], dist[v][b], dist[v][c]) for v in range(n))
        cand = (cost, (a, b, c))
        if best is None or cand < best:
            best = cand
    return [best[0], list(best[1])]

def solve_alternating_slope(data, spec):
    grid = data["grid"]
    R, C = len(grid), len(grid[0])
    NEG = -10**18
    dp_v = [[[[NEG] * 3 for _ in range(2)] for _ in range(C)] for _ in range(R)]
    dp_c = [[[[0] * 3 for _ in range(2)] for _ in range(C)] for _ in range(R)]
    if R > 1:
        dp_v[1][0][0][1] = grid[0][0] + grid[1][0]
        dp_c[1][0][0][1] = 1
    if C > 1:
        dp_v[0][1][1][1] = grid[0][0] + grid[0][1]
        dp_c[0][1][1][1] = 1
    for r in range(R):
        for c in range(C):
            for d in range(2):
                for run in (1, 2):
                    v = dp_v[r][c][d][run]
                    k = dp_c[r][c][d][run]
                    if v == NEG:
                        continue
                    for nd, dr, dc in ((0, 1, 0), (1, 0, 1)):
                        nr, nc = r + dr, c + dc
                        if nr >= R or nc >= C:
                            continue
                        nrun = (run + 1) if nd == d else 1
                        if nrun > 2:
                            continue
                        nv = v + grid[nr][nc]
                        if nv > dp_v[nr][nc][nd][nrun]:
                            dp_v[nr][nc][nd][nrun] = nv
                            dp_c[nr][nc][nd][nrun] = k
                        elif nv == dp_v[nr][nc][nd][nrun]:
                            dp_c[nr][nc][nd][nrun] += k
    best = NEG
    cnt = 0
    for d in range(2):
        for run in (1, 2):
            v = dp_v[R - 1][C - 1][d][run]
            k = dp_c[R - 1][C - 1][d][run]
            if v > best:
                best, cnt = v, k
            elif v == best:
                cnt += k
    return [best, cnt]

def solve_manifest_alignment(data, spec):
    A, B = data["source"], data["target"]
    c = data["costs"]
    ci, cd, cr, cs = c["insert"], c["delete"], c["replace"], c["swap"]
    n, m = len(A), len(B)
    INF = 10**18
    dp = [[INF] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0
    for i in range(n + 1):
        for j in range(m + 1):
            v = dp[i][j]
            if i + 1 <= n and v + cd < dp[i + 1][j]:
                dp[i + 1][j] = v + cd
            if j + 1 <= m and v + ci < dp[i][j + 1]:
                dp[i][j + 1] = v + ci
            if i + 1 <= n and j + 1 <= m:
                nv = v + (0 if A[i] == B[j] else cr)
                if nv < dp[i + 1][j + 1]:
                    dp[i + 1][j + 1] = nv
            if i + 2 <= n and j + 2 <= m and A[i] == B[j + 1] and A[i + 1] == B[j]:
                if v + cs < dp[i + 2][j + 2]:
                    dp[i + 2][j + 2] = v + cs
    return dp[n][m]

def solve_bridge_schedule(data, spec):
    n = data["nodes"]
    edges = data["edges"]
    sched = data["schedule"]
    queries = data["queries"]
    p = list(range(n))
    def find(x):
        while p[x] != x:
            p[x] = p[p[x]]
            x = p[x]
        return x
    ans = [0 if u == v else None for u, v in queries]
    for pos, ei in enumerate(sched):
        t = pos + 1
        u, v = edges[ei]
        ru, rv = find(u), find(v)
        if ru != rv:
            p[ru] = rv
            for qi, (a, b) in enumerate(queries):
                if ans[qi] is None and find(a) == find(b):
                    ans[qi] = t
    return ans

def solve_quota_courier(data, spec):
    cost = data["cost"]
    grp = data["group"]
    quotas = tuple(data["quotas"])
    n = len(cost)
    ng = len(quotas)
    # Precompute remaining missions in each group for i..n-1 (Wait: we process i = n-1 down to 0,
    # so before processing i, missions i..n-1 are assigned; missions 0..i-1 remain)
    rem_before = [[0] * ng for _ in range(n + 1)]
    for i in range(n):
        for g in range(ng):
            rem_before[i + 1][g] = rem_before[i][g]
        rem_before[i + 1][grp[i]] += 1
    by_pc = [[] for _ in range(n + 1)]
    for mask in range(1 << n):
        by_pc[mask.bit_count()].append(mask)
    dp = {(0, (0,) * ng): (0, ())}
    for sz in range(1, n + 1):
        i = n - sz
        gi = grp[i]
        row = cost[i]
        ndp = {}
        for (sub_mask, q), (sub_c, sub_t) in dp.items():
            for j in range(n):
                bit = 1 << j
                if sub_mask & bit:
                    continue
                nmask = sub_mask | bit
                if grp[j] == gi:
                    if q[gi] + 1 > quotas[gi]:
                        continue
                    nq = q[:gi] + (q[gi] + 1,) + q[gi + 1 :]
                else:
                    nq = q
                # Prune if impossible to reach quotas with remaining missions 0..i-1
                if nq[gi] + rem_before[i][gi] < quotas[gi]:
                    continue
                cand = (row[j] + sub_c, (j,) + sub_t)
                key = (nmask, nq)
                old = ndp.get(key)
                if old is None or cand < old:
                    ndp[key] = cand
        dp = ndp
    ans_c, ans_t = dp[((1 << n) - 1, quotas)]
    return [ans_c, list(ans_t)]

def solve_multi_signature(data, spec):
    n = data["nodes"]
    start, finish = data["start"], data["finish"]
    req = data["required_distinct"]
    adj = [[] for _ in range(n)]
    for u, v, c, st in data["edges"]:
        adj[u].append((v, c, st))
    INF = 10**18
    dist = {(start, 0): 0}
    pq = [(0, start, 0)]
    while pq:
        d, u, mask = heapq.heappop(pq)
        if d > dist[(u, mask)]:
            continue
        for v, c, st in adj[u]:
            nmask = mask | (1 << st)
            nd = d + c
            if nd < dist.get((v, nmask), INF):
                dist[(v, nmask)] = nd
                heapq.heappush(pq, (nd, v, nmask))
    best = min((d, mask) for (u, mask), d in dist.items() if u == finish and mask.bit_count() >= req)
    return [best[0], best[1]]

def solve_ration_frontier(data, spec):
    vals = data["values"]
    costs = data["costs"]
    B = data["budget"]
    NEG = -10**18
    dp_v = [NEG] * (B + 1)
    dp_c = [0] * (B + 1)
    dp_v[0] = 0
    dp_c[0] = 1
    for v, c in zip(vals, costs):
        for b in range(B, c - 1, -1):
            if dp_v[b - c] == NEG:
                continue
            nv = dp_v[b - c] + v
            if nv > dp_v[b]:
                dp_v[b] = nv
                dp_c[b] = dp_c[b - c]
            elif nv == dp_v[b]:
                dp_c[b] += dp_c[b - c]
    best_v = max(dp_v)
    best_b = next(b for b in range(B + 1) if dp_v[b] == best_v)
    return [best_v, best_b, dp_c[best_b]]

def solve_five_escape(data, spec):
    n = data["vertices"]
    src, dst = data["source"], data["destination"]
    adj = [[] for _ in range(n)]
    for ei, (u, v, c) in enumerate(data["edges"]):
        adj[u].append((v, c, ei))
    pq = [(0, (src,), (), 1 << src)]
    found = []
    while pq and len(found) < 5:
        cost, path, eseq, mask = heapq.heappop(pq)
        u = path[-1]
        if u == dst:
            found.append([cost, list(path)])
            continue
        for v, c, ei in adj[u]:
            if not ((mask >> v) & 1):
                heapq.heappush(pq, (cost + c, path + (v,), eseq + (ei,), mask | (1 << v)))
    return found

SOLVERS = {
    "Two couriers": lambda d, s: solve_two_couriers(d),
    "Rooted stores": lambda d, s: solve_rooted_stores(d),
    "Fuel voucher": solve_fuel_voucher,
    "Departures": solve_departures,
    "Alternating checkpoints": solve_alternating_checkpoints,
    "Packing-list corrections": solve_packing_list,
    "Weekly supply inventory": solve_weekly_inventory,
    "Marked bridge repair": solve_marked_bridge,
    "Crew assignment": solve_crew_assignment,
    "Crate order": solve_crate_order,
    "Quarantine camps": solve_quarantine_camps,
    "Secure perimeter": solve_secure_perimeter,
    "Inventory ledger": solve_inventory_ledger,
    "Repair crews": solve_repair_crews,
    "Sparse route alignment": solve_sparse_alignment,
    "Dormant emergency register": solve_dormant_register,
    "Alternating departures": solve_alternating_departures,
    "Convoy grouping": solve_convoy_grouping,
    "Fifteen-day watch": solve_fifteen_day_watch,
    "Tree message registers": solve_tree_registers,
    "Shelter approach": solve_shelter_approach,
    "Resource allocations": solve_resource_allocations,
    "Supply game": solve_supply_game,
    "Circular delivery manifest": solve_circular_manifest,
    "Marked night tour": solve_marked_tour,
    "Ration distribution": solve_ration_distribution,
    "Uncertain radio route": solve_uncertain_radio,
    "Forbidden dispatch strings": solve_forbidden_strings,
    "Emergency gate network": solve_gate_network,
    "Guard posts on the drainage tree": solve_drainage_tree,
    "Radio dispatch components": solve_radio_scc,
    "Inventory checksum windows": solve_checksum_windows,
    "Dispatch deadlines": solve_dispatch_deadlines,
    "Crate dominos on a damaged floor": solve_crate_dominoes,
    "Balanced cargo partitions": solve_balanced_cargo,
    "Three relief depots": solve_three_depots,
    "Alternating slope route": solve_alternating_slope,
    "Damaged manifest alignment": solve_manifest_alignment,
    "Bridge opening schedule": solve_bridge_schedule,
    "Quota-constrained courier assignment": solve_quota_courier,
    "Multi-signature route": solve_multi_signature,
    "Ration-budget frontier": solve_ration_frontier,
    "Five alternate escape paths": solve_five_escape,
}

def main():
    doc = load_src()
    rem_by_num = {e["number"]: e for e in doc["remaining_dockets"]}
    max_num = max(rem_by_num)

    # Save first_docket as docket_01.json if not saved
    p1 = os.path.join(DOCKETS_DIR, "docket_01.json")
    if not os.path.exists(p1):
        with open(p1, "w") as f:
            json.dump(doc["first_docket"], f)

    cur = 1
    while os.path.exists(os.path.join(DOCKETS_DIR, f"docket_{cur+1:02d}.json")):
        cur += 1

    while cur < max_num:
        with open(os.path.join(DOCKETS_DIR, f"docket_{cur:02d}.json")) as f:
            docket = json.load(f)
        rec_name = docket["record"]
        fn = SOLVERS.get(rec_name)
        if fn is None:
            print(f"\n=== UNHANDLED DOCKET {cur:02d} ({docket['id']}: {rec_name}) ===")
            print("Spec:", docket["specification"])
            print("Data:", json.dumps(docket["data"])[:2000])
            return
        res = fn(docket["data"], docket["specification"])
        print(f"Docket {cur:02d} [{docket['id']} {rec_name}]: res={str(res)[:100]}")
        nxt_txt = decrypt_docket(rem_by_num[cur + 1], res)
        if cur + 1 == max_num:
            print(f"\n=== FINAL TOKEN (Docket {max_num}) ===")
            print(nxt_txt)
            raw = decrypt_archive(doc["sealed_archive"], nxt_txt.strip())
            out_path = os.path.join(BASE, "archive_out.bin")
            with open(out_path, "wb") as f:
                f.write(raw)
            print(f"Restored sealed archive ({len(raw)} bytes) to {out_path}")
            print("Preview:", raw[:500])
            return
        with open(os.path.join(DOCKETS_DIR, f"docket_{cur+1:02d}.json"), "w") as f:
            f.write(nxt_txt)
        cur += 1

if __name__ == "__main__":
    main()
