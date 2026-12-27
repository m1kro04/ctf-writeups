import hashlib
import json
import struct
import zlib
import numpy as np

SOLVERS = {}

def register(name):
    def dec(fn):
        SOLVERS[name] = fn
        return fn
    return dec

def gf2_solve(A_rows, rhs_bits, n_vars):
    # Gaussian elimination over GF(2) using Python big ints
    pivots = {}
    for row_mask, b in zip(A_rows, rhs_bits):
        m = row_mask
        v = b & 1
        while m:
            lsb = m & -m
            col = lsb.bit_length() - 1
            if col in pivots:
                pm, pv = pivots[col]
                m ^= pm
                v ^= pv
            else:
                pivots[col] = (m, v)
                break
        if m == 0 and v != 0:
            raise ValueError("Inconsistent GF(2) system")
    # Back-substitute
    sol = [0] * n_vars
    for col in sorted(pivots.keys(), reverse=True):
        pm, pv = pivots[col]
        # clear bits > col
        val = pv
        rem = pm ^ (1 << col)
        while rem:
            lsb = rem & -rem
            c2 = lsb.bit_length() - 1
            val ^= sol[c2]
            rem ^= lsb
        sol[col] = val
    return sol

@register("Unwritten Parities")
def solve_unwritten_parities(rec):
    obj = rec["observations"][0]["json"]
    w = obj["width"]
    h = obj.get("height", w)
    N = w * h
    known = {int(k): int(v) for k, v in obj["known"].items()}
    rows = []
    rhs = []
    for k, v in known.items():
        rows.append(1 << k)
        rhs.append(v)
    for p in obj["parities"]:
        mask = 0
        for cell in p["cells"]:
            mask ^= (1 << cell)
        rows.append(mask)
        rhs.append(int(p["parity"]))
    sol = gf2_solve(rows, rhs, N)
    ans = "".join(str(b) for b in sol)
    if "checksum" in obj:
        crc = zlib.crc32(ans.encode("ascii")) & 0xffffffff
        assert crc == obj["checksum"], f"CRC mismatch {crc} != {obj['checksum']}"
    return ans

@register("Carry Cipher")
def solve_carry_cipher(rec):
    obj = rec["observations"][0]["json"]
    p = obj["p"]
    probes = obj["probes"]
    # Solve (x_{t+1} - 3*x_t)*a - 2*b == y_{t+1} - 4*y_t - 5*x_t (mod p)
    # Build two equations
    eqs = []
    for xs, ys in probes:
        for t in range(len(xs) - 1):
            c_a = (xs[t+1] - 3 * xs[t]) % p
            c_b = (-2) % p
            r = (ys[t+1] - 4 * ys[t] - 5 * xs[t]) % p
            eqs.append((c_a, c_b, r))
    # Subtract two equations with different c_a to eliminate b
    c_a0, c_b0, r0 = eqs[0]
    a = b = None
    for c_a1, c_b1, r1 in eqs[1:]:
        da = (c_a1 - c_a0) % p
        if da != 0:
            a = ((r1 - r0) * pow(da, -1, p)) % p
            b = ((c_a0 * a - r0) * pow(2, -1, p)) % p
            break
    assert a is not None
    # Recover S0 from probes
    S0s = set()
    for xs, ys in probes:
        S0 = (ys[0] - a * xs[0] - b) % p
        S0s.add(S0)
        # Verify full probe
        S = S0
        for x, y in zip(xs, ys):
            assert (a * x + b + S) % p == y
            S = (3 * S + 5 * x + y) % p
    assert len(S0s) == 1
    S = next(iter(S0s))
    ia = pow(a, -1, p)
    out = bytearray()
    for y in obj["target"]:
        x = ((y - b - S) * ia) % p
        out.append(x)
        S = (3 * S + 5 * x + y) % p
    ans = out.decode("ascii")
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

