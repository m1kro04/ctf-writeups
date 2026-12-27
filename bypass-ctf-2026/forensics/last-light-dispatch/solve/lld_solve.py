import struct, json, zlib, hashlib, os, sys, time, itertools, random
from collections import defaultdict, Counter
import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "hardware", "feral-circuit", "solve")))
import solve as fc_solve
import jtf_solve

PCAP_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Last_Light_Dispatch.pcap")
SCRATCH = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.path.join(SCRATCH, "lld_state.json")

def solve_survey_datum_2d(spec, data):
    by_name = {f["name"]: f for f in data}
    cp = by_name["control-points.json"]["json"]
    sv = by_name["surveys.json"]["json"]
    scales = cp["scales"]
    valid_per = cp["valid_per_frame"]
    ties = cp["ties"]

    by_frame = defaultdict(list)
    for t in ties:
        by_frame[t["frame"]].append(t)

    signed_perms = [((0, 1), (s0, s1)) for s0 in (-1, 1) for s1 in (-1, 1)] + \
                   [((1, 0), (s0, s1)) for s0 in (-1, 1) for s1 in (-1, 1)]

    transforms = {}
    for fr, flist in by_frame.items():
        found = []
        for s in scales:
            for perm, signs in signed_perms:
                cnt = Counter()
                for t in flist:
                    gv = t["global"]
                    lv = t["local"]
                    off = (gv[0] - s * signs[0] * lv[perm[0]], gv[1] - s * signs[1] * lv[perm[1]])
                    cnt[off] += 1
                off, votes = cnt.most_common(1)[0]
                if votes == valid_per:
                    found.append((perm, signs, s, off))
        assert len(found) == 1, f"Frame {fr} ambiguous: {found}"
        transforms[fr] = found[0]

    def to_global(fr, lv):
        perm, signs, s, off = transforms[fr]
        return (s * signs[0] * lv[perm[0]] + off[0], s * signs[1] * lv[perm[1]] + off[1])

    bad_ties = sorted(t["id"] for t in ties if to_global(t["frame"], t["local"]) != tuple(t["global"]))

    stations = [(st["id"], to_global(st["frame"], st["local"]), st["square_range"]) for st in sv["stations"]]
    lim = sv["limit"]
    v_ranges = sv["valid_ranges"]

    rng = random.Random(2048)
    true_pt = None
    true_matched = None
    for _ in range(10000):
        samp = rng.sample(stations, 3)
        _, (x0, y0), r0 = samp[0]
        c0 = x0*x0 + y0*y0 - r0
        A = []
        rhs = []
        for _, (xi, yi), ri in samp[1:]:
            ci = xi*xi + yi*yi - ri
            A.append([2*(xi - x0), 2*(yi - y0)])
            rhs.append(ci - c0)
        det = A[0][0]*A[1][1] - A[0][1]*A[1][0]
        if det == 0:
            continue
        nx = rhs[0]*A[1][1] - rhs[1]*A[0][1]
        ny = A[0][0]*rhs[1] - A[1][0]*rhs[0]
        if nx % det != 0 or ny % det != 0:
            continue
        px, py = nx // det, ny // det
        if not (-lim <= px <= lim and -lim <= py <= lim):
            continue
        matched = {sid for sid, (sx, sy), r2 in stations if (px - sx)**2 + (py - sy)**2 == r2}
        if len(matched) == v_ranges:
            true_pt = (px, py)
            true_matched = matched
            break
    assert true_pt is not None, "Failed to find 2D beacon!"
    bad_ranges = sorted(sid for sid, _, _ in stations if sid not in true_matched)
    return f"{true_pt[0]},{true_pt[1]}|{','.join(bad_ties)}|{','.join(bad_ranges)}"

def solve_cargo_packing(spec, data):
    j = data[0]["json"]
    weights = j["weights"]
    cap = j["capacity"]
    incomp = j["incompatibilities"]
    N = len(weights)

    bad_adj = [0] * N
    for u, v in incomp:
        bad_adj[u] |= (1 << v)
        bad_adj[v] |= (1 << u)

    # Generate all valid non-empty container subsets grouped by their lowest set bit (smallest item)
    by_lsb = [[] for _ in range(N)]
    for first in range(N):
        # DFS subsets starting at `first`
        def gen(idx, cur_mask, cur_w, forbidden, items_tup):
            by_lsb[first].append((items_tup, cur_mask))
            for nxt in range(idx, N):
                if (forbidden >> nxt) & 1:
                    continue
                if cur_w + weights[nxt] <= cap:
                    gen(nxt + 1, cur_mask | (1 << nxt), cur_w + weights[nxt], forbidden | bad_adj[nxt], items_tup + (nxt,))
        if weights[first] <= cap:
            gen(first + 1, 1 << first, weights[first], bad_adj[first], (first,))
        by_lsb[first].sort(key=lambda x: x[0]) # sort containers lexicographically!

    # Top-down memoized min_bins(rem_mask)
    full = (1 << N) - 1
    INF = 10**9
    memo = {0: 0}

    def min_bins(rem):
        res = memo.get(rem)
        if res is not None:
            return res
        lsb_bit = rem & -rem
        first = lsb_bit.bit_length() - 1
        best = INF
        for _, bmask in by_lsb[first]:
            if (bmask & rem) == bmask:
                v = 1 + min_bins(rem ^ bmask)
                if v < best:
                    best = v
        memo[rem] = best
        return best

    opt = min_bins(full)
    assert opt < INF

    # Lexicographical reconstruction
    bins = []
    rem = full
    while rem:
        lsb_bit = rem & -rem
        first = lsb_bit.bit_length() - 1
        need = min_bins(rem)
        chosen = None
        for items_tup, bmask in by_lsb[first]:
            if (bmask & rem) == bmask and 1 + min_bins(rem ^ bmask) == need:
                chosen = (items_tup, bmask)
                break
        assert chosen is not None
        bins.append(chosen[0])
        rem ^= chosen[1]

    # Verify
    assert len(bins) == opt
    assert sorted(x for b in bins for x in b) == list(range(N))
    for b in bins:
        assert sum(weights[x] for x in b) <= cap
        for i in range(len(b)):
            for k in range(i + 1, len(b)):
                assert not ((bad_adj[b[i]] >> b[k]) & 1)
    return f"{opt}|{';'.join(','.join(map(str, b)) for b in bins)}"

