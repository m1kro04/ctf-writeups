import json, sys, heapq
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(1)

# --- Record 0: 24x24 Nonogram with missing runs ---
def gen_line_masks(N, runs):
    # runs is a tuple of positive ints
    res = []
    k = len(runs)
    rem_min = [0]*(k+1)
    for i in range(k-1, -1, -1):
        rem_min[i] = runs[i] + (1 + rem_min[i+1] if i+1 < k else 0)
    def dfs(idx, pos, mask):
        if idx == k:
            res.append(mask)
            return
        r = runs[idx]
        max_start = N - rem_min[idx]
        block = ((1 << r) - 1)
        for s in range(pos, max_start + 1):
            dfs(idx + 1, s + r + 1, mask | (block << s))
    dfs(0, 0, 0)
    return res

def gen_all_candidates(N, runs, total):
    null_idxs = [i for i, x in enumerate(runs) if x is None]
    if not null_idxs:
        return gen_line_masks(N, tuple(runs))
    known_sum = sum(x for x in runs if x is not None)
    rem = total - known_sum
    assert len(null_idxs) == 2
    seen = set()
    res = []
    for a in range(1, rem):
        b = rem - a
        r = list(runs)
        r[null_idxs[0]] = a
        r[null_idxs[1]] = b
        for m in gen_line_masks(N, tuple(r)):
            if m not in seen:
                seen.add(m)
                res.append(m)
    return res

def solve_rec0(data):
    j = data[0]["json"]
    N = j["size"]
    row_cands = [gen_all_candidates(N, r["runs"], r["total"]) for r in j["rows"]]
    col_cands = [gen_all_candidates(N, c["runs"], c["total"]) for c in j["columns"]]
    quads = j["quadrants"] # TL, TR, BL, BR
    diags = j["diagonals"] # main, anti
    print("Rec0 initial max row/col cands:", max(len(x) for x in row_cands), max(len(x) for x in col_cands))

    full_mask = (1 << N) - 1

    def propagate(rc, cc):
        rc = [list(x) for x in rc]
        cc = [list(x) for x in cc]
        row_ones = [0]*N
        row_zeros = [0]*N
        col_ones = [0]*N
        col_zeros = [0]*N
        changed = True
        while changed:
            changed = False
            for r in range(N):
                cands = rc[r]
                if not cands:
                    return None
                o = full_mask
                z = full_mask
                for m in cands:
                    o &= m
                    z &= (~m & full_mask)
                if o != row_ones[r] or z != row_zeros[r]:
                    row_ones[r] = o
                    row_zeros[r] = z
                    # filter columns
                    for c in range(N):
                        bit = 1 << c
                        if o & bit:
                            rbit = 1 << r
                            nc = [m for m in cc[c] if (m & rbit)]
                            if len(nc) != len(cc[c]):
                                cc[c] = nc
                                changed = True
                                if not nc: return None
                        elif z & bit:
                            rbit = 1 << r
                            nc = [m for m in cc[c] if not (m & rbit)]
                            if len(nc) != len(cc[c]):
                                cc[c] = nc
                                changed = True
                                if not nc: return None
            for c in range(N):
                cands = cc[c]
                if not cands:
                    return None
                o = full_mask
                z = full_mask
                for m in cands:
                    o &= m
                    z &= (~m & full_mask)
                if o != col_ones[c] or z != col_zeros[c]:
                    col_ones[c] = o
                    col_zeros[c] = z
                    for r in range(N):
                        bit = 1 << r
                        if o & bit:
                            cbit = 1 << c
                            nr = [m for m in rc[r] if (m & cbit)]
                            if len(nr) != len(rc[r]):
                                rc[r] = nr
                                changed = True
                                if not nr: return None
                        elif z & bit:
                            cbit = 1 << c
                            nr = [m for m in rc[r] if not (m & cbit)]
                            if len(nr) != len(rc[r]):
                                rc[r] = nr
                                changed = True
                                if not nr: return None
        # Check quad and diag bounds!
        half = N // 2
        tl_min = tl_max = tr_min = tr_max = bl_min = bl_max = br_min = br_max = 0
        md_min = md_max = ad_min = ad_max = 0
        low_mask = (1 << half) - 1
        high_mask = full_mask ^ low_mask
        for r in range(N):
            o = row_ones[r]
            u = full_mask ^ (o | row_zeros[r]) # unknown
            lo_o = (o & low_mask).bit_count()
            lo_u = (u & low_mask).bit_count()
            hi_o = (o & high_mask).bit_count()
            hi_u = (u & high_mask).bit_count()
            if r < half:
                tl_min += lo_o; tl_max += lo_o + lo_u
                tr_min += hi_o; tr_max += hi_o + hi_u
            else:
                bl_min += lo_o; bl_max += lo_o + lo_u
                br_min += hi_o; br_max += hi_o + hi_u
            mb = 1 << r
            if o & mb: md_min += 1; md_max += 1
            elif u & mb: md_max += 1
            ab = 1 << (N - 1 - r)
            if o & ab: ad_min += 1; ad_max += 1
            elif u & ab: ad_max += 1
        if not (tl_min <= quads[0] <= tl_max and tr_min <= quads[1] <= tr_max and
                bl_min <= quads[2] <= bl_max and br_min <= quads[3] <= br_max and
                md_min <= diags[0] <= md_max and ad_min <= diags[1] <= ad_max):
            return None
        return rc, cc

    sols = []
    def search(rc, cc):
        res = propagate(rc, cc)
        if res is None:
            return
        rc, cc = res
        # find row or col with min len > 1
        best = None
        for r in range(N):
            if len(rc[r]) > 1:
                if best is None or len(rc[r]) < best[0]:
                    best = (len(rc[r]), "r", r)
        for c in range(N):
            if len(cc[c]) > 1:
                if best is None or len(cc[c]) < best[0]:
                    best = (len(cc[c]), "c", c)
        if best is None:
            sols.append([rc[r][0] for r in range(N)])
            return
        _, kind, idx = best
        if kind == "r":
            for m in rc[idx]:
                rc2 = list(rc)
                rc2[idx] = [m]
                search(rc2, cc)
        else:
            for m in cc[idx]:
                cc2 = list(cc)
                cc2[idx] = [m]
                search(rc, cc2)

    search(row_cands, col_cands)
    print("Rec0 solutions found:", len(sols))
    assert len(sols) == 1
    board = sols[0]
    bits = "".join("1" if (board[r] >> c) & 1 else "0" for r in range(N) for c in range(N))
    return bits

