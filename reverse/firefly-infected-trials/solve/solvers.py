import json, base64, struct, zlib, hashlib, itertools
from collections import defaultdict, Counter

def solve_linear_mod(A, b, mod):
    m, n = len(A), len(A[0])
    M = [row[:] + [bi % mod] for row, bi in zip(A, b)]
    r = 0
    for c in range(n):
        piv = next((i for i in range(r, m) if M[i][c] % mod != 0), None)
        if piv is None: continue
        M[r], M[piv] = M[piv], M[r]
        inv = pow(M[r][c], -1, mod)
        M[r] = [(v * inv) % mod for v in M[r]]
        for i in range(m):
            if i != r and M[i][c] != 0:
                fac = M[i][c]
                M[i] = [(M[i][j] - fac * M[r][j]) % mod for j in range(n + 1)]
        r += 1
    assert r == n, f"Rank {r} < {n}"
    return [M[i][n] for i in range(n)]

def invert_matrix_mod(mat, mod):
    n = len(mat)
    M = [row[:] + [1 if i == j else 0 for j in range(n)] for i, row in enumerate(mat)]
    for c in range(n):
        piv = next(i for i in range(c, n) if M[i][c] % mod != 0)
        M[c], M[piv] = M[piv], M[c]
        inv = pow(M[c][c], -1, mod)
        M[c] = [(v * inv) % mod for v in M[c]]
        for i in range(n):
            if i != c and M[i][c] != 0:
                fac = M[i][c]
                M[i] = [(M[i][j] - fac * M[c][j]) % mod for j in range(2 * n)]
    return [row[n:] for row in M]

def poly_eval(poly, x, mod):
    res = 0
    for c in reversed(poly):
        res = (res * x + c) % mod
    return res

def poly_div(num, den, mod):
    num = num[:]
    while len(num) > 1 and num[-1] == 0: num.pop()
    while len(den) > 1 and den[-1] == 0: den.pop()
    inv_lc = pow(den[-1], -1, mod)
    q = [0] * (len(num) - len(den) + 1)
    for i in range(len(q) - 1, -1, -1):
        coef = (num[i + len(den) - 1] * inv_lc) % mod
        q[i] = coef
        for j in range(len(den)):
            num[i + j] = (num[i + j] - coef * den[j]) % mod
    while len(num) > 1 and num[-1] == 0: num.pop()
    return q, num

def poly_mul(a, b, mod):
    res = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            res[i + j] = (res[i + j] + x * y) % mod
    return res