def solve_timetable_direct(spec, data):
    nw = data[0]["json"]
    nodes = nw["nodes"]
    N = len(nodes)
    idx_of = {nd: i for i, nd in enumerate(nodes)}
    cp0 = idx_of[nw["checkpoints"][0]]
    cp1 = idx_of[nw["checkpoints"][1]]
    max_E = nw["energy"]
    max_R = nw["risk"]
    deadline = nw["deadline"]
    perm_col = nw["permit_color"]
    perm_disc = nw["permit_discount"]
    chg_fee = nw["change_fee"]

    adj = [[] for _ in range(N)]
    for eid, u_s, v_s, toll, dur, eng, rsk, col, gp, ga, gs in nw["edges"]:
        u, v = idx_of[u_s], idx_of[v_s]
        assert u < v
        adj[u].append((eid, v, toll, dur, eng, rsk, col, (gp, ga, gs)))

    def min_to(target_node):
        INF = 10**9
        me = [INF] * N; mr = [INF] * N; mt = [INF] * N
        me[target_node] = mr[target_node] = mt[target_node] = 0
        for u in range(target_node - 1, -1, -1):
            for _, v, _, dur, eng, rsk, _, _ in adj[u]:
                if v <= target_node:
                    if me[v] + eng < me[u]: me[u] = me[v] + eng
                    if mr[v] + rsk < mr[u]: mr[u] = mr[v] + rsk
                    if mt[v] + dur < mt[u]: mt[u] = mt[v] + dur
        return me, mr, mt

    me_end, mr_end, mt_end = min_to(N - 1)
    me_cp0, mr_cp0, mt_cp0 = min_to(cp0)
    me_cp1, mr_cp1, mt_cp1 = min_to(cp1)

    layers = [defaultdict(list) for _ in range(N)]
    layers[0][(1 if 0 == cp0 else 0, 1 if 0 == cp1 else 0, 0, -1, 0)].append((0, 0, 0, (nodes[0],), ""))

    def insert_pareto(lst, cand):
        c, e, r, pth, ve = cand
        for oc, oe, orsk, opth, ove in lst:
            if oc <= c and oe <= e and orsk <= r:
                if oc < c or oe < e or orsk < r or (opth, ove) <= (pth, ve):
                    return
        new_lst = [x for x in lst if not (c <= x[0] and e <= x[1] and r <= x[2])]
        new_lst.append(cand)
        lst[:] = new_lst

    for u in range(N - 1):
        layer = layers[u]
        if not layer: continue
        for (vouch, cp1_v, cmask, last_c, t), front in layer.items():
            if vouch == 0 and u > cp0: continue
            if cp1_v == 0 and u > cp1: continue
            for eid, v, toll, dur, eng, rsk, col, (gp, ga, gs) in adj[u]:
                rem = (t - ga) % gp
                dep = t if rem < gs else t + (gp - rem)
                nt = dep + dur
                if nt > deadline: continue
                nv_base = 1 if (v == cp0 and vouch == 0) else vouch
                ncp1 = cp1_v | (1 if v == cp1 else 0)
                if nv_base == 0 and v > cp0: continue
                if ncp1 == 0 and v > cp1: continue
                if nt + mt_end[v] > deadline: continue
                if nv_base == 0 and nt + mt_cp0[v] > deadline: continue
                if ncp1 == 0 and nt + mt_cp1[v] > deadline: continue
                ncmask = cmask | (1 << col)
                cf = chg_fee if (last_c != -1 and last_c != col) else 0
                v_choices = [(nv_base, toll + cf, None)]
                if vouch == 1 and col == perm_col:
                    v_choices.append((2, max(0, toll - perm_disc) + cf, eid))
                for nv, add_cost, use_eid in v_choices:
                    dst_list = layers[v][(nv, ncp1, ncmask, col, nt)]
                    for cost, ce, cr, pth, ve in front:
                        ne = ce + eng; nr = cr + rsk
                        if ne + me_end[v] > max_E or nr + mr_end[v] > max_R: continue
                        if nv == 0 and (ne + me_cp0[v] > max_E or nr + mr_cp0[v] > max_R): continue
                        if ncp1 == 0 and (ne + me_cp1[v] > max_E or nr + mr_cp1[v] > max_R): continue
                        insert_pareto(dst_list, (cost + add_cost, ne, nr, pth + (nodes[v],), use_eid if use_eid is not None else ve))

    best = None
    for (vouch, cp1_v, cmask, last_c, t), front in layers[N - 1].items():
        if vouch == 2 and cp1_v == 1 and cmask == 15:
            for cost, ce, cr, pth, ve in front:
                cand = (cost, t, pth, ve)
                if best is None or cand < best:
                    best = cand
    assert best is not None
    opt_cost, opt_arr, opt_path, opt_veid = best
    return f"{'>'.join(opt_path)}|{opt_veid}|{opt_cost}|{opt_arr}"