# --- Record 1: Blackout Timetable ---
def solve_rec1(data):
    ge = [x["json"] for x in data if x["name"] == "gate-experiments.json"][0]
    net = [x["json"] for x in data if x["name"] == "network.json"][0]
    pmin, pmax = ge["period_range"]
    gates = {}
    for g in ge["gates"]:
        tag = g["gate"]
        obs = g["observations"]
        faults = g["faults"]
        cands = []
        for p in range(pmin, pmax + 1):
            for a in range(p):
                for s in range(1, p):
                    mism = 0
                    for t, v in obs:
                        pred = 1 if ((t - a) % p) < s else 0
                        if pred != v:
                            mism += 1
                            if mism > faults:
                                break
                    if mism == faults:
                        cands.append((p, a, s))
        assert len(cands) == 1, f"{tag}: {cands}"
        gates[tag] = cands[0]

    def next_open(t, tag):
        p, a, s = gates[tag]
        r = (t - a) % p
        if r < s:
            return t
        return t + (p - r)

    nodes = net["nodes"]
    node_idx = {n: i for i, n in enumerate(nodes)}
    start_node = nodes[0]
    end_node = nodes[-1]
    cp0, cp1 = net["checkpoints"]
    max_e = net["energy"]
    max_r = net["risk"]
    deadline = net["deadline"]
    perm_color = net["permit_color"]
    perm_disc = net["permit_discount"]
    change_fee = net["change_fee"]

    adj = {n: [] for n in nodes}
    for e in net["edges"]:
        eid, u, v, toll, dur, ene, rsk, col, gate = e
        adj[u].append((eid, v, toll, dur, ene, rsk, col, gate))

    # Dijkstra over state:
    # (cost, arrival, path_tuple, voucher_eid, node, cp_mask, voucher_state, color_mask, last_color, energy, risk)
    # voucher_state: 0 = not yet earned, 1 = earned & unused, 2 = used
    # Wait: "The first checkpoint grants a voucher used exactly once on a later edge of permit_color"
    # cp0 grants voucher when arrived at cp0!
    # Check if start_node could be cp0 (unlikely, cp0 is N11)
    init_cp = (1 if start_node == cp0 else 0) | (2 if start_node == cp1 else 0)
    init_v = 1 if start_node == cp0 else 0

    # To keep state space small, prune dominated states for (node, cp_mask, voucher_state, color_mask, last_color, energy, risk)
    # Actually we need exact tie-breaking on (cost, arrival, path, voucher_eid).
    # In Dijkstra ordered by (cost, arrival, path, voucher_eid), the FIRST time we pop a state
    # (node, cp_mask, voucher_state, color_mask, last_color, energy, risk, arrival) it has the best (cost, arrival, path, voucher_eid)!
    # Even better: for fixed (node, cp_mask, voucher_state, color_mask, last_color), we only keep Pareto-minimal (energy, risk, arrival) for popped states!
    # Wait: since we pop in non-decreasing order of (cost, arrival, path, voucher_eid), if an already-popped state for the same
    # (node, cp_mask, voucher_state, color_mask, last_color) had energy' <= energy, risk' <= risk, AND arrival' <= arrival...
    # WAIT: Is later arrival always worse? YES! Wait: could arriving LATER at a gate ever allow a better departure? NO, earliest legal departure is monotone non-decreasing in arrival time!
    # Wait: what about tie-breaking? If cost' == cost and arrival' == arrival and energy' <= energy and risk' <= risk, then path' < path (since popped earlier), AND extending both by the same suffix preserves path' + suffix < path + suffix!
    # Wait: what if path' is SHORTER or DIFFERENT length and lexicographic comparison?
    # Let's check: in Python tuple comparison, ("N00", "N02", "N05") vs ("N00", "N03", "N05"): first differing element decides! Since both end at the same node `u`, if path1 < path2, does path1 + (v,) < path2 + (v,)?
    # ONLY if neither is a prefix of the other! Since it's a DAG (nodes strictly increasing) and both start at N00 and end at `u`, CAN one be a strict prefix of the other? NO! Because `u` only appears at the very end of both paths!
    # What if cost' == cost, arrival' == arrival, path' == path (wait: different voucher_eid)? Since voucher_eid is fixed once used, or both unused -> same; if both used, voucher_eid1 < voucher_eid2 stays smaller after appending suffix!
    # So Pareto dominance on (arrival, energy, risk) for fixed (node, cp_mask, voucher_state, color_mask, last_color) is 100% EXACT!!

    pq = []
    heapq.heappush(pq, (0, 0, (start_node,), "", start_node, init_cp, init_v, 0, -1, 0, 0))
    pareto = {} # key -> list of (arrival, energy, risk)

    best_ans = None
    while pq:
        cost, arr, path, veid, u, cp_m, v_st, col_m, last_c, ene, rsk = heapq.heappop(pq)
        if u == end_node and cp_m == 3 and v_st == 2 and col_m == 15:
            best_ans = (cost, arr, path, veid)
            break
        key = (u, cp_m, v_st, col_m, last_c)
        plist = pareto.get(key)
        if plist is not None:
            dom = False
            for pa, pe, pr in plist:
                if pa <= arr and pe <= ene and pr <= rsk:
                    dom = True
                    break
            if dom:
                continue
            # remove dominated by new? Optional
            plist.append((arr, ene, rsk))
        else:
            pareto[key] = [(arr, ene, rsk)]

        for eid, v, toll, dur, de, dr, col, gate in adj[u]:
            ne = ene + de
            nr = rsk + dr
            if ne > max_e or nr > max_r:
                continue
            dep = next_open(arr, gate)
            narr = dep + dur
            if narr > deadline:
                continue
            fee = 0 if (last_c == -1 or last_c == col) else change_fee
            ncp = cp_m | (1 if v == cp0 else 0) | (2 if v == cp1 else 0)
            ncol = col_m | (1 << col)
            npath = path + (v,)
            # Option 1: don't use voucher on this edge
            nv_st = v_st
            if v == cp0 and nv_st == 0:
                nv_st = 1
            ncost = cost + toll + fee
            heapq.heappush(pq, (ncost, narr, npath, veid, v, ncp, nv_st, ncol, col, ne, nr))
            # Option 2: use voucher on this edge (only if v_st == 1 and col == perm_color)
            if v_st == 1 and col == perm_color:
                dtoll = max(0, toll - perm_disc)
                ncost2 = cost + dtoll + fee
                heapq.heappush(pq, (ncost2, narr, npath, eid, v, ncp, 2, ncol, col, ne, nr))

    assert best_ans is not None
    cost, arr, path, veid = best_ans
    sched = ";".join(f"{tag}:{gates[tag][0]},{gates[tag][1]},{gates[tag][2]}" for tag in sorted(gates))
    ans = f"{sched}|{'>'.join(path)}|{veid}|{cost}|{arr}"
    print("Rec1 ans:", ans)
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(1, [a0, a1])