@register("Triangular Function")
def solve_triangular_function(rec):
    obj = rec["observations"][0]["json"]
    w = obj["width"]
    probes = obj["probes"]
    xs = [p[0] for p in probes]
    ys = [p[1] for p in probes]

    # Recover f_i(x_0..x_{i-1}) = y_i ^ x_i for each i = 0..w-1 via GF(2) solve over monomials up to deg 2!
    # Wait: even faster for i >= 2: we know there is 1 constant + i linear + 1 quadratic pair!
    # Solving the full 1 + i + i*(i-1)/2 <= 277 variable GF(2) system with 360 probes is exact and fast.
    polys = [] # list of lists of monomial bitmasks for each bit i
    for i in range(w):
        mons = [0] + [1 << j for j in range(i)]
        if i >= 2:
            for j in range(i):
                for k in range(j + 1, i):
                    mons.append((1 << j) | (1 << k))
        n_m = len(mons)
        A_rows = []
        rhs = []
        for x, y in probes:
            row = 1 # constant term
            # linear terms
            low = x & ((1 << i) - 1)
            row |= (low << 1)
            if i >= 2:
                idx = 1 + i
                for j in range(i):
                    if (low >> j) & 1:
                        # bits k > j that are 1 in low
                        hi_bits = low >> (j + 1)
                        # shift into position
                        row |= (hi_bits << idx)
                    idx += (i - 1 - j)
            A_rows.append(row)
            rhs.append(((y >> i) ^ (x >> i)) & 1)
        sol = gf2_solve(A_rows, rhs, n_m)
        active = [mons[m_i] for m_i, b in enumerate(sol) if b]
        # Verify on all probes!
        for x, y in probes:
            val = 0
            for mm in active:
                if (x & mm) == mm:
                    val ^= 1
            assert val == (((y >> i) ^ (x >> i)) & 1), f"Bit {i} poly verify failed"
        polys.append(active)

    # Invert target words
    raw = bytearray()
    n_bytes = w // 8
    for y in obj["target"]:
        x = 0
        for i in range(w):
            val = 0
            for mm in polys[i]:
                if (x & mm) == mm:
                    val ^= 1
            xi = ((y >> i) & 1) ^ val
            if xi:
                x |= (1 << i)
        raw.extend(x.to_bytes(n_bytes, "little"))
    # Strip trailing zero padding
    pt = raw.rstrip(b"\x00").decode("ascii")
    if "answer_sha256" in obj:
        assert hashlib.sha256(pt.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return pt

@register("Column Cipher")
def solve_column_cipher(rec):
    obj = rec["observations"][0]["json"]
    probes = obj["probes"]
    target = obj["target"]
    tlen = obj["length"]
    # Infer block size B (divides all probe lengths and target length; spec says 7)
    import math, re
    B = math.gcd(len(target), *(len(p[0]) for p in probes))
    # If B is a multiple of 7, check spec
    if B > 7 and B % 7 == 0:
        B = 7
    blocks_in = []
    blocks_out = []
    for pin, pout in probes:
        for i in range(0, len(pin), B):
            blocks_in.append(pin[i:i+B])
            blocks_out.append(pout[i:i+B])

    # For each (out_pos j, in_pos p), check functional consistency!
    perm = [None] * B # out[j] = sub[in[perm[j]]]
    sub = {}
    for j in range(B):
        cands = []
        for p in range(B):
            mp = {}
            rev = {}
            ok = True
            for bi, bo in zip(blocks_in, blocks_out):
                ci, co = bi[p], bo[j]
                if ci in mp and mp[ci] != co:
                    ok = False; break
                if co in rev and rev[co] != ci:
                    ok = False; break
                mp[ci] = co; rev[co] = ci
            if ok:
                cands.append((p, mp))
        assert len(cands) == 1, f"Column {j} cands={len(cands)}"
        perm[j] = cands[0][0]
        for k, v in cands[0][1].items():
            if k in sub: assert sub[k] == v
            sub[k] = v

    # If any single alphabet char is missing from sub (bijection on alphabet), deduce it!
    alpha = obj["alphabet"]
    missing_in = set(alpha) - set(sub.keys())
    missing_out = set(alpha) - set(sub.values())
    if len(missing_in) == 1:
        sub[next(iter(missing_in))] = next(iter(missing_out))

    inv_sub = {v: k for k, v in sub.items()}
    out_chars = []
    for i in range(0, len(target), B):
        blk = target[i:i+B]
        orig = [None] * B
        for j in range(B):
            orig[perm[j]] = inv_sub[blk[j]]
        out_chars.extend(orig)
    ans = "".join(out_chars)[:tlen]
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans


def fit_similarity(src, dst):
    # Fit dst ~ s * R * src + t (no reflection; apply reflection to src beforehand)
    # Using complex numbers: dst_z ~ a * src_z + b
    sz = src[:, 0] + 1j * src[:, 1]
    dz = dst[:, 0] + 1j * dst[:, 1]
    sz_m = sz.mean()
    dz_m = dz.mean()
    a = np.vdot(sz - sz_m, dz - dz_m) / np.vdot(sz - sz_m, sz - sz_m)
    b = dz_m - a * sz_m
    return a, b

@register("Cold Constellation: Twin Plates")
def solve_cold_constellation(rec):
    obs = {ob["name"]: ob["json"] for ob in rec["observations"]}
    cat = obs["catalog.json"]["stars"]
    plate = obs["plate.json"]
    cat_map = {s[0]: np.array([float(s[1]), float(s[2])]) for s in cat}
    cat_ids = [s[0] for s in cat]
    cat_pts = np.array([[float(s[1]), float(s[2])] for s in cat])

    fids = np.array(plate["fiducials"], dtype=float)
    det = np.array(plate["detected_stars"], dtype=float)
    poss_ids = plate["possible_fiducial_ids"]
    poss_pts = np.array([cat_map[sid] for sid in poss_ids])
    n_gen = plate["genuine_stars"]
    smin, smax = plate["scale_bounds"]
    tol = float(plate["matching_tolerance"])

    f0, f1 = fids[0], fids[1]
    df = np.linalg.norm(f1 - f0)
    fz = fids[:, 0] + 1j * fids[:, 1]

    for reflect in [False, True]:
        p_pts = poss_pts.copy()
        c_pts = cat_pts.copy()
        if reflect:
            p_pts[:, 1] = -p_pts[:, 1]
            c_pts[:, 1] = -c_pts[:, 1]
        pz = p_pts[:, 0] + 1j * p_pts[:, 1]
        cz = c_pts[:, 0] + 1j * c_pts[:, 1]

        for i in range(len(poss_ids)):
            for j in range(len(poss_ids)):
                if i == j: continue
                ds = abs(pz[j] - pz[i])
                if ds < 1e-6: continue
                sc = df / ds
                if not (smin * 0.95 <= sc <= smax * 1.05):
                    continue
                a = (fz[1] - fz[0]) / (pz[j] - pz[i])
                b = fz[0] - a * pz[i]
                # Map other fiducials back to catalog space
                inv_f = (fz[2:] - b) / a
                # Check nearest in pz for each of fids[2], fids[3], fids[4]
                fid_idxs = [i, j]
                ok = True
                for k in range(len(inv_f)):
                    dists = np.abs(pz - inv_f[k]) * abs(a)
                    best = int(np.argmin(dists))
                    if dists[best] > tol * 2.5 + 3.0 or best in fid_idxs:
                        ok = False
                        break
                    fid_idxs.append(best)
                if not ok:
                    continue
                # Refine similarity over all 5 fiducials!
                a, b = fit_similarity(p_pts[fid_idxs], fids)
                # Check fiducial residuals
                res_f = np.abs(a * pz[fid_idxs] + b - fz)
                if res_f.max() > tol + 1.5:
                    continue
                # Project all catalog stars to plate space and find matches to det
                pred_c = a * cz + b
                dz = det[:, 0] + 1j * det[:, 1]
                # Distance matrix (len(cat) x len(det))
                fid_id_set = {poss_ids[k] for k in fid_idxs}
                matches = []
                for di in range(len(det)):
                    dists = np.abs(pred_c - dz[di])
                    best_c = int(np.argmin(dists))
                    if dists[best_c] <= tol + 2.0 and cat_ids[best_c] not in fid_id_set:
                        matches.append((best_c, di, dists[best_c]))
                if len(matches) < n_gen:
                    continue
                # Refine fit using fiducials + matched stars!
                matches.sort(key=lambda x: x[2])
                use_m = matches[:n_gen]
                src_all = np.vstack([p_pts[fid_idxs], c_pts[[m[0] for m in use_m]]])
                dst_all = np.vstack([fids, det[[m[1] for m in use_m]]])
                a, b = fit_similarity(src_all, dst_all)
                if not (smin <= abs(a) <= smax):
                    continue
                # Final re-match against all catalog stars
                pred_c = a * cz + b
                final_f = np.abs(a * pz[fid_idxs] + b - fz)
                final_matches = []
                for di in range(len(det)):
                    dists = np.abs(pred_c - dz[di])
                    best_c = int(np.argmin(dists))
                    if dists[best_c] <= tol and cat_ids[best_c] not in fid_id_set:
                        final_matches.append((cat_ids[best_c], di, dists[best_c]))
                if final_f.max() <= tol and len(final_matches) == n_gen and len({m[0] for m in final_matches}) == n_gen:
                    star_ids = sorted(m[0] for m in final_matches)
                    fid_ids = sorted(fid_id_set)
                    return ",".join(star_ids) + "|" + ",".join(fid_ids)
    raise RuntimeError("Cold Constellation: no valid fit found")

_RC_TRANS = str.maketrans("ACGT", "TGCA")
def rc(s):
    return s.translate(_RC_TRANS)[::-1]

def canon_kmer(s):
    r = rc(s)
    return s if s < r else r

@register("Circular Bloom: Repeated Islands")
def solve_circular_bloom(rec):
    obs = {ob["name"]: ob["json"] for ob in rec["observations"]}
    sr = obs["short-reads.json"]
    pr = obs["paired-reads.json"]
    L = sr["length"]
    k = sr["k"]
    depth = sr["nominal_depth"]
    anchor = sr["anchor"]
    reads = sr["reads"]
    bridges = pr["bridges"]

    from collections import Counter, defaultdict
    raw_cnt = Counter(canon_kmer(r) for r in reads)
    mult = {}
    for ck, cnt in raw_cnt.items():
        m = int(round(cnt / depth))
        if m > 0:
            mult[ck] = m
    assert sum(mult.values()) == L, f"Sum mult {sum(mult.values())} != {L}"

    # Build directed adjacency for all oriented k-mers whose canonical form is in mult
    # Map (k-1)-mer -> list of next bases
    next_bases = defaultdict(list)
    for ck in mult:
        for s in (ck, rc(ck)):
            next_bases[s[:-1]].append(s[-1])
        if ck == rc(ck):
            next_bases[ck[:-1]].pop()
    # Deduplicate
    for pref in next_bases:
        next_bases[pref] = sorted(set(next_bases[pref]))

    # Compress linear paths! From any oriented k-mer, walk forward while out-degree == 1
    # Even simpler: DFS directly on the compressed graph of branching points, tracking remaining canonical counts!
    rem = dict(mult)
    ck_a = canon_kmer(anchor)
    rem[ck_a] -= 1

    # Prepare bridge checks: for each bridge, either (left, right, d) or (rc(right), rc(left), d) must occur!
    bridge_pairs = []
    for br in bridges:
        l, r, d = br["left"], br["right"], br["start_distance"]
        bridge_pairs.append(((l, r, d), (rc(r), rc(l), d)))

    def check_bridges(seq):
        dbl = seq + seq[:k + 200]
        # index k-mer positions
        pos = defaultdict(list)
        for i in range(L):
            pos[dbl[i:i+k]].append(i)
        for (l1, r1, d1), (l2, r2, d2) in bridge_pairs:
            ok = False
            for (l, r, d) in [(l1, r1, d1), (l2, r2, d2)]:
                for p in pos.get(l, ()):
                    if dbl[(p + d) % L : (p + d) % L + k] == r:
                        ok = True
                        break
                if ok: break
            if not ok:
                return False
        return True

    # DFS with path compression (only branch when >1 available next edge)
    # seq_chars holds the L characters (first k are anchor)
    solutions = []
    path = [anchor] # list of k-mers visited (length up to L)

    def dfs(cur_kmer, steps_done):
        if steps_done == L:
            # Must close cleanly back to anchor!
            if cur_kmer[1:] == anchor[:-1]:
                # Wait: path has L k-mers; the L-th k-mer's suffix of len k-1 must equal anchor's prefix of len k-1
                # No: if path has L k-mers starting at anchor (index 0..L-1), then k-mer L-1 ends with anchor[:k-1]!
                seq = "".join(km[0] for km in path)
                if check_bridges(seq):
                    solutions.append(seq)
            return

        # Walk forced single-choice edges!
        added = []
        cur = cur_kmer
        s_done = steps_done
        while s_done < L:
            pref = cur[1:]
            cands = []
            for base in next_bases.get(pref, ()):
                nxt = pref + base
                ck = canon_kmer(nxt)
                if rem.get(ck, 0) > 0:
                    cands.append((nxt, ck))
            if not cands:
                # Dead end: undo added
                for nxt, ck in added:
                    rem[ck] += 1
                    path.pop()
                return
            if len(cands) == 1:
                nxt, ck = cands[0]
                rem[ck] -= 1
                path.append(nxt)
                added.append((nxt, ck))
                cur = nxt
                s_done += 1
            else:
                # Branch!
                for nxt, ck in cands:
                    rem[ck] -= 1
                    path.append(nxt)
                    dfs(nxt, s_done + 1)
                    path.pop()
                    rem[ck] += 1
                    if len(solutions) >= 2:
                        break
                for nxt, ck in added:
                    rem[ck] += 1
                    path.pop()
                return
        # Reached s_done == L via forced moves
        if cur[1:] == anchor[:-1]:
            seq = "".join(km[0] for km in path)
            if check_bridges(seq):
                solutions.append(seq)
        for nxt, ck in added:
            rem[ck] += 1
            path.pop()

    dfs(anchor, 1)
    assert len(solutions) >= 1, "No circular sequence found"
    if len(solutions) > 1:
        print(f"  Warning: {len(solutions)} Circular Bloom solutions found")
    return solutions[0]

@register("Broken Telegraph: Lost Codebook")
def solve_broken_telegraph(rec):
    import itertools
    obj = rec["observations"][0]["json"]
    partial = obj["partial_lengths"]
    erased_ms = sorted(obj["erased_length_multiset"])
    lanes = obj["lanes"]
    tx_str = obj["transmitted_bits"]
    L = len(tx_str)
    tx_bits = [int(ch) for ch in tx_str]
    windows = obj["burst_windows"]
    burst_lens = obj["burst_lengths"]
    pt_len = obj["plaintext_length"]
    exp_crc = obj["crc32"]

    missing_chars = sorted(ch for ch, l in partial.items() if l is None)
    assert len(missing_chars) == len(erased_ms)

    # Precompute lane-to-raw index mapping:
    # Raw position p goes to lane p % lanes, offset p // lanes
    lane_sizes = [len(range(l, L, lanes)) for l in range(lanes)]
    lane_starts = [0]
    for sz in lane_sizes[:-1]:
        lane_starts.append(lane_starts[-1] + sz)
    tx_to_raw = [0] * L
    for raw_p in range(L):
        l = raw_p % lanes
        off = raw_p // lanes
        tx_to_raw[lane_starts[l] + off] = raw_p

    base_raw = [0] * L
    for tp, b in enumerate(tx_bits):
        base_raw[tx_to_raw[tp]] = b

    # Enumerate candidate bursts for each window
    win_bursts = []
    for w_start, w_end in windows:
        bs = []
        for bl in burst_lens:
            for s in range(w_start, w_end - bl + 1):
                raw_positions = tuple(tx_to_raw[p] for p in range(s, s + bl))
                bs.append((s, bl, raw_positions))
        win_bursts.append(bs)

    # Deduplicate permutations of erased_ms
    unique_perms = sorted(set(itertools.permutations(erased_ms)))

    def build_huff_table(lengths):
        # Canonical Huffman: order by (length, ASCII char)
        items = sorted(lengths.items(), key=lambda kv: (kv[1], ord(kv[0])))
        code = 0
        prev_len = 0
        # Build flat trie array for blazing-fast decoding!
        # trie[node] = [left, right, char_or_None]
        trie = [[-1, -1, None]]
        for ch, clen in items:
            code <<= (clen - prev_len)
            prev_len = clen
            node = 0
            for shift in range(clen - 1, -1, -1):
                bit = (code >> shift) & 1
                nxt = trie[node][bit]
                if nxt == -1:
                    nxt = len(trie)
                    trie.append([-1, -1, None])
                    trie[node][bit] = nxt
                node = nxt
            trie[node][2] = ch
            code += 1
        return trie

    # Fast decode on raw list
    def try_decode(raw, trie):
        out = []
        node = 0
        for b in raw:
            node = trie[node][b]
            if node == -1:
                return None
            ch = trie[node][2]
            if ch is not None:
                out.append(ch)
                node = 0
                if len(out) > pt_len:
                    return None
        if node == 0 and len(out) == pt_len:
            return "".join(out)
        return None

    for perm in unique_perms:
        lengths = dict(partial)
        for ch, l in zip(missing_chars, perm):
            lengths[ch] = l
        # Check Kraft inequality == 1 (exact prefix-free full tree? or <= 1)
        kraft = sum(2 ** (max(lengths.values()) - l) for l in lengths.values())
        if kraft > 2 ** max(lengths.values()):
            continue
        trie = build_huff_table(lengths)
        # Note: optimize by checking prefix before min raw pos of win_bursts[1]!
        min_raw_w1 = min(min(rp) for _, _, rp in win_bursts[1])
        # Pre-filter win_bursts[0] by decoding up to min_raw_w1!
        valid_b0 = []
        for s0, bl0, rp0 in win_bursts[0]:
            for p in rp0: base_raw[p] ^= 1
            node = 0
            cnt = 0
            ok = True
            for i in range(min_raw_w1):
                node = trie[node][base_raw[i]]
                if node == -1:
                    ok = False; break
                if trie[node][2] is not None:
                    cnt += 1; node = 0
                    if cnt > pt_len:
                        ok = False; break
            for p in rp0: base_raw[p] ^= 1
            if ok:
                valid_b0.append((s0, bl0, rp0))
        for s0, bl0, rp0 in valid_b0:
            for p in rp0: base_raw[p] ^= 1
            for s1, bl1, rp1 in win_bursts[1]:
                for p in rp1: base_raw[p] ^= 1
                msg = try_decode(base_raw, trie)
                if msg is not None:
                    crc = zlib.crc32(msg.encode("ascii")) & 0xffffffff
                    if crc == exp_crc:
                        for p in rp1: base_raw[p] ^= 1
                        for p in rp0: base_raw[p] ^= 1
                        b_str = f"{s0}:{bl0},{s1}:{bl1}"
                        c_str = ",".join(f"{ch}:{lengths[ch]}" for ch in missing_chars)
                        return f"{msg}|{b_str}|{c_str}"
                for p in rp1: base_raw[p] ^= 1
            for p in rp0: base_raw[p] ^= 1
    raise RuntimeError("Broken Telegraph: no solution found")

@register("Nonlinear Parity")
def solve_nonlinear_parity(rec):
    import random
    obj = rec["observations"][0]["json"]
    w = obj["width"]
    deg = obj["algebraic_degree_bound"]
    examples = obj["examples"]
    ct = obj["ciphertext"]
    exp_crc = obj["crc32"]

    # Build monomial list up to degree `deg` in `w` bits
    monomials = [0] # bitmask of variables
    for i in range(w):
        monomials.append(1 << i)
    if deg >= 2:
        for i in range(w):
            for j in range(i + 1, w):
                monomials.append((1 << i) | (1 << j))
    if deg >= 3:
        for i in range(w):
            for j in range(i + 1, w):
                for k in range(j + 1, w):
                    monomials.append((1 << i) | (1 << j) | (1 << k))
    n_mon = len(monomials)

    # Precompute feature row bitmask for every byte x in 0..255
    feat_all = []
    for x in range(1 << w):
        row = 0
        for mi, mm in enumerate(monomials):
            if (x & mm) == mm:
                row |= (1 << mi)
        feat_all.append(row)

    ex_rows = [feat_all[x] for x, y in examples]
    rng = random.Random(1337)

    # Solve each output bit via RANSAC over GF(2)!
    def solve_bit(bit_idx):
        ys = [(y >> bit_idx) & 1 for x, y in examples]
        n_ex = len(examples)
        best_score = -1
        best_sol = None
        for attempt in range(2000):
            # Sample n_mon + 6 indices and check if consistent & full rank
            idxs = rng.sample(range(n_ex), min(n_ex, n_mon + 6))
            pivots = {}
            inconsistent = False
            for idx in idxs:
                m = ex_rows[idx]
                v = ys[idx]
                while m:
                    lsb = m & -m
                    col = lsb.bit_length() - 1
                    if col in pivots:
                        pm, pv = pivots[col]
                        m ^= pm
                        v ^= pv
                    else:
                        pivots[col] = (m, v)
                        break
                if m == 0 and v != 0:
                    inconsistent = True
                    break
            if inconsistent or len(pivots) < n_mon:
                continue
            # Back-substitute
            sol_mask = 0
            for col in range(n_mon - 1, -1, -1):
                pm, pv = pivots[col]
                val = pv ^ (((pm ^ (1 << col)) & sol_mask).bit_count() & 1)
                if val:
                    sol_mask |= (1 << col)
            # Score across all examples
            matches = sum(1 for idx in range(n_ex) if ((ex_rows[idx] & sol_mask).bit_count() & 1) == ys[idx])
            if matches > best_score:
                best_score = matches
                best_sol = sol_mask
                if matches >= n_ex - 35:
                    # Refine using ALL inliers (guaranteed exact!)
                    inliers = [idx for idx in range(n_ex) if ((ex_rows[idx] & sol_mask).bit_count() & 1) == ys[idx]]
                    if len(inliers) >= n_mon + 20:
                        return sol_mask
        assert best_sol is not None
        return best_sol

    bit_masks = [solve_bit(b) for b in range(w)]
    perm = []
    for x in range(1 << w):
        y = 0
        fx = feat_all[x]
        for b in range(w):
            if (fx & bit_masks[b]).bit_count() & 1:
                y |= (1 << b)
        perm.append(y)
    assert len(set(perm)) == (1 << w), "Recovered map is not a bijection!"
    inv_perm = [0] * (1 << w)
    for x, y in enumerate(perm):
        inv_perm[y] = x
    pt_bytes = bytes(inv_perm[c] for c in ct)
    crc = zlib.crc32(pt_bytes) & 0xffffffff
    assert crc == exp_crc, f"CRC mismatch {crc} != {exp_crc}"
    msg = pt_bytes.decode("ascii")
    return f"{msg}|{bytes(perm).hex()}"

@register("Two Half-Rounds")
def solve_two_half_rounds(rec):
    obj = rec["observations"][0]["json"]
    F = {}
    G = {}
    for x, y in obj["probes"]:
        L, R = x >> 4, x & 0xF
        L1, R1 = y >> 4, y & 0xF
        f_val = L ^ L1
        g_val = R ^ R1
        if R in F: assert F[R] == f_val
        F[R] = f_val
        if L1 in G: assert G[L1] == g_val
        G[L1] = g_val
    out = bytearray()
    for y in obj["target"]:
        L1, R1 = y >> 4, y & 0xF
        R = R1 ^ G[L1]
        L = L1 ^ F[R]
        out.append((L << 4) | R)
    ans = out.decode("ascii")
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

@register("Triangular Function")
def solve_triangular_function(rec):
    obj = rec["observations"][0]["json"]
    w = obj["width"]
    probes = obj["probes"]
    xs = [p[0] for p in probes]
    ys = [p[1] for p in probes]

    # Recover f_i(x_0..x_{i-1}) = y_i ^ x_i for each i = 0..w-1 via GF(2) solve over monomials up to deg 2!
    # Wait: even faster for i >= 2: we know there is 1 constant + i linear + 1 quadratic pair!
    # Solving the full 1 + i + i*(i-1)/2 <= 277 variable GF(2) system with 360 probes is exact and fast.
    polys = [] # list of lists of monomial bitmasks for each bit i
    for i in range(w):
        mons = [0] + [1 << j for j in range(i)]
        if i >= 2:
            for j in range(i):
                for k in range(j + 1, i):
                    mons.append((1 << j) | (1 << k))
        n_m = len(mons)
        A_rows = []
        rhs = []
        for x, y in probes:
            row = 1 # constant term
            # linear terms
            low = x & ((1 << i) - 1)
            row |= (low << 1)
            if i >= 2:
                idx = 1 + i
                for j in range(i):
                    if (low >> j) & 1:
                        # bits k > j that are 1 in low
                        hi_bits = low >> (j + 1)
                        # shift into position
                        row |= (hi_bits << idx)
                    idx += (i - 1 - j)
            A_rows.append(row)
            rhs.append(((y >> i) ^ (x >> i)) & 1)
        sol = gf2_solve(A_rows, rhs, n_m)
        active = [mons[m_i] for m_i, b in enumerate(sol) if b]
        # Verify on all probes!
        for x, y in probes:
            val = 0
            for mm in active:
                if (x & mm) == mm:
                    val ^= 1
            assert val == (((y >> i) ^ (x >> i)) & 1), f"Bit {i} poly verify failed"
        polys.append(active)

    # Invert target words
    raw = bytearray()
    n_bytes = w // 8
    for y in obj["target"]:
        x = 0
        for i in range(w):
            val = 0
            for mm in polys[i]:
                if (x & mm) == mm:
                    val ^= 1
            xi = ((y >> i) & 1) ^ val
            if xi:
                x |= (1 << i)
        raw.extend(x.to_bytes(n_bytes, "little"))
    # Strip trailing zero padding
    pt = raw.rstrip(b"\x00").decode("ascii")
    if "answer_sha256" in obj:
        assert hashlib.sha256(pt.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return pt

@register("Column Cipher")
def solve_column_cipher(rec):
    obj = rec["observations"][0]["json"]
    probes = obj["probes"]
    target = obj["target"]
    tlen = obj["length"]
    # Infer block size B (divides all probe lengths and target length; spec says 7)
    import math, re
    B = math.gcd(len(target), *(len(p[0]) for p in probes))
    # If B is a multiple of 7, check spec
    if B > 7 and B % 7 == 0:
        B = 7
    blocks_in = []
    blocks_out = []
    for pin, pout in probes:
        for i in range(0, len(pin), B):
            blocks_in.append(pin[i:i+B])
            blocks_out.append(pout[i:i+B])

    # For each (out_pos j, in_pos p), check functional consistency!
    perm = [None] * B # out[j] = sub[in[perm[j]]]
    sub = {}
    for j in range(B):
        cands = []
        for p in range(B):
            mp = {}
            rev = {}
            ok = True
            for bi, bo in zip(blocks_in, blocks_out):
                ci, co = bi[p], bo[j]
                if ci in mp and mp[ci] != co:
                    ok = False; break
                if co in rev and rev[co] != ci:
                    ok = False; break
                mp[ci] = co; rev[co] = ci
            if ok:
                cands.append((p, mp))
        assert len(cands) == 1, f"Column {j} cands={len(cands)}"
        perm[j] = cands[0][0]
        for k, v in cands[0][1].items():
            if k in sub: assert sub[k] == v
            sub[k] = v

    # If any single alphabet char is missing from sub (bijection on alphabet), deduce it!
    alpha = obj["alphabet"]
    missing_in = set(alpha) - set(sub.keys())
    missing_out = set(alpha) - set(sub.values())
    if len(missing_in) == 1:
        sub[next(iter(missing_in))] = next(iter(missing_out))

    inv_sub = {v: k for k, v in sub.items()}
    out_chars = []
    for i in range(0, len(target), B):
        blk = target[i:i+B]
        orig = [None] * B
        for j in range(B):
            orig[perm[j]] = inv_sub[blk[j]]
        out_chars.extend(orig)
    ans = "".join(out_chars)[:tlen]
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans


def encode_h74_msb(nib):
    d1, d2, d3, d4 = (nib >> 3) & 1, (nib >> 2) & 1, (nib >> 1) & 1, nib & 1
    p1 = d1 ^ d2 ^ d4
    p2 = d1 ^ d3 ^ d4
    p4 = d2 ^ d3 ^ d4
    return [p1, p2, d1, p4, d2, d3, d4]

def decode_h74_msb(bits7):
    b = list(bits7)
    syn = 0
    for pos in range(1, 8):
        if b[pos - 1]: syn ^= pos
    if syn != 0:
        b[syn - 1] ^= 1
    return (b[2] << 3) | (b[4] << 2) | (b[5] << 1) | b[6]

@register("Sheared Codebook")
def solve_sheared_codebook(rec):
    obs = {ob["name"]: ob["json"] for ob in rec["observations"]}
    cal = obs["codebook-calibration.json"]
    cap = obs["capture.json"]
    training = cal["training"]
    cws = [encode_h74_msb(n) for n, _ in training]

    perm = []
    pol = []
    for exp_i in range(7):
        best = (-1, -1, -1)
        for can_c in range(7):
            for p in (0, 1):
                score = sum(1 for k, (_, ob7) in enumerate(training) if (cws[k][can_c] ^ p) == ob7[exp_i])
                if score > best[0]:
                    best = (score, can_c, p)
        perm.append(best[1])
        pol.append(best[2])
    assert sorted(perm) == list(range(7)), f"Invalid perm {perm}"

    tag_to_plane = {e["tag"]: e["actual_plane"] for e in cal["plane_tags"]}
    wc = cap["word_count"]
    bit_str = cap["bits"]
    assert len(bit_str) == 7 * wc
    # plane_bits[actual_plane][w] = bit
    plane_bits = [None] * 7
    for idx, tag in enumerate(cap["planes"]):
        ap = tag_to_plane[tag]
        plane_bits[ap] = [int(ch) for ch in bit_str[idx*wc : (idx+1)*wc]]

    nibs = []
    for w in range(wc):
        canon7 = [0] * 7
        for exp_i in range(7):
            canon7[perm[exp_i]] = plane_bits[exp_i][w] ^ pol[exp_i]
        nibs.append(decode_h74_msb(canon7))
    raw = bytes((nibs[2*i] << 4) | nibs[2*i+1] for i in range(wc // 2))
    msg_bytes, crc_bytes = raw[:-4], raw[-4:]
    exp_crc = struct.unpack(">I", crc_bytes)[0]
    got_crc = zlib.crc32(msg_bytes) & 0xffffffff
    assert got_crc == exp_crc, f"CRC mismatch {got_crc} != {exp_crc}"
    msg = msg_bytes.decode("ascii")
    perm_str = ",".join(str(x) for x in perm)
    pol_str = "".join(str(x) for x in pol)
    return f"{msg}|{perm_str}|{pol_str}"

@register("Residue Chronicle")
def solve_residue_chronicle(rec):
    import random, math
    obs = {ob["name"]: ob["json"] for ob in rec["observations"]}
    caps = obs["captures.json"]
    cals = obs["channel-calibration.json"]
    bit_limit = caps["bit_limit"]
    n_faults = caps["faults"]
    exp_sha = caps["sha256"]
    fpc = cals["faults_per_channel"]
    cap_map = {r["channel"]: int(r["captured"]) for r in caps["records"]}

    ch_data = [] # (channel_id, p, recovered_residue)
    for ch in cals["channels"]:
        cid = ch["channel"]
        p = int(ch["modulus"])
        tvs = ch["test_vectors"]
        need = len(tvs) - fpc
        found_gb = None
        for i in range(len(tvs)):
            x0, y0 = tvs[i]
            for j in range(i + 1, len(tvs)):
                x1, y1 = tvs[j]
                dx = (x1 - x0) % p
                if dx == 0: continue
                gain = ((y1 - y0) * pow(dx, -1, p)) % p
                if gain == 0: continue
                bias = (y0 - gain * x0) % p
                hits = sum(1 for x, y in tvs if (gain * x + bias) % p == y)
                if hits >= need:
                    found_gb = (gain, bias)
                    break
            if found_gb: break
        assert found_gb is not None, f"Calibration failed for {cid}"
        gain, bias = found_gb
        res = ((cap_map[cid] - bias) * pow(gain, -1, p)) % p
        ch_data.append((cid, p, res))

    def crt_subset(subset):
        x = 0
        M = 1
        for _, p, r in subset:
            t = ((r - x) * pow(M, -1, p)) % p
            x += M * t
            M *= p
        return x, M

    # Determine minimal subset size whose product > 2^bit_limit
    ps_sorted = sorted(p for _, p, _ in ch_data)
    k = 0
    prod = 1
    while prod < (1 << bit_limit):
        prod *= ps_sorted[k]
        k += 1

    n_bytes = (bit_limit + 7) // 8
    limit_val = 1 << bit_limit
    rng = random.Random(42)
    for _ in range(50000):
        sub = rng.sample(ch_data, k)
        x, M = crt_subset(sub)
        if x >= limit_val:
            continue
        bad = [cid for cid, p, r in ch_data if x % p != r]
        if len(bad) == n_faults:
            h = hashlib.sha256(x.to_bytes(n_bytes, "big")).hexdigest()
            if h == exp_sha:
                bad.sort()
                return f"{x}|{','.join(bad)}"
    raise RuntimeError("Residue Chronicle: RANSAC CRT failed")

@register("Polyform Foundry")
def solve_polyform_foundry(rec):
    obj = rec["observations"][0]["json"]
    W = obj["width"]
    H = obj["height"]
    holes = {tuple(h) for h in obj["holes"]}
    pieces = obj["pieces"]
    anchors = {pid: tuple(pt) for pid, pt in obj["anchors"].items()}

    # Map valid board cells (x, y) to bit indices 0..N_cells-1
    valid_cells = [(x, y) for y in range(H) for x in range(W) if (x, y) not in holes]
    cell_to_bit = {xy: i for i, xy in enumerate(valid_cells)}
    n_cells = len(valid_cells)
    full_mask = (1 << n_cells) - 1

    def all_orientations(coords):
        seen = set()
        out = []
        pts = [tuple(c) for c in coords]
        for ref in (1, -1):
            cur = [(x * ref, y) for x, y in pts]
            for _ in range(4):
                minx = min(x for x, y in cur)
                miny = min(y for x, y in cur)
                norm = tuple(sorted((x - minx, y - miny) for x, y in cur))
                if norm not in seen:
                    seen.add(norm)
                    out.append(norm)
                cur = [(-y, x) for x, y in cur]
        return out

    pids = sorted(pieces.keys())
    n_p = len(pids)
    # Build valid placements for each piece (must cover its anchor cell!)
    placements = [] # list of lists of (mask, tuple_of_global_xy)
    for pid in pids:
        ax, ay = anchors[pid]
        pl = []
        seen_masks = set()
        for orient in all_orientations(pieces[pid]):
            for ox, oy in orient:
                dx, dy = ax - ox, ay - oy
                gcells = []
                mask = 0
                ok = True
                for px, py in orient:
                    gx, gy = px + dx, py + dy
                    b = cell_to_bit.get((gx, gy))
                    if b is None:
                        ok = False
                        break
                    mask |= (1 << b)
                    gcells.append((gx, gy))
                if ok and mask not in seen_masks:
                    seen_masks.add(mask)
                    pl.append((mask, tuple(sorted(gcells, key=lambda xy: (xy[1], xy[0])))))
        assert pl, f"No valid placement for piece {pid}"
        placements.append(pl)

    # Precompute for each cell which (piece_idx, placement_idx) cover it
    cell_cov = [[] for _ in range(n_cells)]
    for pi, pl in enumerate(placements):
        for pli, (mask, _) in enumerate(pl):
            m = mask
            while m:
                lsb = m & -m
                b = lsb.bit_length() - 1
                cell_cov[b].append((pi, pli, mask))
                m ^= lsb

    chosen = [None] * n_p
    used_p = [False] * n_p

    def dfs(covered_mask, placed_cnt):
        if placed_cnt == n_p:
            return covered_mask == full_mask
        # Pick MRV: either uncovered cell with fewest compatible placements, OR unplaced piece with fewest compatible placements!
        best_kind = None
        best_opts = None
        best_id = -1

        # Check unplaced pieces
        for pi in range(n_p):
            if used_p[pi]: continue
            opts = [(pi, pli, mask) for pli, (mask, _) in enumerate(placements[pi]) if (mask & covered_mask) == 0]
            if not opts:
                return False
            if best_opts is None or len(opts) < len(best_opts):
                best_opts = opts
                best_kind = "p"
                best_id = pi
                if len(best_opts) == 1:
                    break
        # Check uncovered cells if best > 1
        if best_opts is None or len(best_opts) > 1:
            rem = full_mask ^ covered_mask
            while rem:
                lsb = rem & -rem
                b = lsb.bit_length() - 1
                rem ^= lsb
                opts = [(pi, pli, mask) for (pi, pli, mask) in cell_cov[b] if not used_p[pi] and (mask & covered_mask) == 0]
                if not opts:
                    return False
                if len(opts) < len(best_opts):
                    best_opts = opts
                    best_kind = "c"
                    best_id = b
                    if len(best_opts) == 1:
                        break

        for pi, pli, mask in best_opts:
            used_p[pi] = True
            chosen[pi] = pli
            if dfs(covered_mask | mask, placed_cnt + 1):
                return True
            chosen[pi] = None
            used_p[pi] = False
        return False

    assert dfs(0, 0), "Polyform Foundry: no exact cover found"
    parts = []
    for pi, pid in enumerate(pids):
        _, gcells = placements[pi][chosen[pi]]
        cstr = ",".join(f"{x}.{y}" for x, y in gcells)
        parts.append(f"{pid}:{cstr}")
    return "|".join(parts)

@register("Unglossed Register")
def solve_unglossed_register(rec):
    obs = {ob["name"]: ob["json"] for ob in rec["observations"]}
    lex_info = obs["compound-lexicon.json"]
    long_ins = obs["long-inscription.json"]
    min_l = lex_info["minimum_lexeme_length"]
    max_l = lex_info["maximum_lexeme_length"]
    symbols = list(lex_info["symbols"])
    examples = [(e["gloss"], e["encoded"]) for e in lex_info["examples"]]

    # Build initial candidate set for each symbol using examples where it appears first or last
    cands = {}
    for sym in symbols:
        first_encs = [enc for g, enc in examples if g[0] == sym]
        last_encs = [enc for g, enc in examples if g[-1] == sym]
        s = None
        if first_encs:
            cur = {e[:l] for e in first_encs[:1] for l in range(min_l, max_l + 1)}
            for e in first_encs[1:]:
                cur &= {e[:l] for l in range(min_l, max_l + 1)}
            s = cur
        if last_encs:
            cur = {e[-l:] for e in last_encs[:1] for l in range(min_l, max_l + 1)}
            for e in last_encs[1:]:
                cur &= {e[-l:] for l in range(min_l, max_l + 1)}
            s = cur if s is None else (s & cur)
        if s is None:
            # fallback: substrings of examples containing sym
            cur = set()
            for g, e in examples:
                if sym in g:
                    for i in range(len(e)):
                        for l in range(min_l, max_l + 1):
                            if i + l <= len(e): cur.add(e[i:i+l])
            s = cur
        cands[sym] = s

    # Constraint propagation across all 3-symbol examples (and prefix-free + distinctness)
    def propagate(cd):
        cd = {k: set(v) for k, v in cd.items()}
        changed = True
        while changed:
            changed = False
            # Distinctness & prefix-free from singleton candidates
            fixed = {k: next(iter(v)) for k, v in cd.items() if len(v) == 1}
            if len(set(fixed.values())) != len(fixed):
                return None
            for k, v in cd.items():
                if not v: return None
                if len(v) > 1:
                    rem = {x for x in v if not any(x == fv or x.startswith(fv) or fv.startswith(x) for fk, fv in fixed.items())}
                    if len(rem) < len(v):
                        cd[k] = rem
                        if not rem: return None
                        changed = True
            # Consistency on every example (g0, g1, g2) -> enc
            for g, enc in examples:
                a, b, c = g[0], g[1], g[2]
                ok_a, ok_b, ok_c = set(), set(), set()
                for sa in cd[a]:
                    if not enc.startswith(sa): continue
                    la = len(sa)
                    for sc in cd[c]:
                        if not enc.endswith(sc): continue
                        lc = len(sc)
                        if la + lc >= len(enc): continue
                        mid = enc[la : len(enc) - lc]
                        if mid in cd[b]:
                            ok_a.add(sa); ok_b.add(mid); ok_c.add(sc)
                for sym, ok_s in ((a, ok_a), (b, ok_b), (c, ok_c)):
                    if not ok_s: return None
                    if len(ok_s) < len(cd[sym]):
                        cd[sym] = ok_s
                        changed = True
        return cd

    def search(cd):
        cd = propagate(cd)
        if cd is None: return None
        unresolved = [k for k, v in cd.items() if len(v) > 1]
        if not unresolved:
            return {k: next(iter(v)) for k, v in cd.items()}
        k = min(unresolved, key=lambda x: len(cd[x]))
        for val in sorted(cd[k]):
            cd2 = dict(cd)
            cd2[k] = {val}
            res = search(cd2)
            if res is not None:
                return res
        return None

    lex = search(cands)
    assert lex is not None, "Unglossed Register: failed to infer lexicon"
    rev = {v: k for k, v in lex.items()}
    enc = long_ins["encoded"]
    out = []
    pos = 0
    while pos < len(enc):
        matched = False
        for l in range(min_l, max_l + 1):
            sub = enc[pos:pos+l]
            if sub in rev:
                out.append(rev[sub])
                pos += l
                matched = True
                break
        assert matched, f"Decode failed at pos {pos}"
    msg = "".join(out)
    assert len(msg) == long_ins["symbol_count"]
    assert (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == long_ins["crc32"]
    lex_list = ",".join(lex[s] for s in symbols)
    return f"{msg}|{lex_list}"

@register("Trellis Echo")
def solve_trellis_echo(rec):
    obs = {ob["name"]: ob["json"] for ob in rec["observations"]}
    ke = obs["known-experiments.json"]
    cap = obs["capture.json"]
    mem = ke["memory"]
    n_ch = ke["output_channels"]
    n_states = 1 << mem
    state_mask = n_states - 1

    # Infer (mask, pol) for each output channel from noisy training data
    masks = []
    pols = []
    # Precompute all x values across training
    train_xs = []
    train_outs = [[] for _ in range(n_ch)]
    for ex in ke["training"]:
        inp = ex["input"]
        out = ex["output"]
        st = 0
        for i, bch in enumerate(inp):
            b = int(bch)
            x = (st << 1) | b
            train_xs.append(x)
            for c in range(n_ch):
                train_outs[c].append(int(out[i * n_ch + c]))
            st = x & state_mask

    for c in range(n_ch):
        best = (10**9, -1, -1)
        obs_c = train_outs[c]
        for m in range(1, 1 << (mem + 1)):
            for p in (0, 1):
                errs = sum(1 for x, o in zip(train_xs, obs_c) if (((x & m).bit_count() & 1) ^ p) != o)
                if errs < best[0]:
                    best = (errs, m, p)
        masks.append(best[1])
        pols.append(best[2])

    # Precompute trellis transitions: trans[state][bit] = (next_state, out_bits_tuple)
    trans = []
    for st in range(n_states):
        row = []
        for b in (0, 1):
            x = (st << 1) | b
            em = tuple((((x & masks[c]).bit_count() & 1) ^ pols[c]) for c in range(n_ch))
            row.append((x & state_mask, em))
        trans.append(row)

    # Viterbi decoding on capture["encoded"]
    enc_str = cap["encoded"]
    n_steps = len(enc_str) // n_ch
    payload_bytes = cap["payload_bytes"]
    tail_bits = cap["tail_bits"]
    assert n_steps == payload_bytes * 8 + tail_bits

    INF = 10**9
    dp = [INF] * n_states
    dp[0] = 0
    back_st = [None] * n_steps
    back_bit = [None] * n_steps

    for t in range(n_steps):
        rx = tuple(int(enc_str[t * n_ch + c]) for c in range(n_ch))
        ndp = [INF] * n_states
        bst = [0] * n_states
        bbit = [0] * n_states
        allowed_bits = (0,) if t >= n_steps - tail_bits else (0, 1)
        for st in range(n_states):
            cost = dp[st]
            if cost >= INF: continue
            for b in allowed_bits:
                nst, em = trans[st][b]
                nc = cost + sum(1 for a, e in zip(rx, em) if a != e)
                if nc < ndp[nst]:
                    ndp[nst] = nc
                    bst[nst] = st
                    bbit[nst] = b
        dp = ndp
        back_st[t] = bst
        back_bit[t] = bbit

    # Backtrack from state 0
    bits = [0] * n_steps
    st = 0
    for t in range(n_steps - 1, -1, -1):
        bits[t] = back_bit[t][st]
        st = back_st[t][st]
    assert st == 0
    data_bits = bits[:payload_bytes * 8]
    raw = bytes(sum(data_bits[i*8 + j] << (7 - j) for j in range(8)) for i in range(payload_bytes))
    msg_bytes, crc_bytes = raw[:-4], raw[-4:]
    exp_crc = struct.unpack(">I", crc_bytes)[0]
    got_crc = zlib.crc32(msg_bytes) & 0xffffffff
    assert got_crc == exp_crc, f"Trellis Echo CRC mismatch {got_crc} != {exp_crc}"
    msg = msg_bytes.decode("ascii")
    return f"{msg}|{','.join(map(str, masks))}|{''.join(map(str, pols))}"

@register("Reordered Alphabet")
def solve_reordered_alphabet(rec):
    import base64, re
    obs = {ob["name"]: ob["json"] for ob in rec["observations"]}
    card = obs["card.json"]
    records = obs["records.json"]
    mapping = {}
    for ex in card["examples"]:
        std = base64.b32encode(bytes.fromhex(ex["raw"])).decode("ascii").rstrip("=")
        enc = ex["encoded"]
        assert len(std) == len(enc)
        for c_std, c_enc in zip(std, enc):
            if c_enc in mapping:
                assert mapping[c_enc] == c_std
            mapping[c_enc] = c_std

    valid = {}
    for r in records:
        content = r["content"]
        if (zlib.crc32(content.encode("ascii")) & 0xffffffff) == r["crc32"]:
            valid[r["order"]] = content
    joined = "".join(valid[k] for k in sorted(valid.keys()))
    std_b32 = "".join(mapping[ch] for ch in joined)
    pad = (-len(std_b32)) % 8
    raw = base64.b32decode(std_b32 + "=" * pad)
    assert len(raw) == card["size"]
    assert hashlib.sha256(raw).hexdigest() == card["archive_sha256"]
    m = re.search(r"(\d+)\s+ASCII bytes at zero-based offset\s+(\d+)", rec["specification"])
    length, offset = int(m.group(1)), int(m.group(2))
    return raw[offset:offset+length].decode("ascii")

@register("Serpentine Film")
def solve_serpentine_film(rec):
    import re
    obj = rec["observations"][0]["json"]
    m = re.search(r"row mask XOR\s+(\d+)", rec["specification"])
    mask_xor = int(m.group(1)) if m else 17
    w = obj["width"]
    rows = obj["rows"]
    h = len(rows)
    grid = [None] * h
    for y, pixels, mval in rows:
        rmask = mval ^ mask_xor
        vals = [p ^ rmask for p in pixels]
        if y % 2 == 1:
            vals = vals[::-1]
        grid[y] = vals
    flat = [v for row in grid for v in row]
    alpha = obj["alphabet"]
    ans = "".join(alpha[flat[i]] for i in obj["indices"])
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

@register("Triangular Function")
def solve_triangular_function(rec):
    obj = rec["observations"][0]["json"]
    w = obj["width"]
    probes = obj["probes"]
    xs = [p[0] for p in probes]
    ys = [p[1] for p in probes]

    # Recover f_i(x_0..x_{i-1}) = y_i ^ x_i for each i = 0..w-1 via GF(2) solve over monomials up to deg 2!
    # Wait: even faster for i >= 2: we know there is 1 constant + i linear + 1 quadratic pair!
    # Solving the full 1 + i + i*(i-1)/2 <= 277 variable GF(2) system with 360 probes is exact and fast.
    polys = [] # list of lists of monomial bitmasks for each bit i
    for i in range(w):
        mons = [0] + [1 << j for j in range(i)]
        if i >= 2:
            for j in range(i):
                for k in range(j + 1, i):
                    mons.append((1 << j) | (1 << k))
        n_m = len(mons)
        A_rows = []
        rhs = []
        for x, y in probes:
            row = 1 # constant term
            # linear terms
            low = x & ((1 << i) - 1)
            row |= (low << 1)
            if i >= 2:
                idx = 1 + i
                for j in range(i):
                    if (low >> j) & 1:
                        # bits k > j that are 1 in low
                        hi_bits = low >> (j + 1)
                        # shift into position
                        row |= (hi_bits << idx)
                    idx += (i - 1 - j)
            A_rows.append(row)
            rhs.append(((y >> i) ^ (x >> i)) & 1)
        sol = gf2_solve(A_rows, rhs, n_m)
        active = [mons[m_i] for m_i, b in enumerate(sol) if b]
        # Verify on all probes!
        for x, y in probes:
            val = 0
            for mm in active:
                if (x & mm) == mm:
                    val ^= 1
            assert val == (((y >> i) ^ (x >> i)) & 1), f"Bit {i} poly verify failed"
        polys.append(active)

    # Invert target words
    raw = bytearray()
    n_bytes = w // 8
    for y in obj["target"]:
        x = 0
        for i in range(w):
            val = 0
            for mm in polys[i]:
                if (x & mm) == mm:
                    val ^= 1
            xi = ((y >> i) & 1) ^ val
            if xi:
                x |= (1 << i)
        raw.extend(x.to_bytes(n_bytes, "little"))
    # Strip trailing zero padding
    pt = raw.rstrip(b"\x00").decode("ascii")
    if "answer_sha256" in obj:
        assert hashlib.sha256(pt.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return pt

@register("Column Cipher")
def solve_column_cipher(rec):
    obj = rec["observations"][0]["json"]
    probes = obj["probes"]
    target = obj["target"]
    tlen = obj["length"]
    # Infer block size B (divides all probe lengths and target length; spec says 7)
    import math, re
    B = math.gcd(len(target), *(len(p[0]) for p in probes))
    # If B is a multiple of 7, check spec
    if B > 7 and B % 7 == 0:
        B = 7
    blocks_in = []
    blocks_out = []
    for pin, pout in probes:
        for i in range(0, len(pin), B):
            blocks_in.append(pin[i:i+B])
            blocks_out.append(pout[i:i+B])

    # For each (out_pos j, in_pos p), check functional consistency!
    perm = [None] * B # out[j] = sub[in[perm[j]]]
    sub = {}
    for j in range(B):
        cands = []
        for p in range(B):
            mp = {}
            rev = {}
            ok = True
            for bi, bo in zip(blocks_in, blocks_out):
                ci, co = bi[p], bo[j]
                if ci in mp and mp[ci] != co:
                    ok = False; break
                if co in rev and rev[co] != ci:
                    ok = False; break
                mp[ci] = co; rev[co] = ci
            if ok:
                cands.append((p, mp))
        assert len(cands) == 1, f"Column {j} cands={len(cands)}"
        perm[j] = cands[0][0]
        for k, v in cands[0][1].items():
            if k in sub: assert sub[k] == v
            sub[k] = v

    # If any single alphabet char is missing from sub (bijection on alphabet), deduce it!
    alpha = obj["alphabet"]
    missing_in = set(alpha) - set(sub.keys())
    missing_out = set(alpha) - set(sub.values())
    if len(missing_in) == 1:
        sub[next(iter(missing_in))] = next(iter(missing_out))

    inv_sub = {v: k for k, v in sub.items()}
    out_chars = []
    for i in range(0, len(target), B):
        blk = target[i:i+B]
        orig = [None] * B
        for j in range(B):
            orig[perm[j]] = inv_sub[blk[j]]
        out_chars.extend(orig)
    ans = "".join(out_chars)[:tlen]
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans








@register("Serial Operators")
def solve_serial_operators(rec):
    obj = rec["observations"][0]["json"]
    p = obj["p"]
    by_op = {}
    for op, x, y in obj["probes"]:
        by_op.setdefault(op, []).append((x, y))
    ops = {}
    for op, pairs in by_op.items():
        x0, y0 = pairs[0]
        a = b = None
        for x1, y1 in pairs[1:]:
            dx = (x1 - x0) % p
            if dx != 0:
                a = ((y1 - y0) * pow(dx, -1, p)) % p
                b = (y0 - a * x0) % p
                break
        assert a is not None
        for x, y in pairs:
            assert (a * x + b) % p == y
        ops[op] = (a, b)
    val = obj["terminal"]
    for op in reversed(obj["program"]):
        a, b = ops[op]
        val = ((val - b) * pow(a, -1, p)) % p
    ans = str(val)
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

@register("Sequence Alignment")
def solve_sequence_alignment(rec):
    obj = rec["observations"][0]["json"]
    A = obj["first"]
    B = obj["second"]
    sub = obj["substitution"]
    dele = obj["deletion"]
    ins = obj["insertion"]
    n, m = len(A), len(B)
    INF = 10**18
    dp = [[INF] * (m + 1) for _ in range(n + 1)]
    dp[n][m] = 0
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i == n and j == m: continue
            best = INF
            if i < n:
                c = dele[A[i]] + dp[i + 1][j]
                if c < best: best = c
            if j < m:
                c = ins[B[j]] + dp[i][j + 1]
                if c < best: best = c
            if i < n and j < m:
                c = sub[A[i]][B[j]] + dp[i + 1][j + 1]
                if c < best: best = c
            dp[i][j] = best
    # Reconstruct lexicographically smallest op string ('D' < 'I' < 'M')
    ops = []
    i = j = 0
    while i < n or j < m:
        if i < n and dele[A[i]] + dp[i + 1][j] == dp[i][j]:
            ops.append("D")
            i += 1
        elif j < m and ins[B[j]] + dp[i][j + 1] == dp[i][j]:
            ops.append("I")
            j += 1
        else:
            assert i < n and j < m and sub[A[i]][B[j]] + dp[i + 1][j + 1] == dp[i][j]
            ops.append("M")
            i += 1
            j += 1
    return f"{dp[0][0]}|{''.join(ops)}"

@register("Fractional Press")
def solve_fractional_press(rec):
    from fractions import Fraction
    obj = rec["observations"][0]["json"]
    alpha = obj["alphabet"]
    weights = obj["weights"]
    length = obj["length"]
    tag = int(obj["tag_hex"], 16)
    dpow = obj["denominator_power"]
    W = sum(weights)
    cum = [0]
    for w in weights:
        cum.append(cum[-1] + w)
    # Exact integer arithmetic: maintain num / den (initially tag / 2^dpow)
    # Wait: even simpler, Fraction is exact and tiny for 96 steps!
    # Actually keeping (num, den) where val = num/den:
    # scaled = (num * W) // den -> find i with cum[i] <= scaled < cum[i+1]
    # new val = (val * W - cum[i]) / weights[i] = (num * W - cum[i] * den) / (den * weights[i])
    num = tag
    den = 1 << dpow
    out = []
    for _ in range(length):
        scaled = (num * W) // den
        # Binary search or linear scan over 32 symbols
        lo, hi = 0, len(weights) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if cum[mid] <= scaled:
                lo = mid
            else:
                hi = mid - 1
        idx = lo
        assert cum[idx] <= scaled < cum[idx + 1]
        out.append(alpha[idx])
        num = num * W - cum[idx] * den
        den = den * weights[idx]
    msg = "".join(out)
    assert (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == obj["crc32"]
    return msg

@register("Affine Transport")
def solve_affine_transport(rec):
    import base64, re
    obs = {ob["name"]: ob for ob in rec["observations"]}
    card = obs["card.json"]["json"]
    raw_ct = base64.b64decode(obs["capture.bin"]["base64"])
    cal = card["calibration"]
    need = len(cal) - card["faults"]
    best = None
    for m in range(1, 256, 2):
        # Compute bias candidates from first faults+2 points
        from collections import Counter
        bc = Counter((y - m * x) & 0xFF for x, y in cal)
        b, cnt = bc.most_common(1)[0]
        if cnt >= need:
            best = (m, b)
            break
    assert best is not None
    m, b = best
    inv_m = pow(m, -1, 256)
    prev = card["initial_feedback"]
    out = bytearray()
    for y in raw_ct:
        x = (((y - b) * inv_m) & 0xFF) ^ prev
        out.append(x)
        prev = y
    assert len(out) == card["size"]
    assert hashlib.sha256(out).hexdigest() == card["archive_sha256"]
    mt = re.search(r"(\d+)\s+ASCII bytes at zero-based offset\s+(\d+)", rec["specification"])
    length, offset = int(mt.group(1)), int(mt.group(2))
    return out[offset:offset+length].decode("ascii")

@register("Mixed Radix")
def solve_mixed_radix(rec):
    obj = rec["observations"][0]["json"]
    bases = obj["bases"]
    k = len(bases)
    def to_digits(n):
        d = []
        for b in bases:
            d.append(n % b)
            n //= b
        assert n == 0
        return d
    probes = [(to_digits(n), vec) for n, vec in obj["probes"]]
    # Find perm where vec[j] == d[perm[j]] for all probes
    perm = []
    for j in range(k):
        cands = [i for i in range(k) if all(vec[j] == d[i] for d, vec in probes)]
        assert len(cands) == 1, f"pos {j}: cands={cands}"
        perm.append(cands[0])
    assert sorted(perm) == list(range(k))
    orig_d = [0] * k
    for j, val in enumerate(obj["target"]):
        orig_d[perm[j]] = val
    n = 0
    mult = 1
    for d, b in zip(orig_d, bases):
        n += d * mult
        mult *= b
    ans = str(n)
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

def _lcp(strings):
    if not strings: return ""
    p = strings[0]
    for s in strings[1:]:
        i = 0
        while i < len(p) and i < len(s) and p[i] == s[i]:
            i += 1
        p = p[:i]
        if not p: break
    return p

def _lcs(strings):
    return _lcp([s[::-1] for s in strings])[::-1]

@register("Sable Grammar: Fractured Dialects")
def solve_sable_grammar(rec):
    from collections import defaultdict, Counter
    obj = rec["observations"][0]["json"]
    exs = obj["examples"]
    qs = obj["queries"]

    by_tense = defaultdict(list)
    for e in exs:
        by_tense[e["gloss"][5]].append((e["utterance"].split(), e["gloss"]))

    # Identify (S_pos, V_pos, O_pos) per tense by functional consistency with gloss[0], gloss[2], gloss[3]
    role_pos = {}
    all_S, all_O = [], []
    verbs_by_tense = {}
    for t, items in by_tense.items():
        # Score each (pos, role_idx) by how few distinct glosses share the same surface word
        scores = {}
        for pos in range(3):
            for rname, gidx in [("S", 0), ("V", 2), ("O", 3)]:
                mp = defaultdict(set)
                for u, g in items:
                    if g[gidx] != "?":
                        mp[u[pos]].add(g[gidx])
                # Perfect mapping has len(v)==1 for every surface word!
                bad = sum(len(v) - 1 for v in mp.values())
                scores[(pos, rname)] = bad
        import itertools
        best_p = min(itertools.permutations(["S", "V", "O"]),
                     key=lambda p: scores[(0, p[0])] + scores[(1, p[1])] + scores[(2, p[2])])
        rp = {best_p[i]: i for i in range(3)}
        role_pos[t] = rp
        verbs_by_tense[t] = []
        for u, g in items:
            all_S.append((u[rp["S"]], g[0], g[1]))
            all_O.append((u[rp["O"]], g[3], g[4]))
            verbs_by_tense[t].append((u[rp["V"]], g[2]))

    # Role affixes for S and O (prefix and/or suffix)
    s_pref, s_suf = _lcp([w for w, _, _ in all_S]), _lcs([w for w, _, _ in all_S])
    o_pref, o_suf = _lcp([w for w, _, _ in all_O]), _lcs([w for w, _, _ in all_O])

    def strip_aff(w, pref, suf):
        return w[len(pref) : len(w) - len(suf) if suf else len(w)]

    # Collect noun bodies -> (gloss, num)
    body_to_noun = {}
    one_bodies = []
    many_bodies = []
    noun_one_body = {}
    noun_many_body = {}
    for w, gl, num in all_S:
        b = strip_aff(w, s_pref, s_suf)
        if num == "one": one_bodies.append(b)
        else: many_bodies.append(b)
        if gl != "?":
            body_to_noun[b] = (gl, num)
            if num == "one": noun_one_body[gl] = b
            else: noun_many_body[gl] = b
    for w, gl, num in all_O:
        b = strip_aff(w, o_pref, o_suf)
        if num == "one": one_bodies.append(b)
        else: many_bodies.append(b)
        if gl != "?":
            body_to_noun[b] = (gl, num)
            if num == "one": noun_one_body[gl] = b
            else: noun_many_body[gl] = b

    # Number affixes: one_pref/one_suf and regular many_pref/many_suf
    one_pref, one_suf = _lcp(one_bodies), _lcs(one_bodies)
    many_pref_all, many_suf_all = _lcp(many_bodies), _lcs(many_bodies)

    # Identify regular plural suffix (or prefix) by comparing noun_one_body[n] and noun_many_body[n]
    reg_pl_sufs = Counter()
    reg_pl_prefs = Counter()
    stem_to_noun = {}
    for gl, ob in noun_one_body.items():
        stem = strip_aff(ob, one_pref, one_suf)
        stem_to_noun[stem] = gl
        if gl in noun_many_body:
            mb = noun_many_body[gl]
            if mb.startswith(stem) and len(mb) > len(stem):
                reg_pl_sufs[mb[len(stem):]] += 1
            if mb.endswith(stem) and len(mb) > len(stem):
                reg_pl_prefs[mb[:len(mb)-len(stem)]] += 1
    reg_pl_suf = reg_pl_sufs.most_common(1)[0][0] if reg_pl_sufs else many_suf_all
    reg_pl_pref = reg_pl_prefs.most_common(1)[0][0] if reg_pl_prefs else many_pref_all
    if reg_pl_sufs and (not reg_pl_prefs or reg_pl_sufs.most_common(1)[0][1] >= reg_pl_prefs.most_common(1)[0][1]):
        reg_pl_pref = ""
    else:
        reg_pl_suf = ""

    # Also learn stems from regular many bodies whose one body wasn't seen!
    for gl, mb in noun_many_body.items():
        if mb.startswith(reg_pl_pref) and mb.endswith(reg_pl_suf):
            st = strip_aff(mb, reg_pl_pref, reg_pl_suf)
            if st not in stem_to_noun:
                # only add if not an irregular plural whose singular already exists
                if gl not in noun_one_body:
                    stem_to_noun[st] = gl

    # Verb affixes per tense
    v_aff = {}
    verb_stem_to_gloss = {}
    for t, items in verbs_by_tense.items():
        ws = [w for w, _ in items]
        vp, vs = _lcp(ws), _lcs(ws)
        v_aff[t] = (vp, vs)
        for w, gl in items:
            if gl != "?":
                verb_stem_to_gloss[strip_aff(w, vp, vs)] = gl

    def decode_noun_body(b):
        if b in body_to_noun:
            return body_to_noun[b]
        # Try stripping one affix
        if b.startswith(one_pref) and b.endswith(one_suf):
            st = strip_aff(b, one_pref, one_suf)
            if st in stem_to_noun:
                return (stem_to_noun[st], "one")
        # Try stripping regular plural affix
        if b.startswith(reg_pl_pref) and b.endswith(reg_pl_suf):
            st = strip_aff(b, reg_pl_pref, reg_pl_suf)
            if st in stem_to_noun:
                return (stem_to_noun[st], "many")
        raise ValueError(f"Unknown noun body {b!r}")

    out_glosses = []
    for q in qs:
        ws = q.split()
        matched = []
        for t, rp in role_pos.items():
            sw = ws[rp["S"]]
            ow = ws[rp["O"]]
            vw = ws[rp["V"]]
            vp, vs = v_aff[t]
            if not (sw.startswith(s_pref) and sw.endswith(s_suf)): continue
            if not (ow.startswith(o_pref) and ow.endswith(o_suf)): continue
            if not (vw.startswith(vp) and vw.endswith(vs)): continue
            vst = strip_aff(vw, vp, vs)
            if vst not in verb_stem_to_gloss: continue
            try:
                s_gl, s_num = decode_noun_body(strip_aff(sw, s_pref, s_suf))
                o_gl, o_num = decode_noun_body(strip_aff(ow, o_pref, o_suf))
            except ValueError:
                continue
            v_gl = verb_stem_to_gloss[vst]
            matched.append(f"{s_gl}-{s_num}-{v_gl}-{o_gl}-{o_num}-{t}".lower())
        assert len(matched) == 1, f"Query {q!r} matched {matched}"
        out_glosses.append(matched[0])
    return "|".join(out_glosses)

@register("Projection Calc")
def solve_projection_calc(rec):
    from scipy.optimize import milp, LinearConstraint, Bounds
    obj = rec["observations"][0]["json"]
    W, H = obj["width"], obj["height"]
    N = W * H
    max_c = obj["max_cell"]
    meas = obj["measurements"]
    M_cnt = len(meas)
    faults = obj["faults"]

    # Vars: x_0..x_{N-1} in [0, max_c], f_0..f_{M-1} in {0, 1}
    nv = N + M_cnt
    c_obj = np.zeros(nv)
    c_obj[N:] = 1.0

    rows = []
    lbs = []
    ubs = []
    # Row totals
    for r, tot in enumerate(obj["row_totals"]):
        row = np.zeros(nv)
        row[r*W : (r+1)*W] = 1.0
        rows.append(row); lbs.append(tot); ubs.append(tot)
    # Column totals
    for col, tot in enumerate(obj["column_totals"]):
        row = np.zeros(nv)
        for r in range(H): row[r*W + col] = 1.0
        rows.append(row); lbs.append(tot); ubs.append(tot)
    # Fault count == faults (or <= faults, minimized by objective)
    rf = np.zeros(nv); rf[N:] = 1.0
    rows.append(rf); lbs.append(faults); ubs.append(faults)

    for k, m in enumerate(meas):
        mask = np.array(m["mask"], dtype=float)
        reading = float(m["reading"])
        bigM = float(np.sum(np.abs(mask)) * max_c + abs(reading) + 10)
        # mask . x - bigM * f_k <= reading
        r1 = np.zeros(nv); r1[:N] = mask; r1[N + k] = -bigM
        rows.append(r1); lbs.append(-np.inf); ubs.append(reading)
        # mask . x + bigM * f_k >= reading
        r2 = np.zeros(nv); r2[:N] = mask; r2[N + k] = bigM
        rows.append(r2); lbs.append(reading); ubs.append(np.inf)

    A = np.array(rows)
    lb = np.zeros(nv)
    ub = np.ones(nv)
    ub[:N] = max_c
    integrality = np.ones(nv, dtype=int)

    res = milp(c=c_obj, integrality=integrality, bounds=Bounds(lb, ub), constraints=LinearConstraint(A, lbs, ubs))
    assert res.success, f"Projection Calc MILP failed: {res.message}"
    xs = [int(round(res.x[i])) for i in range(N)]
    bad = []
    for m in meas:
        dot = sum(a * b for a, b in zip(m["mask"], xs))
        if dot != m["reading"]:
            bad.append(m["id"])
    assert len(bad) == faults, f"Expected {faults} faults, got {len(bad)}"
    bad.sort()
    return f"{''.join(str(x) for x in xs)}|{','.join(bad)}"

@register("Weighted Syntax")
def solve_weighted_syntax(rec):
    obj = rec["observations"][0]["json"]
    syms = obj["symbols"]
    terms = obj["terminals"]
    leaf = obj["leaf_costs"]
    rules_by_lhs = {s: [] for s in syms}
    for lhs, b, c, cost in obj["rules"]:
        rules_by_lhs[lhs].append((b, c, cost))
    root = obj["root"]
    n = len(terms)
    INF = 10**18
    # dp[i][j][sym] = (cost, tree_str) for span [i, j)
    dp = [[{s: (INF, "") for s in syms} for _ in range(n + 1)] for _ in range(n)]
    for i in range(n):
        t = terms[i]
        for s in syms:
            dp[i][i + 1][s] = (leaf[s][t], f"{s}({t})")
    for length in range(2, n + 1):
        for i in range(n - length + 1):
            j = i + length
            cell = dp[i][j]
            for lhs in syms:
                best = (INF, "")
                for b, c, rc in rules_by_lhs[lhs]:
                    for k in range(i + 1, j):
                        cb, tb = dp[i][k][b]
                        if cb >= INF: continue
                        cc, tc = dp[k][j][c]
                        if cc >= INF: continue
                        cand_cost = cb + cc + rc
                        if cand_cost < best[0]:
                            best = (cand_cost, f"{lhs}({tb},{tc})")
                        elif cand_cost == best[0]:
                            cand_str = f"{lhs}({tb},{tc})"
                            if cand_str < best[1]:
                                best = (cand_cost, cand_str)
                cell[lhs] = best
    cost, tree = dp[0][n][root]
    assert cost < INF
    return f"{cost}|{tree}"

@register("State Echo")
def solve_state_echo(rec):
    from collections import Counter, defaultdict
    obs = {ob["name"]: ob["json"] for ob in rec["observations"]}
    ct = obs["compound-traces.json"]
    rec_info = obs["recording.json"]
    states = sorted(ct["states"])
    inp_syms = list(ct["input_symbols"])
    traces = ct["traces"]

    # Step 1: exact output table from trusted first emissions
    out_tbl = {}
    for tr in traces:
        k = (tr["start"], tr["inputs"][0])
        v = tr["outputs"][0]
        if k in out_tbl: assert out_tbl[k] == v
        out_tbl[k] = v
    assert len(out_tbl) == len(states) * len(inp_syms)

    # Step 2: infer next_state(s, a) by matching majority vote of (inp1 -> out1) against each state's signature!
    votes = defaultdict(Counter)
    for tr in traces:
        if len(tr["inputs"]) >= 2:
            votes[(tr["start"], tr["inputs"][0], tr["inputs"][1])][tr["outputs"][1]] += 1

    next_tbl = {}
    for s in states:
        for a in inp_syms:
            best_q = None
            best_score = -1
            for q in states:
                # Score how many traces' (inp1, out1) agree with state q's outputs
                sc = sum(votes[(s, a, b)][out_tbl[(q, b)]] for b in inp_syms)
                if sc > best_score:
                    best_score = sc
                    best_q = q
            next_tbl[(s, a)] = best_q

    # Verify against all trace endpoints (if clean, majority of traces should match end!)
    end_ok = 0
    for tr in traces:
        cur = tr["start"]
        for ch in tr["inputs"]:
            cur = next_tbl[(cur, ch)]
        if cur == tr["end"]:
            end_ok += 1
    assert end_ok == len(traces), f"Endpoint match {end_ok}/{len(traces)}"

    # Step 3: decode recording.json
    inv_step = {(s, out_tbl[(s, a)]): (a, next_tbl[(s, a)]) for s in states for a in inp_syms}
    cur = rec_info["initial"]
    decoded = []
    for byte_val in rec_info["encoded"]:
        a, cur = inv_step[(cur, byte_val)]
        decoded.append(a)
    assert cur == rec_info["terminal"], f"End state {cur} != {rec_info['terminal']}"
    msg = "".join(decoded)
    assert (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == rec_info["crc32"]

    lines = [f"{s},{a},{out_tbl[(s, a)]},{next_tbl[(s, a)]}" for s in states for a in inp_syms]
    tbl_sha = hashlib.sha256("\n".join(lines).encode("ascii")).hexdigest()
    return f"{msg}|{tbl_sha}"

@register("Lane Permutation")
def solve_lane_permutation(rec):
    import base64, re
    from collections import Counter
    obs = {ob["name"]: ob for ob in rec["observations"]}
    card = obs["card.json"]["json"]
    w = card["width"]
    faults = card["faults"]
    cal = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in card["calibration"]]
    need = len(cal) - faults

    perm = []
    masks = []
    for j in range(w):
        found = None
        for p in range(w):
            cnts = Counter(ob[j] ^ ib[p] for ib, ob in cal)
            mask, c = cnts.most_common(1)[0]
            if c >= need:
                found = (p, mask)
                break
        assert found is not None, f"Slot {j} calibration failed"
        perm.append(found[0])
        masks.append(found[1])
    assert sorted(perm) == list(range(w))

    lanes = [base64.b64decode(obs[f"lanes/{j}.bin"]["base64"]) for j in range(w)]
    n_words = len(lanes[0])
    raw = bytearray()
    for wi in range(n_words):
        word = [0] * w
        for j in range(w):
            word[perm[j]] = lanes[j][wi] ^ masks[j]
        raw.extend(word)
    data = bytes(raw[:card["size"]])
    assert hashlib.sha256(data).hexdigest() == card["archive_sha256"]
    mt = re.search(r"(\d+)\s+ASCII bytes at zero-based offset\s+(\d+)", rec["specification"])
    length, offset = int(mt.group(1)), int(mt.group(2))
    return data[offset:offset+length].decode("ascii")

def _lagrange_coeffs(xs, ys, p):
    # Return degree <= len(xs)-1 polynomial coefficients [c0, c1, ..., c_{k-1}] mod p
    k = len(xs)
    res = [0] * k
    for i in range(k):
        # Compute prod_{j != i} (X - xs[j]) / (xs[i] - xs[j])
        num = [1]
        den = 1
        xi = xs[i]
        for j in range(k):
            if i == j: continue
            xj = xs[j]
            den = (den * (xi - xj)) % p
            nnum = [0] * (len(num) + 1)
            for idx, c in enumerate(num):
                nnum[idx] = (nnum[idx] - c * xj) % p
                nnum[idx + 1] = (nnum[idx + 1] + c) % p
            num = nnum
        scale = (ys[i] * pow(den, -1, p)) % p
        for idx, c in enumerate(num):
            res[idx] = (res[idx] + c * scale) % p
    return res

def _poly_eval(coeffs, x, p):
    v = 0
    for c in reversed(coeffs):
        v = (v * x + c) % p
    return v

@register("Stripe Morgue")
def solve_stripe_morgue(rec):
    import base64, itertools, os
    from collections import defaultdict
    card = None
    groups = defaultdict(list)
    for ob in rec["observations"]:
        if ob["name"] == "rack-card.json":
            card = ob["json"]
    p = card["field"]
    deg = card["degree"]
    tag_len = card["classification_tag_bytes"]
    vcols = card["value_columns"]
    corrupt_pg = card["corrupt_per_group"]

    for ob in rec["observations"]:
        if ob["name"] == "rack-card.json": continue
        sid = os.path.splitext(os.path.basename(ob["name"]))[0]
        raw = base64.b64decode(ob["base64"])
        tag = raw[:tag_len].decode("ascii")
        x = raw[tag_len]
        vals = struct.unpack(f">{vcols}H", raw[tag_len + 1 : tag_len + 1 + 2 * vcols])
        groups[tag].append((sid, x, vals))

    chunks = {}
    bad_ids = []
    for tag, shards in groups.items():
        n = len(shards)
        found = None
        for bad_pair in itertools.combinations(range(n), corrupt_pg):
            bad_set = set(bad_pair)
            good = [shards[i] for i in range(n) if i not in bad_set]
            xs = [s[1] for s in good[:deg + 1]]
            # Quick test on col 0 against remaining good shards!
            c0 = _lagrange_coeffs(xs, [s[2][0] for s in good[:deg + 1]], p)
            if not all(_poly_eval(c0, s[1], p) == s[2][0] for s in good[deg + 1:]):
                continue
            # Check all columns!
            all_coeffs = [c0]
            ok = True
            for col in range(1, vcols):
                cc = _lagrange_coeffs(xs, [s[2][col] for s in good[:deg + 1]], p)
                if not all(_poly_eval(cc, s[1], p) == s[2][col] for s in good[deg + 1:]):
                    ok = False; break
                all_coeffs.append(cc)
            if not ok: continue
            # Reconstruct 8 rows x 20 bytes (row r = degree-r coeff across columns 0..19)
            if any(all_coeffs[col][r] >= 256 for r in range(deg + 1) for col in range(vcols)):
                continue
            frame = bytes(all_coeffs[col][r] for r in range(deg + 1) for col in range(vcols))
            cidx = frame[0]
            clen = frame[1]
            if 2 + clen + 4 > len(frame): continue
            cdata = frame[2 : 2 + clen]
            crc_got = struct.unpack(">I", frame[2 + clen : 6 + clen])[0]
            crc_exp = zlib.crc32(frame[:2 + clen]) & 0xffffffff
            if crc_got != crc_exp: continue
            # Also confirm bad shards actually disagree in every column!
            found = (cidx, cdata.decode("ascii"), [shards[i][0] for i in bad_pair])
            break
        assert found is not None, f"Stripe Morgue failed on group {tag}"
        chunks[found[0]] = found[1]
        bad_ids.extend(found[2])

    text = "".join(chunks[i] for i in sorted(chunks.keys()))
    bad_ids.sort()
    return f"{text}|{','.join(bad_ids)}"

def _mobius_apply(m, x, p):
    a, b, c, d = m
    if x == p: # infinity
        if c % p == 0: return p
        return (a * pow(c, -1, p)) % p
    den = (c * x + d) % p
    if den == 0: return p
    return ((a * x + b) * pow(den, -1, p)) % p

def _mobius_from_3(x1, x2, x3, y1, y2, y3, p):
    # Matrix sending (x1, x2, x3) -> (0, 1, inf) over P^1(F_p)
    def to_01inf(u1, u2, u3):
        if u1 == p:
            # send (inf, u2, u3) -> (0, 1, inf): (u2 - u3) / (x - u3)
            return (0, (u2 - u3) % p, 1, (-u3) % p)
        if u2 == p:
            # send (u1, inf, u3) -> (0, 1, inf): (x - u1) / (x - u3)
            return (1, (-u1) % p, 1, (-u3) % p)
        if u3 == p:
            # send (u1, u2, inf) -> (0, 1, inf): (x - u1) / (u2 - u1)
            return (1, (-u1) % p, 0, (u2 - u1) % p)
        # finite: ((x - u1)*(u2 - u3)) / ((x - u3)*(u2 - u1))
        m00 = (u2 - u3) % p
        m01 = (-u1 * m00) % p
        m10 = (u2 - u1) % p
        m11 = (-u3 * m10) % p
        return (m00, m01, m10, m11)
    mx = to_01inf(x1, x2, x3)
    my = to_01inf(y1, y2, y3)
    # adj(my) * mx
    a = (my[3] * mx[0] - my[1] * mx[2]) % p
    b = (my[3] * mx[1] - my[1] * mx[3]) % p
    c = (-my[2] * mx[0] + my[0] * mx[2]) % p
    d = (-my[2] * mx[1] + my[0] * mx[3]) % p
    if (a * d - b * c) % p == 0:
        return None
    return (a, b, c, d)

@register("Projective Alphabet")
def solve_projective_alphabet(rec):
    import random
    obj = rec["observations"][0]["json"]
    p = obj["p"]
    probes = obj["probes"]
    rng = random.Random(99)
    best_m = None
    best_hits = 0
    for _ in range(500):
        (x1, y1), (x2, y2), (x3, y3) = rng.sample(probes, 3)
        if len({x1, x2, x3}) < 3 or len({y1, y2, y3}) < 3:
            continue
        m = _mobius_from_3(x1, x2, x3, y1, y2, y3, p)
        if m is None: continue
        hits = sum(1 for x, y in probes if _mobius_apply(m, x, p) == y)
        if hits > best_hits:
            best_hits = hits
            best_m = m
            if hits >= len(probes) - 12 and hits >= 20:
                # check if really strong consensus
                if hits >= len(probes) // 2 + 5:
                    break
    assert best_m is not None
    a, b, c, d = best_m
    inv_m = (d % p, (-b) % p, (-c) % p, a % p)
    out = bytes(_mobius_apply(inv_m, y, p) for y in obj["target"])
    ans = out.decode("ascii")
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

@register("Phase Mesh")
def solve_phase_mesh(rec):
    from collections import Counter, defaultdict
    obj = rec["observations"][0]["json"]
    p = obj["modulus"]
    anchor_node, anchor_val = obj["anchor"]
    nodes = obj["nodes"]
    readings = obj["readings"]
    faults = obj["faults"]

    adj = defaultdict(dict)
    for r in readings:
        a, b, d = r["a"], r["b"], r["delta"] % p
        adj[a][b] = d
        adj[b][a] = (-d) % p

    # Initial estimate from 2-hop voting from anchor
    phase = {anchor_node: anchor_val}
    for v in nodes:
        if v == anchor_node: continue
        votes = Counter()
        if v in adj[anchor_node]:
            votes[(anchor_val + adj[anchor_node][v]) % p] += 1
        for u, d1 in adj[anchor_node].items():
            if v in adj[u]:
                votes[(anchor_val + d1 + adj[u][v]) % p] += 1
        phase[v] = votes.most_common(1)[0][0]

    # Refine with 3 rounds of full-neighbor majority voting
    for _ in range(3):
        new_phase = {anchor_node: anchor_val}
        for v in nodes:
            if v == anchor_node: continue
            votes = Counter((phase[u] + adj[u][v]) % p for u in adj[v])
            new_phase[v] = votes.most_common(1)[0][0]
        phase = new_phase

    bad = [r["id"] for r in readings if (phase[r["b"]] - phase[r["a"]]) % p != (r["delta"] % p)]
    assert len(bad) == faults, f"Phase Mesh: expected {faults} faults, got {len(bad)}"
    bad.sort()
    ph_str = ",".join(str(phase[n]) for n in nodes)
    return f"{ph_str}|{','.join(bad)}"

def _ibwt(last_col, primary):
    n = len(last_col)
    # Stable sort of last_col gives LF mapping
    # Count occurrences
    order = sorted(range(n), key=lambda i: (last_col[i], i))
    # T[i] = position in F corresponding to L[i]? Actually order[r] is index in L of the r-th char in F!
    # Wait: if row r starts with F[r] and ends with L[r], then row order[r] is the cyclic shift rotated left by 1!
    # Check: F[r] = L[order[r]]. Walking cur = order[cur] yields F[primary], F[order[primary]], ...
    out = bytearray(n)
    cur = primary
    for k in range(n):
        cur = order[cur]
        out[k] = last_col[cur]
    return bytes(out)

@register("Textile Codec")
def solve_textile_codec(rec):
    import base64
    from collections import Counter
    card = None
    cal = None
    weaves = []
    for ob in rec["observations"]:
        if ob["name"] == "archive-card.json": card = ob["json"]
        elif ob["name"] == "codec-calibration.json": cal = ob["json"]
        else: weaves.append((ob["name"], base64.b64decode(ob["base64"])))

    mtf_init = [0] * len(cal["possible_characters"])
    for w in cal["witnesses"]:
        val = Counter(w["observations"]).most_common(1)[0][0]
        mtf_init[w["index"]] = val
    assert len(set(mtf_init)) == len(mtf_init)

    # Decode each authentic weave file
    chunks = {} # chunk_idx -> (crc, prev_low, msg_str)
    for name, raw in weaves:
        if len(raw) < 7 or (len(raw) - 7) % 2 != 0:
            continue
        hdr_crc, size, prev_low = struct.unpack(">IHB", raw[:7])
        rle = raw[7:]
        # Decode RLE
        mtf_stream = []
        valid = True
        for i in range(0, len(rle), 2):
            cnt, idx = rle[i], rle[i + 1]
            if cnt == 0 or idx >= len(mtf_init):
                valid = False; break
            mtf_stream.extend([idx] * cnt)
            if len(mtf_stream) > size:
                valid = False; break
        if not valid or len(mtf_stream) != size:
            continue
        # Inverse MTF
        tbl = list(mtf_init)
        bwt_col = bytearray(size)
        for i, idx in enumerate(mtf_stream):
            ch = tbl.pop(idx)
            tbl.insert(0, ch)
            bwt_col[i] = ch
        # Try all primary rows
        for prim in range(size):
            pt = _ibwt(bwt_col, prim)
            if (zlib.crc32(pt) & 0xffffffff) == hdr_crc:
                s = pt.decode("ascii")
                if len(s) >= 3 and s[2] == "|" and s[:2].isdigit():
                    cidx = int(s[:2])
                    chunks[cidx] = (hdr_crc, prev_low, s[3:])
                break

    parts = card["parts"]
    assert len(chunks) == parts, f"Expected {parts} chunks, got {len(chunks)}"
    # Verify chain and archive sha256
    for i in range(1, parts):
        assert chunks[i][1] == (chunks[i - 1][0] & 0xFF)
    assert chunks[parts - 1][0] == card["terminal_crc32"]
    ans = "".join(chunks[i][2] for i in range(parts))
    assert hashlib.sha256(ans.encode("ascii")).hexdigest() == card["archive_sha256"]
    return ans

@register("Resonance Kernel")
def solve_resonance_kernel(rec):
    import random
    obs = {ob["name"]: ob["json"] for ob in rec["observations"]}
    cal = obs["impulse-calibration.json"]
    ring = obs["shuffled-ring.json"]
    K = cal["kernel_length"]
    cmin, cmax = cal["coefficient_range"]
    bmin, bmax = cal["bias_range"]
    faults = cal["faults"]
    trials = cal["trials"]
    need = len(trials) - faults

    # Solve c_1..c_{K-1}, bias via RANSAC linear algebra (c_0 == 1)
    rng = random.Random(7)
    coeffs = None
    bias = None
    for _ in range(5000):
        sub = rng.sample(trials, K)
        A = np.array([[s[0][j] for j in range(1, K)] + [1] for s in sub], dtype=float)
        y = np.array([s[1] - s[0][0] for s in sub], dtype=float)
        if abs(np.linalg.det(A)) < 1e-6:
            continue
        sol = np.linalg.solve(A, y)
        cand = [int(round(v)) for v in sol]
        cs = [1] + cand[:-1]
        bs = cand[-1]
        if not (all(cmin <= c <= cmax for c in cs) and bmin <= bs <= bmax):
            continue
        hits = sum(1 for xvec, yval in trials if sum(c * x for c, x in zip(cs, xvec)) + bs == yval)
        if hits >= need:
            coeffs, bias = cs, bs
            break
    assert coeffs is not None, "Resonance Kernel calibration failed"

    samples = ring["samples"]
    hist_init = list(ring["history_oldest_first"])
    exp_crc = ring["message_crc32"]
    n = len(samples)
    for rot in range(n):
        buf = list(hist_init)
        ok = True
        for i in range(n):
            yval = samples[(rot + i) % n]
            # yval = x_new + sum_{j=1..K-1} coeffs[j] * buf[-j] + bias
            x_new = yval - bias - sum(coeffs[j] * buf[-j] for j in range(1, K))
            if not (32 <= x_new < 127):
                ok = False
                break
            buf.append(x_new)
        if not ok:
            continue
        msg_bytes = bytes(buf[len(hist_init):])
        if (zlib.crc32(msg_bytes) & 0xffffffff) == exp_crc:
            msg = msg_bytes.decode("ascii")
            params = ",".join(str(v) for v in coeffs + [bias])
            return f"{msg}|{params}"
    raise RuntimeError("Resonance Kernel: no valid ring rotation found")

@register("Anonymous Scans")
def solve_anonymous_scans(rec):
    import itertools
    from collections import Counter
    obj = rec["observations"][0]["json"]
    glob = [tuple(p) for p in obj["global"]]
    need = obj["matching_points"]
    out = []
    for scan in sorted(obj["scans"], key=lambda s: s["id"]):
        pts = scan["points"]
        found = None
        for perm in itertools.permutations((0, 1, 2)):
            p0, p1, p2 = perm
            for signs in itertools.product((1, -1), repeat=3):
                s0, s1, s2 = signs
                tpts = [(s0 * p[p0], s1 * p[p1], s2 * p[p2]) for p in pts]
                cnt = Counter()
                for gx, gy, gz in glob:
                    for qx, qy, qz in tpts:
                        cnt[(gx - qx, gy - qy, gz - qz)] += 1
                (tx, ty, tz), c = cnt.most_common(1)[0]
                if c >= need:
                    found = (p0, p1, p2, s0, s1, s2, tx, ty, tz)
                    break
            if found: break
        assert found is not None, f"Anonymous Scans failed on {scan['id']}"
        out.append(f"{scan['id']}:{','.join(map(str, found))}")
    return ";".join(out)

@register("Calibration Film")
def solve_calibration_film(rec):
    import base64, re
    obs = {ob["name"]: ob for ob in rec["observations"]}
    card = obs["card.json"]["json"]
    ppm = base64.b64decode(obs["film.ppm"]["base64"])
    # Parse P6 header: magic, width, height, maxval separated by whitespace
    idx = 0
    tokens = []
    while len(tokens) < 4:
        while ppm[idx] in b" \t\r\n": idx += 1
        if ppm[idx] == ord("#"):
            while ppm[idx] != ord("\n"): idx += 1
            continue
        st = idx
        while ppm[idx] not in b" \t\r\n": idx += 1
        tokens.append(ppm[st:idx].decode("ascii"))
    idx += 1 # single whitespace byte after maxval
    assert tokens[0] == "P6"
    W, H = int(tokens[1]), int(tokens[2])
    assert W == card["width"] and H == card["height"]
    pixels = np.frombuffer(ppm[idx:], dtype=np.uint8).reshape(H, W, 3)
    R = pixels[:, :, 0]

    # Prototype value per nibble
    protos = {entry["nibble"]: float(np.mean(entry["samples"])) for entry in card["calibration"]}
    nib_keys = sorted(protos.keys())
    proto_vals = np.array([protos[k] for k in nib_keys])

    nibs = []
    for r in range(H):
        # Undo cyclic left shift
        row = np.roll(R[r], card["row_left_shifts"][r])
        # Map each pixel to nearest prototype
        diffs = np.abs(row[:, None].astype(float) - proto_vals[None, :])
        best_idx = np.argmin(diffs, axis=1)
        nibs.extend(nib_keys[i] for i in best_idx)

    raw = bytes((nibs[2*i] << 4) | nibs[2*i+1] for i in range(card["size"]))
    assert hashlib.sha256(raw).hexdigest() == card["archive_sha256"]
    mt = re.search(r"(\d+)\s+ASCII bytes at zero-based offset\s+(\d+)", rec["specification"])
    length, offset = int(mt.group(1)), int(mt.group(2))
    return raw[offset:offset+length].decode("ascii")

@register("Quiet Carrier: Overlapping Frames")
def solve_quiet_carrier(rec):
    import base64
    obs = {ob["name"]: ob for ob in rec["observations"]}
    recv = obs["receiver.json"]["json"]
    pilot = np.frombuffer(base64.b64decode(obs["pilot.i16"]["base64"]), dtype="<i2").astype(np.float64)
    cap = np.frombuffer(base64.b64decode(obs["capture.i16"]["base64"]), dtype="<i2").astype(np.float64)

    # Infer (base, extra_period) from pilot run lengths!
    signs = (pilot > 0).astype(int)
    runs = []
    cur = signs[0]; cnt = 1
    for s in signs[1:]:
        if s == cur: cnt += 1
        else: runs.append(cnt); cur = s; cnt = 1
    runs.append(cnt)

    base_val = None
    period_val = None
    for b in recv["base_candidates"]:
        for p in recv["extra_period_candidates"]:
            exp = [b + (1 if (i + 1) % p == 0 else 0) for i in range(len(runs))]
            if exp == runs:
                base_val, period_val = b, p
                break
        if base_val is not None: break
    assert base_val is not None, f"Could not match pilot runs {runs[:30]}"

    sync_str = recv["sync"]
    sync_bits = [int(c) for c in sync_str]
    n_sync = len(sync_bits)
    pbytes = recv["payload_bytes"]
    total_bits = n_sync + 7 * 2 * pbytes
    chip_len = len(recv["chip_candidates"][0])
    total_chips = total_bits * chip_len

    # Precompute sample start/end for each chip c = 0..total_chips-1
    chip_durs = np.array([base_val + (1 if (c + 1) % period_val == 0 else 0) for c in range(total_chips)], dtype=int)
    chip_ends = np.cumsum(chip_durs)
    chip_starts = np.concatenate(([0], chip_ends[:-1]))
    sync_samp_len = int(chip_ends[n_sync * chip_len - 1])
    total_samp_len = int(chip_ends[-1])

    s_lo, s_hi = recv["start_interval"]
    # Build sync templates for each chip candidate
    sync_signs = np.array([1.0 if b == 1 else -1.0 for b in sync_bits])
    candidates_found = []

    for ci, code in enumerate(recv["chip_candidates"]):
        code_arr = np.array(code, dtype=np.float64)
        # Expand sync chips to samples
        sync_chips = np.repeat(sync_signs, chip_len) * np.tile(code_arr, n_sync)
        sync_tmpl = np.repeat(sync_chips, chip_durs[:n_sync * chip_len])
        # Correlate over [s_lo, s_hi]
        max_st = min(s_hi, len(cap) - total_samp_len)
        corrs = np.array([np.dot(cap[st : st + sync_samp_len], sync_tmpl) for st in range(s_lo, max_st + 1)])
        # Check top peaks (both positive and negative polarity!)
        order = np.argsort(-np.abs(corrs))
        for idx_o in order[:4]:
            st = s_lo + int(idx_o)
            pol = 1.0 if corrs[idx_o] > 0 else -1.0
            # Despread all bits!
            seg = cap[st : st + total_samp_len]
            # Sum samples per chip using prefix sum!
            cs = np.concatenate(([0.0], np.cumsum(seg)))
            chip_sums = cs[chip_ends] - cs[chip_starts]
            bit_dots = (chip_sums.reshape(total_bits, chip_len) @ code_arr) * pol
            bits = (bit_dots > 0).astype(int)
            if "".join(str(b) for b in bits[:n_sync]) != sync_str:
                continue
            # Deinterleave column-major (7 x 2*pbytes) and Hamming(7,4) decode
            pay_bits = bits[n_sync:].reshape(7, 2 * pbytes)
            nibs = [decode_h74_msb(pay_bits[:, j]) for j in range(2 * pbytes)]
            raw = bytes((nibs[2*i] << 4) | nibs[2*i+1] for i in range(pbytes))
            msg_b, crc_b = raw[:-4], raw[-4:]
            if (zlib.crc32(msg_b) & 0xffffffff) == struct.unpack(">I", crc_b)[0]:
                return msg_b.decode("ascii")
    raise RuntimeError("Quiet Carrier: no valid frame decoded")

def _fp_solve(A, b, p):
    # Solve A x = b (mod p) for square n x n matrix A (lists of ints)
    n = len(A)
    M = [[A[i][j] % p for j in range(n)] + [b[i] % p] for i in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] != 0:
                piv = r
                break
        if piv is None:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, p)
        row_c = M[col]
        for j in range(col, n + 1):
            row_c[j] = (row_c[j] * inv) % p
        for r in range(n):
            if r == col: continue
            fac = M[r][col]
            if fac == 0: continue
            row_r = M[r]
            for j in range(col, n + 1):
                row_r[j] = (row_r[j] - fac * row_c[j]) % p
    return [M[i][n] for i in range(n)]

@register("Rational Refraction")
def solve_rational_refraction(rec):
    import random
    obj = rec["observations"][0]["json"]
    p = obj["prime"]
    dn = obj["numerator_degree"]
    dd = obj["denominator_degree"]
    faults = obj["faults"]
    rows = obj["rows"]
    nv = (dn + 1) + dd
    need = len(rows) - faults

    rng = random.Random(123)
    for _ in range(5000):
        sub = rng.sample(rows, nv)
        A = []
        rhs = []
        for x, y in sub:
            xp = [1]
            for _ in range(max(dn, dd)):
                xp.append((xp[-1] * x) % p)
            row = [xp[k] for k in range(dn + 1)] + [(-y * xp[k]) % p for k in range(dd)]
            A.append(row)
            rhs.append((y * xp[dd]) % p)
        sol = _fp_solve(A, rhs, p)
        if sol is None:
            continue
        P = sol[:dn + 1]
        Q = sol[dn + 1:] + [1]
        if P[-1] == 0:
            continue
        bad = []
        ok_den = True
        for x, y in rows:
            qv = _poly_eval(Q, x, p)
            if qv == 0:
                ok_den = False; break
            pv = _poly_eval(P, x, p)
            if (pv * pow(qv, -1, p)) % p != y:
                bad.append(x)
        if ok_den and len(bad) == faults:
            bad.sort()
            return f"{','.join(map(str, P))}|{','.join(map(str, Q))}|{','.join(map(str, bad))}"
    raise RuntimeError("Rational Refraction failed")

@register("Circular Multiplication")
def solve_circular_multiplication(rec):
    obj = rec["observations"][0]["json"]
    p = obj["p"]
    probes = obj["probes"]
    L = len(probes[0][0])

    # Solve for kernel k[0..L-1] using first probe (or try probes until invertible)
    # y[i] = sum_j k[j] * x[(i - j) % L] (mod p)
    kernel = None
    for x, y in probes:
        A = [[x[(i - j) % L] for j in range(L)] for i in range(L)]
        k = _fp_solve(A, y, p)
        if k is not None:
            # Verify on all probes!
            ok = True
            for px, py in probes:
                for i in range(L):
                    if sum(k[j] * px[(i - j) % L] for j in range(L)) % p != py[i]:
                        ok = False; break
                if not ok: break
            if ok:
                kernel = k
                break
    assert kernel is not None, "Circular Multiplication: failed to find kernel"

    # Build circulant matrix of kernel and solve for each target vector!
    C = [[kernel[(i - j) % L] for j in range(L)] for i in range(L)]
    raw = bytearray()
    for ty in obj["target"]:
        tx = _fp_solve(C, ty, p)
        assert tx is not None
        raw.extend(tx)
    ans = raw.rstrip(b"\x00").decode("ascii")
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

@register("Differential Stream")
def solve_differential_stream(rec):
    import base64, re
    card = None
    frames = []
    for ob in rec["observations"]:
        if ob["name"] == "card.json":
            card = ob["json"]
        else:
            raw = base64.b64decode(ob["base64"])
            if len(raw) < 12: continue
            seq, parent_crc, plen, crc = struct.unpack(">HIHI", raw[:12])
            body = raw[12:]
            if len(body) != plen: continue
            mask = (parent_crc ^ (seq * 41)) & 0xFF
            plain = bytearray(plen)
            prev_p = 0
            for i, b in enumerate(body):
                p = b ^ prev_p ^ mask
                plain[i] = p
                prev_p = p
            if (zlib.crc32(plain) & 0xffffffff) == crc:
                frames.append((seq, parent_crc, crc, bytes(plain)))

    # Deduplicate valid frames and chain from seq=0, parent_crc=0 to terminal_crc
    from collections import defaultdict
    by_seq = defaultdict(list)
    seen = set()
    for fr in frames:
        key = (fr[0], fr[1], fr[2])
        if key not in seen:
            seen.add(key)
            by_seq[fr[0]].append(fr)

    term_crc = card["terminal_crc"]
    exp_size = card["size"]
    exp_sha = card["archive_sha256"]

    def chain(seq, prev_crc, acc):
        if prev_crc == term_crc and len(acc) == exp_size:
            if hashlib.sha256(acc).hexdigest() == exp_sha:
                return acc
        for s, pc, crc, pl in by_seq.get(seq, ()):
            if pc == prev_crc:
                res = chain(seq + 1, crc, acc + pl)
                if res is not None:
                    return res
        return None

    data = chain(0, 0, b"")
    assert data is not None, "Differential Stream chain failed"
    mt = re.search(r"(\d+)\s+ASCII bytes at zero-based offset\s+(\d+)", rec["specification"])
    length, offset = int(mt.group(1)), int(mt.group(2))
    return data[offset:offset+length].decode("ascii")

@register("Glass Orchard: False Plates")
def solve_glass_orchard(rec):
    import base64, io, itertools
    from PIL import Image
    from collections import defaultdict
    obs = {ob["name"]: ob for ob in rec["observations"]}
    card = obs["plate-card.json"]["json"]
    fcols = [tuple(c) for c in card["fiducial_bgr"]]
    fbytes = card["frame_bytes"]
    comb_crc = card["combined_crc32"]

    # Group plates by prefix plate-k
    plate_ids = sorted({n.split("-")[1] for n in obs if n.startswith("plate-") and n.endswith(".bmp")})

    def load_bgr(b64):
        im = Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")
        return np.array(im, dtype=np.uint8)[:, :, ::-1] # BGR, shape (H, W, 3)

    def find_centers(bgr, color):
        ys, xs = np.where((bgr[:,:,0] == color[0]) & (bgr[:,:,1] == color[1]) & (bgr[:,:,2] == color[2]))
        pts = set(zip(xs.tolist(), ys.tolist()))
        # Group 4/8-connected components into integer centers
        centers = []
        while pts:
            seed = next(iter(pts))
            comp = [seed]
            pts.remove(seed)
            q = [seed]
            while q:
                cx, cy = q.pop()
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        nb = (cx + dx, cy + dy)
                        if nb in pts:
                            pts.remove(nb)
                            comp.append(nb)
                            q.append(nb)
            mx = int(round(sum(p[0] for p in comp) / len(comp)))
            my = int(round(sum(p[1] for p in comp) / len(comp)))
            centers.append((mx, my))
        return centers

    valid_parts = defaultdict(list)
    for pid in plate_ids:
        ref = load_bgr(obs[f"plate-{pid}-reference.bmp"]["base64"])
        exp = load_bgr(obs[f"plate-{pid}-exposed.bmp"]["base64"])
        H, W, _ = ref.shape
        diff = ref ^ exp
        c0s = find_centers(ref, fcols[0])
        c1s = find_centers(ref, fcols[1])
        c2s = find_centers(ref, fcols[2])

        found_frames = set()
        for x0, y0 in c0s:
            for x1, y1 in c1s:
                ux, uy = x1 - x0, y1 - y0
                # Must be axis-aligned and nonzero
                if not ((ux == 0) ^ (uy == 0)):
                    continue
                L = abs(ux) + abs(uy)
                for x2, y2 in c2s:
                    vx, vy = x2 - x0, y2 - y0
                    if ux * vx + uy * vy != 0 or abs(vx) + abs(vy) != L:
                        continue
                    # Check all logical (x, y) in 1..15 x 1..15 are in bounds!
                    corners = [
                        (x0 + 1*ux + 1*vx, y0 + 1*uy + 1*vy),
                        (x0 + 15*ux + 1*vx, y0 + 15*uy + 1*vy),
                        (x0 + 1*ux + 15*vx, y0 + 1*uy + 15*vy),
                        (x0 + 15*ux + 15*vx, y0 + 15*uy + 15*vy),
                    ]
                    if not all(0 <= cx < W and 0 <= cy < H for cx, cy in corners):
                        continue
                    for c_off in (0, 1, 2):
                        bits = []
                        for ly in range(1, 16):
                            for lx in range(1, 16):
                                px = x0 + lx * ux + ly * vx
                                py = y0 + lx * uy + ly * vy
                                ch = (lx + 2 * ly + c_off) % 3
                                bits.append(int(diff[py, px, ch]) & 1)
                        raw = bytes(sum(bits[i*8 + j] << (7 - j) for j in range(8)) for i in range(fbytes))
                        pidx, plen = raw[0], raw[1]
                        if pidx in (0, 1, 2) and plen == 20:
                            crc_got = struct.unpack(">I", raw[22:26])[0]
                            crc_exp = zlib.crc32(raw[:22]) & 0xffffffff
                            if crc_got == crc_exp:
                                msg = raw[2:22].decode("ascii")
                                found_frames.add((pidx, msg))
        for pidx, msg in found_frames:
            if msg not in valid_parts[pidx]:
                valid_parts[pidx].append(msg)

    for p0 in valid_parts[0]:
        for p1 in valid_parts[1]:
            for p2 in valid_parts[2]:
                full = p0 + p1 + p2
                if (zlib.crc32(full.encode("ascii")) & 0xffffffff) == comb_crc:
                    return full
    raise RuntimeError(f"Glass Orchard failed, parts={dict(valid_parts)}")

@register("Integer Lifts")
def solve_integer_lifts(rec):
    obj = rec["observations"][0]["json"]
    cells = [int(x) for x in obj["terminal"]]
    for i, j, c in reversed(obj["operations"]):
        cells[i] -= c * cells[j] * cells[j]
    ans = ",".join(str(x) for x in cells)
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

def _nonogram_line_deduce(N, run_options, m0, m1):
    # m0: bitmask of cells forced to 0; m1: bitmask of cells forced to 1
    # Returns (possible_0_mask, possible_1_mask) over all valid lines across all run_options!
    # If impossible, returns (0, 0)
    full = (1 << N) - 1
    can0_all = 0
    can1_all = 0
    # Precompute prefix sums of m0 and m1 for O(1) range checks
    for runs in run_options:
        K = len(runs)
        if K == 0:
            if m1 == 0:
                can0_all |= full
            continue
        # Quick feasibility: min length = sum(runs) + K - 1
        if sum(runs) + K - 1 > N:
            continue
        # F[r][p]: True if runs[0..r-1] can fit in [0..p) with cell p-1 being 0 (for r>0) or all zeros before
        # Simpler: F_end[r][p]: True if runs[0..r-1] can be placed in [0..p) (leaving [0..p) valid, next run can start at >= p;
        #   if r > 0, there is ALREADY a separating 0 before p, except possibly p == N+1 for r == K)
        # Let's index start positions s of run r:
        # valid_run[r][s] = True if [s, s+L) has no m0 bit, and if r < K-1 then s+L < N and cell s+L has no m1 bit.
        F = [[False] * (N + 2) for _ in range(K + 1)]
        # F[0][p] = True iff [0..p) has no m1 bit
        for p in range(N + 1):
            if (m1 & ((1 << p) - 1)) == 0:
                F[0][p] = True
            else:
                break
        for r in range(K):
            L = runs[r]
            run_mask_base = (1 << L) - 1
            for s in range(N - L + 1):
                if not F[r][s]:
                    continue
                rm = run_mask_base << s
                if m0 & rm:
                    continue
                end = s + L
                if r < K - 1:
                    if end >= N or ((m1 >> end) & 1):
                        continue
                    # Next run can start at end+1, or further if zeros allowed
                    p = end + 1
                    while p <= N:
                        if F[r + 1][p]:
                            break # already propagated from here onward
                        F[r + 1][p] = True
                        if p < N and ((m1 >> p) & 1):
                            break
                        p += 1
                else:
                    # Last run: check remaining [end..N) has no m1 bit
                    rem_mask = full ^ ((1 << end) - 1)
                    if (m1 & rem_mask) == 0:
                        F[K][end] = True
        if not any(F[K]):
            continue
        # Backward DP B[r][s]: True if runs[r..K-1] can be placed starting with run r at >= s
        # Specifically B_at[r][s]: True if run r placed at s leads to valid completion!
        B_ge = [[False] * (N + 2) for _ in range(K + 1)]
        # B_ge[K][p]: True iff [p..N) has no m1 bit
        for p in range(N, -1, -1):
            rem_mask = full ^ ((1 << p) - 1)
            if (m1 & rem_mask) == 0:
                B_ge[K][p] = True
            else:
                break
        B_at = [[False] * N for _ in range(K)]
        for r in range(K - 1, -1, -1):
            L = runs[r]
            run_mask_base = (1 << L) - 1
            for s in range(N - L, -1, -1):
                rm = run_mask_base << s
                if m0 & rm:
                    continue
                end = s + L
                if r < K - 1:
                    if end < N and not ((m1 >> end) & 1) and B_ge[r + 1][end + 1]:
                        B_at[r][s] = True
                else:
                    if B_ge[K][end]:
                        B_at[r][s] = True
            # Propagate B_ge[r][p] = exists s >= p with B_at[r][s] and [p..s) has no m1
            ok = False
            for p in range(N - 1, -1, -1):
                if B_at[r][p]:
                    ok = True
                elif (m1 >> p) & 1:
                    ok = False
                B_ge[r][p] = ok

        # Now accumulate possible 1s and possible 0s!
        # A cell x can be 1 if some (r, s) has F[r][s] and B_at[r][s] and s <= x < s + runs[r]
        # A cell x can be 0 if:
        #   - before run 0: exists s > x with F[0][s] and B_at[0][s] -> i.e., x < max_s0 where F[0][s0]&B_at[0][s0]
        #   - after run K-1: exists end <= x with F[K][end] -> i.e., x >= min_end
        #   - between run r and r+1: exists s_r, s_{r+1} with F[r][s_r]&B_at[r][s_r], end_r = s_r+L_r <= x < s_{r+1},
        #     [end_r..s_{r+1}) has no m1, and B_at[r+1][s_{r+1}]!
        #     Equivalently: cell x (not in m1) is a valid gap after run r iff F_gap[r+1][x] (meaning some valid run r ended <= x with no m1 in [end..x]) AND B_ge[r+1][x+1]!
        # Check that!
        #   - For r=0..K-1, any valid (r, s) covers [s, s+L) with 1s!
        for r in range(K):
            L = runs[r]
            rm_base = (1 << L) - 1
            for s in range(N - L + 1):
                if F[r][s] and B_at[r][s]:
                    can1_all |= (rm_base << s)
        # Valid zeros:
        # Prefix zeros before run 0:
        for x in range(N):
            if F[0][x + 1] and B_ge[0][x + 1]:
                can0_all |= (1 << x)
        # Suffix zeros after run K-1:
        min_end = None
        for end in range(N + 1):
            if F[K][end]:
                min_end = end
                break
        if min_end is not None and min_end < N:
            can0_all |= (full ^ ((1 << min_end) - 1))
        # Inter-run zeros between run r and r+1 (r = 0..K-2):
        # Cell x can be a 0 between run r and r+1 iff there is a valid run r ending at end <= x with no m1 in [end..x], AND B_ge[r+1][x+1]!
        for r in range(K - 1):
            L = runs[r]
            active = False
            for x in range(N):
                # Did a valid run r end at x? (s = x - L >= 0)
                if x >= L and F[r][x - L] and B_at[r][x - L]:
                    active = True
                if (m1 >> x) & 1:
                    active = False
                elif active and x + 1 < N and B_ge[r + 1][x + 1]:
                    can0_all |= (1 << x)
    return can0_all, can1_all

@register("Ivory Mosaic: Missing Runs")
def solve_ivory_mosaic(rec):
    obj = rec["observations"][0]["json"]
    N = obj["size"]
    half = N // 2
    quads = obj["quadrants"] # TL, TR, BL, BR
    diags = obj["diagonals"] # main, anti

    def expand_line_opts(line_spec):
        runs = line_spec["runs"]
        tot = line_spec["total"]
        nulls = [i for i, v in enumerate(runs) if v is None]
        rem = tot - sum(v for v in runs if v is not None)
        if len(nulls) == 0:
            return [tuple(runs)]
        if len(nulls) == 1:
            r = list(runs); r[nulls[0]] = rem
            return [tuple(r)] if rem >= 1 else []
        if len(nulls) == 2:
            opts = []
            for a in range(1, rem):
                b = rem - a
                r = list(runs)
                r[nulls[0]] = a
                r[nulls[1]] = b
                opts.append(tuple(r))
            return opts
        # General recursion for >=3 nulls
        opts = []
        def gen(idx, left, cur):
            if idx == len(nulls) - 1:
                if left >= 1:
                    cur[nulls[idx]] = left
                    opts.append(tuple(cur))
                return
            for a in range(1, left - (len(nulls) - 1 - idx) + 1):
                cur[nulls[idx]] = a
                gen(idx + 1, left - a, cur)
        gen(0, rem, list(runs))
        return opts

    row_opts = [expand_line_opts(r) for r in obj["rows"]]
    col_opts = [expand_line_opts(c) for c in obj["columns"]]
    row_tot = [r["total"] for r in obj["rows"]]
    col_tot = [c["total"] for c in obj["columns"]]

    def check_global_bounds(rm0, rm1):
        # Check quadrants and diagonals feasibility!
        # Quad masks:
        lo_mask = (1 << half) - 1
        hi_mask = ((1 << N) - 1) ^ lo_mask
        # TL (r < half, lo_mask), TR (r < half, hi_mask), BL (r >= half, lo_mask), BR (r >= half, hi_mask)
        q_min = [0, 0, 0, 0]
        q_max = [0, 0, 0, 0]
        d0_min = d0_max = d1_min = d1_max = 0
        for r in range(N):
            m1, m0 = rm1[r], rm0[r]
            q_base = 0 if r < half else 2
            q_min[q_base] += (m1 & lo_mask).bit_count()
            q_max[q_base] += half - (m0 & lo_mask).bit_count()
            q_min[q_base + 1] += (m1 & hi_mask).bit_count()
            q_max[q_base + 1] += half - (m0 & hi_mask).bit_count()
            # Main diag (r, r)
            if (m1 >> r) & 1: d0_min += 1; d0_max += 1
            elif not ((m0 >> r) & 1): d0_max += 1
            # Anti diag (r, N-1-r)
            c_a = N - 1 - r
            if (m1 >> c_a) & 1: d1_min += 1; d1_max += 1
            elif not ((m0 >> c_a) & 1): d1_max += 1
        for qi in range(4):
            if not (q_min[qi] <= quads[qi] <= q_max[qi]):
                return False
        if not (d0_min <= diags[0] <= d0_max and d1_min <= diags[1] <= d1_max):
            return False
        return True

    def propagate(rm0, rm1, cm0, cm1):
        rm0 = list(rm0); rm1 = list(rm1); cm0 = list(cm0); cm1 = list(cm1)
        dirty_r = set(range(N))
        dirty_c = set(range(N))
        full = (1 << N) - 1
        while dirty_r or dirty_c:
            while dirty_r:
                r = dirty_r.pop()
                c0, c1 = _nonogram_line_deduce(N, row_opts[r], rm0[r], rm1[r])
                if (c0 | c1) != full:
                    return None
                new_m0 = full ^ c1
                new_m1 = full ^ c0
                if new_m0 & new_m1:
                    return None
                diff0 = new_m0 ^ rm0[r]
                diff1 = new_m1 ^ rm1[r]
                if diff0 or diff1:
                    rm0[r] = new_m0
                    rm1[r] = new_m1
                    d = diff0 | diff1
                    while d:
                        lsb = d & -d
                        col = lsb.bit_length() - 1
                        d ^= lsb
                        if (new_m0 >> col) & 1: cm0[col] |= (1 << r)
                        if (new_m1 >> col) & 1: cm1[col] |= (1 << r)
                        if cm0[col] & cm1[col]: return None
                        dirty_c.add(col)
            while dirty_c:
                col = dirty_c.pop()
                c0, c1 = _nonogram_line_deduce(N, col_opts[col], cm0[col], cm1[col])
                if (c0 | c1) != full:
                    return None
                new_m0 = full ^ c1
                new_m1 = full ^ c0
                if new_m0 & new_m1:
                    return None
                diff0 = new_m0 ^ cm0[col]
                diff1 = new_m1 ^ cm1[col]
                if diff0 or diff1:
                    cm0[col] = new_m0
                    cm1[col] = new_m1
                    d = diff0 | diff1
                    while d:
                        lsb = d & -d
                        r = lsb.bit_length() - 1
                        d ^= lsb
                        if (new_m0 >> r) & 1: rm0[r] |= (1 << col)
                        if (new_m1 >> r) & 1: rm1[r] |= (1 << col)
                        if rm0[r] & rm1[r]: return None
                        dirty_r.add(r)
            if not check_global_bounds(rm0, rm1):
                return None
            # Also deduce forced quadrant/diagonal cells when min==target or max==target!
            lo_mask = (1 << half) - 1
            hi_mask = full ^ lo_mask
            for qi, (r_rng, cmask) in enumerate([(range(0, half), lo_mask), (range(0, half), hi_mask),
                                                 (range(half, N), lo_mask), (range(half, N), hi_mask)]):
                qmin = sum((rm1[r] & cmask).bit_count() for r in r_rng)
                qmax = sum(half - (rm0[r] & cmask).bit_count() for r in r_rng)
                if qmin == quads[qi] and qmax > qmin:
                    # All undecided cells in this quadrant must be 0!
                    for r in r_rng:
                        und = cmask & ~(rm0[r] | rm1[r])
                        if und:
                            rm0[r] |= und
                            dirty_r.add(r)
                            d = und
                            while d:
                                lsb = d & -d; col = lsb.bit_length() - 1; d ^= lsb
                                cm0[col] |= (1 << r); dirty_c.add(col)
                elif qmax == quads[qi] and qmax > qmin:
                    for r in r_rng:
                        und = cmask & ~(rm0[r] | rm1[r])
                        if und:
                            rm1[r] |= und
                            dirty_r.add(r)
                            d = und
                            while d:
                                lsb = d & -d; col = lsb.bit_length() - 1; d ^= lsb
                                cm1[col] |= (1 << r); dirty_c.add(col)
            # Diagonals
            for d_idx, coords in [(0, [(r, r) for r in range(N)]), (1, [(r, N - 1 - r) for r in range(N)])]:
                dmin = sum(1 for r, c in coords if (rm1[r] >> c) & 1)
                dmax = sum(1 for r, c in coords if not ((rm0[r] >> c) & 1))
                if dmin == diags[d_idx] and dmax > dmin:
                    for r, c in coords:
                        if not ((rm0[r] | rm1[r]) >> c) & 1:
                            rm0[r] |= (1 << c); cm0[c] |= (1 << r)
                            dirty_r.add(r); dirty_c.add(c)
                elif dmax == diags[d_idx] and dmax > dmin:
                    for r, c in coords:
                        if not ((rm0[r] | rm1[r]) >> c) & 1:
                            rm1[r] |= (1 << c); cm1[c] |= (1 << r)
                            dirty_r.add(r); dirty_c.add(c)
        return rm0, rm1, cm0, cm1

    full = (1 << N) - 1
    def search(rm0, rm1, cm0, cm1):
        res = propagate(rm0, rm1, cm0, cm1)
        if res is None:
            return None
        rm0, rm1, cm0, cm1 = res
        # Pick an undecided cell in a row with fewest undecided cells (or on a diagonal!)
        best = None
        best_score = 999
        for r in range(N):
            und = full ^ (rm0[r] | rm1[r])
            if und:
                uc = und.bit_count()
                if uc < best_score:
                    best_score = uc
                    col = (und & -und).bit_length() - 1
                    best = (r, col)
        if best is None:
            return rm1
        r, col = best
        for val in (1, 0):
            rm0_n = list(rm0); rm1_n = list(rm1); cm0_n = list(cm0); cm1_n = list(cm1)
            if val == 1:
                rm1_n[r] |= (1 << col); cm1_n[col] |= (1 << r)
            else:
                rm0_n[r] |= (1 << col); cm0_n[col] |= (1 << r)
            ans = search(rm0_n, rm1_n, cm0_n, cm1_n)
            if ans is not None:
                return ans
        return None

    sol = search([0]*N, [0]*N, [0]*N, [0]*N)
    assert sol is not None, "Ivory Mosaic: no solution found"
    bits = []
    for r in range(N):
        for col in range(N):
            bits.append("1" if (sol[r] >> col) & 1 else "0")
    return "".join(bits)

@register("Overlapping Export")
def solve_overlapping_export(rec):
    import re
    obj = rec["observations"][0]["json"]
    m = re.search(r"(\d+)-cell source", rec["specification"])
    L = int(m.group(1))
    recs = obj["records"]
    for sign in (1, -1):
        src = [None] * L
        ok = True
        for start, rot, frag in recs:
            k = len(frag)
            r = (rot * sign) % k
            # undo rotation
            unrot = frag[-r:] + frag[:-r] if r else list(frag)
            for i, val in enumerate(unrot):
                pos = (start + i) % L
                if src[pos] is not None and src[pos] != val:
                    ok = False; break
                src[pos] = val
            if not ok: break
        if ok and all(src[i] is not None for i in obj["indices"]):
            ans = ",".join(str(src[i]) for i in obj["indices"])
            if "answer_sha256" not in obj or hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]:
                return ans
    raise RuntimeError("Overlapping Export failed")

@register("Reversible Loom")
def solve_reversible_loom(rec):
    obj = rec["observations"][0]["json"]
    W = obj["width"]
    mask = (1 << W) - 1
    cals = sorted(obj["calibration"], key=lambda e: e["steps"])

    def step_F(row, rule):
        # bit i: left=(i-1)%W, center=i, right=(i+1)%W
        # Vectorized bit-parallel CA!
        # left_bits[i] = bit (i-1)%W -> row shifted UP by 1 bit (with bit W-1 wrapping to bit 0)
        left = ((row << 1) | (row >> (W - 1))) & mask
        center = row
        right = ((row >> 1) | ((row & 1) << (W - 1))) & mask
        out = 0
        for nb in range(8):
            if (rule >> nb) & 1:
                m_l = left if (nb & 4) else (mask ^ left)
                m_c = center if (nb & 2) else (mask ^ center)
                m_r = right if (nb & 1) else (mask ^ right)
                out |= (m_l & m_c & m_r)
        return out

    def rot_l_str(val, r):
        # Rotate bitstring [b_0, b_1, ..., b_{W-1}] left by r: new b_j = old b_{(j+r)%W}
        r %= W
        if r == 0: return val
        return ((val >> r) | ((val & ((1 << r) - 1)) << (W - r))) & mask

    def rot_l_int(val, r):
        # Standard integer cyclic left shift by r: new b_j = old b_{(j-r)%W}
        r %= W
        if r == 0: return val
        return (((val << r) & mask) | (val >> (W - r))) & mask

    def run_fwd(A, B, rule, steps):
        for _ in range(steps):
            A, B = B, A ^ step_F(B, rule)
        return A, B

    def run_rev(A, B, rule, steps):
        for _ in range(steps):
            A, B = B ^ step_F(A, rule), A
        return A, B

    # Find (rule, rot, rot_fn) using calibration[0], verify on all calibrations!
    found = None
    c0 = cals[0]
    for rule in range(256):
        A, B = run_fwd(c0["initial"][0], c0["initial"][1], rule, c0["steps"])
        eA, eB = c0["exported"]
        for rname, rfn in [("int", rot_l_int)]:
            for rot in range(W):
                if rfn(A, rot) == eA and rfn(B, rot) == eB:
                    # Verify on all calibrations!
                    ok = True
                    for c in cals[1:]:
                        cA, cB = run_fwd(c["initial"][0], c["initial"][1], rule, c["steps"])
                        if rfn(cA, rot) != c["exported"][0] or rfn(cB, rot) != c["exported"][1]:
                            ok = False; break
                    if ok:
                        found = (rule, rot, rfn)
                        break
            if found: break
        if found: break
    assert found is not None, "Reversible Loom: rule/rot not found"
    rule, rot, rfn = found
    inv_rot = (W - rot) % W
    tA = rfn(obj["exported_terminal"][0], inv_rot)
    tB = rfn(obj["exported_terminal"][1], inv_rot)
    A0, B0 = run_rev(tA, tB, rule, obj["main_steps"])
    return f"{rule},{rot},{A0},{B0}"

@register("Frozen Recurrence")
def solve_frozen_recurrence(rec):
    import random
    obj = rec["observations"][0]["json"]
    p = obj["modulus"]
    K = obj["order"]
    traces = obj["traces"]
    rng = random.Random(2026)

    coeffs = None
    for _ in range(5000):
        sub = rng.sample(traces, K)
        # Equation at index K (uses exact seeds 0..K-1 newest-first)
        A = [[tr[K - 1 - j] for j in range(K)] for tr in sub]
        b = [tr[K] for tr in sub]
        c = _fp_solve(A, b, p)
        if c is None: continue
        # Verify on ALL traces: evolving from seed tr[:K] must disagree with tr[K:] at <= 1 position per trace!
        ok = True
        for tr in traces:
            seq = list(tr[:K])
            diffs = 0
            for t in range(K, len(tr)):
                nxt = sum(c[j] * seq[t - 1 - j] for j in range(K)) % p
                seq.append(nxt)
                if nxt != tr[t]:
                    diffs += 1
                    if diffs > 1:
                        ok = False; break
            if not ok: break
        if ok:
            coeffs = c
            break
    assert coeffs is not None, "Frozen Recurrence failed"
    seq = list(obj["terminal_seed"])
    fc = obj["forecast_count"]
    for _ in range(fc):
        nxt = sum(coeffs[j] * seq[-1 - j] for j in range(K)) % p
        seq.append(nxt)
    forecast = seq[K:]
    return f"{','.join(map(str, coeffs))}|{','.join(map(str, forecast))}"

@register("State Bus")
def solve_state_bus(rec):
    obj = rec["observations"][0]["json"]
    inv = {}
    for st, inp, out, nxt in obj["probes"]:
        inv[(st, out)] = (inp, nxt)
    cur = 0
    res = []
    for o in obj["target"]:
        inp, cur = inv[(cur, o)]
        res.append(str(inp))
    ans = "".join(res)
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

@register("Binary Lattice")
def solve_binary_lattice(rec):
    import random
    obj = rec["observations"][0]["json"]
    w = obj["width"]
    traces = obj["traces"]
    capture = obj["capture"]
    max_f = obj["max_faults_per_output_bit"]
    n_tr = len(traces)
    # Augmented input row: bits 0..w-1 are x, bit w is constant 1
    aug_x = [x | (1 << w) for x, _ in traces]
    rng = random.Random(314)

    A_rows = []
    c_vec = 0
    for b_idx in range(w):
        ys = [(y >> b_idx) & 1 for _, y in traces]
        sol_mask = None
        for _ in range(5000):
            idxs = rng.sample(range(n_tr), min(n_tr, w + 4))
            pivots = {}
            bad = False
            for idx in idxs:
                m = aug_x[idx]
                v = ys[idx]
                while m:
                    lsb = m & -m
                    col = lsb.bit_length() - 1
                    if col in pivots:
                        pm, pv = pivots[col]
                        m ^= pm; v ^= pv
                    else:
                        pivots[col] = (m, v)
                        break
                if m == 0 and v != 0:
                    bad = True; break
            if bad or len(pivots) < w + 1:
                continue
            sm = 0
            for col in range(w, -1, -1):
                pm, pv = pivots[col]
                val = pv ^ (((pm ^ (1 << col)) & sm).bit_count() & 1)
                if val: sm |= (1 << col)
            errs = sum(1 for idx in range(n_tr) if ((aug_x[idx] & sm).bit_count() & 1) != ys[idx])
            if errs <= max_f:
                sol_mask = sm
                break
        assert sol_mask is not None, f"Binary Lattice bit {b_idx} failed"
        A_rows.append(sol_mask & ((1 << w) - 1))
        if (sol_mask >> w) & 1:
            c_vec |= (1 << b_idx)

    # Invert A over GF(2)
    M = [(A_rows[i], 1 << i) for i in range(w)]
    for col in range(w):
        piv = None
        for r in range(col, w):
            if (M[r][0] >> col) & 1:
                piv = r; break
        assert piv is not None, "Binary Lattice A singular"
        M[col], M[piv] = M[piv], M[col]
        ra, ri = M[col]
        for r in range(w):
            if r != col and ((M[r][0] >> col) & 1):
                M[r] = (M[r][0] ^ ra, M[r][1] ^ ri)
    A_inv = [M[i][1] for i in range(w)]

    hex_w = (w + 3) // 4
    out = []
    for y in capture:
        yc = y ^ c_vec
        x = 0
        for i in range(w):
            if (A_inv[i] & yc).bit_count() & 1:
                x |= (1 << i)
        out.append(f"{x:0{hex_w}x}")
    return ",".join(out)

@register("Composite Register")
def solve_composite_register(rec):
    import random
    obj = rec["observations"][0]["json"]
    p = obj["p"]
    probes = obj["probes"]
    d = len(probes[0][0])
    n_p = len(probes)
    rng = random.Random(2718)

    A = []
    b = []
    for coord in range(d):
        best_sol = None
        best_hits = -1
        for _ in range(1000):
            sub = rng.sample(probes, d + 1)
            M = [list(x) + [1] for x, _ in sub]
            rhs = [y[coord] for _, y in sub]
            sol = _fp_solve(M, rhs, p)
            if sol is None: continue
            hits = sum(1 for x, y in probes if (sum(sol[j] * x[j] for j in range(d)) + sol[d]) % p == y[coord])
            if hits > best_hits:
                best_hits = hits
                best_sol = sol
                if hits >= n_p - 5:
                    if hits == n_p: break
        assert best_sol is not None and best_hits >= n_p - 6
        A.append(best_sol[:d])
        b.append(best_sol[d])

    raw = bytearray()
    for ty in obj["target"]:
        rhs = [(ty[i] - b[i]) % p for i in range(d)]
        tx = _fp_solve(A, rhs, p)
        assert tx is not None
        raw.extend(tx)
    ans = raw.rstrip(b"\x00").decode("ascii")
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

@register("Feedback Alphabet")
def solve_feedback_alphabet(rec):
    from collections import Counter
    obj = rec["observations"][0]["json"]
    p = 251
    probes = obj["probes"]
    # Infer multiplier a via pairwise differences at same position i >= 1 across probes
    a_votes = Counter()
    for i in range(1, min(15, min(len(pr[0]) for pr in probes))):
        for p1 in range(len(probes)):
            m1, c1 = probes[p1]
            for p2 in range(p1 + 1, len(probes)):
                m2, c2 = probes[p2]
                dc = (c1[i - 1] - c2[i - 1]) % p
                if dc == 0: continue
                lhs = ((c1[i] - m1[i]) - (c2[i] - m2[i])) % p
                a_votes[(lhs * pow(dc, -1, p)) % p] += 1
    a = a_votes.most_common(1)[0][0]

    for period in range(5, 11):
        k = []
        for r in range(period):
            kv = Counter()
            for m, c in probes:
                for i in range(1, len(m)):
                    if i % period == r:
                        kv[(c[i] - m[i] - a * c[i - 1]) % p] += 1
            k.append(kv.most_common(1)[0][0])
        iv_votes = Counter()
        for m, c in probes:
            # c[0] = m[0] + k[0] + a * iv
            a_iv = (c[0] - m[0] - k[0]) % p
            iv_votes[(a_iv * pow(a, -1, p)) % p] += 1
        iv = iv_votes.most_common(1)[0][0]
        # Decrypt target
        tc = obj["target"]
        out = bytearray()
        prev = iv
        for i, ci in enumerate(tc):
            mi = (ci - k[i % period] - a * prev) % p
            out.append(mi)
            prev = ci
        try:
            ans = out.decode("ascii")
        except Exception:
            continue
        if "answer_sha256" in obj and hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]:
            return ans
    raise RuntimeError("Feedback Alphabet failed")

@register("Ghost Instrument: Coupled Sensors")
def solve_ghost_instrument(rec):
    import random, math
    obs = {ob["name"]: ob["json"] for ob in rec["observations"]}
    cal = obs["calibration.json"]
    inst_a = obs["instrument-a.json"]
    inst_b = obs["instrument-b.json"]

    # 1. Infer B permutation: perm[b_idx] = canonical_idx
    fpairs = cal["feature_pairs"]
    n_feat = len(fpairs[0]["canonical"])
    need_fp = len(fpairs) - cal["feature_pair_faults"]
    perm = []
    for bi in range(n_feat):
        cands = [ci for ci in range(n_feat) if sum(1 for fp in fpairs if fp["sensor_b"][bi] == fp["canonical"][ci]) >= need_fp]
        assert len(cands) == 1, f"B slot {bi}: cands={cands}"
        perm.append(cands[0])
    assert sorted(perm) == list(range(n_feat))

    # 2. Infer (gain, bias)
    gcal = cal["gain_calibration"]
    need_g = len(gcal) - cal["gain_faults"]
    q = cal["quantum"]
    b_lo, b_hi = cal["bias_bounds"]
    gain = bias = None
    for g in cal["gain_options"]:
        for b in range(b_lo, b_hi + 1):
            hits = sum(1 for pt in gcal if ((g * pt["level"] + b) // q) * q == pt["reading"])
            if hits >= need_g:
                gain, bias = g, b
                break
        if gain is not None: break
    assert gain is not None, "Ghost Instrument: gain/bias failed"

    # Unpermute B features into canonical order
    inv_perm = [0] * n_feat
    for bi, ci in enumerate(perm):
        inv_perm[ci] = bi

    rows_a = inst_a["rows"]
    rows_b = inst_b["rows"]
    need_a = len(rows_a) - inst_a["bad_count"]
    need_b = len(rows_b) - inst_b["bad_count"]

    Xa = np.array([[1] + r["features"] for r in rows_a], dtype=float)
    ya = np.array([r["reading"] for r in rows_a], dtype=float)
    Xb = np.array([[1] + [r["features"][inv_perm[ci]] for ci in range(n_feat)] for r in rows_b], dtype=int)
    yb = np.array([r["reading"] for r in rows_b], dtype=int)

    def check_model(coeffs):
        c_arr = np.array(coeffs, dtype=int)
        pred_a = (Xa.astype(int) @ c_arr)
        hits_a = int(np.sum(pred_a == ya.astype(int)))
        pred_b_raw = Xb @ c_arr
        pred_b = ((gain * pred_b_raw + bias) // q) * q
        hits_b = int(np.sum(pred_b == yb))
        return hits_a, hits_b

    # Peel coherent models from A via RANSAC!
    rng = random.Random(555)
    remaining = list(range(len(rows_a)))
    genuine_coeffs = None
    for peel in range(5):
        if len(remaining) < n_feat + 1: break
        found_cluster = None
        for _ in range(15000):
            sub = rng.sample(remaining, n_feat + 1)
            M = Xa[sub]
            if abs(np.linalg.det(M)) < 1e-3: continue
            sol = np.linalg.solve(M, ya[sub])
            cand = [int(round(v)) for v in sol]
            if not all(-27 <= c <= 27 for c in cand): continue
            ha, hb = check_model(cand)
            if ha == need_a and hb == need_b:
                genuine_coeffs = cand
                break
            if ha >= n_feat + 5:
                found_cluster = cand
                break
        if genuine_coeffs is not None:
            break
        if found_cluster is not None:
            # Remove rows matching this decoy cluster and try remaining!
            c_arr = np.array(found_cluster, dtype=int)
            pred_a = Xa.astype(int) @ c_arr
            remaining = [i for i in remaining if pred_a[i] != int(ya[i])]
            # Also directly try solving from remaining if len(remaining) >= n_feat + 1!
            if len(remaining) == need_a:
                # Solve directly via least squares on remaining
                sol, _, _, _ = np.linalg.lstsq(Xa[remaining], ya[remaining], rcond=None)
                cand = [int(round(v)) for v in sol]
                ha, hb = check_model(cand)
                if ha == need_a and hb == need_b:
                    genuine_coeffs = cand
                    break

    assert genuine_coeffs is not None, "Ghost Instrument: genuine model not found"
    c_arr = np.array(genuine_coeffs, dtype=int)
    rej_a = [rows_a[i]["id"] for i in range(len(rows_a)) if int(Xa[i].astype(int) @ c_arr) != rows_a[i]["reading"]]
    pred_b = ((gain * (Xb @ c_arr) + bias) // q) * q
    rej_b = [rows_b[i]["id"] for i in range(len(rows_b)) if int(pred_b[i]) != rows_b[i]["reading"]]
    assert len(rej_a) == inst_a["bad_count"] and len(rej_b) == inst_b["bad_count"]
    rej_all = sorted(rej_a + rej_b)
    return f"{','.join(map(str, genuine_coeffs))}|{','.join(map(str, perm))}|{gain},{bias}|{','.join(rej_all)}"

@register("Transposed Bitplanes")
def solve_transposed_bitplanes(rec):
    import base64, re
    obs = {ob["name"]: ob for ob in rec["observations"]}
    card = obs["card.json"]["json"]
    samples = card["samples"]
    n_pl = card["planes"]
    size = card["size"]

    perm = []
    pol = []
    for j in range(n_pl):
        best = (-1, -1, -1)
        for p in range(n_pl):
            for fl in (0, 1):
                sc = sum(1 for a, b in samples if (((a >> p) & 1) ^ fl) == ((b >> j) & 1))
                if sc > best[0]:
                    best = (sc, p, fl)
        perm.append(best[1])
        pol.append(best[2])
    assert sorted(perm) == list(range(n_pl))

    planes = []
    for j in range(n_pl):
        raw = base64.b64decode(obs[f"planes/{j}.rle"]["base64"])
        bits = []
        for off in range(0, len(raw), 5):
            bv, cnt = struct.unpack("<BI", raw[off : off + 5])
            bits.extend([bv] * cnt)
        assert len(bits) >= size
        planes.append(bits[:size])

    out = bytearray(size)
    for i in range(size):
        val = 0
        for j in range(n_pl):
            if planes[j][i] ^ pol[j]:
                val |= (1 << perm[j])
        out[i] = val
    data = bytes(out)
    assert hashlib.sha256(data).hexdigest() == card["archive_sha256"]
    mt = re.search(r"(\d+)\s+ASCII bytes at zero-based offset\s+(\d+)", rec["specification"])
    length, offset = int(mt.group(1)), int(mt.group(2))
    return data[offset:offset+length].decode("ascii")

@register("Exponent Ledger")
def solve_exponent_ledger(rec):
    obj = rec["observations"][0]["json"]
    p = obj["p"]
    cals = obj["calibration"]
    n_ch = len(cals)
    # Build discrete log table per distinct base g in calibration (p=65537 -> O(p) is 1ms!)
    dlogs = {}
    for g, _ in cals:
        if g not in dlogs:
            tbl = {}
            cur = 1
            for e in range(p - 1):
                tbl[cur] = e
                cur = (cur * g) % p
            dlogs[g] = tbl
    inv_es = [pow(dlogs[g][y], -1, p - 1) for g, y in cals]
    out = bytes(pow(y, inv_es[j % n_ch], p) for j, y in enumerate(obj["target"]))
    ans = out.decode("ascii")
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

@register("Archive of Echoes: Broken Directory")
def solve_archive_of_echoes(rec):
    import base64
    from collections import defaultdict
    card = None
    valid_blocks = {} # (ordinal, parent_tag, crc) -> plain_bytes
    for ob in rec["observations"]:
        if ob["name"] == "directory-card.json":
            card = ob["json"]
            continue
        raw = base64.b64decode(ob["base64"])
        if len(raw) < 8: continue
        body = raw[8:]
        for rev in ("A", "B"):
            if rev == "A":
                ptag, ordv, plen, crc = struct.unpack("<BBHI", raw[:8])
            else:
                crc, ordv, ptag, plen = struct.unpack(">IBBH", raw[:8])
            if plen != len(body) or plen % 2 != 0 or ordv >= 8:
                continue
            mask = (ptag ^ (ordv * 29)) & 0xFF
            unw = bytes(b ^ mask for b in body)
            deltas = bytearray()
            ok = True
            for i in range(0, plen, 2):
                if rev == "A":
                    cnt, val = unw[i], unw[i + 1]
                else:
                    val, cnt = unw[i], unw[i + 1]
                if cnt == 0:
                    ok = False; break
                deltas.extend([val] * cnt)
            if not ok: continue
            plain = bytearray(len(deltas))
            prev = 0
            for i, d in enumerate(deltas):
                p = d ^ prev
                plain[i] = p
                prev = p
            if (zlib.crc32(plain) & 0xffffffff) == crc:
                valid_blocks[(ordv, ptag, crc)] = bytes(plain)

    n_blocks = card["blocks"]
    term_crc = card["terminal_crc32"]
    exp_sha = card["archive_sha256"]

    by_key = defaultdict(list) # (ord, ptag) -> list of (crc, plain)
    for (ordv, ptag, crc), pl in valid_blocks.items():
        by_key[(ordv, ptag)].append((crc, pl))

    # Backward reachability DP: reach[step] = set of ptags that can reach term_crc at step n_blocks-1
    reach = [set() for _ in range(n_blocks + 1)]
    # At step n_blocks-1, we need crc == term_crc
    reach_crc = [set() for _ in range(n_blocks)]
    for (ordv, ptag), lst in by_key.items():
        if ordv == (n_blocks - 1) % 8:
            for crc, _ in lst:
                if crc == term_crc:
                    reach[n_blocks - 1].add(ptag)
    for step in range(n_blocks - 2, -1, -1):
        for (ordv, ptag), lst in by_key.items():
            if ordv == step % 8:
                for crc, _ in lst:
                    if (crc & 0xFF) in reach[step + 1]:
                        reach[step].add(ptag)

    def dfs(step, ptag, acc):
        if step == n_blocks - 1:
            for crc, pl in by_key.get((step % 8, ptag), ()):
                if crc == term_crc:
                    full = b"".join(acc) + pl
                    if hashlib.sha256(full).hexdigest() == exp_sha:
                        return full
            return None
        for crc, pl in by_key.get((step % 8, ptag), ()):
            nxt_ptag = crc & 0xFF
            if nxt_ptag in reach[step + 1]:
                acc.append(pl)
                res = dfs(step + 1, nxt_ptag, acc)
                if res is not None:
                    return res
                acc.pop()
        return None

    ans = dfs(0, 0, [])
    assert ans is not None, "Archive of Echoes: chain not found"
    return ans.decode("ascii")

@register("Phantom Choir: Detuned Pilot")
def solve_phantom_choir(rec):
    import base64, io, wave
    obs = {ob["name"]: ob for ob in rec["observations"]}
    card = obs["receiver-card.json"]["json"]
    alpha = card["alphabet"]
    low_nom = np.array(card["low_nominal_hz"], dtype=float)
    high_nom = np.array(card["high_nominal_hz"], dtype=float)
    nom_durs = card["nominal_pilot_samples"]
    sync = card["sync"]
    s_lo, s_hi = card["start_interval"]
    pay_syms = card["payload_symbols"]

    def read_diff(b64):
        with wave.open(io.BytesIO(base64.b64decode(b64)), "rb") as w:
            sr = w.getframerate()
            raw = w.readframes(w.getnframes())
        arr = np.frombuffer(raw, dtype="<i2").reshape(-1, 2).astype(np.float64)
        return sr, arr[:, 0] - arr[:, 1]

    sr, p_side = read_diff(obs["pilot.wav"]["base64"])
    _, r_side = read_diff(obs["receiver.wav"]["base64"])

    # Measure the two nonzero bursts in pilot.wav!
    nz = np.abs(p_side) > 100
    # Find contiguous nonzero runs (allowing tiny zero-crossings <= 10 samples)
    idx = np.where(nz)[0]
    bursts = []
    if len(idx):
        bs = idx[0]; prev = idx[0]
        for x in idx[1:]:
            if x > prev + 25:
                bursts.append((bs, prev + 1))
                bs = x
            prev = x
        bursts.append((bs, prev + 1))
    assert len(bursts) == 2, f"Expected 2 pilot bursts, got {bursts}"
    d0 = bursts[0][1] - bursts[0][0]
    d1 = bursts[1][1] - bursts[1][0]
    # Exact stretch factor
    scale = (d0 / nom_durs[0] + d1 / nom_durs[1]) / 2.0
    # Measure exact frequency scale from pilot bursts too (just in case!)
    low_hz = low_nom / scale
    high_hz = high_nom / scale

    def decode_sym(seg):
        n = len(seg)
        t = np.arange(n) / sr
        sw = seg * np.hanning(n)
        lo_e = [np.abs(np.sum(sw * np.exp(-2j * np.pi * f * t))) for f in low_hz]
        hi_e = [np.abs(np.sum(sw * np.exp(-2j * np.pi * f * t))) for f in high_hz]
        return alpha[int(np.argmax(lo_e)) * len(high_hz) + int(np.argmax(hi_e))]

    total_syms = len(sync) + pay_syms + 7
    a_map = {ch: i for i, ch in enumerate(alpha)}

    for first_idx in (0, 1):
        # Exact float symbol boundaries using nom_durs * scale (rounded)
        durs_f = [nom_durs[first_idx if k % 2 == 0 else 1 - first_idx] * scale for k in range(total_syms)]
        # Step through start_interval
        for st in range(s_lo, s_hi + 1, 20):
            # Quick check sync
            cur = float(st)
            s_got = []
            for k in range(len(sync)):
                d = durs_f[k]
                a = int(round(cur)) + int(d * 0.15)
                b = int(round(cur + d)) - int(d * 0.15)
                s_got.append(decode_sym(r_side[a:b]))
                cur += d
            if "".join(s_got) != sync:
                continue
            # Decode full sequence!
            for fine_st in range(max(s_lo, st - 25), min(s_hi, st + 25) + 1, 5):
                cur = float(fine_st)
                syms = []
                ok = True
                for k in range(total_syms):
                    d = durs_f[k]
                    a = int(round(cur)) + int(d * 0.15)
                    b = int(round(cur + d)) - int(d * 0.15)
                    if b > len(r_side): ok = False; break
                    syms.append(decode_sym(r_side[a:b]))
                    cur += d
                if not ok or "".join(syms[:len(sync)]) != sync:
                    continue
                msg = "".join(syms[len(sync) : len(sync) + pay_syms])
                crc_digits = syms[len(sync) + pay_syms :]
                crc_val = 0
                for ch in crc_digits:
                    crc_val = crc_val * 32 + a_map[ch]
                if (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == crc_val:
                    return msg
    raise RuntimeError("Phantom Choir: no valid message decoded")

@register("Congruence Matrix")
def solve_congruence_matrix(rec):
    import random
    obj = rec["observations"][0]["json"]
    tables = obj["tables"]
    k = len(tables[0]["rows"][0]) - 1
    rng = random.Random(101)
    mod_sols = [] # (p, sol_vec)
    for tbl in tables:
        p = tbl["p"]
        rows = tbl["rows"]
        need = len(rows) - 3
        found = None
        for _ in range(5000):
            sub = rng.sample(rows, k)
            A = [r[:k] for r in sub]
            b = [r[k] for r in sub]
            sol = _fp_solve(A, b, p)
            if sol is None: continue
            hits = sum(1 for r in rows if sum(r[i] * sol[i] for i in range(k)) % p == r[k] % p)
            if hits >= need:
                found = sol
                break
        assert found is not None, f"Congruence Matrix failed at p={p}"
        mod_sols.append((p, found))

    # CRT across all tables for each of the k integers
    vals = []
    for idx in range(k):
        x = 0
        M = 1
        for p, sol in mod_sols:
            r = sol[idx]
            t = ((r - x) * pow(M, -1, p)) % p
            x += M * t
            M *= p
        vals.append(x)
    ans = ",".join(str(v) for v in vals)
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

def _is_prime(n):
    if n < 2: return False
    if n % 2 == 0: return n == 2
    d = 3
    while d * d <= n:
        if n % d == 0: return False
        d += 2
    return True

def _tonelli_shanks(n, p):
    n %= p
    if n == 0: return 0
    if pow(n, (p - 1) // 2, p) != 1: return None
    if p % 4 == 3:
        return pow(n, (p + 1) // 4, p)
    q = p - 1; s = 0
    while q % 2 == 0: q //= 2; s += 1
    z = 2
    while pow(z, (p - 1) // 2, p) != p - 1: z += 1
    m = s
    c = pow(z, q, p)
    t = pow(n, q, p)
    r = pow(n, (q + 1) // 2, p)
    while t != 1:
        i = 1
        tt = (t * t) % p
        while tt != 1:
            tt = (tt * tt) % p
            i += 1
        b = pow(c, 1 << (m - i - 1), p)
        m = i
        c = (b * b) % p
        t = (t * c) % p
        r = (r * b) % p
    return r

@register("Field of Mirrors")
def solve_field_of_mirrors(rec):
    import random
    obs = {ob["name"]: ob["json"] for ob in rec["observations"]}
    bench = obs["bench.json"]
    mirrors = obs["mirrors.json"]

    # 1. Recover prime p
    lo, hi = bench["prime_interval"]
    rtests = bench["register_tests"]
    need_r = len(rtests) - bench["register_faults"]
    p = None
    for cand in range(lo, hi + 1):
        if not _is_prime(cand): continue
        hits = sum(1 for a, b, c, res in rtests if (a * b + c) % cand == res)
        if hits >= need_r:
            p = cand
            break
    assert p is not None, "Field of Mirrors: prime not found"

    # 2. Recover tag affine calibration: tag = (gain * x + bias) mod p
    tcal = bench["tag_calibration"]
    need_t = len(tcal) - bench["tag_faults"]
    gain = bias = None
    for i in range(len(tcal)):
        x0, t0 = tcal[i]
        for j in range(i + 1, len(tcal)):
            x1, t1 = tcal[j]
            dx = (x1 - x0) % p
            if dx == 0: continue
            g = ((t1 - t0) * pow(dx, -1, p)) % p
            if g == 0: continue
            b = (t0 - g * x0) % p
            hits = sum(1 for x, t in tcal if (g * x + b) % p == t)
            if hits >= need_t:
                gain, bias = g, b
                break
        if gain is not None: break
    assert gain is not None, "Field of Mirrors: tag calibration failed"
    inv_g = pow(gain, -1, p)

    # Unlabel mirror rows -> (x, u, v)
    deg = mirrors["degree"]
    corrupt_cnt = mirrors["corrupted_pairs"]
    mrows = []
    for r in mirrors["rows"]:
        x = ((r["tag"] - bias) * inv_g) % p
        u, v = r["pair"]
        mrows.append((x, u % p, v % p))
    need_m = len(mrows) - corrupt_cnt

    # 3. RANSAC on sum polynomial S(x) = P(x) + Q(x) of degree <= deg
    rng = random.Random(777)
    S = None
    clean = None
    bad_xs = None
    for _ in range(5000):
        sub = rng.sample(mrows, deg + 1)
        S_cand = _lagrange_coeffs([r[0] for r in sub], [(r[1] + r[2]) % p for r in sub], p)
        good = [r for r in mrows if _poly_eval(S_cand, r[0], p) == (r[1] + r[2]) % p]
        if len(good) == need_m:
            S = S_cand
            clean = good
            bad_xs = sorted(r[0] for r in mrows if _poly_eval(S_cand, r[0], p) != (r[1] + r[2]) % p)
            break
    assert S is not None, "Field of Mirrors: sum polynomial RANSAC failed"

    # 4. Interpolate product polynomial M(x) = P(x) * Q(x) of degree 2*deg using 2*deg+1 clean rows
    M = _lagrange_coeffs([r[0] for r in clean[:2*deg + 1]], [(r[1] * r[2]) % p for r in clean[:2*deg + 1]], p)
    # Verify M on all clean rows
    for x, u, v in clean:
        assert _poly_eval(M, x, p) == (u * v) % p

    # 5. Compute H(x) = S(x)^2 - 4*M(x) = (P(x) - Q(x))^2 (degree 2*deg)
    H = [0] * (2 * deg + 1)
    for i in range(deg + 1):
        for j in range(deg + 1):
            H[i + j] = (H[i + j] + S[i] * S[j]) % p
    for i in range(2 * deg + 1):
        H[i] = (H[i] - 4 * M[i]) % p

    # Polynomial square root D(x) of H(x) (degree deg, since P and Q have distinct leading coeffs -> H[2*deg] != 0)
    d_lead = _tonelli_shanks(H[2 * deg], p)
    assert d_lead is not None and d_lead != 0
    D = [0] * (deg + 1)
    D[deg] = d_lead
    inv2d = pow((2 * d_lead) % p, -1, p)
    for k in range(deg - 1, -1, -1):
        # coeff of x^{deg + k} in D^2 is 2*D[deg]*D[k] + sum_{j=k+1..deg-1} D[j]*D[deg+k-j]
        s_mid = 0
        for j in range(k + 1, deg):
            s_mid = (s_mid + D[j] * D[deg + k - j]) % p
        D[k] = ((H[deg + k] - s_mid) * inv2d) % p

    # Verify D^2 == H
    for i in range(2 * deg + 1):
        val = sum(D[j] * D[i - j] for j in range(max(0, i - deg), min(deg, i) + 1)) % p
        assert val == H[i], f"Poly sqrt mismatch at {i}"

    inv2 = pow(2, -1, p)
    P = [((S[i] + D[i]) * inv2) % p for i in range(deg + 1)]
    Q = [((S[i] - D[i]) * inv2) % p for i in range(deg + 1)]
    # Verify on all clean rows!
    for x, u, v in clean:
        pv, qv = _poly_eval(P, x, p), _poly_eval(Q, x, p)
        assert {pv, qv} == {u, v}
    p_lo, p_hi = (P, Q) if P < Q else (Q, P)
    return f"{p},{gain},{bias}|{','.join(map(str, p_lo))}|{','.join(map(str, p_hi))}|{','.join(map(str, bad_xs))}"

@register("Split Codeword")
def solve_split_codeword(rec):
    import random, re
    obj = rec["observations"][0]["json"]
    p = obj["p"]
    obs = obj["observations"]
    # Parse degree if different (default 9)
    deg = 9
    for word, val in [("six",6),("seven",7),("eight",8),("nine",9),("ten",10),("eleven",11),("twelve",12)]:
        if f"degree-{word}" in rec["specification"]:
            deg = val
            break
    rng = random.Random(28)
    for _ in range(5000):
        sub = rng.sample(obs, deg)
        # f(x) = x^deg + g(x) where deg(g) < deg -> g(x) = y - x^deg
        xs = [x for x, _ in sub]
        ys = [(y - pow(x, deg, p)) % p for x, y in sub]
        g = _lagrange_coeffs(xs, ys, p)
        f = g + [1]
        hits = sum(1 for x, y in obs if _poly_eval(f, x, p) == y % p)
        if hits >= len(obs) - 6:
            roots = [x for x in range(p) if _poly_eval(f, x, p) == 0]
            if len(roots) == deg:
                ans = ",".join(str(r) for r in roots)
                if "answer_sha256" not in obj or hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]:
                    return ans
    raise RuntimeError("Split Codeword failed")

def _parse_ppm(raw):
    idx = 0
    tokens = []
    while len(tokens) < 4:
        while raw[idx] in b" \t\r\n": idx += 1
        if raw[idx] == ord("#"):
            while raw[idx] != ord("\n"): idx += 1
            continue
        st = idx
        while raw[idx] not in b" \t\r\n": idx += 1
        tokens.append(raw[st:idx].decode("ascii"))
    idx += 1
    assert tokens[0] == "P6"
    W, H = int(tokens[1]), int(tokens[2])
    return np.frombuffer(raw[idx:], dtype=np.uint8).reshape(H, W, 3)

@register("Mosaic of Salt: Damaged Tesserae")
def solve_mosaic_of_salt(rec):
    import base64, os
    card = None
    tile_imgs = {}
    for ob in rec["observations"]:
        if ob["name"] == "mural-card.json":
            card = ob["json"]
        else:
            tid = os.path.splitext(os.path.basename(ob["name"]))[0]
            tile_imgs[tid] = _parse_ppm(base64.b64decode(ob["base64"]))

    S = card["size"]
    anchor_id = card["anchor"]
    thresh = card["threshold"]
    tids = sorted(tile_imgs.keys())
    N_t = len(tids)
    assert N_t == S * S
    tid_to_i = {t: i for i, t in enumerate(tids)}
    anchor_i = tid_to_i[anchor_id]

    # For each tile i and CW rotation k in 0..3:
    # edges[i][k] = [N, E, S, W] each shape (22, 3) int16 clockwise around tile
    # dark[i][k] = [bool N, E, S, W]
    edges = [[None] * 4 for _ in range(N_t)]
    dark = [[None] * 4 for _ in range(N_t)]
    for i, tid in enumerate(tids):
        im0 = tile_imgs[tid]
        for k in range(4):
            im = np.rot90(im0, -k) # clockwise k quarter turns!
            eN = im[0, 1:-1].astype(np.int16)
            eE = im[1:-1, -1].astype(np.int16)
            eS = im[-1, -2:0:-1].astype(np.int16)
            eW = im[-2:0:-1, 0].astype(np.int16)
            es = [eN, eE, eS, eW]
            edges[i][k] = es
            dark[i][k] = [bool(np.all(e <= 6)) for e in es]

    # Classify valid states (i, k) per board cell (r, c) based on dark exterior edges!
    # Also precompute compatibility lists: compat_WE[(i,k)] = list of (j,l) where E of (i,k) matches W of (j,l)
    # and compat_NS[(i,k)] = list of (j,l) where S of (i,k) matches N of (j,l)
    # Vectorize edge matching using numpy!
    all_states = [(i, k) for i in range(N_t) for k in range(4)]
    # Precompute E, W_rev, S, N_rev arrays of shape (4*N_t, 66)
    E_arr = np.array([edges[i][k][1].reshape(-1) for i, k in all_states], dtype=np.int16)
    Wr_arr = np.array([edges[i][k][3][::-1].reshape(-1) for i, k in all_states], dtype=np.int16)
    S_arr = np.array([edges[i][k][2].reshape(-1) for i, k in all_states], dtype=np.int16)
    Nr_arr = np.array([edges[i][k][0][::-1].reshape(-1) for i, k in all_states], dtype=np.int16)

    compat_WE = [set() for _ in range(len(all_states))]
    compat_NS = [set() for _ in range(len(all_states))]
    for s1, (i1, k1) in enumerate(all_states):
        if not dark[i1][k1][1]: # E not dark
            dWE = np.sum(np.abs(E_arr[s1][None, :] - Wr_arr), axis=1)
            for s2 in np.where(dWE <= thresh)[0]:
                i2, k2 = all_states[s2]
                if i2 != i1 and not dark[i2][k2][3]:
                    compat_WE[s1].add(int(s2))
        if not dark[i1][k1][2]: # S not dark
            dNS = np.sum(np.abs(S_arr[s1][None, :] - Nr_arr), axis=1)
            for s2 in np.where(dNS <= thresh)[0]:
                i2, k2 = all_states[s2]
                if i2 != i1 and not dark[i2][k2][0]:
                    compat_NS[s1].add(int(s2))

    # Build cell domains based on dark border rules + anchor at (0, 0)
    cell_dom = [[set() for _ in range(S)] for _ in range(S)]
    for r in range(S):
        for c in range(S):
            needN = (r == 0)
            needE = (c == S - 1)
            needS = (r == S - 1)
            needW = (c == 0)
            for s_idx, (i, k) in enumerate(all_states):
                if r == 0 and c == 0 and i != anchor_i:
                    continue
                if (r != 0 or c != 0) and i == anchor_i:
                    continue
                dk = dark[i][k]
                if dk[0] == needN and dk[1] == needE and dk[2] == needS and dk[3] == needW:
                    cell_dom[r][c].add(s_idx)

    # AC-3 arc consistency on cell_dom before search!
    changed = True
    while changed:
        changed = False
        for r in range(S):
            for c in range(S):
                dom = cell_dom[r][c]
                keep = set()
                for s in dom:
                    if c < S - 1 and not (compat_WE[s] & cell_dom[r][c + 1]): continue
                    if r < S - 1 and not (compat_NS[s] & cell_dom[r + 1][c]): continue
                    if c > 0 and not any(s in compat_WE[sl] for sl in cell_dom[r][c - 1]): continue
                    if r > 0 and not any(s in compat_NS[su] for su in cell_dom[r - 1][c]): continue
                    keep.add(s)
                if len(keep) < len(dom):
                    cell_dom[r][c] = keep
                    changed = True

    grid = [[-1] * S for _ in range(S)]
    used_t = [False] * N_t

    def dfs(placed):
        if placed == N_t:
            return True
        best_rc = None
        best_cands = None
        for r in range(S):
            for c in range(S):
                if grid[r][c] != -1: continue
                cs = cell_dom[r][c]
                if r > 0 and grid[r - 1][c] != -1:
                    cs = cs & compat_NS[grid[r - 1][c]]
                if c > 0 and grid[r][c - 1] != -1:
                    cs = cs & compat_WE[grid[r][c - 1]]
                dn = grid[r + 1][c] if r < S - 1 else -1
                rt = grid[r][c + 1] if c < S - 1 else -1
                cands = [s for s in cs if not used_t[all_states[s][0]] and (dn == -1 or dn in compat_NS[s]) and (rt == -1 or rt in compat_WE[s])]
                if not cands:
                    return False
                if best_cands is None or len(cands) < len(best_cands):
                    best_cands = cands
                    best_rc = (r, c)
                    if len(best_cands) == 1: break
            if best_cands is not None and len(best_cands) == 1: break
        r, c = best_rc
        for s in best_cands:
            ti = all_states[s][0]
            grid[r][c] = s
            used_t[ti] = True
            if dfs(placed + 1):
                return True
            used_t[ti] = False
            grid[r][c] = -1
        return False

    assert dfs(0), "Mosaic of Salt: no placement found"
    out = []
    for r in range(S):
        for c in range(S):
            ti, k = all_states[grid[r][c]]
            out.append(f"{tids[ti]}:{k}")
    return ",".join(out)

@register("Feedback Cell")
def solve_feedback_cell(rec):
    obj = rec["observations"][0]["json"]
    p = obj["p"]
    probes = obj["probes"]
    a = b = None
    for i in range(len(probes)):
        for j in range(i + 1, len(probes)):
            sol = _fp_solve([[probes[i][0], probes[i][1]], [probes[j][0], probes[j][1]]],
                            [probes[i][2], probes[j][2]], p)
            if sol is not None:
                a, b = sol
                break
        if a is not None: break
    assert a is not None
    for s, u, sn in probes:
        assert (a * s + b * u) % p == sn
    inv_a = pow(a, -1, p)
    s = obj["terminal"]
    for u in reversed(obj["inputs"]):
        s = ((s - b * u) * inv_a) % p
    ans = str(s)
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

@register("Numbered Shares")
def solve_numbered_shares(rec):
    import random
    obj = rec["observations"][0]["json"]
    p = obj["p"]
    lookup = {((x*x + 17*x + 9) % p, (x*x*x + 3*x) % p): x for x in range(1, 101)}
    pts = [(lookup[(a % p, b % p)], y % p) for a, b, y in obj["shares"]]
    deg = 11
    rng = random.Random(29)
    for _ in range(5000):
        sub = rng.sample(pts, deg + 1)
        coeffs = _lagrange_coeffs([x for x, _ in sub], [y for _, y in sub], p)
        hits = sum(1 for x, y in pts if _poly_eval(coeffs, x, p) == y)
        if hits >= len(pts) - 10:
            ans = ",".join(map(str, coeffs))
            if "answer_sha256" not in obj or hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]:
                return ans
    raise RuntimeError("Numbered Shares failed")

@register("Black Pendulum: Phantom Clock")
def solve_black_pendulum(rec):
    from collections import Counter
    obj = rec["observations"][0]["json"]
    imp = obj["impulses"]
    T = len(imp)
    x_fin = obj["final_position"]
    fv_lo, fv_hi = obj["final_velocity_bounds"]
    ix_lo, ix_hi = obj["initial_x_bounds"]
    iv_lo, iv_hi = obj["initial_v_bounds"]
    d_lo, d_hi = obj["divisors"]
    k_lo, k_hi = obj["clock_shifts"]
    gains = obj["gain_options"]
    b_lo, b_hi = obj["bias_bounds"]
    corrupt_cnt = obj["corrupt_count"]
    readings = obj["readings"]
    need = len(readings) - corrupt_cnt

    fvs = np.arange(fv_lo, fv_hi + 1, dtype=np.int64)
    n_fv = len(fvs)

    # Note: clarify tick indexing: on tick t (0..T-1), update v and x -> record x_after[t]
    # Check both 0-based (tick t -> x_after[t]) and 1-based (tick t -> x_after[t-1]) just in case!
    # Wait: "on tick t, update ... secondary sensor samples positions after updates ... record labeled t measures physical tick t+k"
    # Let us check min and max tick in readings to see if 0-based!
    min_tick = min(r["tick"] for r in readings)
    max_tick = max(r["tick"] for r in readings)

    for d in range(d_lo, d_hi + 1):
        # Vectorized backward simulation across all final_v in [fv_lo, fv_hi]!
        x = np.full(n_fv, x_fin, dtype=np.int64)
        v = fvs.copy()
        for t in range(T - 1, -1, -1):
            x = x - v
            # Python floor division // matches np.floor_divide for ints!
            v = v - imp[t] + np.floor_divide(x, d)
        mask = (x >= ix_lo) & (x <= ix_hi) & (v >= iv_lo) & (v <= iv_hi)
        idxs = np.where(mask)[0]
        for idx in idxs:
            ix = int(x[idx])
            iv = int(v[idx])
            fv = int(fvs[idx])
            # Forward simulate once to get exact x_after[0..T-1]
            cx, cv = ix, iv
            x_after = []
            for t in range(T):
                cv = cv + imp[t] - (cx // d)
                cx = cx + cv
                x_after.append(cx)
            assert cx == x_fin and cv == fv
            for k in range(k_lo, k_hi + 1):
                if min_tick + k < 0 or max_tick + k >= T:
                    continue
                for g in gains:
                    b_cnt = Counter(r["sensor"] - g * x_after[r["tick"] + k] for r in readings)
                    bias, hits = b_cnt.most_common(1)[0]
                    if hits == need and b_lo <= bias <= b_hi:
                        bad_ticks = sorted(r["tick"] for r in readings if g * x_after[r["tick"] + k] + bias != r["sensor"])
                        if len(bad_ticks) == corrupt_cnt:
                            return f"{ix},{iv},{d},{fv},{k},{g},{bias}|{','.join(map(str, bad_ticks))}"
    raise RuntimeError("Black Pendulum: no valid solution found")

@register("Postfix Scriptorium")
def solve_postfix_scriptorium(rec):
    import itertools
    obj = rec["observations"][0]["json"]
    tags = obj["operators"]
    faults = obj["faults"]
    cal = obj["calibration"]
    need = len(cal) - faults
    op_names = ["ADD", "SUB", "MUL", "XOR", "ROL", "MIX"]

    def apply_op(name, a, b):
        if name == "ADD": return (a + b) & 0xFF
        if name == "SUB": return (a - b) & 0xFF
        if name == "MUL": return (a * b) & 0xFF
        if name == "XOR": return a ^ b
        if name == "ROL":
            s = b & 7
            return ((a << s) | (a >> (8 - s))) & 0xFF
        if name == "MIX": return (3 * a + 5 * b) & 0xFF
        raise ValueError(name)

    def eval_expr(expr, mp):
        st = []
        for tok in expr:
            if isinstance(tok, int):
                st.append(tok)
            else:
                b = st.pop()
                a = st.pop()
                st.append(apply_op(mp[tok], a, b))
        return st[0]

    best_mp = None
    for perm in itertools.permutations(op_names):
        mp = dict(zip(tags, perm))
        # Quick early exit if > faults misses
        misses = 0
        for item in cal:
            if eval_expr(item["expression"], mp) != item["result"]:
                misses += 1
                if misses > faults:
                    break
        if misses == faults:
            best_mp = mp
            break
    assert best_mp is not None, "Postfix Scriptorium failed"
    raw = bytes(eval_expr(e, best_mp) for e in obj["program"])
    assert (zlib.crc32(raw) & 0xffffffff) == obj["crc32"]
    msg = raw.decode("ascii")
    pairs = ",".join(f"{t}:{best_mp[t]}" for t in sorted(tags))
    return f"{msg}|{pairs}"

@register("Prism Matrix")
def solve_prism_matrix(rec):
    import random
    obs = {ob["name"]: ob["json"] for ob in rec["observations"]}
    cal = obs["calibration.json"]
    cap = obs["capture.json"]
    p = cal["modulus"]
    clabs = cal["channel_labels"]
    d = len(clabs[0]["canonical"])
    need_l = len(clabs) - cal["label_faults"]

    # perm[exported_j] = canonical_i
    perm = []
    for j in range(d):
        cands = [i for i in range(d) if sum(1 for cl in clabs if cl["exported"][j] == cl["canonical"][i]) >= need_l]
        assert len(cands) == 1
        perm.append(cands[0])
    assert sorted(perm) == list(range(d))
    inv_perm = [0] * d
    for j, i in enumerate(perm):
        inv_perm[i] = j

    samples = []
    for s in cal["samples"]:
        y_can = [s["exported"][inv_perm[i]] for i in range(d)]
        samples.append((s["id"], s["stimulus"], y_can))
    need_s = len(samples) - cal["sample_faults"]

    rng = random.Random(31)
    A = b = bad_ids = None
    for _ in range(5000):
        sub = rng.sample(samples, d + 1)
        M = [list(x) + [1] for _, x, _ in sub]
        # Solve each output coordinate
        cand_A = []
        cand_b = []
        ok = True
        for i in range(d):
            sol = _fp_solve(M, [y[i] for _, _, y in sub], p)
            if sol is None:
                ok = False; break
            cand_A.append(sol[:d])
            cand_b.append(sol[d])
        if not ok: continue
        bad = []
        for sid, x, y in samples:
            pred = [(sum(cand_A[i][j] * x[j] for j in range(d)) + cand_b[i]) % p for i in range(d)]
            if pred != y:
                bad.append(sid)
        if len(bad) == cal["sample_faults"]:
            A, b, bad_ids = cand_A, cand_b, sorted(bad)
            break
    assert A is not None, "Prism Matrix: affine map RANSAC failed"

    alpha = cap["alphabet"]
    prev_y = list(cap["initial_feedback"])
    chars = []
    for blk in cap["blocks"]:
        y_can = [blk[inv_perm[i]] for i in range(d)]
        rhs = [(y_can[i] - b[i]) % p for i in range(d)]
        u = _fp_solve(A, rhs, p)
        assert u is not None
        pt = [(u[i] - prev_y[i]) % p for i in range(d)]
        chars.extend(alpha[v] for v in pt)
        prev_y = y_can
    msg = "".join(chars)
    assert (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == cap["crc32"]
    return f"{msg}|{','.join(bad_ids)}"

@register("Erased Stripes")
def solve_erased_stripes(rec):
    import base64, re
    from collections import defaultdict
    card = None
    shards = defaultdict(dict)
    for ob in rec["observations"]:
        if ob["name"] == "card.json":
            card = ob["json"]
    bbytes = card["block_bytes"]
    dlanes = card["data_lanes"]
    for ob in rec["observations"]:
        if ob["name"] == "card.json": continue
        raw = base64.b64decode(ob["base64"])
        stripe, lane = struct.unpack(">HB", raw[:3])
        blk = raw[3 : 3 + bbytes]
        crc = struct.unpack(">I", raw[3 + bbytes : 7 + bbytes])[0]
        if (zlib.crc32(raw[:3 + bbytes]) & 0xffffffff) == crc:
            shards[stripe][lane] = blk

    out = bytearray()
    for s in range(card["stripes"]):
        st = shards[s]
        missing = [l for l in range(dlanes + 1) if l not in st]
        if len(missing) == 1 and missing[0] < dlanes:
            rec_blk = bytearray(bbytes)
            for l, blk in st.items():
                for i in range(bbytes):
                    rec_blk[i] ^= blk[i]
            st[missing[0]] = bytes(rec_blk)
        for l in range(dlanes):
            out.extend(st[l])
    data = bytes(out[:card["size"]])
    assert hashlib.sha256(data).hexdigest() == card["archive_sha256"]
    mt = re.search(r"(\d+)\s+ASCII bytes at zero-based offset\s+(\d+)", rec["specification"])
    length, offset = int(mt.group(1)), int(mt.group(2))
    return data[offset:offset+length].decode("ascii")

@register("Scarred Inscription")
def solve_scarred_inscription(rec):
    from collections import Counter
    obj = rec["observations"][0]["json"]
    L = obj["original_length"]
    alpha = obj["alphabet"]

    def align_copy(s, c):
        # Find best aligned length-L view of copy c against target s (1 ins or 1 del)
        best_cost = 999
        best_aligned = None
        if len(c) == L + 1:
            for p in range(L + 1):
                cand = c[:p] + c[p+1:]
                d = sum(1 for a, b in zip(s, cand) if a != b)
                if d < best_cost:
                    best_cost = d
                    best_aligned = cand
        elif len(c) == L - 1:
            for p in range(L):
                cand = c[:p] + "?" + c[p:]
                d = sum(1 for a, b in zip(s, cand) if b != "?" and a != b)
                if d < best_cost:
                    best_cost = d
                    best_aligned = cand
        else:
            return c, sum(1 for a, b in zip(s, c) if a != b)
        return best_aligned, best_cost

    def verify_orig(s, copies, exp_crc):
        if (zlib.crc32(s.encode("ascii")) & 0xffffffff) != exp_crc:
            return False
        for c in copies:
            _, cost = align_copy(s, c)
            if cost > 1: # 1 ins/del + at most 1 sub
                return False
        return True

    recs_sorted = sorted(obj["records"], key=lambda r: r["index"])
    out = []
    for item in recs_sorted:
        copies = item["copies"]
        exp_crc = item["crc32"]
        # Initial guess: left half from start, right half from end
        s_chars = []
        for i in range(L):
            if i < L // 2:
                s_chars.append(Counter(c[i] for c in copies if i < len(c)).most_common(1)[0][0])
            else:
                off = i - L
                s_chars.append(Counter(c[off] for c in copies if abs(off) <= len(c)).most_common(1)[0][0])
        s = "".join(s_chars)
        # 5 EM-like refinement rounds
        for _ in range(5):
            if verify_orig(s, copies, exp_crc):
                break
            aligned = [align_copy(s, c)[0] for c in copies]
            s = "".join(Counter(a[i] for a in aligned if a[i] != "?").most_common(1)[0][0] for i in range(L))
        if not verify_orig(s, copies, exp_crc):
            # Exact guaranteed recovery from any copy!
            found = None
            c_ref = next((c for c in copies if len(c) == L + 1), None)
            if c_ref is not None:
                for p in range(L + 1):
                    base_s = c_ref[:p] + c_ref[p+1:]
                    if verify_orig(base_s, copies, exp_crc):
                        found = base_s; break
                    # Try refining with all copies first
                    aligned = [align_copy(base_s, c)[0] for c in copies]
                    cons = "".join(Counter(a[i] for a in aligned if a[i] != "?").most_common(1)[0][0] for i in range(L))
                    if verify_orig(cons, copies, exp_crc):
                        found = cons; break
                    # Exact 1-char substitution scan on base_s (guaranteed to find true S!)
                    for i in range(L):
                        for ch in alpha:
                            if ch == base_s[i]: continue
                            cand = base_s[:i] + ch + base_s[i+1:]
                            if (zlib.crc32(cand.encode("ascii")) & 0xffffffff) == exp_crc and verify_orig(cand, copies, exp_crc):
                                found = cand; break
                        if found: break
                    if found: break
            if found is None:
                c_ref = copies[0] # length L-1
                for p in range(L):
                    for ch1 in alpha:
                        base_s = c_ref[:p] + ch1 + c_ref[p:]
                        aligned = [align_copy(base_s, c)[0] for c in copies]
                        cons = "".join(Counter(a[i] for a in aligned if a[i] != "?").most_common(1)[0][0] for i in range(L))
                        if verify_orig(cons, copies, exp_crc):
                            found = cons; break
                    if found: break
            assert found is not None, f"Scarred Inscription failed on record {item['index']}"
            s = found
        out.append(s)
    return "".join(out)

@register("Interaction Ghost")
def solve_interaction_ghost(rec):
    import random
    obj = rec["observations"][0]["json"]
    F = obj["features"]
    B = obj["bound"]
    corrupt = obj["corrupt_rows"]
    rows = obj["rows"]
    n_r = len(rows)
    need = n_r - corrupt
    y_all = np.array([r["output"] for r in rows], dtype=int)
    feat_all = np.array([r["features"] for r in rows], dtype=int)

    rng = random.Random(32)
    nv = 1 + F + 1
    for a in range(F):
        for b in range(a + 1, F):
            X = np.column_stack([np.ones(n_r, dtype=int), feat_all, feat_all[:, a] * feat_all[:, b]])
            Xf = X.astype(float)
            yf = y_all.astype(float)
            for _ in range(800):
                sub = rng.sample(range(n_r), nv)
                M = Xf[sub]
                if abs(np.linalg.det(M)) < 1e-3: continue
                sol = np.linalg.solve(M, yf[sub])
                cand = [int(round(v)) for v in sol]
                if cand[-1] == 0 or not all(-B <= c <= B for c in cand):
                    continue
                pred = X @ np.array(cand, dtype=int)
                if int(np.sum(pred == y_all)) == need:
                    bad = sorted(rows[i]["id"] for i in range(n_r) if int(pred[i]) != int(y_all[i]))
                    return f"{a},{b}|{','.join(map(str, cand))}|{','.join(bad)}"
    raise RuntimeError("Interaction Ghost failed")

@register("Residue Mirror")
def solve_residue_mirror(rec):
    obj = rec["observations"][0]["json"]
    x = 0
    M = 1
    for p, s, prod, a, b, qtag, ctag in obj["rows"]:
        cands = [v for v in range(p)
                 if (v*v - s*v + prod) % p == 0
                 and (a*v*v + b*v) % p == qtag
                 and (v*v*v + 3*v + 5) % p == ctag]
        assert len(cands) == 1, f"p={p}: cands={cands}"
        r = cands[0]
        t = ((r - x) * pow(M, -1, p)) % p
        x += M * t
        M *= p
    ans = str(x)
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

@register("Spectrum Card")
def solve_spectrum_card(rec):
    import base64, io, wave
    obs = {ob["name"]: ob for ob in rec["observations"]}
    card = obs["terminal-card.json"]["json"]
    train_syms = card["training_symbols"]
    nom_dur = card["nominal_training_samples"]
    nom_freqs = np.array(card["nominal_frequency_candidates"], dtype=float)
    alpha = card["alphabet"]
    sync = card["sync"]
    deltas = card["actual_duration_delta_candidates"]
    s_lo, s_hi = card["start_interval"]
    pay_syms = card["payload_symbols"]

    def read_mono(b64):
        with wave.open(io.BytesIO(base64.b64decode(b64)), "rb") as w:
            sr = w.getframerate()
            raw = w.readframes(w.getnframes())
        return sr, np.frombuffer(raw, dtype="<i2").astype(np.float64)

    sr, t_sig = read_mono(obs["training.wav"]["base64"])
    _, r_sig = read_mono(obs["recording.wav"]["base64"])

    d_train = len(t_sig) / len(train_syms)
    scale = d_train / nom_dur
    actual_freqs = nom_freqs / scale

    def top2_pair(seg):
        n = len(seg)
        t = np.arange(n) / sr
        sw = seg * np.hanning(n)
        # Matrix dot for all 26 frequencies
        E = np.abs(np.exp(-2j * np.pi * actual_freqs[:, None] * t[None, :]) @ sw)
        top2 = np.argsort(E)[-2:]
        i1, i2 = sorted(int(x) for x in top2)
        return (int(nom_freqs[i1]), int(nom_freqs[i2]))

    sym_to_pair = {}
    pair_to_sym = {}
    for k, ch in enumerate(train_syms):
        a = int(round(k * d_train)) + int(d_train * 0.12)
        b = int(round((k + 1) * d_train)) - int(d_train * 0.12)
        pr = top2_pair(t_sig[a:b])
        sym_to_pair[ch] = pr
        pair_to_sym[pr] = ch
    assert len(pair_to_sym) == len(alpha), f"Non-unique tone pairs: {len(pair_to_sym)}"

    # Find loud start in recording.wav to narrow start search!
    nz = np.where(np.abs(r_sig) > 50)[0]
    approx_start = int(nz[0]) if len(nz) else s_lo
    total_syms = len(sync) + pay_syms + 7
    a_map = {ch: i for i, ch in enumerate(alpha)}

    # Build candidate (d0, d1) pairs
    dur_pairs = []
    for delta in deltas:
        for pair in [(d_train, d_train + delta), (d_train + delta, d_train),
                     (d_train, d_train - delta), (d_train - delta, d_train)]:
            if pair[0] > 100 and pair[1] > 100:
                dur_pairs.append(pair)
    # Sort by closeness of total duration to actual loud length
    loud_len = int(nz[-1] - nz[0] + 1) if len(nz) else len(r_sig)
    dur_pairs.sort(key=lambda dp: abs(((total_syms + 1)//2)*dp[0] + (total_syms//2)*dp[1] - loud_len))

    def try_decode(st, d0, d1):
        cur = float(st)
        syms = []
        for k in range(total_syms):
            d = d0 if (k % 2 == 0) else d1
            a = int(round(cur)) + int(d * 0.12)
            b = int(round(cur + d)) - int(d * 0.12)
            if b > len(r_sig) or a < 0: return None
            pr = top2_pair(r_sig[a:b])
            if pr not in pair_to_sym: return None
            syms.append(pair_to_sym[pr])
            cur += d
            if k == len(sync) - 1 and "".join(syms) != sync:
                return None
        msg = "".join(syms[len(sync) : len(sync) + pay_syms])
        crc_val = 0
        for ch in syms[len(sync) + pay_syms :]:
            crc_val = crc_val * 32 + a_map[ch]
        if (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == crc_val:
            return msg
        return None

    for d0, d1 in dur_pairs:
        # Check near approx_start first, then full interval
        cands = list(range(max(s_lo, approx_start - 30), min(s_hi, approx_start + 30) + 1, 2))
        cands += list(range(s_lo, s_hi + 1, 25))
        for st in cands:
            msg = try_decode(st, d0, d1)
            if msg is not None:
                pairs_str = ",".join(f"{sym_to_pair[ch][0]}/{sym_to_pair[ch][1]}" for ch in alpha)
                return f"{msg}|{pairs_str}"
    raise RuntimeError("Spectrum Card failed")

@register("Rotated Bit Bus")
def solve_rotated_bit_bus(rec):
    obj = rec["observations"][0]["json"]
    probes = obj["probes"]
    perm = []
    pol = []
    for j in range(32):
        best = (-1, -1, -1)
        for p in range(32):
            for fl in (0, 1):
                sc = sum(1 for a, b in probes if (((a >> p) & 1) ^ fl) == ((b >> j) & 1))
                if sc > best[0]:
                    best = (sc, p, fl)
        perm.append(best[1])
        pol.append(best[2])
    assert sorted(perm) == list(range(32))
    raw = bytearray()
    for y in obj["target"]:
        x = 0
        for j in range(32):
            if ((y >> j) & 1) ^ pol[j]:
                x |= (1 << perm[j])
        raw.extend(x.to_bytes(4, "little"))
    ans = raw.decode("ascii")
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

@register("Cipher Cages")
def solve_cipher_cages(rec):
    from scipy.optimize import milp, LinearConstraint, Bounds
    obj = rec["observations"][0]["json"]
    N = obj["size"]
    nv = N * N * N
    def vid(r, c, d): # d in 0..N-1 represents digit d+1
        return (r * N + c) * N + d

    rows = []
    rhs = []
    # 1. Each cell has exactly 1 digit
    for r in range(N):
        for c in range(N):
            row = np.zeros(nv)
            for d in range(N): row[vid(r, c, d)] = 1.0
            rows.append(row); rhs.append(1.0)
    # 2. Each row has each digit once
    for r in range(N):
        for d in range(N):
            row = np.zeros(nv)
            for c in range(N): row[vid(r, c, d)] = 1.0
            rows.append(row); rhs.append(1.0)
    # 3. Each col has each digit once
    for c in range(N):
        for d in range(N):
            row = np.zeros(nv)
            for r in range(N): row[vid(r, c, d)] = 1.0
            rows.append(row); rhs.append(1.0)
    # 4. Cages
    for cage in obj["cages"]:
        row = np.zeros(nv)
        for cell in cage["cells"]:
            r, c = divmod(cell, N)
            for d in range(N): row[vid(r, c, d)] = float(d + 1)
        rows.append(row); rhs.append(float(cage["sum"]))

    lb = np.zeros(nv)
    ub = np.ones(nv)
    for cell, dig in obj["givens"]:
        r, c = divmod(cell, N)
        lb[vid(r, c, dig - 1)] = 1.0

    A = np.array(rows)
    b = np.array(rhs)
    res = milp(c=np.zeros(nv), integrality=np.ones(nv, dtype=int),
               bounds=Bounds(lb, ub), constraints=LinearConstraint(A, b, b))
    assert res.success, f"Cipher Cages MILP failed: {res.message}"
    out = []
    for r in range(N):
        for c in range(N):
            d = int(np.argmax([res.x[vid(r, c, k)] for k in range(N)])) + 1
            out.append(str(d))
    return "".join(out)

@register("Network Projection")
def solve_network_projection(rec):
    import random
    obj = rec["observations"][0]["json"]
    nodes = obj["nodes"]
    N = len(nodes)
    lc = obj["label_calibration"]
    # perm[exp_j] = canon_i
    perm = []
    for j in range(N):
        best = max(range(N), key=lambda i: sum(1 for a, b in lc if b[j] == a[i]))
        perm.append(best)
    assert sorted(perm) == list(range(N))
    inv_perm = [0] * N
    for j, i in enumerate(perm):
        inv_perm[i] = j

    probes = obj["probe_tests"]
    P_mat = np.array([pr["probe"] for pr in probes], dtype=float)
    M_mat = np.array([[pr["measured"][inv_perm[i]] for i in range(N)] for pr in probes], dtype=int)
    n_pr = len(probes)
    max_c = obj["max_corrupt_per_channel"]
    need = n_pr - max_c

    rng = random.Random(35)
    adj = [[0] * N for _ in range(N)]
    for v in range(N):
        cols = [c for c in range(N) if c != v]
        Xv = P_mat[:, cols]
        yv = M_mat[:, v]
        found = None
        for _ in range(2000):
            sub = rng.sample(range(n_pr), N - 1)
            A = Xv[sub]
            if abs(np.linalg.det(A)) < 1e-4: continue
            sol = np.linalg.solve(A, yv[sub].astype(float))
            cand = [int(round(val)) for val in sol]
            if not all(c in (0, 1) for c in cand): continue
            pred = (Xv.astype(int) @ np.array(cand, dtype=int))
            if int(np.sum(pred == yv)) >= need:
                found = cand
                break
        assert found is not None, f"Network Projection failed at node {v}"
        for c, val in zip(cols, found):
            adj[v][c] = val

    for i in range(N):
        for j in range(N):
            assert adj[i][j] == adj[j][i], f"Asymmetric edge ({i},{j})"
    edges = sorted(f"{nodes[i]}>{nodes[j]}" for i in range(N) for j in range(i + 1, N) if adj[i][j])
    return f"{','.join(edges)}|{','.join(map(str, perm))}"

@register("Relative Datum")
def solve_relative_datum(rec):
    import itertools, random
    from collections import Counter, defaultdict
    obs = {ob["name"]: ob["json"] for ob in rec["observations"]}
    rc = obs["relative-control.json"]
    br = obs["beacon-ranges.json"]

    gframe = rc["global_frame"]
    scales = rc["scales"]
    need_pair = rc["genuine_per_pair"]
    ties = rc["ties"]

    # Group ties by unordered pair of frames, orienting each pair both ways
    adj_ties = defaultdict(list)
    for t in ties:
        adj_ties[(t["a"], t["b"])].append((t["id"], t["a_local"], t["b_local"]))
        adj_ties[(t["b"], t["a"])].append((t["id"], t["b_local"], t["a_local"]))

    def apply_tf(pt, tf):
        perm, signs, sc, off = tf
        return (
            sc * signs[0] * pt[perm[0]] + off[0],
            sc * signs[1] * pt[perm[1]] + off[1],
            sc * signs[2] * pt[perm[2]] + off[2],
        )

    # BFS from global_frame to find exact local->global transform for all frames
    tfs = {gframe: ((0, 1, 2), (1, 1, 1), 1, (0, 0, 0))}
    q = [gframe]
    while q:
        fa = q.pop(0)
        for fb in rc["frames"]:
            if fb in tfs or (fa, fb) not in adj_ties:
                continue
            pair_ties = adj_ties[(fa, fb)]
            a_globs = [apply_tf(al, tfs[fa]) for _, al, _ in pair_ties]
            b_locs = [bl for _, _, bl in pair_ties]
            found_tf = None
            for sc in scales:
                for perm in itertools.permutations((0, 1, 2)):
                    p0, p1, p2 = perm
                    for signs in itertools.product((1, -1), repeat=3):
                        s0, s1, s2 = signs
                        offs = Counter(
                            (ag[0] - sc * s0 * bl[p0], ag[1] - sc * s1 * bl[p1], ag[2] - sc * s2 * bl[p2])
                            for ag, bl in zip(a_globs, b_locs)
                        )
                        off, cnt = offs.most_common(1)[0]
                        if cnt >= need_pair:
                            found_tf = (perm, signs, sc, off)
                            break
                    if found_tf: break
                if found_tf: break
            if found_tf is not None:
                tfs[fb] = found_tf
                q.append(fb)
    assert len(tfs) == len(rc["frames"]), f"Recovered only {len(tfs)} frames"

    bad_ties = sorted(t["id"] for t in ties if apply_tf(t["a_local"], tfs[t["a"]]) != apply_tf(t["b_local"], tfs[t["b"]]))

    # Transform all stations to global coordinates
    stations = []
    for s in br["stations"]:
        gx, gy, gz = apply_tf(s["local"], tfs[s["frame"]])
        stations.append((s["id"], gx, gy, gz, s["squared_range"]))

    b_lo, b_hi = br["bounds"]
    need_r = br["genuine_ranges"]
    rng = random.Random(350)
    beacon = None
    for _ in range(10000):
        sub = rng.sample(stations, 4)
        _, x0, y0, z0, r0 = sub[0]
        c0 = x0*x0 + y0*y0 + z0*z0 - r0
        A = []
        rhs = []
        for _, xk, yk, zk, rk in sub[1:]:
            A.append([2*(xk - x0), 2*(yk - y0), 2*(zk - z0)])
            rhs.append((xk*xk + yk*yk + zk*zk - rk) - c0)
        A_arr = np.array(A, dtype=float)
        if abs(np.linalg.det(A_arr)) < 1e-3: continue
        sol = np.linalg.solve(A_arr, np.array(rhs, dtype=float))
        X, Y, Z = int(round(sol[0])), int(round(sol[1])), int(round(sol[2]))
        if not (b_lo <= X <= b_hi and b_lo <= Y <= b_hi and b_lo <= Z <= b_hi):
            continue
        hits = sum(1 for _, sx, sy, sz, sr in stations if (X-sx)**2 + (Y-sy)**2 + (Z-sz)**2 == sr)
        if hits == need_r:
            beacon = (X, Y, Z)
            break
    assert beacon is not None, "Relative Datum: beacon not found"
    X, Y, Z = beacon
    bad_ranges = sorted(sid for sid, sx, sy, sz, sr in stations if (X-sx)**2 + (Y-sy)**2 + (Z-sz)**2 != sr)
    return f"{X},{Y},{Z}|{','.join(bad_ties)}|{','.join(bad_ranges)}"

@register("Parity Cathedral: Twin Choirs")
def solve_parity_cathedral(rec):
    import random
    obj = rec["observations"][0]["json"]
    p = obj["modulus"]
    deg = obj["degree_each"]
    bad_cnt = obj["bad_pairs"]
    mrows = [(r["x"] % p, r["unordered_pair"][0] % p, r["unordered_pair"][1] % p)
             for r in obj["rows"] if r["unordered_pair"] is not None]
    need = len(mrows) - bad_cnt

    rng = random.Random(36)
    S = clean = bad_xs = None
    for _ in range(5000):
        sub = rng.sample(mrows, deg + 1)
        S_cand = _lagrange_coeffs([r[0] for r in sub], [(r[1] + r[2]) % p for r in sub], p)
        good = [r for r in mrows if _poly_eval(S_cand, r[0], p) == (r[1] + r[2]) % p]
        if len(good) == need:
            S = S_cand
            clean = good
            bad_xs = sorted(r[0] for r in mrows if _poly_eval(S_cand, r[0], p) != (r[1] + r[2]) % p)
            break
    assert S is not None, "Parity Cathedral: sum RANSAC failed"

    M = _lagrange_coeffs([r[0] for r in clean[:2*deg + 1]], [(r[1] * r[2]) % p for r in clean[:2*deg + 1]], p)
    H = [0] * (2 * deg + 1)
    for i in range(deg + 1):
        for j in range(deg + 1):
            H[i + j] = (H[i + j] + S[i] * S[j]) % p
    for i in range(2 * deg + 1):
        H[i] = (H[i] - 4 * M[i]) % p

    d_lead = _tonelli_shanks(H[2 * deg], p)
    assert d_lead is not None and d_lead != 0
    D = [0] * (deg + 1)
    D[deg] = d_lead
    inv2d = pow((2 * d_lead) % p, -1, p)
    for k in range(deg - 1, -1, -1):
        s_mid = sum(D[j] * D[deg + k - j] for j in range(k + 1, deg)) % p
        D[k] = ((H[deg + k] - s_mid) * inv2d) % p

    inv2 = pow(2, -1, p)
    P = [((S[i] + D[i]) * inv2) % p for i in range(deg + 1)]
    Q = [((S[i] - D[i]) * inv2) % p for i in range(deg + 1)]
    for x, u, v in clean:
        assert {_poly_eval(P, x, p), _poly_eval(Q, x, p)} == {u, v}
    p_lo, p_hi = (P, Q) if P < Q else (Q, P)
    return f"{','.join(map(str, p_lo))}|{','.join(map(str, p_hi))}|{','.join(map(str, bad_xs))}"

@register("Adjacent Powers")
def solve_adjacent_powers(rec):
    obj = rec["observations"][0]["json"]
    inv_p = {z: y for _, y, z in obj["probes"]}
    ans = ",".join(str(inv_p[t]) for t in obj["target"])
    if "answer_sha256" in obj:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == obj["answer_sha256"]
    return ans

@register("Latent Channel")
def solve_latent_channel(rec):
    obj = rec["observations"][0]["json"]
    state_labels = obj["states"]
    K = len(state_labels)
    tc = obj["transition_cost"]
    ec = obj["emission_cost"]
    start = obj["start"]
    term = obj["terminal"]
    obs = obj["observations"]
    T = len(obs)
    INF = 10**18

    # Backward DP: dp[t][s] = min cost for steps t..T-1 given hidden state at step t-1 is s
    # (for t == T: dp[T][s] = 0 if s == term else INF)
    dp = [[INF] * K for _ in range(T + 1)]
    dp[T][term] = 0
    for t in range(T - 1, -1, -1):
        o = obs[t]
        nxt_dp = dp[t + 1]
        cur_dp = dp[t]
        for s in range(K):
            best = INF
            row_t = tc[s]
            for j in range(K):
                c = row_t[j] + ec[j][o] + nxt_dp[j]
                if c < best:
                    best = c
            cur_dp[s] = best

    # Walk forward choosing smallest state label (in alphabetical order) achieving optimal cost!
    alpha_order = sorted(range(K), key=lambda j: state_labels[j])
    path = []
    cur = start
    for t in range(T):
        o = obs[t]
        target = dp[t][cur]
        chosen = None
        for j in alpha_order:
            if tc[cur][j] + ec[j][o] + dp[t + 1][j] == target:
                chosen = j
                break
        assert chosen is not None
        path.append(state_labels[chosen])
        cur = chosen
    assert cur == term
    return f"{dp[0][start]}|{''.join(path)}"