def solve_stable_matching(spec, data):
    j = data[0]["json"]
    lpref = j["left_preferences"]
    rpref = j["right_preferences"]
    costs = j["costs"]
    N = len(lpref)

    # Precompute rank tables: lrank[l][r], rrank[r][l] (smaller = preferred)
    lrank = [[0] * N for _ in range(N)]
    rrank = [[0] * N for _ in range(N)]
    for i in range(N):
        for rank, r in enumerate(lpref[i]):
            lrank[i][r] = rank
        for rank, l in enumerate(rpref[i]):
            rrank[i][l] = rank

    # DFS with immediate stability pruning
    assign = [-1] * N
    used_r = [False] * N
    best = None # (cost, tuple(assign))

    def dfs(i, cur_cost):
        nonlocal best
        if i == N:
            cand = (cur_cost, tuple(assign))
            if best is None or cand < best:
                best = cand
            return
        for r in range(N):
            if used_r[r]:
                continue
            # Check stability against all j < i
            ok = True
            for k in range(i):
                rk = assign[k]
                if lrank[i][rk] < lrank[i][r] and rrank[rk][i] < rrank[rk][k]:
                    ok = False; break
                if lrank[k][r] < lrank[k][rk] and rrank[r][k] < rrank[r][i]:
                    ok = False; break
            if not ok:
                continue
            assign[i] = r
            used_r[r] = True
            dfs(i + 1, cur_cost + costs[i][r])
            used_r[r] = False
            assign[i] = -1

    dfs(0, 0)
    assert best is not None
    opt_cost, opt_vec = best
    return f"{opt_cost}|{','.join(map(str, opt_vec))}"

def solve_rational_homography(spec, data):
    from fractions import Fraction
    j = data[0]["json"]
    ctrl = [(r[0], r[1], Fraction(r[2]), Fraction(r[3])) for r in j["control"]]
    pu, pv = Fraction(j["photograph"][0]), Fraction(j["photograph"][1])
    ans_sha = j.get("answer_sha256")
    # Constant in denominator = 101 (parse if different)
    import re
    m = re.search(r'denominator has constant (\d+)', spec)
    C_den = int(m.group(1)) if m else 101

    def solve_8x8_frac(pts):
        # 8 unknowns: a, b, c, d, e, f, g, h
        M = []
        for x, y, u, v in pts:
            M.append([Fraction(x), Fraction(y), Fraction(1), Fraction(0), Fraction(0), Fraction(0), -u * x, -u * y, C_den * u])
            M.append([Fraction(0), Fraction(0), Fraction(0), Fraction(x), Fraction(y), Fraction(1), -v * x, -v * y, C_den * v])
        for col in range(8):
            piv = None
            for r in range(col, 8):
                if M[r][col] != 0:
                    piv = r; break
            if piv is None:
                return None
            M[col], M[piv] = M[piv], M[col]
            pv_val = M[col][col]
            for c_i in range(col, 9):
                M[col][c_i] /= pv_val
            for r in range(8):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    for c_i in range(col, 9):
                        M[r][c_i] -= fac * M[col][c_i]
        return [M[i][8] for i in range(8)]

    rng = random.Random(101)
    found = None
    for _ in range(5000):
        samp = rng.sample(ctrl, 4)
        sol = solve_8x8_frac(samp)
        if sol is None:
            continue
        a, b, c, d, e, f, g, h = sol
        bad = 0
        for x, y, u, v in ctrl:
            den = g * x + h * y + C_den
            if den == 0 or (a * x + b * y + c) / den != u or (d * x + e * y + f) / den != v:
                bad += 1
                if bad > 5:
                    break
        if bad <= 5:
            found = sol
            break
    assert found is not None, "Failed Rational Homography!"
    a, b, c, d, e, f, g, h = found

    # Search integer source coordinate in [1, 11]^2 (or solve linear system directly!)
    # Solve directly: (a - pu*g)*x + (b - pu*h)*y = pu*C_den - c; (d - pv*g)*x + (e - pv*h)*y = pv*C_den - f
    A11, A12, B1 = a - pu * g, b - pu * h, pu * C_den - c
    A21, A22, B2 = d - pv * g, e - pv * h, pv * C_den - f
    det = A11 * A22 - A12 * A21
    assert det != 0
    rx = (B1 * A22 - B2 * A12) / det
    ry = (A11 * B2 - A21 * B1) / det
    assert rx.denominator == 1 and ry.denominator == 1
    ans = f"{int(rx)},{int(ry)}"
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha
    return ans