def mod_sqrt(a, p):
    a %= p
    if a == 0: return 0
    assert pow(a, (p - 1) // 2, p) == 1
    q, s = p - 1, 0
    while q % 2 == 0:
        q //= 2
        s += 1
    z = 2
    while pow(z, (p - 1) // 2, p) != p - 1:
        z += 1
    m, c, t, r = s, pow(z, q, p), pow(a, q, p), pow(a, (q + 1) // 2, p)
    while t != 1:
        i, tt = 1, (t * t) % p
        while tt != 1:
            tt = (tt * tt) % p
            i += 1
        b = pow(c, 1 << (m - i - 1), p)
        m, c, t, r = i, (b * b) % p, (t * b * b) % p, (r * b) % p
    return r

def bw_decode(xs, ys, deg, e_cnt, p):
    A, b_vec = [], []
    for x, y in zip(xs, ys):
        row = [pow(x, j, p) for j in range(deg + e_cnt + 1)]
        row += [(-y * pow(x, k, p)) % p for k in range(e_cnt)]
        A.append(row)
        b_vec.append((y * pow(x, e_cnt, p)) % p)
    sol = solve_linear_mod(A, b_vec, p)
    Q = sol[:deg + e_cnt + 1]
    E = sol[deg + e_cnt + 1:] + [1]
    P, rem = poly_div(Q, E, p)
    assert rem == [0]
    return P

def solve_twin_choirs(obs):
    ev = obs[0]["json"]
    p, deg, e_cnt = ev["modulus"], ev["degree_each"], ev["bad_pairs"]
    rows = [r for r in ev["rows"] if r["unordered_pair"] is not None]
    xs = [r["x"] for r in rows]
    sums = [(r["unordered_pair"][0] + r["unordered_pair"][1]) % p for r in rows]
    prods = [(r["unordered_pair"][0] * r["unordered_pair"][1]) % p for r in rows]
    S = bw_decode(xs, sums, deg, e_cnt, p)
    good_idx = [i for i, (x, y) in enumerate(zip(xs, sums)) if poly_eval(S, x, p) == y]
    bad_xs = sorted(xs[i] for i in range(len(xs)) if i not in good_idx)
    assert len(bad_xs) == e_cnt
    Ap = [[pow(xs[i], j, p) for j in range(2 * deg + 1)] for i in good_idx[:2 * deg + 1]]
    bp = [prods[i] for i in good_idx[:2 * deg + 1]]
    P = solve_linear_mod(Ap, bp, p)
    S2 = poly_mul(S, S, p)
    H = [(S2[i] - 4 * P[i]) % p for i in range(2 * deg + 1)]
    D = [0] * (deg + 1)
    D[deg] = mod_sqrt(H[2 * deg], p)
    inv2d = pow(2 * D[deg], -1, p)
    for k in range(deg - 1, -1, -1):
        acc = H[k + deg]
        for i in range(k + 1, deg):
            j = k + deg - i
            if k < j < deg:
                acc = (acc - D[i] * D[j]) % p
        D[k] = (acc * inv2d) % p
    assert poly_mul(D, D, p) == H
    inv2 = pow(2, -1, p)
    F = [((S[i] + D[i]) * inv2) % p for i in range(deg + 1)]
    G = [((S[i] - D[i]) * inv2) % p for i in range(deg + 1)]
    for i in good_idx:
        assert sorted([poly_eval(F, xs[i], p), poly_eval(G, xs[i], p)]) == sorted(rows[i]["unordered_pair"])
    v1, v2 = sorted([F, G])
    return ",".join(map(str, v1)) + "|" + ",".join(map(str, v2)) + "|" + ",".join(map(str, bad_xs))

def solve_latent_channel(obs):
    ev = obs[0]["json"]
    states = ev["states"]
    S = len(states)
    Tcost, Ecost = ev["transition_cost"], ev["emission_cost"]
    start, term, seq = ev["start"], ev["terminal"], ev["observations"]
    dp = [(Tcost[start][j] + Ecost[j][seq[0]], states[j]) for j in range(S)]
    for o in seq[1:]:
        ndp = []
        for j in range(S):
            ec = Ecost[j][o]
            ndp.append(min((dp[i][0] + Tcost[i][j] + ec, dp[i][1] + states[j]) for i in range(S)))
        dp = ndp
    return f"{dp[term][0]}|{dp[term][1]}"

def solve_telegraph(obs):
    ev = obs[0]["json"]
    partial = ev["partial_lengths"]
    missing_syms = sorted([k for k, v in partial.items() if v is None])
    multiset = ev["erased_length_multiset"]
    tx = ev["transmitted_bits"]
    N, lanes = len(tx), ev["lanes"]
    target_len, target_crc = ev["plaintext_length"], ev["crc32"]
    w1, w2 = ev["burst_windows"]
    blens = ev["burst_lengths"]
    lane_lens = [(N - l + lanes - 1) // lanes for l in range(lanes)]
    lane_starts = [0]
    for ll in lane_lens[:-1]: lane_starts.append(lane_starts[-1] + ll)
    raw_to_tx = [lane_starts[i % lanes] + (i // lanes) for i in range(N)]
    tx_to_raw = [0] * N
    for r, t in enumerate(raw_to_tx): tx_to_raw[t] = r
    def build_trie(lengths):
        items = sorted(lengths.items(), key=lambda kv: (kv[1], ord(kv[0])))
        code = prev_len = 0
        root = [None, None, None]
        for ch, ln in items:
            code <<= (ln - prev_len)
            prev_len = ln
            node = root
            for b in range(ln - 1, -1, -1):
                bit = (code >> b) & 1
                if node[bit] is None: node[bit] = [None, None, None]
                node = node[bit]
            node[2] = ch
            code += 1
        return root
    def decode(bits, root):
        out, node = [], root
        for bit in bits:
            node = node[bit]
            if node is None: return None
            if node[2] is not None:
                out.append(node[2])
                if len(out) > target_len: return None
                node = root
        return "".join(out) if (node is root and len(out) == target_len) else None
    tx_bits = [int(c) for c in tx]
    base_raw = [tx_bits[raw_to_tx[i]] for i in range(N)]
    def cands(win):
        s, e = win
        return [(st, bl, [tx_to_raw[t] for t in range(st, st + bl)]) for bl in blens for st in range(s, e - bl + 1)]
    c1s, c2s = cands(w1), cands(w2)
    for perm in set(itertools.permutations(multiset)):
        lengths = dict(partial)
        for ch, ln in zip(missing_syms, perm): lengths[ch] = ln
        root = build_trie(lengths)
        raw = base_raw[:]
        for st1, bl1, idxs1 in c1s:
            for idx in idxs1: raw[idx] ^= 1
            for st2, bl2, idxs2 in c2s:
                for idx in idxs2: raw[idx] ^= 1
                pt = decode(raw, root)
                if pt is not None and (zlib.crc32(pt.encode("ascii")) & 0xffffffff) == target_crc:
                    mdict = dict(zip(missing_syms, perm))
                    return f"{pt}|{st1}:{bl1},{st2}:{bl2}|" + ",".join(f"{k}:{mdict[k]}" for k in sorted(mdict, key=ord))
                for idx in idxs2: raw[idx] ^= 1
            for idx in idxs1: raw[idx] ^= 1
    raise RuntimeError("No telegraph solution")

def solve_rack_shards(obs):
    card = next(e["json"] for e in obs if e["name"] == "rack-card.json")
    p, deg, e_cnt = card["field"], card["degree"], card["corrupt_per_group"]
    groups = defaultdict(list)
    for ev in obs:
        if "base64" not in ev: continue
        raw = base64.b64decode(ev["base64"])
        tag = raw[:card["classification_tag_bytes"]].decode("ascii")
        x = raw[card["classification_tag_bytes"]]
        vals = struct.unpack(f"!{card['value_columns']}H", raw[card["classification_tag_bytes"]+1:])
        groups[tag].append((ev["name"], x, vals))
    chunks, bad_names = {}, []
    for tag, shards in sorted(groups.items()):
        xs = [s[1] for s in shards]
        ys0 = [s[2][0] for s in shards]
        P0 = bw_decode(xs, ys0, deg, e_cnt, p)
        bad_idx = [i for i, (x, y) in enumerate(zip(xs, ys0)) if poly_eval(P0, x, p) != y]
        good_idx = [i for i in range(len(shards)) if i not in bad_idx]
        for i in bad_idx: bad_names.append(shards[i][0].split("/")[-1].replace(".bin", ""))
        Ag = [[pow(xs[i], j, p) for j in range(deg + 1)] for i in good_idx[:deg + 1]]
        coeffs = [solve_linear_mod(Ag, [shards[i][2][col] for i in good_idx[:deg + 1]], p) for col in range(card["value_columns"])]
        frame = bytearray(coeffs[col][row] for row in range(deg + 1) for col in range(card["value_columns"]))
        idx1, ln1 = frame[0], frame[1]
        body1 = bytes(frame[2:2+ln1])
        assert struct.unpack("!I", frame[2+ln1:6+ln1])[0] == (zlib.crc32(frame[:2+ln1]) & 0xffffffff)
        chunks[idx1] = body1.decode("ascii")
    return "".join(chunks[i] for i in sorted(chunks)) + "|" + ",".join(sorted(bad_names))

def solve_textile_bwt(obs):
    ev_by_name = {e["name"]: e for e in obs}
    card = ev_by_name["archive-card.json"]["json"]
    calib = ev_by_name["codec-calibration.json"]["json"]
    mtf_init = [None] * len(calib["possible_characters"])
    for w in calib["witnesses"]:
        mtf_init[w["index"]] = Counter(w["observations"]).most_common(1)[0][0]
    def inv_bwt_cands(L):
        n = len(L)
        counts = Counter(L)
        first_occ, acc = {}, 0
        for ch in sorted(counts):
            first_occ[ch] = acc; acc += counts[ch]
        seen, LF = Counter(), [0] * n
        for i, ch in enumerate(L):
            LF[i] = first_occ[ch] + seen[ch]; seen[ch] += 1
        out = []
        for p in range(n):
            res, idx = bytearray(n), p
            for k in range(n - 1, -1, -1):
                res[k] = L[idx]; idx = LF[idx]
            if idx == p: out.append(bytes(res))
        return out
    by_chunk = {}
    for e in obs:
        if "base64" not in e: continue
        raw = base64.b64decode(e["base64"])
        crc_exp, sz, prev_lo = struct.unpack("!IHB", raw[:7])
        runs = raw[7:]
        if len(runs) % 2 != 0: continue
        mtf_idxs, ok = [], True
        for i in range(0, len(runs), 2):
            cnt, idx = runs[i], runs[i+1]
            if cnt == 0 or idx >= len(mtf_init): ok = False; break
            mtf_idxs.extend([idx] * cnt)
        if not ok or len(mtf_idxs) != sz: continue
        table, L = mtf_init[:], bytearray()
        for idx in mtf_idxs:
            ch = table.pop(idx); table.insert(0, ch); L.append(ch)
        for pt in inv_bwt_cands(bytes(L)):
            if (zlib.crc32(pt) & 0xffffffff) == crc_exp:
                s = pt.decode("ascii")
                idx_str, msg = s.split("|", 1)
                by_chunk[int(idx_str)] = (crc_exp, prev_lo, msg)
                break
    ans = "".join(by_chunk[i][2] for i in range(card["parts"]))
    assert hashlib.sha256(ans.encode("ascii")).hexdigest() == card["archive_sha256"]
    return ans

def solve_clock_register(obs):
    ev = obs[0]["json"]
    bad_per = ev["bad_per_device"]
    gains = ev["gain_options"]
    plo, phi = ev["step_period_bounds"]
    by_dev = defaultdict(list)
    for c in ev["calibration"]: by_dev[c["device"]].append((c["reference"], c["raw"]))
    params = {}
    for dev, pts in sorted(by_dev.items()):
        n = len(pts)
        for g in gains:
            for per in range(plo, phi + 1):
                b, cnt = Counter(raw - g * t - (t // per) for t, raw in pts).most_common(1)[0]
                if cnt == n - bad_per:
                    params[dev] = (g, b, per)
    events = []
    for e in ev["events"]:
        g, b, per = params[e["device"]]
        raw = e["raw"]
        lo, hi = -10**9, 10**9
        while lo < hi:
            mid = (lo + hi) // 2
            if g * mid + b + (mid // per) < raw: lo = mid + 1
            else: hi = mid
        assert g * lo + b + (lo // per) == raw
        events.append((lo, e["id"]))
    events.sort()
    return ",".join(eid for _, eid in events) + "|" + ";".join(f"{dev}:{params[dev][0]},{params[dev][1]},{params[dev][2]}" for dev in sorted(params))

def solve_convolutional(obs):
    ev_by_name = {e["name"]: e["json"] for e in obs}
    cap = ev_by_name["capture.json"]
    cal = ev_by_name["known-experiments.json"]["training"]
    masks, pols = [], []
    for ch in range(3):
        scores = []
        for mask in range(1, 32):
            for pol in (0, 1):
                errs = 0
                for ex in cal:
                    hist = 0
                    for i, bc in enumerate(ex["input"]):
                        x = (hist << 1) | int(bc)
                        if (((x & mask).bit_count() & 1) ^ pol) != int(ex["output"][3*i+ch]):
                            errs += 1
                        hist = x & 15
                scores.append((errs, mask, pol))
        scores.sort()
        masks.append(scores[0][1]); pols.append(scores[0][2])
    enc = cap["encoded"]
    T = len(enc) // 3
    INF = 10**9
    dp = [INF] * 16; dp[0] = 0
    parent = [[None] * 16 for _ in range(T)]
    trans = [[((s<<1|b)&15, tuple((((s<<1|b)&masks[c]).bit_count()&1)^pols[c] for c in range(3))) for b in (0,1)] for s in range(16)]
    for t in range(T):
        ob = (int(enc[3*t]), int(enc[3*t+1]), int(enc[3*t+2]))
        ndp = [INF] * 16
        ab = (0,) if t >= T - cap["tail_bits"] else (0, 1)
        for s in range(16):
            if dp[s] == INF: continue
            for b in ab:
                ns, o3 = trans[s][b]
                cost = dp[s] + (ob[0]!=o3[0]) + (ob[1]!=o3[1]) + (ob[2]!=o3[2])
                if cost < ndp[ns]: ndp[ns] = cost; parent[t][ns] = (s, b)
        dp = ndp
    bits, s = [], 0
    for t in range(T - 1, -1, -1):
        ps, b = parent[t][s]; bits.append(b); s = ps
    bits.reverse()
    pbits = bits[:-cap["tail_bits"]]
    bs = bytearray()
    for i in range(0, len(pbits), 8):
        v = 0
        for j in range(8): v = (v << 1) | pbits[i+j]
        bs.append(v)
    msg = bytes(bs[:-4])
    assert struct.unpack("!I", bs[-4:])[0] == (zlib.crc32(msg) & 0xffffffff)
    return f"{msg.decode('ascii')}|{','.join(map(str, masks))}|{''.join(map(str, pols))}"

def solve_inscriptions(obs):
    ev = obs[0]["json"]
    alpha, L = ev["alphabet"], ev["original_length"]
    def ed_le2(a, b):
        la, lb = len(a), len(b)
        prev = list(range(lb + 1))
        for i in range(1, la + 1):
            curr = [i] + [0] * lb
            ai = a[i - 1]
            for j in range(1, lb + 1):
                curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + (0 if ai == b[j - 1] else 1))
            prev = curr
        return prev[lb] <= 2
    out = []
    for rec in sorted(ev["records"], key=lambda r: r["index"]):
        copies, tcrc = rec["copies"], rec["crc32"]
        c24 = [c for c in copies if len(c) == L + 1]
        found = None
        if c24:
            c = c24[0]
            seen = set()
            for dp in range(len(c)):
                base = c[:dp] + c[dp+1:]
                if base not in seen:
                    seen.add(base)
                    if (zlib.crc32(base.encode("ascii")) & 0xffffffff) == tcrc and all(ed_le2(base, cp) for cp in copies):
                        found = base; break
                if found: break
                for sp in range(L):
                    pre, suf, oc = base[:sp], base[sp+1:], base[sp]
                    for ch in alpha:
                        if ch == oc: continue
                        cand = pre + ch + suf
                        if cand in seen: continue
                        seen.add(cand)
                        if (zlib.crc32(cand.encode("ascii")) & 0xffffffff) == tcrc and all(ed_le2(cand, cp) for cp in copies):
                            found = cand; break
                    if found: break
                if found: break
        assert found is not None
        out.append(found)
    return "".join(out)

def solve_alignment(obs):
    ev = obs[0]["json"]
    A, B, sub, dele, ins = ev["first"], ev["second"], ev["substitution"], ev["deletion"], ev["insertion"]
    n, m = len(A), len(B)
    INF = 10**18
    dp = [[INF] * (m + 1) for _ in range(n + 1)]
    dp[n][m] = 0
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i == n and j == m: continue
            best = INF
            if i < n: best = min(best, dele[A[i]] + dp[i+1][j])
            if j < m: best = min(best, ins[B[j]] + dp[i][j+1])
            if i < n and j < m: best = min(best, sub[A[i]][B[j]] + dp[i+1][j+1])
            dp[i][j] = best
    ops, i, j = [], 0, 0
    while i < n or j < m:
        if i < n and dele[A[i]] + dp[i+1][j] == dp[i][j]: ops.append('D'); i += 1
        elif j < m and ins[B[j]] + dp[i][j+1] == dp[i][j]: ops.append('I'); j += 1
        else: ops.append('M'); i += 1; j += 1
    return f"{dp[0][0]}|{''.join(ops)}"

def solve_base32_export(obs):
    ev_by_name = {e["name"]: e["json"] for e in obs}
    card, recs = ev_by_name["card.json"], ev_by_name["records.json"]
    c2s = {}
    for ex in card["examples"]:
        std = base64.b32encode(bytes.fromhex(ex["raw"])).decode("ascii").rstrip("=")
        for sc, ec in zip(std, ex["encoded"]): c2s[ec] = sc
    valid = {r["order"]: r["content"] for r in recs if (zlib.crc32(r["content"].encode("ascii")) & 0xffffffff) == r["crc32"]}
    std = "".join(c2s[c] for c in "".join(valid[k] for k in sorted(valid)))
    dec = base64.b32decode(std + "=" * ((-len(std)) % 8))
    assert hashlib.sha256(dec).hexdigest() == card["archive_sha256"]
    return dec[256:256+48].decode("ascii")

def solve_bitplane_export(obs):
    ev_by_name = {e["name"]: e for e in obs}
    card = ev_by_name["card.json"]["json"]
    samples = card["samples"]
    mapping = {}
    for ob in range(8):
        best = max(((sum(1 for s, e in samples if (((e>>ob)&1) == (((s>>ib)&1)^pol))), ib, pol) for ib in range(8) for pol in (0,1)))
        mapping[ob] = (best[1], best[2])
    planes = []
    for b in range(8):
        raw = base64.b64decode(ev_by_name[f"planes/{b}.rle"]["base64"])
        bits = []
        for i in range(0, len(raw), 5):
            bit, cnt = struct.unpack("<BI", raw[i:i+5])
            bits.extend([bit] * cnt)
        planes.append(bits)
    out = bytearray(card["size"])
    for i in range(card["size"]):
        v = 0
        for ob in range(8):
            ib, pol = mapping[ob]
            v |= ((planes[ob][i] ^ pol) << ib)
        out[i] = v
    assert hashlib.sha256(out).hexdigest() == card["archive_sha256"]
    return out[256:256+48].decode("ascii")

def solve_circ_conv(obs):
    ev = obs[0]["json"]
    p, probes = ev["p"], ev["probes"]
    N = len(probes[0][0])
    x0, y0 = probes[0]
    K = solve_linear_mod([[x0[(i - j) % N] for j in range(N)] for i in range(N)], y0, p)
    CK_inv = invert_matrix_mod([[K[(i - j) % N] for j in range(N)] for i in range(N)], p)
    out = bytearray()
    for blk in ev["target"]:
        out.extend(sum(CK_inv[i][j] * blk[j] for j in range(N)) % p for i in range(N))
    ans = bytes(out).rstrip(b"\x00").decode("ascii")
    if "answer_sha256" in ev: assert hashlib.sha256(ans.encode()).hexdigest() == ev["answer_sha256"]
    return ans