def solve_blake2s_chain(spec, data):
    j = data[0]["json"]
    pages = j["pages"]
    term_digest = bytes.fromhex(j["terminal"])
    ans_sha = j.get("answer_sha256")

    by_frame = defaultdict(lambda: defaultdict(set))
    frame_cnt = {}
    for p_hex in pages:
        raw = bytes.fromhex(p_hex)
        if len(raw) < 10:
            continue
        crc_pkt = struct.unpack("<I", raw[-4:])[0]
        if (zlib.crc32(raw[:-4]) & 0xffffffff) != crc_pkt:
            continue
        fid, fidx, fcnt = struct.unpack("<IBB", raw[:6])
        body = raw[6:-4]
        by_frame[fid][fidx].add(body)
        frame_cnt[fid] = fcnt

    # Reassemble valid frames
    by_digest = defaultdict(list)
    seen_frames = set()
    for fid, parts in by_frame.items():
        cnt = frame_cnt[fid]
        if len(parts) != cnt or any(i not in parts for i in range(cnt)):
            continue
        for combo in itertools.product(*[parts[i] for i in range(cnt)]):
            frame = b"".join(combo)
            if len(frame) != 38:
                continue
            fcrc = struct.unpack("<I", frame[34:38])[0]
            if (zlib.crc32(frame[:34]) & 0xffffffff) != fcrc:
                continue
            seq = struct.unpack("<H", frame[:2])[0]
            parent = frame[2:14]
            payload = frame[14:22]
            digest = frame[22:34]
            if hashlib.blake2s(frame[:22], digest_size=12).digest() != digest:
                continue
            key = (seq, parent, payload, digest)
            if key not in seen_frames:
                seen_frames.add(key)
                by_digest[digest].append((seq, parent, payload))

    # Trace backwards from term_digest to b"\x00"*12
    zero = b"\x00" * 12
    hits = []
    def trace(cur_d, exp_seq, acc_rev):
        for seq, parent, pl in by_digest.get(cur_d, ()):
            if exp_seq is not None and seq != exp_seq:
                continue
            if parent == zero:
                if seq in (0, 1):
                    full = b"".join(reversed(acc_rev + [pl])).decode("ascii")
                    if not ans_sha or hashlib.sha256(full.encode("utf-8")).hexdigest() == ans_sha:
                        hits.append(full)
            else:
                trace(parent, seq - 1, acc_rev + [pl])

    trace(term_digest, None, [])
    assert len(hits) == 1, f"Expected 1 BLAKE2s chain, got {len(hits)}"
    return hits[0]

def solve_street_offsets(spec, data):
    j = data[0]["json"]
    constraints = j["constraints"]
    ans_sha = j.get("answer_sha256")
    nodes = sorted({x for a, b, _ in constraints for x in (a, b)})
    N = len(nodes)
    idx_of = {nd: i for i, nd in enumerate(nodes)}
    edges = [(idx_of[a], idx_of[b], int(d)) for a, b, d in constraints]

    # Random spanning tree + check if exact 6 edges disagree
    rng = random.Random(666)
    e_idxs = list(range(len(edges)))
    for _ in range(10000):
        rng.shuffle(e_idxs)
        parent = list(range(N))
        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        tree_adj = [[] for _ in range(N)]
        t_cnt = 0
        for ei in e_idxs:
            u, v, d = edges[ei]
            ru, rv = find(u), find(v)
            if ru != rv:
                parent[ru] = rv
                tree_adj[u].append((v, d))
                tree_adj[v].append((u, -d))
                t_cnt += 1
                if t_cnt == N - 1:
                    break
        if t_cnt < N - 1:
            continue
        pos = [None] * N
        pos[0] = 0
        stk = [0]
        while stk:
            u = stk.pop()
            for v, d in tree_adj[u]:
                if pos[v] is None:
                    pos[v] = pos[u] + d
                    stk.append(v)
        bad = sum(1 for u, v, d in edges if pos[v] - pos[u] != d)
        if bad == 6:
            order_asc = [nodes[i] for i in sorted(range(N), key=lambda i: pos[i])]
            for cand in (order_asc, list(reversed(order_asc))):
                ans = ",".join(cand)
                if ans_sha:
                    if hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha:
                        return ans
                else:
                    return ans
    raise RuntimeError("Failed Signed Street Offsets!")

def solve_scan_records(spec, data):
    import base64, re
    j = data[0]["json"]
    img = base64.b64decode(j["image"])
    term_digest = bytes.fromhex(j["terminal"])
    ans_sha = j.get("answer_sha256")
    m = re.search(r'marker ([0-9a-fA-F]+)', spec)
    marker = bytes.fromhex(m.group(1)) if m else b"\x9d\x53\x52"

    by_digest = defaultdict(list)
    seen = set()
    pos = 0
    mlen = len(marker)
    N = len(img)
    while True:
        idx = img.find(marker, pos)
        if idx == -1:
            break
        pos = idx + 1
        off = idx + mlen
        if off + 23 > N:
            continue
        seq = struct.unpack(">H", img[off:off+2])[0]
        parent = img[off+6:off+22]
        plen = img[off+22]
        end_pl = off + 23 + plen
        if end_pl + 20 > N:
            continue
        payload = img[off+23:end_pl]
        digest = img[end_pl:end_pl+16]
        crc_pkt = struct.unpack(">I", img[end_pl+16:end_pl+20])[0]
        if (zlib.crc32(img[off:end_pl+16]) & 0xffffffff) != crc_pkt:
            continue
        if hashlib.sha256(img[off:end_pl]).digest()[:16] != digest:
            continue
        key = (seq, parent, payload, digest)
        if key not in seen:
            seen.add(key)
            by_digest[digest].append((seq, parent, payload))

    zero = b"\x00" * 16
    hits = []
    def trace(cur_d, exp_seq, acc_rev):
        for seq, parent, pl in by_digest.get(cur_d, ()):
            if exp_seq is not None and seq != exp_seq:
                continue
            if parent == zero:
                if seq in (0, 1):
                    full = b"".join(reversed(acc_rev + [pl])).decode("ascii")
                    if not ans_sha or hashlib.sha256(full.encode("utf-8")).hexdigest() == ans_sha:
                        hits.append(full)
            else:
                trace(parent, seq - 1, acc_rev + [pl])

    trace(term_digest, None, [])
    assert len(hits) == 1, f"Expected 1 Scan Records chain, got {len(hits)}"
    return hits[0]

def solve_xor_replicas(spec, data):
    j = data[0]["json"]
    rows = j["rows"]
    ans_sha = j.get("answer_sha256")

    by_seq = defaultdict(list)
    for seq, key, sprev, stored, crc in rows:
        by_seq[seq].append((key, sprev, stored, crc))

    def decode_stored(key, sprev, stored):
        out = bytearray()
        prev = sprev
        for b in stored:
            pt = b ^ prev ^ key
            out.append(pt)
            prev = pt
        return bytes(out)

    parts = []
    for seq in sorted(by_seq.keys()):
        reps = by_seq[seq]
        key, sprev, _, exp_crc = reps[0]
        L = len(reps[0][2])
        # Majority vote per byte position; fallback to Cartesian product of observed values per pos
        maj = [Counter(r[2][i] for r in reps).most_common(1)[0][0] for i in range(L)]
        pt = decode_stored(key, sprev, maj)
        if (zlib.crc32(pt) & 0xffffffff) != exp_crc:
            # Try distinct observed byte values at each position (sorted by frequency desc)
            cands_per_pos = [[v for v, _ in Counter(r[2][i] for r in reps).most_common()] for i in range(L)]
            found_pt = None
            for combo in itertools.product(*cands_per_pos):
                p2 = decode_stored(key, sprev, combo)
                if (zlib.crc32(p2) & 0xffffffff) == exp_crc:
                    found_pt = p2
                    break
            assert found_pt is not None, f"Failed XOR Replicas seq {seq}"
            pt = found_pt
        parts.append(pt.decode("ascii"))
    ans = "".join(parts)
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha
    return ans

def solve_poly_erasure_lanes(spec, data):
    j = data[0]["json"]
    p = j["p"]
    lane_x = {lane: x for lane, x in j["lane_calibration"]}
    ans_sha = j.get("answer_sha256")
    by_stripe = defaultdict(list)
    for st_i, lane, y in j["packets"]:
        by_stripe[st_i].append((lane_x[lane], y % p))

    k = 6
    out = bytearray()
    for st_i in sorted(by_stripe.keys()):
        pts = by_stripe[st_i]
        # Interpolate degree k-1 poly from first k points, verify remaining
        samp = pts[:k]
        A = []
        rhs = []
        for x, y in samp:
            row = []
            xp = 1
            for _ in range(k):
                row.append(xp)
                xp = (xp * x) % p
            A.append(row)
            rhs.append(y)
        coeffs = fc_solve.gauss_mod(A, rhs, p)
        assert coeffs is not None
        for x, y in pts[k:]:
            val = 0
            for c in reversed(coeffs):
                val = (val * x + c) % p
            assert val == y
        out.extend(coeffs)
    ans = out.decode("ascii")
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha
    return ans

def solve_quad_cubic_crt(spec, data):
    from sympy.ntheory.modular import crt
    j = data[0]["json"]
    ans_sha = j.get("answer_sha256")
    ps = []
    vs = []
    for p, rsum, rprod, a, b, qtag, ctag in j["rows"]:
        cands = [v for v in range(p)
                 if (v * v - rsum * v + rprod) % p == 0
                 and (a * v * v + b * v) % p == qtag % p
                 and (v * v * v + 3 * v + 5) % p == ctag % p]
        assert len(cands) == 1, f"Row p={p} cands={cands}"
        ps.append(p)
        vs.append(cands[0])
    val, _ = crt(ps, vs)
    ans = str(int(val))
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha
    return ans

def solve_circular_genome(spec, data):
    by_name = {f["name"]: f for f in data}
    sr = by_name["short-reads.json"]["json"]
    pr = by_name["paired-reads.json"]["json"]
    L = sr["length"]
    K = sr["k"]
    depth = sr["nominal_depth"]
    anchor = sr["anchor"]
    bridges = pr["bridges"]

    comp = str.maketrans("ACGT", "TGCA")
    def rc(s):
        return s.translate(comp)[::-1]
    def canon(s):
        r = rc(s)
        return s if s < r else r

    raw_cnt = Counter(canon(r) for r in sr["reads"])
    mult = {}
    for c, cnt in raw_cnt.items():
        # nearest integer (round half up)
        m = (2 * cnt + depth) // (2 * depth)
        if m > 0:
            mult[c] = m
    assert sum(mult.values()) == L, f"Total mult {sum(mult.values())} != {L}"

    # Build directed adjacency between oriented k-mers (edge from u to v if u[1:]==v[:-1])
    # All valid oriented k-mers: for each c in mult, both c and rc(c)
    valid_oriented = set()
    for c in mult:
        valid_oriented.add(c)
        valid_oriented.add(rc(c))

    # Map (k-1)-mer prefix -> list of valid oriented k-mers
    by_pref = defaultdict(list)
    for km in valid_oriented:
        by_pref[km[:-1]].append(km)

    # Precompute compressed jumps: from any k-mer u, while len(by_pref[u[1:]]) == 1 and next doesn't branch
    # Actually simple DFS over oriented k-mers with remaining canonical budget `rem[c]`!
    # Because non-repeat k-mers have out_degree 1, a tight loop fast-forwards along forced paths!
    rem = dict(mult)
    rem[canon(anchor)] -= 1
    assert rem[canon(anchor)] == 0 # anchor is unique

    # Precompute bridges as set of required pairs (either (left, right, d) or (rc(right), rc(left), d))
    bridge_reqs = []
    for b in bridges:
        lt, rt, d = b["left"], b["right"], b["start_distance"]
        bridge_reqs.append(((lt, rt, d), (rc(rt), rc(lt), d)))

    def check_bridges(seq):
        dbl = seq + seq
        km_pos = defaultdict(list)
        for i in range(L):
            km_pos[dbl[i:i+K]].append(i)
        for (l1, r1, d1), (l2, r2, d2) in bridge_reqs:
            ok = False
            for p in km_pos.get(l1, ()):
                if dbl[(p + d1) % L : (p + d1) % L + K] == r1:
                    ok = True; break
            if not ok:
                for p in km_pos.get(l2, ()):
                    if dbl[(p + d2) % L : (p + d2) % L + K] == r2:
                        ok = True; break
            if not ok:
                return False
        return True

    solutions = []
    path_chars = list(anchor) # length K; we need L - K more chars? Wait: circular seq of length L has L k-mers!
    # Specifically, k-mer 0 is seq[0:K], k-mer i is seq[i:i+K] (mod L).
    # After placing k-mer 0 (anchor), we take L - 1 transitions!
    # The last k-mer (index L-1) must transition back to anchor (i.e. last_km[1:] == anchor[:-1])!
    # And the circular sequence is simply the first base of each of the L k-mers (or anchor + next L-K bases)!

    def dfs(cur_km, steps_done):
        # Fast-forward forced single-choice transitions!
        undo = []
        added_chars = 0
        while steps_done < L - 1:
            cands = [nxt for nxt in by_pref[cur_km[1:]] if rem[canon(nxt)] > 0]
            if not cands:
                # Dead end: undo
                for c_k in undo:
                    rem[c_k] += 1
                if added_chars:
                    del path_chars[-added_chars:]
                return
            if len(cands) == 1:
                nxt = cands[0]
                ck = canon(nxt)
                rem[ck] -= 1
                undo.append(ck)
                steps_done += 1
                if steps_done <= L - K:
                    path_chars.append(nxt[-1])
                    added_chars += 1
                cur_km = nxt
            else:
                # Branch!
                for nxt in cands:
                    ck = canon(nxt)
                    rem[ck] -= 1
                    pushed = False
                    if steps_done + 1 <= L - K:
                        path_chars.append(nxt[-1])
                        pushed = True
                    dfs(nxt, steps_done + 1)
                    if pushed:
                        path_chars.pop()
                    rem[ck] += 1
                # Undo fast-forwarded steps
                for c_k in undo:
                    rem[c_k] += 1
                if added_chars:
                    del path_chars[-added_chars:]
                return

        # steps_done == L - 1: verify closure back to anchor!
        if cur_km[1:] == anchor[:-1]:
            seq = "".join(path_chars)
            assert len(seq) == L
            if check_bridges(seq):
                solutions.append(seq)

        for c_k in undo:
            rem[c_k] += 1
        if added_chars:
            del path_chars[-added_chars:]

    dfs(anchor, 0)
    assert len(solutions) == 1, f"Expected 1 circular genome, got {len(solutions)}"
    return solutions[0]

def solve_quadratic_clock(spec, data):
    import math
    from fractions import Fraction
    j = data[0]["json"]
    ties = j["tie_points"]
    targets = j["targets"]
    ans_sha = j.get("answer_sha256")

    by_ch = defaultdict(list)
    for ch, t, loc in ties:
        by_ch[ch].append((t, loc))

    quads = {} # ch -> (a, b, c)
    for ch, pts in by_ch.items():
        # Try triples of points for exact integer (a, b, c) with a > 0
        best = None # (matches, a, b, c)
        for p1, p2, p3 in itertools.combinations(pts, 3):
            t1, y1 = p1; t2, y2 = p2; t3, y3 = p3
            if t1 == t2 or t1 == t3 or t2 == t3:
                continue
            # Lagrange / Vandermonde exact integer
            d12 = t1 - t2; d13 = t1 - t3; d23 = t2 - t3
            a_f = Fraction(y1, d12 * d13) - Fraction(y2, d12 * d23) + Fraction(y3, d13 * d23)
            if a_f.denominator != 1 or a_f <= 0:
                continue
            a = int(a_f)
            # y1 - a*t1^2 = b*t1 + c; y2 - a*t2^2 = b*t2 + c
            r1 = y1 - a * t1 * t1
            r2 = y2 - a * t2 * t2
            if (r1 - r2) % d12 != 0:
                continue
            b = (r1 - r2) // d12
            c = r1 - b * t1
            m = sum(1 for t, y in pts if a * t * t + b * t + c == y)
            if best is None or m > best[0]:
                best = (m, a, b, c)
            if m >= len(pts) - 2:
                break
        assert best is not None
        quads[ch] = best[1:]

    out = []
    for ch, loc in targets:
        a, b, c = quads[ch]
        disc = b * b - 4 * a * (c - loc)
        assert disc >= 0
        s = math.isqrt(disc)
        assert s * s == disc
        roots = []
        for num in (-b + s, -b - s):
            if num % (2 * a) == 0:
                t = num // (2 * a)
                if 0 <= t < 100000 and a * t * t + b * t + c == loc:
                    roots.append(t)
        roots = sorted(set(roots))
        assert len(roots) == 1, f"Target {(ch, loc)} roots={roots}"
        out.append(roots[0])

    ans = ",".join(map(str, out))
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha
    return ans

def solve_point_clouds(spec, data):
    j = data[0]["json"]
    gpts = [tuple(p) for p in j["global"]]
    gset = set(gpts)
    scans = sorted(j["scans"], key=lambda s: s["id"])
    need = j["matching_points"]

    signed_perms = [(perm, signs)
                    for perm in itertools.permutations([0, 1, 2])
                    for signs in itertools.product([-1, 1], repeat=3)]

    out_parts = []
    for sc in scans:
        lpts = sc["points"]
        found = []
        for perm, signs in signed_perms:
            qpts = [(signs[0] * p[perm[0]], signs[1] * p[perm[1]], signs[2] * p[perm[2]]) for p in lpts]
            cnt = Counter()
            for gx, gy, gz in gpts:
                for qx, qy, qz in qpts:
                    cnt[(gx - qx, gy - qy, gz - qz)] += 1
            off, votes = cnt.most_common(1)[0]
            if votes == need:
                # Double check unique point matches
                ox, oy, oz = off
                matched = sum(1 for qx, qy, qz in qpts if (qx + ox, qy + oy, qz + oz) in gset)
                if matched == need:
                    found.append((perm, signs, off))
        assert len(found) == 1, f"Scan {sc['id']} ambiguous: {found}"
        perm, signs, off = found[0]
        vals = list(perm) + list(signs) + list(off)
        out_parts.append(f"{sc['id']}:{','.join(map(str, vals))}")
    return ";".join(out_parts)

jtf_solve.DESC_MATCHERS.append(("Three survey crews use different local coordinate datums", "Survey Datum 2D"))
jtf_solve.DESC_MATCHERS.append(("Pack fifteen fictional cargo items into identical containers", "Cargo Packing"))
jtf_solve.DESC_MATCHERS.append(("A directed route begins at the first node at time zero, ends at the last node", "Timetable Direct"))
jtf_solve.DESC_MATCHERS.append(("Two sets have nine fictional participants. Preferences list opposite participants", "Stable Matching"))
jtf_solve.DESC_MATCHERS.append(("One unknown rational homography maps survey coordinates", "Rational Homography"))
jtf_solve.DESC_MATCHERS.append(("Each page is frame ID:u32le, fragment index:u8", "BLAKE2s Chain"))
jtf_solve.DESC_MATCHERS.append(("The signed street offsets map identical station labels", "Street Offsets"))
jtf_solve.DESC_MATCHERS.append(("Scan records: marker", "Scan Records"))
jtf_solve.DESC_MATCHERS.append(("Rows are sequence, XOR key, starting previous byte", "XOR Replicas"))
jtf_solve.DESC_MATCHERS.append(("Each six-cell block is evaluated as a polynomial over F257", "Poly Erasure Lanes"))
jtf_solve.DESC_MATCHERS.append(("Rows are p, unordered root sum, root product", "Quad Cubic CRT"))
jtf_solve.DESC_MATCHERS.append(("The fictional circular molecule contains repeated islands", "Circular Genome"))
jtf_solve.DESC_MATCHERS.append(("Each channel clock is an unknown integer quadratic in UTC tick", "Quadratic Clock"))
jtf_solve.DESC_MATCHERS.append(("A fictional scanner records anonymous 3-D point clouds", "Point Clouds"))

ALL_SOLVERS = dict(fc_solve.SOLVERS)
ALL_SOLVERS.update(jtf_solve.EXTRA_SOLVERS)
ALL_SOLVERS["Survey Datum 2D"] = solve_survey_datum_2d
ALL_SOLVERS["Cargo Packing"] = solve_cargo_packing
ALL_SOLVERS["Timetable Direct"] = solve_timetable_direct
ALL_SOLVERS["Stable Matching"] = solve_stable_matching
ALL_SOLVERS["Rational Homography"] = solve_rational_homography
ALL_SOLVERS["BLAKE2s Chain"] = solve_blake2s_chain
ALL_SOLVERS["Street Offsets"] = solve_street_offsets
ALL_SOLVERS["Scan Records"] = solve_scan_records
ALL_SOLVERS["XOR Replicas"] = solve_xor_replicas
ALL_SOLVERS["Poly Erasure Lanes"] = solve_poly_erasure_lanes
ALL_SOLVERS["Quad Cubic CRT"] = solve_quad_cubic_crt
ALL_SOLVERS["Circular Genome"] = solve_circular_genome
ALL_SOLVERS["Quadratic Clock"] = solve_quadratic_clock
ALL_SOLVERS["Point Clouds"] = solve_point_clouds

def load_pcap_archive():
    raw = open(PCAP_PATH, "rb").read()
    pos = 24
    frags = defaultdict(dict)
    complete = []
    while pos + 16 <= len(raw):
        ts, tu, incl, orig = struct.unpack("<IIII", raw[pos:pos+16])
        d = raw[pos+16:pos+16+incl]
        ihl = (d[14] & 0x0f) * 4
        tot_len, ip_id, flags_off = struct.unpack(">HHH", d[16:22])
        proto = d[23]
        src, dst = d[26:30], d[30:34]
        mf = (flags_off >> 13) & 1
        off = (flags_off & 0x1fff) * 8
        ip_pl = d[14+ihl : 14+tot_len]
        if mf == 0 and off == 0:
            complete.append(ip_pl)
        else:
            frags[(src, dst, ip_id, proto)][off] = ip_pl
        pos += 16 + incl
    for key, fdict in frags.items():
        buf = bytearray()
        cur = 0
        for o in sorted(fdict.keys()):
            assert o == cur
            buf.extend(fdict[o])
            cur += len(fdict[o])
        complete.append(bytes(buf))

    control = None
    ldp_parts = defaultdict(list)
    ldp_total = None
    lda_parts = defaultdict(dict)
    lda_total = {}
    bad_crc = 0

    for ip_pl in complete:
        sp, dp, ulen, csum = struct.unpack(">HHHH", ip_pl[:8])
        pl = ip_pl[8:ulen]
        magic = pl[:4]
        if magic == b"LDC3":
            control = json.loads(pl[4:].decode("utf-8"))
        elif magic in (b"LDP3", b"LDA3"):
            seq, part, total, ln = struct.unpack(">HHHH", pl[4:12])
            body = pl[12:12+ln]
            crc_pkt = struct.unpack(">I", pl[12+ln:16+ln])[0]
            crc_calc = zlib.crc32(pl[:12+ln]) & 0xffffffff
            if crc_calc != crc_pkt:
                bad_crc += 1
                continue
            if magic == b"LDP3":
                assert seq == 0
                ldp_total = total
                if body not in ldp_parts[part]:
                    ldp_parts[part].append(body)
            else:
                lda_total[seq] = total
                lda_parts[seq][part] = body

    print(f"Parsed PCAP: bad_crc={bad_crc}, ldp_parts={len(ldp_parts)}/{ldp_total}, lda_seqs={len(lda_parts)}")
    dispatch = None
    for combo in itertools.product(*[ldp_parts[i] for i in range(ldp_total)]):
        comp_dispatch = b"".join(combo)
        if hashlib.sha256(comp_dispatch).hexdigest() == control["anchor_sha256"]:
            dispatch = zlib.decompress(comp_dispatch).decode("utf-8")
            break
    assert dispatch is not None, "anchor_sha256 mismatch!"
    print("Recovered dispatch:", dispatch)

    records = {}
    for seq in range(1, control["count"] + 1):
        tot = lda_total[seq]
        assert len(lda_parts[seq]) == tot, f"Missing parts for seq {seq}: {len(lda_parts[seq])}/{tot}"
        records[seq] = b"".join(lda_parts[seq][i] for i in range(tot))
    return control, dispatch, records

def decrypt_record(control, seq, prev_utf8, ct):
    seed = control["domain"].encode("ascii") + struct.pack(">I", seq) + prev_utf8.encode("utf-8")
    ks = hashlib.shake_256(seed).digest(len(ct))
    pt_z = bytes(a ^ b for a, b in zip(ct, ks))
    return zlib.decompress(pt_z)

def parse_lnp3(blob):
    assert blob[:4] == b"LNP3"
    pos = 4
    items = []
    while pos < len(blob):
        ln = struct.unpack("<I", blob[pos:pos+4])[0]
        pos += 4
        obj = json.loads(blob[pos:pos+ln].decode("utf-8"))
        pos += ln
        items.append(obj)
    return items

def load_state():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH) as f:
            return json.load(f)
    return {"answers": {}}

def save_state(st):
    with open(STATE_PATH, "w") as f:
        json.dump(st, f, indent=2)

def run():
    control, dispatch, records = load_pcap_archive()
    st = load_state()
    total = control["count"]

    for seq in range(1, total + 1):
        prev = dispatch if seq == 1 else st["answers"][str(seq - 1)]
        blob = decrypt_record(control, seq, prev, records[seq])
        if not blob.startswith(b"LNP3"):
            print(f"\n*** TERMINAL RECORD {seq} ***")
            print(blob.decode("utf-8", errors="replace"))
            return
        items = parse_lnp3(blob)
        if seq == 1 and str(seq) not in st["answers"]:
            print("Sample LNP3 item keys:", [list(it.keys()) for it in items])
        if str(seq) in st["answers"]:
            titles = [it.get("title") or it.get("name") or "?" for it in items]
            print(f"[Rec {seq:2d}] cached ({', '.join(titles)})")
            continue

        t0 = time.time()
        ans_list = []
        for idx, it in enumerate(items):
            spec = it.get("specification") or it.get("spec") or it.get("description") or ""
            first_line = spec.splitlines()[0].strip() if spec else ""
            title = it.get("title") or it.get("name") or (first_line if first_line in ALL_SOLVERS else None)
            data = it.get("observations") or it.get("data") or it.get("evidence") or it.get("files")
            if title not in ALL_SOLVERS:
                title = jtf_solve.match_solver(spec)
            if title is None or title not in ALL_SOLVERS:
                print(f"\n[Rec {seq:2d} Task {idx}] UNKNOWN task! Keys={list(it.keys())}, first_line={first_line!r}")
                print("SPEC:\n", spec[:1000])
                if isinstance(data, list):
                    print(f"DATA list len={len(data)}, names={[x.get('name') for x in data[:5]]}")
                else:
                    print("DATA preview:", json.dumps(data)[:500])
                return
            a = ALL_SOLVERS[title](spec, data)
            print(f"  [Rec {seq:2d} Task {idx}] {title} -> {a[:90]}{'...' if len(a)>90 else ''}")
            ans_list.append(a)
        combined = "\n".join(ans_list)
        if seq < total:
            try:
                nxt = decrypt_record(control, seq + 1, combined, records[seq + 1])
                print(f"[Rec {seq:2d}] VERIFIED in {time.time()-t0:.2f}s! Next magic={nxt[:8]}")
                st["answers"][str(seq)] = combined
                save_state(st)
            except Exception as e:
                print(f"[Rec {seq:2d}] VERIFICATION FAILED: {e}")
                print("Combined:", combined)
                return

if __name__ == "__main__":
    run()
