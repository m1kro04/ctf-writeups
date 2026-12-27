import base64
import hashlib
import json
import math
import os
import random
import re
import struct
import zlib
from collections import Counter

CHALL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Obsidian_Lattice.json")
CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache")
os.makedirs(CACHE_DIR, exist_ok=True)


def load_obs_map(cg):
    return {obs["name"]: obs for obs in cg["observations"]}


def solve_differential_stream(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    card = obs_map["card.json"]["json"]
    # Parse multiplier in `(parent_crc XOR sequence*41)&255`
    m_mul = re.search(r"sequence\*(\d+)", spec)
    assert m_mul, f"Cannot parse sequence multiplier from spec: {spec}"
    seq_mul = int(m_mul.group(1))

    # Parse answer extraction: "the N ASCII bytes at zero-based offset M in the reconstructed stream"
    m_ans = re.search(r"the (\d+) ASCII bytes at zero-based offset (\d+)", spec)
    assert m_ans, f"Cannot parse answer format from spec: {spec}"
    ans_len, ans_off = int(m_ans.group(1)), int(m_ans.group(2))

    # Decode and validate candidate frames
    valid_by_seq = {}
    for name, obs in obs_map.items():
        if name == "card.json":
            continue
        raw = base64.b64decode(obs["base64"])
        if len(raw) < 12:
            continue
        seq, prev_crc, plen, pt_crc = struct.unpack(">HIHI", raw[:12])
        payload = raw[12:]
        if len(payload) != plen:
            continue
        # Decode payload: stored[i] = pt[i] ^ prev_pt ^ ((parent_crc ^ (seq * seq_mul)) & 255)
        mask = (prev_crc ^ (seq * seq_mul)) & 0xFF
        pt = bytearray(plen)
        prev = 0
        for i, b in enumerate(payload):
            pbyte = b ^ prev ^ mask
            pt[i] = pbyte
            prev = pbyte
        pt_bytes = bytes(pt)
        if (zlib.crc32(pt_bytes) & 0xFFFFFFFF) != pt_crc:
            continue
        valid_by_seq.setdefault(seq, []).append((prev_crc, pt_crc, pt_bytes))

    # DFS from seq 0, prev_crc 0
    max_seq = max(valid_by_seq.keys())
    found = []

    def dfs(seq, expected_prev_crc, acc):
        if seq not in valid_by_seq:
            if expected_prev_crc == card["terminal_crc"] and len(acc) == card["size"]:
                if hashlib.sha256(acc).hexdigest() == card["archive_sha256"]:
                    found.append(bytes(acc))
            return
        seen = set()
        for prev_crc, pt_crc, pt_bytes in valid_by_seq[seq]:
            if prev_crc != expected_prev_crc:
                continue
            key = (pt_crc, pt_bytes)
            if key in seen:
                continue
            seen.add(key)
            dfs(seq + 1, pt_crc, acc + pt_bytes)

    # Check if sequence starts at 0 or 1
    start_seq = 0 if 0 in valid_by_seq else 1
    dfs(start_seq, 0, b"")
    assert len(found) == 1, f"Expected 1 valid stream, found {len(found)}"
    stream = found[0]
    ans = stream[ans_off : ans_off + ans_len].decode("ascii")
    return ans


def solve_residue_chronicle(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    captures = obs_map["captures.json"]["json"]
    calib = obs_map["channel-calibration.json"]["json"]

    bit_limit = captures["bit_limit"]
    num_faults = captures["faults"]
    target_sha = captures["sha256"]
    faults_per_ch = calib["faults_per_channel"]
    byte_len = (bit_limit + 7) // 8

    # Verify byte_len matches spec if mentioned
    m_bl = re.search(r"(\d+)-byte big-endian", spec)
    if m_bl:
        byte_len = int(m_bl.group(1))

    # Step 1: recover (gain, bias) for each channel
    ch_params = {}
    for ch in calib["channels"]:
        cid = ch["channel"]
        p = ch["modulus"]
        tvs = ch["test_vectors"]
        n_tv = len(tvs)
        expected_good = n_tv - faults_per_ch
        found_gb = None
        for i in range(n_tv):
            x1, y1 = tvs[i]
            for j in range(i + 1, n_tv):
                x2, y2 = tvs[j]
                dx = (x2 - x1) % p
                if dx == 0:
                    continue
                gain = ((y2 - y1) * pow(dx, p - 2, p)) % p
                if gain == 0:
                    continue
                bias = (y1 - gain * x1) % p
                good = sum(1 for x, y in tvs if (gain * x + bias) % p == y)
                if good >= expected_good:
                    found_gb = (p, gain, bias)
                    break
            if found_gb:
                break
        assert found_gb is not None, f"Failed calibration for {cid}"
        ch_params[cid] = found_gb

    # Step 2: invert captured values to get residues r_i = N mod p_i
    items = []  # (cid, p, r)
    for rec in captures["records"]:
        cid = rec["channel"]
        cap = rec["captured"]
        p, gain, bias = ch_params[cid]
        r = ((cap - bias) * pow(gain, p - 2, p)) % p
        items.append((cid, p, r))

    n_ch = len(items)
    n_good = n_ch - num_faults
    limit = 1 << bit_limit

    # Choose k such that product of k smallest primes > limit
    sorted_ps = sorted(p for _, p, _ in items)
    prod = 1
    k = 0
    for p in sorted_ps:
        prod *= p
        k += 1
        if prod > limit:
            break

    def crt(subset):
        M = 1
        for _, p, _ in subset:
            M *= p
        x = 0
        for _, p, r in subset:
            Mi = M // p
            x += r * Mi * pow(Mi, p - 2, p)
        return x % M, M

    # Check helper
    def verify_N(N):
        if not (0 <= N < limit):
            return None
        bad = [cid for cid, p, r in items if N % p != r]
        if len(bad) == num_faults:
            h = hashlib.sha256(N.to_bytes(byte_len, "big")).hexdigest()
            if h == target_sha:
                return N, sorted(bad)
        return None

    # Method A: RANSAC with k channels
    rng = random.Random(42)
    for _ in range(20000):
        sub = rng.sample(items, k)
        N, _ = crt(sub)
        res = verify_N(N)
        if res is not None:
            N_ok, bad_ok = res
            return f"{N_ok}|{','.join(bad_ok)}"

    raise RuntimeError("Failed to recover Residue Chronicle integer")


def solve_state_bus(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    probes = data["probes"]
    target = data["target"]
    ans_sha = data.get("answer_sha256")

    # Build transition table: (state, output) -> (input, next_state)
    # Handle possible duplicate/corrupted probes if any via majority vote
    counts = {}
    for st, inp, out, nxt in probes:
        counts.setdefault((st, out), Counter())[(inp, nxt)] += 1
    trans = {}
    for k, ctr in counts.items():
        trans[k] = ctr.most_common(1)[0][0]

    state = 0
    inputs = []
    for out in target:
        inp, nxt = trans[(state, out)]
        inputs.append(str(inp))
        state = nxt
    ans = "".join(inputs)
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "State Bus sha256 mismatch"
    return ans


def solve_network_projection(cg):
    obs_map = load_obs_map(cg)
    net = obs_map["network.json"]["json"]
    nodes = net["nodes"]
    n = len(nodes)
    calibs = net["label_calibration"]
    tests = net["probe_tests"]
    max_corr = net["max_corrupt_per_channel"]

    # Step 1: recover perm[slot] = canonical_idx via majority vote across label_calibration
    perm = []
    for slot in range(n):
        votes = Counter()
        for canon_vec, exp_vec in calibs:
            val = exp_vec[slot]
            # Find matching indices in canon_vec
            for ci, cv in enumerate(canon_vec):
                if cv == val:
                    votes[ci] += 1
        best_ci, cnt = votes.most_common(1)[0]
        assert cnt >= len(calibs) // 2 + 1, f"Ambiguous perm at slot {slot}: {votes.most_common(3)}"
        perm.append(best_ci)
    assert sorted(perm) == list(range(n)), f"Recovered perm is not a permutation: {perm}"

    # Step 2: for each exported slot s (canonical vertex u = perm[s]),
    # recover binary row A[u] (length n, A[u][u]=0) from tests using RANSAC mod prime
    P = 1000000007
    num_tests = len(tests)
    probes_mat = [t["probe"] for t in tests]

    def solve_mod_p(rows, rhs):
        m = len(rows[0])
        M = [[v % P for v in r] + [y % P] for r, y in zip(rows, rhs)]
        for col in range(m):
            piv = None
            for r in range(col, m):
                if M[r][col] != 0:
                    piv = r
                    break
            if piv is None:
                return None
            if piv != col:
                M[col], M[piv] = M[piv], M[col]
            iv = pow(M[col][col], P - 2, P)
            row_c = M[col]
            for j in range(col, m + 1):
                row_c[j] = (row_c[j] * iv) % P
            for r in range(m):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    row_r = M[r]
                    for j in range(col, m + 1):
                        row_r[j] = (row_r[j] - fac * row_c[j]) % P
        return [M[i][m] for i in range(m)]

    adj = [[0] * n for _ in range(n)]
    rng = random.Random(12345)
    for slot in range(n):
        u = perm[slot]
        cols = [j for j in range(n) if j != u]
        ys = [t["measured"][slot] for t in tests]
        found_row = None
        for _ in range(2000):
            idxs = rng.sample(range(num_tests), n - 1)
            sub_rows = [[probes_mat[i][j] for j in cols] for i in idxs]
            sub_rhs = [ys[i] for i in idxs]
            sol = solve_mod_p(sub_rows, sub_rhs)
            if sol is None:
                continue
            if not all(v in (0, 1) for v in sol):
                continue
            # Check mismatches across all tests
            mismatches = 0
            for i in range(num_tests):
                s = sum(probes_mat[i][cols[k]] for k, bit in enumerate(sol) if bit)
                if s != ys[i]:
                    mismatches += 1
                    if mismatches > max_corr:
                        break
            if mismatches <= max_corr:
                found_row = sol
                break
        assert found_row is not None, f"Failed to recover adjacency row for node {u} (slot {slot})"
        for k, bit in enumerate(found_row):
            adj[u][cols[k]] = bit

    # Verify symmetry
    for i in range(n):
        assert adj[i][i] == 0
        for j in range(i + 1, n):
            assert adj[i][j] == adj[j][i], f"Asymmetry at ({i},{j})"

    edges = []
    for i in range(n):
        for j in range(i + 1, n):
            if adj[i][j]:
                edges.append(f"{nodes[i]}>{nodes[j]}")
    edges.sort()
    return f"{','.join(edges)}|{','.join(str(x) for x in perm)}"


WORD_TO_NUM = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
}


def parse_num_word(s):
    s = s.lower().strip()
    if s.isdigit():
        return int(s)
    return WORD_TO_NUM[s]


def bw_decode_fp(xs, ys, deg, p):
    def inv(a):
        return pow(a % p, p - 2, p)

    def poly_eval(coeffs, x):
        r = 0
        for c in reversed(coeffs):
            r = (r * x + c) % p
        return r

    def poly_divmod(A, B):
        A = A[:]
        while len(A) > 1 and A[-1] == 0:
            A.pop()
        while len(B) > 1 and B[-1] == 0:
            B.pop()
        if len(A) < len(B):
            return [0], A
        q = [0] * (len(A) - len(B) + 1)
        inv_b = inv(B[-1])
        for i in range(len(A) - len(B), -1, -1):
            c = (A[i + len(B) - 1] * inv_b) % p
            q[i] = c
            for j in range(len(B)):
                A[i + j] = (A[i + j] - c * B[j]) % p
        while len(A) > 1 and A[-1] == 0:
            A.pop()
        return q, A

    n = len(xs)
    max_e = (n - (deg + 1)) // 2
    for err in range(max_e, -1, -1):
        nq = err + deg + 1
        ne = err
        ncols = nq + ne
        M = []
        for x, y in zip(xs, ys):
            row = []
            xp = 1
            for _ in range(nq):
                row.append(xp)
                xp = (xp * x) % p
            xp = 1
            for _ in range(ne):
                row.append((-y * xp) % p)
                xp = (xp * x) % p
            rhs = (y * pow(x, err, p)) % p
            M.append(row + [rhs])
        r = 0
        pivs = []
        for c in range(ncols):
            piv = None
            for i in range(r, len(M)):
                if M[i][c] % p != 0:
                    piv = i
                    break
            if piv is None:
                continue
            M[r], M[piv] = M[piv], M[r]
            iv = inv(M[r][c])
            M[r] = [(v * iv) % p for v in M[r]]
            for i in range(len(M)):
                if i != r and M[i][c]:
                    fac = M[i][c]
                    M[i] = [(M[i][j] - fac * M[r][j]) % p for j in range(ncols + 1)]
            pivs.append(c)
            r += 1
        if not all(M[i][ncols] == 0 for i in range(r, len(M))):
            continue
        if len(pivs) < ncols:
            continue
        sol = [M[i][ncols] for i in range(ncols)]
        Q = sol[:nq]
        E = sol[nq:] + [1]
        P, rem = poly_divmod(Q, E)
        if rem == [0] and len(P) <= deg + 1:
            P = P + [0] * (deg + 1 - len(P))
            matches = sum(1 for x, y in zip(xs, ys) if poly_eval(P, x) == y)
            if matches >= n - err:
                return P
    return None


def solve_split_codeword(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    p = data["p"]
    obs = data["observations"]
    ans_sha = data.get("answer_sha256")

    m_deg = re.search(r"degree-([a-zA-Z0-9]+)", spec)
    assert m_deg, f"Cannot parse degree from spec: {spec}"
    deg = parse_num_word(m_deg.group(1))

    # Since P(x) = x^deg + R(x) with deg(R) <= deg - 1, decode R(x) for extra error capacity!
    xs = [x for x, _ in obs]
    ys_rem = [(y - pow(x, deg, p)) % p for x, y in obs]
    R = bw_decode_fp(xs, ys_rem, deg - 1, p)
    assert R is not None, "Berlekamp-Welch failed on Split Codeword"
    P = R + [1]

    roots = []
    for x in range(p):
        val = 0
        for c in reversed(P):
            val = (val * x + c) % p
        if val == 0:
            roots.append(x)
    assert len(roots) == deg, f"Expected {deg} distinct roots, got {len(roots)}: {roots}"
    ans = ",".join(str(r) for r in sorted(roots))
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Split Codeword sha256 mismatch"
    return ans


def solve_adjacent_powers(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    probes = data["probes"]
    target = data["target"]
    ans_sha = data.get("answer_sha256")

    # Each probe is [x, p^k(x), p^(k+1)(x)], so p(a) = b -> inv_p(b) = a
    fwd = {}
    rev = {}
    for x, a, b in probes:
        fwd[a] = b
        rev[b] = a

    # If one element missing from bijection, fill it in
    all_labels = set(x for x, _, _ in probes) | set(fwd.keys()) | set(rev.keys()) | set(target)
    if len(fwd) == len(all_labels) - 1:
        missing_a = (all_labels - set(fwd.keys())).pop()
        missing_b = (all_labels - set(rev.keys())).pop()
        fwd[missing_a] = missing_b
        rev[missing_b] = missing_a

    # Verify all targets have preimages
    assert all(t in rev for t in target), f"Missing preimages: have {len(rev)}/{len(all_labels)}"
    ans = ",".join(str(rev[t]) for t in target)
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Adjacent Powers sha256 mismatch"
    return ans


def solve_black_pendulum(cg):
    obs_map = load_obs_map(cg)
    s = obs_map["sensor.json"]["json"]
    imp = s["impulses"]
    T = len(imp)
    xf = s["final_position"]
    vf_lo, vf_hi = s["final_velocity_bounds"]
    x0_lo, x0_hi = s["initial_x_bounds"]
    v0_lo, v0_hi = s["initial_v_bounds"]
    d_lo, d_hi = s["divisors"]
    k_lo, k_hi = s["clock_shifts"]
    gains = s["gain_options"]
    b_lo, b_hi = s["bias_bounds"]
    corrupt_cnt = s["corrupt_count"]
    readings = [(r["tick"], r["sensor"]) for r in s["readings"]]
    need_good = len(readings) - corrupt_cnt

    matches = []
    for d in range(d_lo, d_hi + 1):
        for vf in range(vf_lo, vf_hi + 1):
            x, v = xf, vf
            xs = [0] * (T + 1)
            xs[T] = x
            for t in range(T - 1, -1, -1):
                x = x - v
                v = v - imp[t] + (x // d)
                xs[t] = x
            if x0_lo <= x <= x0_hi and v0_lo <= v <= v0_hi:
                for k in range(k_lo, k_hi + 1):
                    if not all(0 <= rt + k + 1 <= T for rt, _ in readings):
                        continue
                    for g in gains:
                        biases = Counter(sens - g * xs[rt + k + 1] for rt, sens in readings)
                        bias, cnt = biases.most_common(1)[0]
                        if cnt == need_good and b_lo <= bias <= b_hi:
                            bad = sorted(rt for rt, sens in readings if sens - g * xs[rt + k + 1] != bias)
                            matches.append((x, v, d, vf, k, g, bias, bad))
    assert len(matches) == 1, f"Expected 1 pendulum match, got {len(matches)}: {matches}"
    x0, v0, d, vf, k, g, bias, bad = matches[0]
    return f"{x0},{v0},{d},{vf},{k},{g},{bias}|{','.join(str(t) for t in bad)}"


def solve_stripe_morgue(cg):
    obs_map = load_obs_map(cg)
    card = obs_map["rack-card.json"]["json"]
    p = card["field"]
    deg = card["degree"]
    tag_len = card["classification_tag_bytes"]
    ncols = card["value_columns"]
    corrupt_per_group = card["corrupt_per_group"]

    groups = {}
    for name, obs in obs_map.items():
        if name == "rack-card.json":
            continue
        raw = base64.b64decode(obs["base64"])
        tag = raw[:tag_len].decode("ascii")
        coord = raw[tag_len]
        vals = struct.unpack(f">{ncols}H", raw[tag_len + 1 :])
        groups.setdefault(tag, []).append((name, coord, vals))

    chunks = {}
    bad_ids = []
    for tag, shards in groups.items():
        xs = [c for _, c, _ in shards]
        rows = [[0] * ncols for _ in range(deg + 1)]
        bad_sets = []
        for col in range(ncols):
            ys = [vals[col] for _, _, vals in shards]
            P = bw_decode_fp(xs, ys, deg, p)
            assert P is not None, f"BW failed on group {tag} col {col}"
            for r in range(deg + 1):
                rows[r][col] = P[r]
            bads = frozenset(
                os.path.splitext(os.path.basename(name))[0]
                for name, x, vals in shards
                if sum(P[r] * pow(x, r, p) for r in range(deg + 1)) % p != vals[col]
            )
            bad_sets.append(bads)
        assert len(set(bad_sets)) == 1 and len(bad_sets[0]) == corrupt_per_group, f"Inconsistent bad shards in {tag}"
        bad_ids.extend(bad_sets[0])
        buf = bytes(b for row in rows for b in row)
        idx, ln = buf[0], buf[1]
        data_bytes = buf[2 : 2 + ln]
        crc = struct.unpack(">I", buf[2 + ln : 6 + ln])[0]
        assert (zlib.crc32(buf[: 2 + ln]) & 0xFFFFFFFF) == crc, f"CRC mismatch on chunk {idx}"
        assert all(b == 0 for b in buf[6 + ln :]), f"Nonzero padding on chunk {idx}"
        chunks[idx] = data_bytes.decode("ascii")

    text = "".join(chunks[i] for i in range(len(chunks)))
    bad_ids.sort()
    return f"{text}|{','.join(bad_ids)}"


def solve_transposed_bitplanes(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    card = obs_map["card.json"]["json"]
    m_ans = re.search(r"the (\d+) ASCII bytes at zero-based offset (\d+)", spec)
    assert m_ans, f"Cannot parse answer format from spec: {spec}"
    ans_len, ans_off = int(m_ans.group(1)), int(m_ans.group(2))

    samples = card["samples"]
    perm = []
    pol = 0
    for j in range(8):
        best = (-1, None, None)
        for i in range(8):
            for pbit in (0, 1):
                cnt = sum(1 for src, exp in samples if (((src >> i) & 1) ^ pbit) == ((exp >> j) & 1))
                if cnt > best[0]:
                    best = (cnt, i, pbit)
        perm.append(best[1])
        pol |= best[2] << j
    assert sorted(perm) == list(range(8)), f"Bitplanes perm invalid: {perm}"

    planes_bits = []
    num_planes = card["planes"]
    for j in range(num_planes):
        raw = base64.b64decode(obs_map[f"planes/{j}.rle"]["base64"])
        bits = []
        for off in range(0, len(raw), 5):
            b, cnt = struct.unpack("<BI", raw[off : off + 5])
            bits.extend([b] * cnt)
        planes_bits.append(bits)

    n = card["size"]
    out = bytearray(n)
    for k in range(n):
        val = 0
        for j in range(8):
            sb = planes_bits[j][k] ^ ((pol >> j) & 1)
            val |= sb << perm[j]
        out[k] = val
    assert hashlib.sha256(out).hexdigest() == card["archive_sha256"], "Bitplanes sha256 mismatch"
    return out[ans_off : ans_off + ans_len].decode("ascii")


def solve_reversible_loom(cg):
    obs_map = load_obs_map(cg)
    loom = obs_map["loom.json"]["json"]
    W = loom["width"]
    mask = (1 << W) - 1
    calibs = loom["calibration"]

    def apply_F(B, rule):
        L = ((B << 1) & mask) | (B >> (W - 1))
        C = B
        R = (B >> 1) | ((B & 1) << (W - 1))
        nL, nC, nR = (~L) & mask, (~C) & mask, (~R) & mask
        F = 0
        for k in range(8):
            if (rule >> k) & 1:
                F |= (L if (k & 4) else nL) & (C if (k & 2) else nC) & (R if (k & 1) else nR)
        return F

    def rotl(val, r):
        r %= W
        if r == 0:
            return val
        return (((val << r) & mask) | (val >> (W - r))) & mask

    # Calibration may or may not have corrupted entries? Check exact matches across all calibrations first
    c0 = calibs[0]
    matches = []
    for rule in range(256):
        A, B = c0["initial"]
        for _ in range(c0["steps"]):
            A, B = B, A ^ apply_F(B, rule)
        ea, eb = c0["exported"]
        for r in range(W):
            if rotl(A, r) == ea and rotl(B, r) == eb:
                ok = True
                for cal in calibs[1:]:
                    a2, b2 = cal["initial"]
                    for _ in range(cal["steps"]):
                        a2, b2 = b2, a2 ^ apply_F(b2, rule)
                    if rotl(a2, r) != cal["exported"][0] or rotl(b2, r) != cal["exported"][1]:
                        ok = False
                        break
                if ok:
                    matches.append((rule, r))
    assert len(matches) == 1, f"Expected 1 loom match, got {matches}"
    rule, r = matches[0]
    ta, tb = loom["exported_terminal"]
    ca, cb = rotl(ta, W - r), rotl(tb, W - r)
    for _ in range(loom["main_steps"]):
        ca, cb = cb ^ apply_F(ca, rule), ca
    return f"{rule},{r},{ca},{cb}"


def solve_serpentine_film(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    m_xor = re.search(r"row mask XOR (\d+)", spec)
    assert m_xor, f"Cannot parse row mask XOR from spec: {spec}"
    mask_xor = int(m_xor.group(1))

    width = data["width"]
    rows_map = {}
    for y, pixels, m_enc in data["rows"]:
        rmask = m_enc ^ mask_xor
        dec = [p ^ rmask for p in pixels]
        if y % 2 == 1:
            dec.reverse()
        rows_map[y] = dec

    flat = []
    for y in range(len(rows_map)):
        flat.extend(rows_map[y])
    alphabet = data["alphabet"]
    ans = "".join(alphabet[flat[idx]] for idx in data["indices"])
    ans_sha = data.get("answer_sha256")
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Serpentine Film sha256 mismatch"
    return ans


def _nonogram_line_deduce(state, completions):
    """Given line state (-1/0/1, len N) and list of concrete run tuples,
    return (feasible, can0_mask, can1_mask, valid_completions)."""
    N = len(state)
    # Pad with virtual 0 at position N
    st = state + [0]
    pref0 = [0] * (N + 2)
    for i in range(N + 1):
        pref0[i + 1] = pref0[i] + (1 if st[i] == 0 else 0)

    can0 = [False] * N
    can1 = [False] * N
    valid_comps = []

    for runs in completions:
        k = len(runs)
        if k == 0:
            if all(v != 1 for v in state):
                valid_comps.append(runs)
                for i in range(N):
                    can0[i] = True
            continue
        # fwd[j][p]: runs 0..j-1 placed in [0..p) (each followed by a 0 at end)
        fwd = [[False] * (N + 2) for _ in range(k + 1)]
        fwd[0][0] = True
        for j in range(k + 1):
            fj = fwd[j]
            L = runs[j] if j < k else 0
            fj1 = fwd[j + 1] if j < k else None
            for p in range(N + 1):
                if not fj[p]:
                    continue
                if st[p] != 1:
                    fj[p + 1] = True
                if j < k and p + L <= N and pref0[p + L] == pref0[p] and st[p + L] != 1:
                    fj1[p + L + 1] = True
        if not fwd[k][N + 1]:
            continue
        valid_comps.append(runs)

        # bwd[j][p]: runs j..k-1 can be placed in [p..N+1)
        bwd = [[False] * (N + 2) for _ in range(k + 1)]
        bwd[k][N + 1] = True
        for p in range(N, -1, -1):
            if st[p] != 1 and bwd[k][p + 1]:
                bwd[k][p] = True
        for j in range(k - 1, -1, -1):
            L = runs[j]
            bj = bwd[j]
            bj1 = bwd[j + 1]
            for p in range(N, -1, -1):
                if st[p] != 1 and bj[p + 1]:
                    bj[p] = True
                if p + L <= N and pref0[p + L] == pref0[p] and st[p + L] != 1 and bj1[p + L + 1]:
                    bj[p] = True

        # Deduce possible 0s and 1s
        diff1 = [0] * (N + 2)
        for j in range(k + 1):
            fj = fwd[j]
            bj = bwd[j]
            for p in range(N):
                if fj[p] and st[p] != 1 and bj[p + 1]:
                    can0[p] = True
            if j < k:
                L = runs[j]
                bj1 = bwd[j + 1]
                for p in range(N - L + 1):
                    if fj[p] and pref0[p + L] == pref0[p] and st[p + L] != 1 and bj1[p + L + 1]:
                        diff1[p] += 1
                        diff1[p + L] -= 1
                        if p + L < N:
                            can0[p + L] = True
        acc = 0
        for i in range(N):
            acc += diff1[i]
            if acc > 0:
                can1[i] = True

    if not valid_comps:
        return False, None, None, None
    return True, can0, can1, valid_comps


def _gen_completions(runs, total, N):
    null_idxs = [i for i, r in enumerate(runs) if r is None]
    known_sum = sum(r for r in runs if r is not None)
    rem = total - known_sum
    k = len(runs)
    # Check total length constraint: total + k - 1 <= N
    if k == 0:
        return [()] if total == 0 else []
    if total + k - 1 > N or rem < len(null_idxs):
        return []
    res = []

    def rec(idx, left, cur):
        if idx == len(null_idxs):
            if left == 0:
                res.append(tuple(cur))
            return
        rem_slots = len(null_idxs) - idx - 1
        pos = null_idxs[idx]
        if rem_slots == 0:
            if left >= 1:
                cur[pos] = left
                res.append(tuple(cur))
            return
        for val in range(1, left - rem_slots + 1):
            cur[pos] = val
            rec(idx + 1, left - val, cur)

    rec(0, rem, list(runs))
    return res


def solve_ivory_mosaic(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["damaged-clues.json"]["json"]
    N = data["size"]
    half = N // 2
    row_comps_init = [_gen_completions(r["runs"], r["total"], N) for r in data["rows"]]
    col_comps_init = [_gen_completions(c["runs"], c["total"], N) for c in data["columns"]]
    quads = data["quadrants"]  # TL, TR, BL, BR
    diags = data["diagonals"]  # main, anti

    # Precompute extra regions: list of (cells, target_sum)
    regions = [
        ([(r, c) for r in range(half) for c in range(half)], quads[0]),
        ([(r, c) for r in range(half) for c in range(half, N)], quads[1]),
        ([(r, c) for r in range(half, N) for c in range(half)], quads[2]),
        ([(r, c) for r in range(half, N) for c in range(half, N)], quads[3]),
        ([(i, i) for i in range(N)], diags[0]),
        ([(i, N - 1 - i) for i in range(N)], diags[1]),
    ]

    def propagate(grid, r_comps, c_comps, dirty_r, dirty_c):
        grid = [row[:] for row in grid]
        r_comps = list(r_comps)
        c_comps = list(c_comps)
        dirty_r = set(dirty_r)
        dirty_c = set(dirty_c)

        while dirty_r or dirty_c:
            while dirty_r:
                r = dirty_r.pop()
                ok, can0, can1, vcomps = _nonogram_line_deduce(grid[r], r_comps[r])
                if not ok:
                    return None
                r_comps[r] = vcomps
                for c in range(N):
                    if grid[r][c] == -1:
                        if can0[c] and not can1[c]:
                            grid[r][c] = 0
                            dirty_c.add(c)
                        elif can1[c] and not can0[c]:
                            grid[r][c] = 1
                            dirty_c.add(c)
                        elif not can0[c] and not can1[c]:
                            return None
            while dirty_c:
                c = dirty_c.pop()
                col = [grid[r][c] for r in range(N)]
                ok, can0, can1, vcomps = _nonogram_line_deduce(col, c_comps[c])
                if not ok:
                    return None
                c_comps[c] = vcomps
                for r in range(N):
                    if grid[r][c] == -1:
                        if can0[r] and not can1[r]:
                            grid[r][c] = 0
                            dirty_r.add(r)
                        elif can1[r] and not can0[r]:
                            grid[r][c] = 1
                            dirty_r.add(r)
                        elif not can0[r] and not can1[r]:
                            return None
            # Check quadrant & diagonal constraints
            for cells, target in regions:
                ones = 0
                unks = []
                for r, c in cells:
                    v = grid[r][c]
                    if v == 1:
                        ones += 1
                    elif v == -1:
                        unks.append((r, c))
                if ones > target or ones + len(unks) < target:
                    return None
                if unks:
                    if ones == target:
                        for r, c in unks:
                            grid[r][c] = 0
                            dirty_r.add(r)
                            dirty_c.add(c)
                    elif ones + len(unks) == target:
                        for r, c in unks:
                            grid[r][c] = 1
                            dirty_r.add(r)
                            dirty_c.add(c)
        return grid, r_comps, c_comps

    solutions = []

    def search(grid, r_comps, c_comps, dirty_r, dirty_c):
        if len(solutions) >= 2:
            return
        res = propagate(grid, r_comps, c_comps, dirty_r, dirty_c)
        if res is None:
            return
        grid, r_comps, c_comps = res
        # Find an undecided cell (prefer line with fewest remaining unknowns > 0)
        best_cell = None
        best_score = 10**9
        for r in range(N):
            unks = [c for c in range(N) if grid[r][c] == -1]
            if unks:
                sc = len(unks) + len(r_comps[r])
                if sc < best_score:
                    best_score = sc
                    best_cell = (r, unks[0])
        if best_cell is None:
            # Verify all regions exact
            for cells, target in regions:
                if sum(grid[r][c] for r, c in cells) != target:
                    return
            solutions.append(grid)
            return
        br, bc = best_cell
        for val in (1, 0):
            g2 = [row[:] for row in grid]
            g2[br][bc] = val
            search(g2, r_comps, c_comps, {br}, {bc})

    init_grid = [[-1] * N for _ in range(N)]
    search(init_grid, row_comps_init, col_comps_init, set(range(N)), set(range(N)))
    assert len(solutions) == 1, f"Expected 1 Ivory Mosaic solution, got {len(solutions)}"
    sol = solutions[0]
    return "".join(str(sol[r][c]) for r in range(N) for c in range(N))


def solve_subset_transcript(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    weights = data["weights"]
    target_sum = data["sum"]
    target_check = data["check"]
    ans_sha = data.get("answer_sha256")
    n = len(weights)

    m_k = re.search(r"exactly (\d+) set bits", spec)
    assert m_k, f"Cannot parse k from spec: {spec}"
    k = int(m_k.group(1))
    cubes = [(i + 1) ** 3 for i in range(n)]

    mid = n // 2
    n_l = mid
    n_r = n - mid

    # Build left table: (pc, w_sum) -> list of (cube_sum, mask)
    left_map = {}
    w_l = weights[:mid]
    c_l = cubes[:mid]
    # Iterative DP over masks (fast!)
    w_arr = [0] * (1 << n_l)
    c_arr = [0] * (1 << n_l)
    pc_arr = [0] * (1 << n_l)
    for bit in range(n_l):
        step = 1 << bit
        wb = w_l[bit]
        cb = c_l[bit]
        for m in range(step):
            nm = m | step
            w_arr[nm] = w_arr[m] + wb
            c_arr[nm] = c_arr[m] + cb
            pc_arr[nm] = pc_arr[m] + 1
    for m in range(1 << n_l):
        pc = pc_arr[m]
        if pc <= k and pc + n_r >= k:
            key = (pc, w_arr[m])
            if key in left_map:
                left_map[key].append((c_arr[m], m))
            else:
                left_map[key] = [(c_arr[m], m)]

    # Scan right half
    w_r = weights[mid:]
    c_r = cubes[mid:]
    wr_arr = [0] * (1 << n_r)
    cr_arr = [0] * (1 << n_r)
    pcr_arr = [0] * (1 << n_r)
    for bit in range(n_r):
        step = 1 << bit
        wb = w_r[bit]
        cb = c_r[bit]
        for m in range(step):
            nm = m | step
            wr_arr[nm] = wr_arr[m] + wb
            cr_arr[nm] = cr_arr[m] + cb
            pcr_arr[nm] = pcr_arr[m] + 1

    matches = []
    for mr in range(1 << n_r):
        pcr = pcr_arr[mr]
        need_pc = k - pcr
        if need_pc < 0 or need_pc > n_l:
            continue
        need_w = target_sum - wr_arr[mr]
        bucket = left_map.get((need_pc, need_w))
        if bucket is None:
            continue
        cr = cr_arr[mr]
        for cl, ml in bucket:
            if cl + cr == target_check:
                full_mask = ml | (mr << mid)
                idxs = [i for i in range(n) if (full_mask >> i) & 1]
                cand = ",".join(str(i) for i in idxs)
                if not ans_sha or hashlib.sha256(cand.encode("utf-8")).hexdigest() == ans_sha:
                    matches.append(cand)
    assert len(matches) == 1, f"Expected 1 Subset Transcript match, got {len(matches)}"
    return matches[0]


def solve_overlapping_export(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    m_src = re.search(r"wraps around a (\d+)-cell source", spec)
    assert m_src, f"Cannot parse source length from spec: {spec}"
    N = int(m_src.group(1))

    votes = [Counter() for _ in range(N)]
    for start, rot, frag in data["records"]:
        L = len(frag)
        r = rot % L
        orig = frag[-r:] + frag[:-r] if r else frag
        for i, val in enumerate(orig):
            votes[(start + i) % N][val] += 1

    cells = []
    for i in range(N):
        assert votes[i], f"Cell {i} uncovered"
        val, _ = votes[i].most_common(1)[0]
        cells.append(val)

    ans = ",".join(str(cells[idx]) for idx in data["indices"])
    ans_sha = data.get("answer_sha256")
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Overlapping Export sha256 mismatch"
    return ans


def _parse_bmp_24(b64_str):
    raw = base64.b64decode(b64_str)
    off = struct.unpack("<I", raw[10:14])[0]
    w, h = struct.unpack("<ii", raw[18:26])
    bpp = struct.unpack("<H", raw[28:30])[0]
    assert bpp == 24, f"Unexpected bpp={bpp}"
    top_down = h < 0
    h = abs(h)
    stride = ((w * 3 + 3) // 4) * 4
    grid = [None] * h
    for row_i in range(h):
        y = row_i if top_down else (h - 1 - row_i)
        base = off + row_i * stride
        row = []
        for x in range(w):
            p = base + x * 3
            row.append((raw[p], raw[p + 1], raw[p + 2]))
        grid[y] = row
    return w, h, grid


def solve_glass_orchard(cg):
    obs_map = load_obs_map(cg)
    card = obs_map["plate-card.json"]["json"]
    fids = [tuple(c) for c in card["fiducial_bgr"]]
    frame_bytes = card["frame_bytes"]
    combined_crc = card["combined_crc32"]
    n_bits = frame_bytes * 8

    # Discover all plate indices
    plate_idxs = sorted(
        int(m.group(1))
        for name in obs_map
        for m in [re.match(r"plate-(\d+)-reference\.bmp$", name)]
        if m
    )

    parts_by_idx = {}  # part_idx -> list of (plate_i, msg_bytes)
    for pi in plate_idxs:
        w, h, ref = _parse_bmp_24(obs_map[f"plate-{pi}-reference.bmp"]["base64"])
        _, _, exp = _parse_bmp_24(obs_map[f"plate-{pi}-exposed.bmp"]["base64"])
        pts = [[] for _ in range(3)]
        for y in range(h):
            for x in range(w):
                px = ref[y][x]
                for fi, fc in enumerate(fids):
                    if px == fc:
                        pts[fi].append((x, y))

        found_frames = set()
        for x0, y0 in pts[0]:
            for x1, y1 in pts[1]:
                vx0, vx1 = x1 - x0, y1 - y0
                if not ((vx0 == 0) ^ (vx1 == 0)):
                    continue
                len2 = vx0 * vx0 + vx1 * vx1
                for x2, y2 in pts[2]:
                    vy0, vy1 = x2 - x0, y2 - y0
                    if vx0 * vy0 + vx1 * vy1 != 0:
                        continue
                    if vy0 * vy0 + vy1 * vy1 != len2:
                        continue
                    # Check all logical cells (0..15, 0..15) in bounds
                    corners = [
                        (x0 + cx * vx0 + cy * vy0, y0 + cx * vx1 + cy * vy1)
                        for cx in (0, 15)
                        for cy in (0, 15)
                    ]
                    if not all(0 <= px < w and 0 <= py < h for px, py in corners):
                        continue
                    for c_off in range(3):
                        bits = []
                        for ly in range(1, 16):
                            for lx in range(1, 16):
                                px = x0 + lx * vx0 + ly * vy0
                                py = y0 + lx * vx1 + ly * vy1
                                ch = (lx + 2 * ly + c_off) % 3
                                bits.append((exp[py][px][ch] ^ ref[py][px][ch]) & 1)
                                if len(bits) == n_bits:
                                    break
                            if len(bits) == n_bits:
                                break
                        frame = bytearray(frame_bytes)
                        for bi in range(frame_bytes):
                            val = 0
                            for k in range(8):
                                val = (val << 1) | bits[bi * 8 + k]
                            frame[bi] = val
                        part_idx = frame[0]
                        ln = frame[1]
                        if ln != frame_bytes - 6:
                            continue
                        crc = struct.unpack(">I", frame[2 + ln : 6 + ln])[0]
                        if (zlib.crc32(frame[: 2 + ln]) & 0xFFFFFFFF) != crc:
                            continue
                        msg = bytes(frame[2 : 2 + ln])
                        if all(32 <= b < 127 for b in msg):
                            found_frames.add((part_idx, msg))
        for part_idx, msg in found_frames:
            parts_by_idx.setdefault(part_idx, []).append((pi, msg))

    # Find combination of parts 0, 1, 2 from distinct plates matching combined_crc32
    matches = []
    for p0, m0 in parts_by_idx.get(0, []):
        for p1, m1 in parts_by_idx.get(1, []):
            if p1 == p0:
                continue
            for p2, m2 in parts_by_idx.get(2, []):
                if p2 in (p0, p1):
                    continue
                full = m0 + m1 + m2
                if (zlib.crc32(full) & 0xFFFFFFFF) == combined_crc:
                    matches.append(full.decode("ascii"))
    matches = sorted(set(matches))
    assert len(matches) == 1, f"Expected 1 Glass Orchard match, got {matches}"
    return matches[0]


def solve_matching_vault(cg):
    obs_map = load_obs_map(cg)
    left_recs = obs_map["left-register.json"]["json"]["records"]
    right_obj = obs_map["right-register.json"]["json"]
    right_recs = right_obj["records"]
    calibs = right_obj["calibration"]
    cal_faults = right_obj["calibration_faults"]
    rec_faults = right_obj["record_faults_per_signature"]

    d = len(left_recs[0]["signature"])
    need_cal = len(calibs) - cal_faults

    # Infer for each right axis j: (left_axis i, sign s, offset b)
    # such that R[j] = s * L[i] + b
    transform = []
    for j in range(d):
        found = None
        for i in range(d):
            for s in (1, -1):
                offs = Counter(rv[j] - s * lv[i] for lv, rv in calibs)
                b, cnt = offs.most_common(1)[0]
                if cnt >= need_cal:
                    found = (i, s, b)
                    break
            if found:
                break
        assert found is not None, f"Failed to infer axis transform for right channel {j}"
        transform.append(found)
    assert sorted(i for i, _, _ in transform) == list(range(d)), f"Not a permutation: {transform}"

    need_agree = d - rec_faults
    pairs = []
    used_right = set()
    for lrec in left_recs:
        lv = lrec["signature"]
        exp_r = [s * lv[i] + b for i, s, b in transform]
        cands = []
        for rrec in right_recs:
            rv = rrec["signature"]
            agree = sum(1 for a, b in zip(exp_r, rv) if a == b)
            if agree >= need_agree:
                cands.append(rrec["id"])
        assert len(cands) == 1, f"Ambiguous match for {lrec['id']}: {cands}"
        rid = cands[0]
        assert rid not in used_right, f"Duplicate right match {rid}"
        used_right.add(rid)
        pairs.append((lrec["id"], rid))

    pairs.sort(key=lambda x: x[0])
    return ",".join(f"{lid}:{rid}" for lid, rid in pairs)


def _solve_lin_mod(rows, rhs, p):
    m = len(rows[0])
    M = [[v % p for v in r] + [y % p] for r, y in zip(rows, rhs)]
    for col in range(m):
        piv = None
        for r in range(col, len(M)):
            if M[r][col] != 0:
                piv = r
                break
        if piv is None:
            return None
        if piv != col:
            M[col], M[piv] = M[piv], M[col]
        iv = pow(M[col][col], p - 2, p)
        row_c = M[col]
        for j in range(col, m + 1):
            row_c[j] = (row_c[j] * iv) % p
        for r in range(len(M)):
            if r != col and M[r][col] != 0:
                fac = M[r][col]
                row_r = M[r]
                for j in range(col, m + 1):
                    row_r[j] = (row_r[j] - fac * row_c[j]) % p
    return [M[i][m] for i in range(m)]


def _inv_mat_mod(A, p):
    n = len(A)
    M = [[A[i][j] % p for j in range(n)] + [1 if i == j else 0 for j in range(n)] for i in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if M[r][col] != 0:
                piv = r
                break
        assert piv is not None, "Matrix not invertible"
        if piv != col:
            M[col], M[piv] = M[piv], M[col]
        iv = pow(M[col][col], p - 2, p)
        M[col] = [(v * iv) % p for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0:
                fac = M[r][col]
                M[r] = [(M[r][j] - fac * M[col][j]) % p for j in range(2 * n)]
    return [row[n:] for row in M]


def solve_composite_register(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    p = data["p"]
    probes = data["probes"]
    target = data["target"]
    ans_sha = data.get("answer_sha256")
    d = len(probes[0][0])
    n_probes = len(probes)

    rng = random.Random(777)
    A = []
    b = []
    for j in range(d):
        best_cnt = -1
        best_sol = None
        for _ in range(500):
            sub = rng.sample(probes, d + 1)
            rows = [x + [1] for x, _ in sub]
            rhs = [y[j] for _, y in sub]
            sol = _solve_lin_mod(rows, rhs, p)
            if sol is None:
                continue
            cnt = sum(1 for x, y in probes if (sum(a * xi for a, xi in zip(sol[:d], x)) + sol[d]) % p == y[j])
            if cnt > best_cnt:
                best_cnt = cnt
                best_sol = sol
                if best_cnt == n_probes:
                    break
        assert best_sol is not None and best_cnt >= n_probes - 10, f"Composite Register row {j} low consensus {best_cnt}/{n_probes}"
        A.append(best_sol[:d])
        b.append(best_sol[d])

    A_inv = _inv_mat_mod(A, p)
    out = bytearray()
    for y in target:
        yb = [(y[i] - b[i]) % p for i in range(d)]
        for i in range(d):
            val = sum(A_inv[i][k] * yb[k] for k in range(d)) % p
            out.append(val)
    ans = bytes(out).rstrip(b"\x00").decode("ascii")
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Composite Register sha256 mismatch"
    return ans


def solve_resonance_kernel(cg):
    obs_map = load_obs_map(cg)
    cal = obs_map["impulse-calibration.json"]["json"]
    ring = obs_map["shuffled-ring.json"]["json"]

    K = cal["kernel_length"]
    c_lo, c_hi = cal["coefficient_range"]
    b_lo, b_hi = cal["bias_range"]
    faults = cal["faults"]
    trials = cal["trials"]
    need = len(trials) - faults

    # Newest coefficient c[0] == 1. Unknowns: c[1..K-1], bias (total K unknowns)
    P = 1000000007
    rng = random.Random(999)
    kernel = None
    bias = None
    for _ in range(5000):
        sub = rng.sample(trials, K)
        rows = [stim[1:] + [1] for stim, _ in sub]
        rhs = [out - stim[0] for stim, out in sub]
        sol = _solve_lin_mod(rows, rhs, P)
        if sol is None:
            continue
        # Convert mod P to signed ints
        signed = [v - P if v > P // 2 else v for v in sol]
        cs = [1] + signed[: K - 1]
        bs = signed[K - 1]
        if not (b_lo <= bs <= b_hi and all(c_lo <= c <= c_hi for c in cs)):
            continue
        good = sum(
            1
            for stim, out in trials
            if sum(c * x for c, x in zip(cs, stim)) + bs == out
        )
        if good == need:
            kernel = cs
            bias = bs
            break
    assert kernel is not None, "Failed to recover Resonance Kernel"

    hist_init = ring["history_oldest_first"]
    samples = ring["samples"]
    target_crc = ring["message_crc32"]
    N = len(samples)

    matches = []
    for shift in range(N):
        hist = list(hist_init)
        msg = bytearray()
        ok = True
        for i in range(N):
            y = samples[(shift + i) % N]
            # y = x_new + sum_{k=1}^{K-1} kernel[k] * hist[-k] + bias
            acc = bias
            for k in range(1, K):
                acc += kernel[k] * hist[-k]
            x_new = y - acc
            if not (0 <= x_new < 128):
                ok = False
                break
            msg.append(x_new)
            hist.append(x_new)
        if ok and (zlib.crc32(msg) & 0xFFFFFFFF) == target_crc:
            matches.append(msg.decode("ascii"))
    assert len(matches) == 1, f"Expected 1 Resonance Kernel match, got {len(matches)}"
    coeffs_str = ",".join(str(v) for v in kernel + [bias])
    return f"{matches[0]}|{coeffs_str}"


def solve_state_echo(cg):
    obs_map = load_obs_map(cg)
    comp = obs_map["compound-traces.json"]["json"]
    rec = obs_map["recording.json"]["json"]

    states = sorted(comp["states"])
    alphabet = list(comp["input_symbols"])
    traces = comp["traces"]

    # Step 1: all first emissions are trusted -> exact out_tbl[(s, a)]
    out_tbl = {}
    for tr in traces:
        k = (tr["start"], tr["inputs"][0])
        v = tr["outputs"][0]
        if k in out_tbl:
            assert out_tbl[k] == v, f"Conflicting first emission for {k}"
        out_tbl[k] = v
    assert len(out_tbl) == len(states) * len(alphabet), f"Incomplete first emissions: {len(out_tbl)}"

    # Verify distinct outputs per state and distinct signatures
    for s in states:
        outs = [out_tbl[(s, a)] for a in alphabet]
        assert len(set(outs)) == len(alphabet), f"Non-distinct outputs in state {s}"

    # Step 2: infer next_tbl[(s, a)] by maximizing agreement on second emission (and length-2 end state)
    by_sa = {}
    for tr in traces:
        if len(tr["inputs"]) >= 2:
            by_sa.setdefault((tr["start"], tr["inputs"][0]), []).append(tr)

    next_tbl = {}
    for s in states:
        for a in alphabet:
            trs = by_sa.get((s, a), [])
            best_score = -1
            best_cands = []
            for s_next in states:
                score = 0
                for tr in trs:
                    if out_tbl[(s_next, tr["inputs"][1])] == tr["outputs"][1]:
                        score += 1
                    if len(tr["inputs"]) == 2 and tr["end"] == s_next:
                        pass  # wait: end is state AFTER second input, not after first!
                if score > best_score:
                    best_score = score
                    best_cands = [s_next]
                elif score == best_score:
                    best_cands.append(s_next)
            assert len(best_cands) == 1, f"Ambiguous next state for ({s},{a}): {best_cands} (score={best_score}/{len(trs)})"
            next_tbl[(s, a)] = best_cands[0]

    # Verify traces end-states (every trace end-state should match simulated end-state!)
    end_ok = 0
    for tr in traces:
        cur = tr["start"]
        for ch in tr["inputs"]:
            cur = next_tbl[(cur, ch)]
        if cur == tr["end"]:
            end_ok += 1
    assert end_ok == len(traces), f"End-state mismatch: {end_ok}/{len(traces)}"

    # Step 3: decode recording.json
    inv_map = {}
    for s in states:
        for a in alphabet:
            inv_map[(s, out_tbl[(s, a)])] = (a, next_tbl[(s, a)])

    cur = rec["initial"]
    decoded = []
    for byte_val in rec["encoded"]:
        a, cur = inv_map[(cur, byte_val)]
        decoded.append(a)
    assert cur == rec["terminal"], f"Terminal state mismatch: got {cur}, expected {rec['terminal']}"
    msg = "".join(decoded)
    assert (zlib.crc32(msg.encode("ascii")) & 0xFFFFFFFF) == rec["crc32"], "State Echo CRC32 mismatch"

    # Step 4: serialize transition table
    lines = []
    for s in states:
        for a in alphabet:
            lines.append(f"{s},{a},{out_tbl[(s, a)]},{next_tbl[(s, a)]}")
    tbl_sha = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
    return f"{msg}|{tbl_sha}"


def solve_orphan_recurrence(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    p = data["p"]
    probes = data["probes"]
    terminal = data["terminal"]
    ans_sha = data.get("answer_sha256")

    m_ord = re.search(r"order-([a-zA-Z0-9]+)", spec)
    assert m_ord, f"Cannot parse order from spec: {spec}"
    d = parse_num_word(m_ord.group(1))

    m_len = re.search(r"length-(\d+)", spec)
    assert m_len, f"Cannot parse stream length from spec: {spec}"
    total_len = int(m_len.group(1))

    # Solve recurrence for each probe stream, take majority
    rec_votes = Counter()
    for stream in probes:
        if len(stream) < 2 * d:
            continue
        rows = [stream[i : i + d] for i in range(len(stream) - d)]
        rhs = [stream[i + d] for i in range(len(stream) - d)]
        sol = _solve_lin_mod(rows, rhs, p)
        if sol is None or sol[0] == 0:
            continue
        # Verify full stream matches
        if all(sum(c * x for c, x in zip(sol, stream[i : i + d])) % p == stream[i + d] for i in range(len(stream) - d)):
            rec_votes[tuple(sol)] += 1

    coeffs, cnt = rec_votes.most_common(1)[0]
    assert cnt >= len(probes) // 2 + 1, f"Low consensus on recurrence: {cnt}/{len(probes)}"

    # Verify terminal satisfies recurrence
    for i in range(len(terminal) - d):
        assert sum(c * x for c, x in zip(coeffs, terminal[i : i + d])) % p == terminal[i + d], "Terminal violates recurrence"

    # Rewind backwards from terminal (indices total_len - len(terminal) .. total_len - 1) to index 0
    inv_c0 = pow(coeffs[0], p - 2, p)
    arr = [0] * (total_len - len(terminal)) + list(terminal)
    for idx in range(total_len - len(terminal) - 1, -1, -1):
        # arr[idx + d] = coeffs[0]*arr[idx] + sum_{k=1}^{d-1} coeffs[k]*arr[idx + k]
        s = sum(coeffs[k] * arr[idx + k] for k in range(1, d)) % p
        arr[idx] = ((arr[idx + d] - s) * inv_c0) % p

    ans = ",".join(str(v) for v in arr[:d])
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Orphan Recurrence sha256 mismatch"
    return ans


def solve_column_cipher(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    m_b = re.search(r"Every ([a-zA-Z0-9]+)-symbol block", spec)
    assert m_b, f"Cannot parse block size from spec: {spec}"
    B = parse_num_word(m_b.group(1))

    blocks = []
    for pt, ct in data["probes"]:
        assert len(pt) == len(ct) and len(pt) % B == 0
        for off in range(0, len(pt), B):
            blocks.append((pt[off : off + B], ct[off : off + B]))

    # For each (pt_pos i, ct_pos j), check if consistent bijection exists
    cand_for_j = []
    for j in range(B):
        cands = []
        for i in range(B):
            fwd, rev = {}, {}
            ok = True
            for pb, cb in blocks:
                a, b = pb[i], cb[j]
                if a in fwd and fwd[a] != b:
                    ok = False
                    break
                if b in rev and rev[b] != a:
                    ok = False
                    break
                fwd[a] = b
                rev[b] = a
            if ok:
                cands.append((i, fwd, rev))
        cand_for_j.append(cands)

    # Backtrack over perm (usually each j has exactly 1 candidate!)
    solutions = []

    def bt(j, used_i, perm, fwd_all, rev_all):
        if j == B:
            solutions.append((list(perm), dict(rev_all)))
            return
        for i, fwd, rev in cand_for_j[j]:
            if i in used_i:
                continue
            # Check compatibility with accumulated fwd_all / rev_all
            if any(fwd_all.get(a, b) != b for a, b in fwd.items()):
                continue
            if any(rev_all.get(b, a) != a for b, a in rev.items()):
                continue
            nfwd = dict(fwd_all)
            nfwd.update(fwd)
            nrev = dict(rev_all)
            nrev.update(rev)
            used_i.add(i)
            perm.append(i)
            bt(j + 1, used_i, perm, nfwd, nrev)
            perm.pop()
            used_i.remove(i)

    bt(0, set(), [], {}, {})
    assert len(solutions) >= 1, "No valid Column Cipher mapping found"

    target = data["target"]
    length = data["length"]
    ans_sha = data.get("answer_sha256")
    valid_ans = set()
    for perm, rev_sub in solutions:
        # perm[j] = i means ct_block[j] came from sub(pt_block[i])
        out = []
        ok = True
        for off in range(0, len(target), B):
            cb = target[off : off + B]
            pb = [None] * B
            for j in range(B):
                if cb[j] not in rev_sub:
                    ok = False
                    break
                pb[perm[j]] = rev_sub[cb[j]]
            if not ok:
                break
            out.extend(pb)
        if not ok:
            continue
        cand = "".join(out[:length])
        if not ans_sha or hashlib.sha256(cand.encode("utf-8")).hexdigest() == ans_sha:
            valid_ans.add(cand)
    assert len(valid_ans) == 1, f"Expected 1 Column Cipher answer, got {len(valid_ans)}"
    return valid_ans.pop()


def solve_threefold_budget(cg):
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp

    obs_map = load_obs_map(cg)
    data = obs_map["budgets.json"]["json"]
    items = sorted(data["items"], key=lambda it: it["id"])
    budgets = data["budgets"]
    n = len(items)
    dim = len(budgets)

    c_obj = np.array([-it["value"] for it in items], dtype=float)
    A_cost = np.array([[it["costs"][d] for it in items] for d in range(dim)], dtype=float)
    ub_cost = np.array(budgets, dtype=float)
    lb_cost = np.full(dim, -np.inf)
    integrality = np.ones(n, dtype=int)

    res = milp(
        c=c_obj,
        integrality=integrality,
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(A_cost, lb_cost, ub_cost),
    )
    assert res.success, f"MILP failed: {res.message}"
    sol_x = [int(round(v)) for v in res.x]
    opt_val = sum(it["value"] for it, x in zip(items, sol_x) if x)
    for d in range(dim):
        assert sum(it["costs"][d] for it, x in zip(items, sol_x) if x) <= budgets[d]

    # Check if there exists ANY other optimal solution (no-good cut)
    def has_feasible(lb_arr, ub_arr, extra_rows=None, extra_lb=None, extra_ub=None):
        rows = [A_cost, np.array([[it["value"] for it in items]], dtype=float)]
        lbs = [lb_cost, np.array([opt_val - 0.5], dtype=float)]
        ubs = [ub_cost, np.array([opt_val + 0.5], dtype=float)]
        if extra_rows is not None:
            rows.append(extra_rows)
            lbs.append(extra_lb)
            ubs.append(extra_ub)
        r = milp(
            c=np.zeros(n),
            integrality=integrality,
            bounds=Bounds(lb_arr, ub_arr),
            constraints=LinearConstraint(np.vstack(rows), np.concatenate(lbs), np.concatenate(ubs)),
        )
        return r.success, ([int(round(v)) for v in r.x] if r.success else None)

    cut_row = np.array([[1.0 if x == 1 else -1.0 for x in sol_x]])
    cut_ub = np.array([sum(sol_x) - 0.5])
    has_other, _ = has_feasible(np.zeros(n), np.ones(n), cut_row, np.array([-np.inf]), cut_ub)
    if has_other:
        # Find exact lexicographically smallest sorted selected-ID list
        lb_f = np.zeros(n)
        ub_f = np.ones(n)
        chosen = []
        last = -1
        while True:
            # First check if stopping here (setting all remaining > last to 0) is optimal
            if sum(items[i]["value"] for i in chosen) == opt_val:
                break
            found_next = False
            for i in range(last + 1, n):
                # Test setting last+1..i-1 = 0, i = 1
                lb_t = lb_f.copy()
                ub_t = ub_f.copy()
                for j in range(last + 1, i):
                    ub_t[j] = 0
                lb_t[i] = 1
                ok, _ = has_feasible(lb_t, ub_t)
                if ok:
                    lb_f, ub_f = lb_t, ub_t
                    chosen.append(i)
                    last = i
                    found_next = True
                    break
            assert found_next, "Lexicographic tie-break failed"
        selected_ids = [items[i]["id"] for i in chosen]
    else:
        selected_ids = [items[i]["id"] for i in range(n) if sol_x[i] == 1]

    return f"{opt_val}|{','.join(selected_ids)}"


def _mod_sqrt(a, p):
    a %= p
    if a == 0:
        return 0
    if p == 2:
        return a
    assert pow(a, (p - 1) // 2, p) == 1, f"{a} is not a QR mod {p}"
    if p % 4 == 3:
        return pow(a, (p + 1) // 4, p)
    # Tonelli-Shanks
    q = p - 1
    s = 0
    while q % 2 == 0:
        q //= 2
        s += 1
    z = 2
    while pow(z, (p - 1) // 2, p) != p - 1:
        z += 1
    m = s
    c = pow(z, q, p)
    t = pow(a, q, p)
    r = pow(a, (q + 1) // 2, p)
    while t != 1:
        i = 1
        t2 = (t * t) % p
        while t2 != 1:
            t2 = (t2 * t2) % p
            i += 1
        b = pow(c, 1 << (m - i - 1), p)
        m = i
        c = (b * b) % p
        t = (t * c) % p
        r = (r * b) % p
    assert (r * r) % p == a
    return r


def _poly_mul_fp(A, B, p):
    res = [0] * (len(A) + len(B) - 1)
    for i, a in enumerate(A):
        for j, b in enumerate(B):
            res[i + j] = (res[i + j] + a * b) % p
    return res


def _poly_sqrt_fp(F, p):
    F = F[:]
    while len(F) > 1 and F[-1] == 0:
        F.pop()
    assert len(F) % 2 == 1, f"Even degree expected for poly_sqrt, got deg {len(F)-1}"
    d = (len(F) - 1) // 2
    D = [0] * (d + 1)
    D[d] = _mod_sqrt(F[2 * d], p)
    inv_2Dd = pow((2 * D[d]) % p, p - 2, p)
    for k in range(d - 1, -1, -1):
        s = 0
        for i in range(k + 1, d):
            j = d + k - i
            if k < j < d:
                s = (s + D[i] * D[j]) % p
        D[k] = ((F[d + k] - s) * inv_2Dd) % p
    prod = _poly_mul_fp(D, D, p)
    while len(prod) > 1 and prod[-1] == 0:
        prod.pop()
    assert prod == F, "Polynomial is not a perfect square"
    return D


def solve_erased_stripes(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    card = obs_map["card.json"]["json"]
    m_ans = re.search(r"the (\d+) ASCII bytes at zero-based offset (\d+)", spec)
    assert m_ans, f"Cannot parse answer format from spec: {spec}"
    ans_len, ans_off = int(m_ans.group(1)), int(m_ans.group(2))

    data_lanes = card["data_lanes"]
    block_bytes = card["block_bytes"]
    num_stripes = card["stripes"]
    total_lanes = data_lanes + 1

    stripes = {}  # stripe_idx -> {lane: bytes}
    for name, obs in obs_map.items():
        if name == "card.json":
            continue
        raw = base64.b64decode(obs["base64"])
        if len(raw) != 2 + 1 + block_bytes + 4:
            continue
        crc_stored = struct.unpack(">I", raw[-4:])[0]
        if (zlib.crc32(raw[:-4]) & 0xFFFFFFFF) != crc_stored:
            continue
        st_idx, lane = struct.unpack(">HB", raw[:3])
        blk = raw[3 : 3 + block_bytes]
        stripes.setdefault(st_idx, {})[lane] = blk

    stream = bytearray()
    for st_idx in range(num_stripes):
        lanes = stripes[st_idx]
        missing = [l for l in range(total_lanes) if l not in lanes]
        if len(missing) == 1:
            ml = missing[0]
            rec = bytearray(block_bytes)
            for l, blk in lanes.items():
                for i in range(block_bytes):
                    rec[i] ^= blk[i]
            lanes[ml] = bytes(rec)
        assert all(l in lanes for l in range(data_lanes)), f"Stripe {st_idx} missing multiple lanes"
        for l in range(data_lanes):
            stream.extend(lanes[l])

    size = card["size"]
    assert all(b == 0 for b in stream[size:]), "Nonzero trailing padding in Erased Stripes"
    payload = bytes(stream[:size])
    assert hashlib.sha256(payload).hexdigest() == card["archive_sha256"], "Erased Stripes sha256 mismatch"
    return payload[ans_off : ans_off + ans_len].decode("ascii")


def solve_parity_cathedral(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["paired-shares.json"]["json"]
    p = data["modulus"]
    deg = data["degree_each"]
    bad_pairs = data["bad_pairs"]
    rows = [r for r in data["rows"] if r["unordered_pair"] is not None]

    xs = [r["x"] for r in rows]
    sums = [(r["unordered_pair"][0] + r["unordered_pair"][1]) % p for r in rows]
    prods = [(r["unordered_pair"][0] * r["unordered_pair"][1]) % p for r in rows]

    S = bw_decode_fp(xs, sums, deg, p)
    assert S is not None, "BW failed on sum poly"
    M = bw_decode_fp(xs, prods, 2 * deg, p)
    assert M is not None, "BW failed on prod poly"

    S2 = _poly_mul_fp(S, S, p)
    n_disc = max(len(S2), len(M))
    disc = [((S2[i] if i < len(S2) else 0) - 4 * (M[i] if i < len(M) else 0)) % p for i in range(n_disc)]
    D = _poly_sqrt_fp(disc, p)
    if len(D) < deg + 1:
        D = D + [0] * (deg + 1 - len(D))

    inv2 = pow(2, p - 2, p)
    P = [((s + d) * inv2) % p for s, d in zip(S, D)]
    Q = [((s - d) * inv2) % p for s, d in zip(S, D)]
    if Q < P:
        P, Q = Q, P

    def peval(poly, x):
        r = 0
        for c in reversed(poly):
            r = (r * x + c) % p
        return r

    bad_xs = []
    for r in rows:
        x = r["x"]
        u, v = r["unordered_pair"]
        pv, qv = peval(P, x), peval(Q, x)
        if {u % p, v % p} != {pv, qv} or (u + v) % p != (pv + qv) % p or (u * v) % p != (pv * qv) % p:
            bad_xs.append(x)
    assert len(bad_xs) == bad_pairs, f"Expected {bad_pairs} bad pairs, got {len(bad_xs)}"
    bad_xs.sort()

    p_str = ",".join(str(c) for c in P)
    q_str = ",".join(str(c) for c in Q)
    b_str = ",".join(str(x) for x in bad_xs)
    return f"{p_str}|{q_str}|{b_str}"


def solve_calibration_film(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    card = obs_map["card.json"]["json"]
    m_ans = re.search(r"the (\d+) ASCII bytes at zero-based offset (\d+)", spec)
    assert m_ans, f"Cannot parse answer format from spec: {spec}"
    ans_len, ans_off = int(m_ans.group(1)), int(m_ans.group(2))

    raw = base64.b64decode(obs_map["film.ppm"]["base64"])
    # Parse PPM header (P6 or P3)
    i = 0
    tokens = []
    while len(tokens) < 4:
        while i < len(raw) and raw[i] in b" \t\r\n":
            i += 1
        if raw[i : i + 1] == b"#":
            while i < len(raw) and raw[i] != ord("\n"):
                i += 1
            continue
        j = i
        while j < len(raw) and raw[j] not in b" \t\r\n#":
            j += 1
        tokens.append(raw[i:j].decode("ascii"))
        i = j
    magic, w_s, h_s, maxval_s = tokens
    w, h = int(w_s), int(h_s)
    assert w == card["width"] and h == card["height"]
    if magic == "P6":
        # Skip single whitespace byte after maxval
        i += 1
        pix_data = raw[i:]
        assert len(pix_data) == w * h * 3, f"PPM P6 length mismatch {len(pix_data)} vs {w*h*3}"
        reds = [[pix_data[(y * w + x) * 3] for x in range(w)] for y in range(h)]
    elif magic == "P3":
        vals = [int(t) for t in raw[i:].decode("ascii").split()]
        reds = [[vals[(y * w + x) * 3] for x in range(w)] for y in range(h)]
    else:
        raise ValueError(f"Unsupported PPM magic: {magic}")

    # Build red -> nibble mapping (nearest prototype)
    protos = [(sum(c["samples"]) / len(c["samples"]), c["nibble"]) for c in card["calibration"]]
    r_to_nib = [min(protos, key=lambda pr: abs(pr[0] - r))[1] for r in range(256)]

    shifts = card["row_left_shifts"]
    nibbles = []
    for y in range(h):
        row = reds[y]
        s = shifts[y] % w
        orig = row[-s:] + row[:-s] if s else row
        for r in orig:
            nibbles.append(r_to_nib[r])

    size = card["size"]
    out = bytearray(size)
    for k in range(size):
        out[k] = (nibbles[2 * k] << 4) | nibbles[2 * k + 1]
    assert hashlib.sha256(out).hexdigest() == card["archive_sha256"], "Calibration Film sha256 mismatch"
    return out[ans_off : ans_off + ans_len].decode("ascii")


def solve_reservoir_relay(cg):
    from collections import deque

    obs_map = load_obs_map(cg)
    data = obs_map["reservoir.json"]["json"]
    N = data["nodes"]
    demand = data["demand"]
    edges_in = data["edges"]
    src, snk = 0, N - 1

    # Build residual graph: adj[u] = list of [v, cap, cost, rev_idx, orig_edge_idx]
    adj = [[] for _ in range(N)]
    fwd_refs = []  # (id, u, idx_in_adj_u, orig_cap)
    for eid, u, v, cap, cost in edges_in:
        idx_u = len(adj[u])
        idx_v = len(adj[v])
        adj[u].append([v, cap, cost, idx_v])
        adj[v].append([u, 0, -cost, idx_u])
        fwd_refs.append((eid, u, idx_u, cap))

    total_flow = 0
    total_cost = 0
    INF = 10**30

    while total_flow < demand:
        dist = [INF] * N
        parent_v = [-1] * N
        parent_e = [-1] * N
        in_q = [False] * N
        dist[src] = 0
        q = deque([src])
        in_q[src] = True
        while q:
            u = q.popleft()
            in_q[u] = False
            du = dist[u]
            for ei, (v, cap, cost, _) in enumerate(adj[u]):
                if cap > 0 and du + cost < dist[v]:
                    dist[v] = du + cost
                    parent_v[v] = u
                    parent_e[v] = ei
                    if not in_q[v]:
                        q.append(v)
                        in_q[v] = True
        assert dist[snk] < INF, f"Cannot route full demand: {total_flow}/{demand}"
        # Augment along shortest path
        push = demand - total_flow
        cur = snk
        while cur != src:
            pu = parent_v[cur]
            pe = parent_e[cur]
            push = min(push, adj[pu][pe][1])
            cur = pu
        cur = snk
        while cur != src:
            pu = parent_v[cur]
            pe = parent_e[cur]
            rev = adj[pu][pe][3]
            adj[pu][pe][1] -= push
            adj[cur][rev][1] += push
            cur = pu
        total_flow += push
        total_cost += push * dist[snk]

    used = []
    for eid, u, idx_u, orig_cap in fwd_refs:
        flow = orig_cap - adj[u][idx_u][1]
        if flow > 0:
            used.append((eid, flow))
    used.sort(key=lambda x: x[0])
    return f"{total_cost}|{','.join(f'{eid}:{fl}' for eid, fl in used)}"


def solve_projection_calc(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["projection.json"]["json"]
    W = data["width"]
    H = data["height"]
    N = W * H
    max_cell = data["max_cell"]
    row_totals = data["row_totals"]
    col_totals = data["column_totals"]
    meas = data["measurements"]
    faults = data["faults"]

    # Build exact trusted equations: H row totals + (W-1) independent col totals
    base_rows = []
    base_rhs = []
    for r in range(H):
        row = [0] * N
        for c in range(W):
            row[r * W + c] = 1
        base_rows.append(row)
        base_rhs.append(row_totals[r])
    for c in range(W - 1):
        row = [0] * N
        for r in range(H):
            row[r * W + c] = 1
        base_rows.append(row)
        base_rhs.append(col_totals[c])

    need_extra = N - len(base_rows)
    P = 1000000007
    rng = random.Random(2026)

    def check_grid(vals):
        if not all(0 <= v <= max_cell for v in vals):
            return None
        for r in range(H):
            if sum(vals[r * W + c] for c in range(W)) != row_totals[r]:
                return None
        for c in range(W):
            if sum(vals[r * W + c] for r in range(H)) != col_totals[c]:
                return None
        bad_ids = []
        for m in meas:
            if sum(a * b for a, b in zip(m["mask"], vals)) != m["reading"]:
                bad_ids.append(m["id"])
                if len(bad_ids) > faults:
                    return None
        if len(bad_ids) == faults:
            return sorted(bad_ids)
        return None

    # Method 1: Fast RANSAC mod prime
    if len(meas) >= need_extra:
        for _ in range(1500):
            sub = rng.sample(meas, need_extra)
            rows = base_rows + [m["mask"] for m in sub]
            rhs = base_rhs + [m["reading"] for m in sub]
            sol = _solve_lin_mod(rows, rhs, P)
            if sol is None:
                continue
            bad_ids = check_grid(sol)
            if bad_ids is not None:
                return f"{''.join(str(v) for v in sol)}|{','.join(bad_ids)}"

    # Method 2: Fallback MILP with indicator variables for faults
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp

    M = len(meas)
    # Variables: x_0..x_{N-1} in [0..max_cell], z_0..z_{M-1} in {0,1} (1 = faulty)
    nvars = N + M
    lb_v = np.zeros(nvars)
    ub_v = np.array([max_cell] * N + [1] * M, dtype=float)
    integrality = np.ones(nvars, dtype=int)

    A_list, l_list, u_list = [], [], []
    for row, rhs in zip(base_rows, base_rhs):
        A_list.append(row + [0] * M)
        l_list.append(rhs)
        u_list.append(rhs)
    # sum(z) == faults
    A_list.append([0] * N + [1] * M)
    l_list.append(faults)
    u_list.append(faults)
    # For each measurement: -BigM * z_i <= mask.x - reading <= BigM * z_i
    for i, m in enumerate(meas):
        bigM = max_cell * sum(abs(v) for v in m["mask"]) + abs(m["reading"]) + 10
        # mask.x - bigM * z_i <= reading
        r1 = list(m["mask"]) + [0] * M
        r1[N + i] = -bigM
        A_list.append(r1)
        l_list.append(-np.inf)
        u_list.append(m["reading"])
        # mask.x + bigM * z_i >= reading
        r2 = list(m["mask"]) + [0] * M
        r2[N + i] = bigM
        A_list.append(r2)
        l_list.append(m["reading"])
        u_list.append(np.inf)

    res = milp(
        c=np.zeros(nvars),
        integrality=integrality,
        bounds=Bounds(lb_v, ub_v),
        constraints=LinearConstraint(np.array(A_list, dtype=float), np.array(l_list, dtype=float), np.array(u_list, dtype=float)),
    )
    assert res.success, f"Projection Calc MILP failed: {res.message}"
    sol = [int(round(v)) for v in res.x[:N]]
    bad_ids = check_grid(sol)
    assert bad_ids is not None, "MILP solution failed check"
    return f"{''.join(str(v) for v in sol)}|{','.join(bad_ids)}"


def solve_unglossed_register(cg):
    obs_map = load_obs_map(cg)
    lex = obs_map["compound-lexicon.json"]["json"]
    insc = obs_map["long-inscription.json"]["json"]

    min_len = lex["minimum_lexeme_length"]
    max_len = lex["maximum_lexeme_length"]
    symbols = lex["symbols"]
    examples = lex["examples"]

    # Initialize candidate sets for each symbol from prefixes/suffixes/substrings of examples
    cands = {s: None for s in symbols}
    for ex in examples:
        g = ex["gloss"]
        e = ex["encoded"]
        s0 = g[0]
        prefs = {e[:L] for L in range(min_len, min(max_len, len(e)) + 1)}
        cands[s0] = prefs if cands[s0] is None else (cands[s0] & prefs)
        s_last = g[-1]
        suffs = {e[-L:] for L in range(min_len, min(max_len, len(e)) + 1)}
        cands[s_last] = suffs if cands[s_last] is None else (cands[s_last] & suffs)

    # For any symbol that never appeared first or last, collect all substrings of len min_len..max_len
    for s in symbols:
        if cands[s] is None:
            sub_inter = None
            for ex in examples:
                if s in ex["gloss"]:
                    e = ex["encoded"]
                    subs = {e[i : i + L] for L in range(min_len, max_len + 1) for i in range(len(e) - L + 1)}
                    sub_inter = subs if sub_inter is None else (sub_inter & subs)
            cands[s] = sub_inter if sub_inter is not None else set()

    def propagate(cur_cands):
        cur = {s: set(v) for s, v in cur_cands.items()}
        changed = True
        while changed:
            changed = False
            # 1. Prefix-free propagation from singleton symbols
            fixed = {s: next(iter(v)) for s, v in cur.items() if len(v) == 1}
            if any(len(v) == 0 for v in cur.values()):
                return None
            # Check fixed are mutually prefix-free
            fvals = list(fixed.values())
            for i in range(len(fvals)):
                for j in range(i + 1, len(fvals)):
                    if fvals[i].startswith(fvals[j]) or fvals[j].startswith(fvals[i]):
                        return None
            for s, v in cur.items():
                if s in fixed:
                    continue
                to_rem = set()
                for w in v:
                    for fs, fw in fixed.items():
                        if w.startswith(fw) or fw.startswith(w):
                            to_rem.add(w)
                            break
                if to_rem:
                    v -= to_rem
                    if not v:
                        return None
                    changed = True

            # 2. Example arc-consistency
            for ex in examples:
                g = ex["gloss"]
                e = ex["encoded"]
                k = len(g)
                # Find all valid decompositions of e into k parts matching cur[g[i]]
                # Keep track of supported strings for each position i
                supp = [set() for _ in range(k)]

                def dfs_ex(idx, pos, chosen):
                    if idx == k:
                        if pos == len(e):
                            for ci, cw in enumerate(chosen):
                                supp[ci].add(cw)
                        return
                    rem_syms = k - idx - 1
                    rem_chars = len(e) - pos
                    if rem_chars < (rem_syms + 1) * min_len or rem_chars > (rem_syms + 1) * max_len:
                        return
                    sym = g[idx]
                    for L in range(min_len, min(max_len, rem_chars) + 1):
                        w = e[pos : pos + L]
                        if w in cur[sym]:
                            # Consistency if same symbol repeats in gloss
                            ok_rep = True
                            for pi, pw in enumerate(chosen):
                                if g[pi] == sym and pw != w:
                                    ok_rep = False
                                    break
                                if g[pi] != sym and (pw.startswith(w) or w.startswith(pw)):
                                    ok_rep = False
                                    break
                            if ok_rep:
                                chosen.append(w)
                                dfs_ex(idx + 1, pos + L, chosen)
                                chosen.pop()

                dfs_ex(0, 0, [])
                for ci, sym in enumerate(g):
                    if not supp[ci]:
                        return None
                    if len(supp[ci]) < len(cur[sym]):
                        cur[sym] &= supp[ci]
                        if not cur[sym]:
                            return None
                        changed = True
        return cur

    solutions = []

    def search(cur):
        if len(solutions) >= 2:
            return
        cur = propagate(cur)
        if cur is None:
            return
        unresolved = [s for s in symbols if len(cur[s]) > 1]
        if not unresolved:
            solutions.append({s: next(iter(cur[s])) for s in symbols})
            return
        pick = min(unresolved, key=lambda s: len(cur[s]))
        for w in sorted(cur[pick]):
            nxt = {s: set(v) for s, v in cur.items()}
            nxt[pick] = {w}
            search(nxt)

    search(cands)
    assert len(solutions) == 1, f"Expected 1 Unglossed Register lexicon, got {len(solutions)}"
    mapping = solutions[0]
    rev_map = {w: s for s, w in mapping.items()}

    # Decode long inscription
    enc = insc["encoded"]
    decoded = []
    pos = 0
    while pos < len(enc):
        matched = False
        for L in range(min_len, max_len + 1):
            w = enc[pos : pos + L]
            if w in rev_map:
                decoded.append(rev_map[w])
                pos += L
                matched = True
                break
        assert matched, f"Failed to decode long inscription at pos {pos}"
    assert len(decoded) == insc["symbol_count"], f"Symbol count mismatch: {len(decoded)} vs {insc['symbol_count']}"
    msg = "".join(decoded)
    assert (zlib.crc32(msg.encode("ascii")) & 0xFFFFFFFF) == insc["crc32"], "Unglossed Register CRC32 mismatch"
    lexemes = ",".join(mapping[s] for s in symbols)
    return f"{msg}|{lexemes}"


def solve_interaction_ghost(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["samples.json"]["json"]
    F = data["features"]
    bound = data["bound"]
    corrupt = data["corrupt_rows"]
    rows = data["rows"]
    n_rows = len(rows)
    n_vars = 1 + F + 1  # intercept + F linear + 1 interaction
    P = 1000000007
    rng = random.Random(31415)

    matches = []
    for i in range(F):
        for j in range(i + 1, F):
            # Precompute design rows
            X = [[1] + r["features"] + [r["features"][i] * r["features"][j]] for r in rows]
            Y = [r["output"] for r in rows]
            found = None
            for _ in range(400):
                idxs = rng.sample(range(n_rows), n_vars)
                sol = _solve_lin_mod([X[k] for k in idxs], [Y[k] for k in idxs], P)
                if sol is None:
                    continue
                coeffs = [v - P if v > P // 2 else v for v in sol]
                if coeffs[-1] == 0 or not all(-bound <= c <= bound for c in coeffs):
                    continue
                bad_ids = []
                for k in range(n_rows):
                    pred = sum(a * b for a, b in zip(coeffs, X[k]))
                    if pred != Y[k]:
                        bad_ids.append(rows[k]["id"])
                        if len(bad_ids) > corrupt:
                            break
                if len(bad_ids) == corrupt:
                    found = (i, j, coeffs, sorted(bad_ids))
                    break
            if found is not None:
                matches.append(found)
    assert len(matches) == 1, f"Expected 1 Interaction Ghost model, got {len(matches)}"
    i, j, coeffs, bad_ids = matches[0]
    return f"{i},{j}|{','.join(str(c) for c in coeffs)}|{','.join(bad_ids)}"


def solve_frozen_recurrence(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["recurrence.json"]["json"]
    p = data["modulus"]
    order = data["order"]
    traces = data["traces"]
    term_seed = data["terminal_seed"]
    fcnt = data["forecast_count"]

    # First post-seed value tr[order] depends only on exact seed tr[0..order-1], newest first: tr[order-1], ..., tr[0]
    X = [list(reversed(tr[:order])) for tr in traces]
    Y = [tr[order] for tr in traces]
    n_tr = len(traces)
    rng = random.Random(271828)

    def check_coeffs(cs):
        for tr in traces:
            hist = list(tr[:order])
            mismatches = 0
            for t in range(order, len(tr)):
                nxt = sum(cs[k] * hist[-1 - k] for k in range(order)) % p
                hist.append(nxt)
                if nxt != tr[t]:
                    mismatches += 1
                    if mismatches > 1:
                        return False
            if mismatches != 1:
                return False
        return True

    coeffs = None
    for _ in range(1000):
        idxs = rng.sample(range(n_tr), order)
        sol = _solve_lin_mod([X[k] for k in idxs], [Y[k] for k in idxs], p)
        if sol is None:
            continue
        if check_coeffs(sol):
            coeffs = sol
            break
    assert coeffs is not None, "Failed to recover Frozen Recurrence"

    hist = list(term_seed)
    forecast = []
    for _ in range(fcnt):
        nxt = sum(coeffs[k] * hist[-1 - k] for k in range(order)) % p
        hist.append(nxt)
        forecast.append(nxt)
    return f"{','.join(str(c) for c in coeffs)}|{','.join(str(v) for v in forecast)}"


def solve_archive_of_echoes(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    card = obs_map["directory-card.json"]["json"]
    num_blocks = card["blocks"]
    term_crc = card["terminal_crc32"]
    target_sha = card["archive_sha256"]

    m_mul = re.search(r"ordinal\*(\d+)", spec)
    assert m_mul, f"Cannot parse ordinal multiplier: {spec}"
    ord_mul = int(m_mul.group(1))
    m_mod = re.search(r"position modulo (\d+)", spec)
    assert m_mod, f"Cannot parse ordinal modulo: {spec}"
    ord_mod = int(m_mod.group(1))

    # Parse every fragment under both Revision A and Revision B
    # Edge: (ordinal, parent_tag) -> list of (frag_name, crc, pt_bytes)
    by_ord_parent = {}
    for name, obs in obs_map.items():
        if name == "directory-card.json":
            continue
        raw = base64.b64decode(obs["base64"])
        if len(raw) < 8:
            continue
        payload = raw[8:]
        # Revision A: LE parent_tag:u8, ordinal:u8, payload_length:u16, plaintext_crc32:u32; pairs (count, value)
        # Revision B: BE plaintext_crc32:u32, ordinal:u8, parent_tag:u8, payload_length:u16; pairs (value, count)
        candidates = [
            ("A", *struct.unpack("<BBHI", raw[:8])),
            ("B", raw[5], raw[4], struct.unpack(">H", raw[6:8])[0], struct.unpack(">I", raw[:4])[0]),
        ]
        for rev, ptag, ordinal, plen, pcrc in candidates:
            if plen != len(payload) or plen % 2 != 0 or ordinal >= ord_mod:
                continue
            mask = (ptag ^ (ordinal * ord_mul)) & 0xFF
            unw = bytes(b ^ mask for b in payload)
            # Expand RLE
            deltas = bytearray()
            ok = True
            for i in range(0, plen, 2):
                if rev == "A":
                    cnt, val = unw[i], unw[i + 1]
                else:
                    val, cnt = unw[i], unw[i + 1]
                if cnt == 0:
                    ok = False
                    break
                deltas.extend([val] * cnt)
            if not ok:
                continue
            # Undo XOR-delta
            pt = bytearray(len(deltas))
            prev = 0
            for i, d in enumerate(deltas):
                pbyte = d ^ prev
                pt[i] = pbyte
                prev = pbyte
            pt_bytes = bytes(pt)
            if (zlib.crc32(pt_bytes) & 0xFFFFFFFF) != pcrc:
                continue
            by_ord_parent.setdefault((ordinal, ptag), []).append((name, pcrc, pt_bytes))

    # Backward DP: reachable[(pos, ptag)] = True if there is a chain from pos..num_blocks-1 ending with term_crc
    reachable = {}
    last_pos = num_blocks - 1
    last_ord = last_pos % ord_mod
    for (o, ptag), items in by_ord_parent.items():
        if o == last_ord:
            for name, crc, _ in items:
                if crc == term_crc:
                    reachable[(last_pos, ptag)] = True
    for pos in range(last_pos - 1, -1, -1):
        o = pos % ord_mod
        for (oo, ptag), items in by_ord_parent.items():
            if oo != o:
                continue
            for name, crc, _ in items:
                if reachable.get((pos + 1, crc & 0xFF)):
                    reachable[(pos, ptag)] = True
                    break

    assert reachable.get((0, 0)), "No reachable chain from (0, 0) to terminal_crc32"

    found = []

    def dfs(pos, ptag, used_names, parts):
        if pos == num_blocks:
            full = b"".join(parts)
            if hashlib.sha256(full).hexdigest() == target_sha:
                found.append(full)
            return
        o = pos % ord_mod
        for name, crc, pt_bytes in by_ord_parent.get((o, ptag), []):
            if name in used_names:
                continue
            if pos == last_pos:
                if crc != term_crc:
                    continue
            else:
                if not reachable.get((pos + 1, crc & 0xFF)):
                    continue
            used_names.add(name)
            parts.append(pt_bytes)
            dfs(pos + 1, crc & 0xFF, used_names, parts)
            parts.pop()
            used_names.remove(name)

    dfs(0, 0, set(), [])
    assert len(found) == 1, f"Expected 1 valid Echoes archive, found {len(found)}"
    return found[0].decode("ascii")


def _poly_gcd_fp(A, B, p):
    def trim(X):
        X = X[:]
        while len(X) > 1 and X[-1] == 0:
            X.pop()
        return X

    def divmod_fp(X, Y):
        X, Y = trim(X), trim(Y)
        if len(X) < len(Y) or Y == [0]:
            return [0], X
        q = [0] * (len(X) - len(Y) + 1)
        inv_y = pow(Y[-1], p - 2, p)
        for i in range(len(X) - len(Y), -1, -1):
            c = (X[i + len(Y) - 1] * inv_y) % p
            q[i] = c
            for j in range(len(Y)):
                X[i + j] = (X[i + j] - c * Y[j]) % p
        return trim(q), trim(X)

    A, B = trim(A), trim(B)
    while B != [0]:
        _, R = divmod_fp(A, B)
        A, B = B, R
    if A[-1] != 0:
        iv = pow(A[-1], p - 2, p)
        A = [(c * iv) % p for c in A]
    return A, divmod_fp


def solve_rational_refraction(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["fractional.json"]["json"]
    p = data["prime"]
    dn = data["numerator_degree"]
    dd = data["denominator_degree"]
    faults = data["faults"]
    rows = data["rows"]

    def peval(poly, x):
        r = 0
        for c in reversed(poly):
            r = (r * x + c) % p
        return r

    def verify_rat(N_poly, D_poly):
        # Pad / check exact degrees and monic D
        while len(N_poly) < dn + 1:
            N_poly.append(0)
        while len(D_poly) < dd + 1:
            D_poly.append(0)
        if len(N_poly) != dn + 1 or len(D_poly) != dd + 1:
            return None
        if N_poly[dn] == 0 or D_poly[dd] == 0:
            return None
        inv_d = pow(D_poly[dd], p - 2, p)
        N_poly = [(c * inv_d) % p for c in N_poly]
        D_poly = [(c * inv_d) % p for c in D_poly]
        bad_xs = []
        for x, y in rows:
            dv = peval(D_poly, x)
            if dv == 0:
                return None
            nv = peval(N_poly, x)
            if (nv * pow(dv, p - 2, p)) % p != y:
                bad_xs.append(x)
                if len(bad_xs) > faults:
                    return None
        if len(bad_xs) == faults:
            return N_poly, D_poly, sorted(bad_xs)
        return None

    # Method 1: Generalized Berlekamp-Welch: P(x) - y*Q(x) = 0 with deg(P)=dn+e, Q monic of deg dd+e
    n_rows = len(rows)
    for err in range(faults, -1, -1):
        np_c = dn + err + 1
        nq_c = dd + err  # Q is monic, leading coeff 1
        ncols = np_c + nq_c
        if n_rows < ncols:
            continue
        M_rows = []
        M_rhs = []
        for x, y in rows:
            r = []
            xp = 1
            for _ in range(np_c):
                r.append(xp)
                xp = (xp * x) % p
            xp = 1
            for _ in range(nq_c):
                r.append((-y * xp) % p)
                xp = (xp * x) % p
            M_rows.append(r)
            M_rhs.append((y * pow(x, dd + err, p)) % p)
        sol = _solve_lin_mod(M_rows, M_rhs, p)
        if sol is None:
            continue
        P_poly = sol[:np_c]
        Q_poly = sol[np_c:] + [1]
        G, divmod_fp = _poly_gcd_fp(P_poly, Q_poly, p)
        N_poly, rem1 = divmod_fp(P_poly, G)
        D_poly, rem2 = divmod_fp(Q_poly, G)
        if rem1 == [0] and rem2 == [0]:
            res = verify_rat(N_poly, D_poly)
            if res is not None:
                N_ok, D_ok, bad_xs = res
                return f"{','.join(str(c) for c in N_ok)}|{','.join(str(c) for c in D_ok)}|{','.join(str(x) for x in bad_xs)}"

    # Method 2: RANSAC on dn + dd + 1 equations
    rng = random.Random(161803)
    k = dn + dd + 1
    for _ in range(5000):
        sub = rng.sample(rows, k)
        M_rows = []
        M_rhs = []
        for x, y in sub:
            r = [pow(x, i, p) for i in range(dn + 1)] + [(-y * pow(x, j, p)) % p for j in range(dd)]
            M_rows.append(r)
            M_rhs.append((y * pow(x, dd, p)) % p)
        sol = _solve_lin_mod(M_rows, M_rhs, p)
        if sol is None:
            continue
        res = verify_rat(sol[: dn + 1], sol[dn + 1 :] + [1])
        if res is not None:
            N_ok, D_ok, bad_xs = res
            return f"{','.join(str(c) for c in N_ok)}|{','.join(str(c) for c in D_ok)}|{','.join(str(x) for x in bad_xs)}"

    raise RuntimeError("Failed to recover Rational Refraction")


def solve_interference_spectrum(cg):
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp

    obs_map = load_obs_map(cg)
    data = obs_map["spectrum-graph.json"]["json"]
    edges = data["edges"]
    costs = data["costs"]
    n = len(costs)
    K = len(costs[0])
    nvars = n * K

    c_obj = np.array([costs[v][ch] for v in range(n) for ch in range(K)], dtype=float)
    A_rows = []
    lbs = []
    ubs = []
    # Each vertex picks exactly 1 channel
    for v in range(n):
        row = [0.0] * nvars
        for ch in range(K):
            row[v * K + ch] = 1.0
        A_rows.append(row)
        lbs.append(1.0)
        ubs.append(1.0)
    # Adjacent vertices cannot share a channel
    for u, v in edges:
        for ch in range(K):
            row = [0.0] * nvars
            row[u * K + ch] = 1.0
            row[v * K + ch] = 1.0
            A_rows.append(row)
            lbs.append(-np.inf)
            ubs.append(1.0)

    A_mat = np.array(A_rows, dtype=float)
    lb_arr = np.array(lbs, dtype=float)
    ub_arr = np.array(ubs, dtype=float)
    integrality = np.ones(nvars, dtype=int)

    res = milp(
        c=c_obj,
        integrality=integrality,
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(A_mat, lb_arr, ub_arr),
    )
    assert res.success, f"Interference Spectrum MILP failed: {res.message}"
    sol_x = [int(round(v)) for v in res.x]
    assign = [max(range(K), key=lambda ch: sol_x[v * K + ch]) for v in range(n)]
    opt_cost = sum(costs[v][assign[v]] for v in range(n))
    for u, v in edges:
        assert assign[u] != assign[v]

    # Check if there is another optimal solution
    A_opt = np.vstack([A_mat, c_obj.reshape(1, -1)])
    lb_opt = np.concatenate([lb_arr, [opt_cost - 0.5]])
    ub_opt = np.concatenate([ub_arr, [opt_cost + 0.5]])

    cut = np.array([[1.0 if sol_x[i] == 1 else 0.0 for i in range(nvars)]])
    r2 = milp(
        c=np.zeros(nvars),
        integrality=integrality,
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(np.vstack([A_opt, cut]), np.concatenate([lb_opt, [-np.inf]]), np.concatenate([ub_opt, [n - 0.5]])),
    )
    if r2.success:
        # Lexicographic minimization vertex by vertex
        lb_v = np.zeros(nvars)
        ub_v = np.ones(nvars)
        lex_assign = []
        for v in range(n):
            picked = None
            for ch in range(K):
                lb_t = lb_v.copy()
                ub_t = ub_v.copy()
                for c2 in range(K):
                    if c2 == ch:
                        lb_t[v * K + c2] = 1.0
                    else:
                        ub_t[v * K + c2] = 0.0
                rt = milp(
                    c=np.zeros(nvars),
                    integrality=integrality,
                    bounds=Bounds(lb_t, ub_t),
                    constraints=LinearConstraint(A_opt, lb_opt, ub_opt),
                )
                if rt.success:
                    lb_v, ub_v = lb_t, ub_t
                    picked = ch
                    break
            assert picked is not None
            lex_assign.append(picked)
        assign = lex_assign

    return f"{opt_cost}|{''.join(str(c) for c in assign)}"


def _solve_gf2(row_masks, rhs_bits, nvars):
    # Each row is an int bitmask of length nvars + 1 (bit nvars is rhs)
    M = [((row_masks[i]) | (rhs_bits[i] << nvars)) for i in range(len(row_masks))]
    for col in range(nvars):
        bit = 1 << col
        piv = None
        for r in range(col, len(M)):
            if M[r] & bit:
                piv = r
                break
        if piv is None:
            return None
        if piv != col:
            M[col], M[piv] = M[piv], M[col]
        pv = M[col]
        for r in range(len(M)):
            if r != col and (M[r] & bit):
                M[r] ^= pv
    # Check remaining rows for inconsistency
    for r in range(nvars, len(M)):
        if M[r] != 0:
            return None
    sol = 0
    for col in range(nvars):
        if (M[col] >> nvars) & 1:
            sol |= 1 << col
    return sol


def _inv_gf2_mat(rows, W):
    # rows[j] is W-bit mask of row j of A
    M = [(rows[j] | (1 << (W + j))) for j in range(W)]
    for col in range(W):
        bit = 1 << col
        piv = None
        for r in range(col, W):
            if M[r] & bit:
                piv = r
                break
        assert piv is not None, "GF(2) matrix not invertible"
        if piv != col:
            M[col], M[piv] = M[piv], M[col]
        pv = M[col]
        for r in range(W):
            if r != col and (M[r] & bit):
                M[r] ^= pv
    return [(M[r] >> W) for r in range(W)]


def solve_binary_lattice(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["binary-calibration.json"]["json"]
    W = data["width"]
    traces = data["traces"]
    capture = data["capture"]
    max_f = data["max_faults_per_output_bit"]
    n_tr = len(traces)

    # Augmented input vectors: bits 0..W-1 are x, bit W is constant 1
    aug_x = [x | (1 << W) for x, _ in traces]
    rng = random.Random(424242)
    A_rows = []
    b_mask = 0

    for j in range(W):
        ys = [(y >> j) & 1 for _, y in traces]
        found_sol = None
        for _ in range(4000):
            idxs = rng.sample(range(n_tr), W + 1)
            sol = _solve_gf2([aug_x[i] for i in idxs], [ys[i] for i in idxs], W + 1)
            if sol is None:
                continue
            bad = 0
            for i in range(n_tr):
                if ((aug_x[i] & sol).bit_count() & 1) != ys[i]:
                    bad += 1
                    if bad > max_f:
                        break
            if bad <= max_f:
                found_sol = sol
                break
        assert found_sol is not None, f"Failed GF(2) RANSAC on output bit {j}"
        A_rows.append(found_sol & ((1 << W) - 1))
        if (found_sol >> W) & 1:
            b_mask |= 1 << j

    A_inv = _inv_gf2_mat(A_rows, W)
    hex_digits = (W + 3) // 4
    out_hex = []
    for y in capture:
        yb = y ^ b_mask
        x = 0
        for i in range(W):
            if (A_inv[i] & yb).bit_count() & 1:
                x |= 1 << i
        out_hex.append(f"{x:0{hex_digits}x}")
    return ",".join(out_hex)


def solve_clockwork_oracle(cg):
    import itertools

    obs_map = load_obs_map(cg)
    cal = obs_map["calibration.json"]["json"]
    prog = obs_map["program.json"]["json"]
    R = cal["registers"]
    traces = cal["compound_traces"]

    parsed_tr = [
        (bytes.fromhex(t["before"]), t["instructions"], bytes.fromhex(t["exported_after"]))
        for t in traces
    ]

    # Step 1: recover perm[slot] = canonical_idx
    # For any trace where canonical idx i does NOT appear as operand a or b, after[i] == before[i] guaranteed!
    perm = []
    for slot in range(R):
        cands = []
        for i in range(R):
            ok = True
            checks = 0
            for bef, instrs, exp_aft in parsed_tr:
                touched = False
                for _, a, b in instrs:
                    if a == i or b == i:
                        touched = True
                        break
                if not touched:
                    checks += 1
                    if exp_aft[slot] != bef[i]:
                        ok = False
                        break
            if ok and checks > 0:
                cands.append(i)
        assert len(cands) == 1, f"Ambiguous register bus perm at slot {slot}: {cands}"
        perm.append(cands[0])
    assert sorted(perm) == list(range(R)), f"Invalid perm: {perm}"

    # Un-permute exported_after -> canonical after
    inv_perm = [0] * R
    for slot, ci in enumerate(perm):
        inv_perm[ci] = slot

    canon_tr = []
    opcodes_set = set()
    for bef, instrs, exp_aft in parsed_tr:
        aft = bytes(exp_aft[inv_perm[i]] for i in range(R))
        canon_tr.append((bef, instrs, aft))
        for op, _, _ in instrs:
            opcodes_set.add(op)
    for op, _, _ in prog["instructions"]:
        opcodes_set.add(op)
    opcodes = sorted(opcodes_set)
    assert len(opcodes) == 7, f"Expected 7 opcodes, got {opcodes}"

    # Filter which opcodes can be register-register ops (SWAP, MIX, XORMIX require 0 <= b < R and a != b)
    reg_ops = set()
    all_instrs = [ins for _, instrs, _ in canon_tr for ins in instrs] + prog["instructions"]
    for op in opcodes:
        if all(0 <= b < R and a != b for o, a, b in all_instrs if o == op):
            reg_ops.add(op)

    def exec_fwd(state, instrs, op_map):
        r = bytearray(state)
        for op, a, b in instrs:
            name = op_map[op]
            if name == "XOR":
                r[a] ^= b & 0xFF
            elif name == "ADD":
                r[a] = (r[a] + b) & 0xFF
            elif name == "ROL":
                sh = b & 7
                v = r[a]
                r[a] = ((v << sh) | (v >> (8 - sh))) & 0xFF
            elif name == "SWAP":
                r[a], r[b] = r[b], r[a]
            elif name == "MIX":
                r[a] = (r[a] + r[b]) & 0xFF
            elif name == "MUL":
                r[a] = (r[a] * ((b | 1) & 0xFF)) & 0xFF
            elif name == "XORMIX":
                r[a] ^= r[b]
        return bytes(r)

    def exec_bwd(state, instrs, op_map):
        r = bytearray(state)
        for op, a, b in reversed(instrs):
            name = op_map[op]
            if name == "XOR":
                r[a] ^= b & 0xFF
            elif name == "ADD":
                r[a] = (r[a] - b) & 0xFF
            elif name == "ROL":
                sh = b & 7
                v = r[a]
                r[a] = ((v >> sh) | (v << (8 - sh))) & 0xFF
            elif name == "SWAP":
                r[a], r[b] = r[b], r[a]
            elif name == "MIX":
                r[a] = (r[a] - r[b]) & 0xFF
            elif name == "MUL":
                m = (b | 1) & 0xFF
                r[a] = (r[a] * pow(m, -1, 256)) & 0xFF
            elif name == "XORMIX":
                r[a] ^= r[b]
        return bytes(r)

    op_names = ["XOR", "ADD", "ROL", "SWAP", "MIX", "XORMIX", "MUL"]
    reg_only_names = {"SWAP", "MIX", "XORMIX"}

    # Sort traces shortest first for instant pruning
    sorted_tr = sorted(canon_tr, key=lambda t: len(t[1]))
    found_maps = []
    for p_names in itertools.permutations(op_names):
        op_map = dict(zip(opcodes, p_names))
        if any(op not in reg_ops for op, nm in op_map.items() if nm in reg_only_names):
            continue
        ok = True
        for bef, instrs, aft in sorted_tr:
            if exec_fwd(bef, instrs, op_map) != aft:
                ok = False
                break
        if ok:
            found_maps.append(op_map)
    assert len(found_maps) == 1, f"Expected 1 opcode map, got {len(found_maps)}"
    op_map = found_maps[0]

    exp_term = bytes.fromhex(prog["exported_terminal"])
    term_canon = bytes(exp_term[inv_perm[i]] for i in range(R))
    init_canon = exec_bwd(term_canon, prog["instructions"], op_map)
    assert exec_fwd(init_canon, prog["instructions"], op_map) == term_canon

    perm_str = ",".join(str(x) for x in perm)
    ops_str = ",".join(f"{op}:{op_map[op]}" for op in opcodes)
    return f"{init_canon.hex()}|{perm_str}|{ops_str}"


def solve_balanced_severance(cg):
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp

    obs_map = load_obs_map(cg)
    data = obs_map["partition.json"]["json"]
    N = data["vertices"]
    left_size = data["left_size"]
    edges = data["edges"]
    quotas = data["quotas"]
    E = len(edges)

    # Variables: x_0..x_{N-1} in {0,1} (1=left), y_0..y_{E-1} in [0,1] (cut indicator)
    nvars = N + E
    c_obj = np.array([0.0] * N + [float(w) for _, _, w in edges], dtype=float)
    integrality = np.array([1] * N + [0] * E, dtype=int)
    lb_v = np.zeros(nvars)
    ub_v = np.ones(nvars)
    lb_v[0] = 1.0  # vertex 0 on left

    A_rows = []
    lbs = []
    ubs = []

    # sum(x) == left_size
    row = [1.0] * N + [0.0] * E
    A_rows.append(row)
    lbs.append(float(left_size))
    ubs.append(float(left_size))

    # Quotas
    for q in quotas:
        row = [0.0] * nvars
        for v in q["vertices"]:
            row[v] = 1.0
        A_rows.append(row)
        lbs.append(float(q["left_count"]))
        ubs.append(float(q["left_count"]))

    # Edge cut constraints: y_e >= x_u - x_v and y_e >= x_v - x_u (and upper bounds if w < 0)
    for ei, (u, v, w) in enumerate(edges):
        # x_u - x_v - y_e <= 0
        r1 = [0.0] * nvars
        r1[u] = 1.0
        r1[v] = -1.0
        r1[N + ei] = -1.0
        A_rows.append(r1)
        lbs.append(-np.inf)
        ubs.append(0.0)
        # x_v - x_u - y_e <= 0
        r2 = [0.0] * nvars
        r2[v] = 1.0
        r2[u] = -1.0
        r2[N + ei] = -1.0
        A_rows.append(r2)
        lbs.append(-np.inf)
        ubs.append(0.0)
        if w < 0:
            r3 = [0.0] * nvars
            r3[u] = -1.0
            r3[v] = -1.0
            r3[N + ei] = 1.0
            A_rows.append(r3)
            lbs.append(-np.inf)
            ubs.append(0.0)
            r4 = [0.0] * nvars
            r4[u] = 1.0
            r4[v] = 1.0
            r4[N + ei] = 1.0
            A_rows.append(r4)
            lbs.append(-np.inf)
            ubs.append(2.0)

    A_mat = np.array(A_rows, dtype=float)
    lb_arr = np.array(lbs, dtype=float)
    ub_arr = np.array(ubs, dtype=float)

    res = milp(
        c=c_obj,
        integrality=integrality,
        bounds=Bounds(lb_v, ub_v),
        constraints=LinearConstraint(A_mat, lb_arr, ub_arr),
    )
    assert res.success, f"Balanced Severance MILP failed: {res.message}"
    sol_x = [int(round(res.x[i])) for i in range(N)]
    opt_cost = sum(w for u, v, w in edges if sol_x[u] != sol_x[v])

    # Check if there is any other optimal solution (no-good cut on fixed-size subset)
    A_opt = np.vstack([A_mat, c_obj.reshape(1, -1)])
    lb_opt = np.concatenate([lb_arr, [opt_cost - 0.5]])
    ub_opt = np.concatenate([ub_arr, [opt_cost + 0.5]])
    cut = np.array([[1.0 if sol_x[i] == 1 else 0.0 for i in range(N)] + [0.0] * E])
    r2 = milp(
        c=np.zeros(nvars),
        integrality=integrality,
        bounds=Bounds(lb_v, ub_v),
        constraints=LinearConstraint(np.vstack([A_opt, cut]), np.concatenate([lb_opt, [-np.inf]]), np.concatenate([ub_opt, [left_size - 0.5]])),
    )
    if r2.success:
        # Lexicographically smallest ascending fixed-size left vertex list = greedily prefer x_v = 1 for v = 1..N-1
        lb_f = lb_v.copy()
        ub_f = ub_v.copy()
        for v in range(1, N):
            lb_t = lb_f.copy()
            lb_t[v] = 1.0
            rt = milp(
                c=np.zeros(nvars),
                integrality=integrality,
                bounds=Bounds(lb_t, ub_f),
                constraints=LinearConstraint(A_opt, lb_opt, ub_opt),
            )
            if rt.success:
                lb_f[v] = 1.0
            else:
                ub_f[v] = 0.0
        sol_x = [int(round(lb_f[i])) for i in range(N)]

    left_verts = [i for i in range(N) if sol_x[i] == 1]
    assert len(left_verts) == left_size
    assert sum(w for u, v, w in edges if sol_x[u] != sol_x[v]) == opt_cost
    return f"{opt_cost}|{','.join(str(v) for v in left_verts)}"


def solve_congruence_matrix(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    tables = data["tables"]
    ans_sha = data.get("answer_sha256")
    m_f = re.search(r"Exactly ([a-zA-Z0-9]+) rows per table", spec)
    faults = parse_num_word(m_f.group(1)) if m_f else 3

    k = len(tables[0]["rows"][0]) - 1
    rng = random.Random(13579)
    mod_sols = []  # (p, [x0..x_{k-1} mod p])

    for tbl in tables:
        p = tbl["p"]
        rows = tbl["rows"]
        n_r = len(rows)
        need = n_r - faults
        found = None
        for _ in range(3000):
            sub = rng.sample(rows, k)
            sol = _solve_lin_mod([r[:-1] for r in sub], [r[-1] for r in sub], p)
            if sol is None:
                continue
            good = sum(1 for r in rows if sum(a * b for a, b in zip(r[:-1], sol)) % p == r[-1] % p)
            if good == need:
                found = sol
                break
        assert found is not None, f"Failed Congruence Matrix for p={p}"
        mod_sols.append((p, found))

    # CRT across all primes for each coordinate
    M = 1
    for p, _ in mod_sols:
        M *= p
    vals = []
    for idx in range(k):
        x = 0
        for p, sol in mod_sols:
            Mi = M // p
            x += sol[idx] * Mi * pow(Mi, p - 2, p)
        vals.append(x % M)

    ans = ",".join(str(v) for v in vals)
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Congruence Matrix sha256 mismatch"
    return ans


def _recover_oracle_vm(R, parsed_tr, prog_instrs, exp_term):
    import itertools

    perm = []
    for slot in range(R):
        cands = []
        for i in range(R):
            ok = True
            checks = 0
            for bef, instrs, exp_aft in parsed_tr:
                touched = False
                for _, a, b in instrs:
                    if a == i or b == i:
                        touched = True
                        break
                if not touched:
                    checks += 1
                    if exp_aft[slot] != bef[i]:
                        ok = False
                        break
            if ok and checks > 0:
                cands.append(i)
        assert len(cands) == 1, f"Ambiguous register bus perm at slot {slot}: {cands}"
        perm.append(cands[0])
    assert sorted(perm) == list(range(R)), f"Invalid perm: {perm}"

    inv_perm = [0] * R
    for slot, ci in enumerate(perm):
        inv_perm[ci] = slot

    canon_tr = []
    opcodes_set = set()
    for bef, instrs, exp_aft in parsed_tr:
        aft = bytes(exp_aft[inv_perm[i]] for i in range(R))
        canon_tr.append((bef, instrs, aft))
        for op, _, _ in instrs:
            opcodes_set.add(op)
    for op, _, _ in prog_instrs:
        opcodes_set.add(op)
    opcodes = sorted(opcodes_set)
    assert len(opcodes) == 7, f"Expected 7 opcodes, got {opcodes}"

    all_instrs = [ins for _, instrs, _ in canon_tr for ins in instrs] + prog_instrs
    reg_ops = {op for op in opcodes if all(0 <= b < R and a != b for o, a, b in all_instrs if o == op)}

    def exec_fwd(state, instrs, op_map):
        r = bytearray(state)
        for op, a, b in instrs:
            name = op_map[op]
            if name == "XOR":
                r[a] ^= b & 0xFF
            elif name == "ADD":
                r[a] = (r[a] + b) & 0xFF
            elif name == "ROL":
                sh = b & 7
                v = r[a]
                r[a] = ((v << sh) | (v >> (8 - sh))) & 0xFF
            elif name == "SWAP":
                r[a], r[b] = r[b], r[a]
            elif name == "MIX":
                r[a] = (r[a] + r[b]) & 0xFF
            elif name == "MUL":
                r[a] = (r[a] * ((b | 1) & 0xFF)) & 0xFF
            elif name == "XORMIX":
                r[a] ^= r[b]
        return bytes(r)

    def exec_bwd(state, instrs, op_map):
        r = bytearray(state)
        for op, a, b in reversed(instrs):
            name = op_map[op]
            if name == "XOR":
                r[a] ^= b & 0xFF
            elif name == "ADD":
                r[a] = (r[a] - b) & 0xFF
            elif name == "ROL":
                sh = b & 7
                v = r[a]
                r[a] = ((v >> sh) | (v << (8 - sh))) & 0xFF
            elif name == "SWAP":
                r[a], r[b] = r[b], r[a]
            elif name == "MIX":
                r[a] = (r[a] - r[b]) & 0xFF
            elif name == "MUL":
                m = (b | 1) & 0xFF
                r[a] = (r[a] * pow(m, -1, 256)) & 0xFF
            elif name == "XORMIX":
                r[a] ^= r[b]
        return bytes(r)

    op_names = ["XOR", "ADD", "ROL", "SWAP", "MIX", "XORMIX", "MUL"]
    reg_only_names = {"SWAP", "MIX", "XORMIX"}
    sorted_tr = sorted(canon_tr, key=lambda t: len(t[1]))
    found_maps = []
    for p_names in itertools.permutations(op_names):
        op_map = dict(zip(opcodes, p_names))
        if any(op not in reg_ops for op, nm in op_map.items() if nm in reg_only_names):
            continue
        ok = True
        for bef, instrs, aft in sorted_tr:
            if exec_fwd(bef, instrs, op_map) != aft:
                ok = False
                break
        if ok:
            found_maps.append(op_map)
    assert len(found_maps) == 1, f"Expected 1 opcode map, got {len(found_maps)}"
    op_map = found_maps[0]

    term_canon = bytes(exp_term[inv_perm[i]] for i in range(R))
    init_canon = exec_bwd(term_canon, prog_instrs, op_map)
    assert exec_fwd(init_canon, prog_instrs, op_map) == term_canon
    return init_canon, perm, opcodes, op_map


def solve_packed_oracle(cg):
    obs_map = load_obs_map(cg)
    af = obs_map["assembler-fixtures.json"]["json"]
    ct = obs_map["compound-traces.json"]["json"]
    prog_raw = base64.b64decode(obs_map["program.bin"]["base64"])
    exp_term = bytes.fromhex(obs_map["terminal.json"]["json"]["exported"])

    fixtures = [(f["logical"], bytes.fromhex(f["packed"])) for f in af["fixtures"]]
    need = len(fixtures) - af["faults"]

    # Infer for each serialized byte position j in 0..2: (src_field_idx i, xor_mask m)
    src_order = []
    masks = []
    for j in range(3):
        found = None
        for i in range(3):
            ctr = Counter(pb[j] ^ log[i] for log, pb in fixtures)
            m, cnt = ctr.most_common(1)[0]
            if cnt >= need:
                found = (i, m)
                break
        assert found is not None, f"Failed to infer packing for byte {j}"
        src_order.append(found[0])
        masks.append(found[1])
    assert sorted(src_order) == [0, 1, 2], f"Invalid src_order: {src_order}"

    def unpack_stream(raw_bytes):
        assert len(raw_bytes) % 3 == 0
        out = []
        for off in range(0, len(raw_bytes), 3):
            b0, b1, b2 = raw_bytes[off] ^ masks[0], raw_bytes[off + 1] ^ masks[1], raw_bytes[off + 2] ^ masks[2]
            log = [0, 0, 0]
            log[src_order[0]] = b0
            log[src_order[1]] = b1
            log[src_order[2]] = b2
            out.append(log)
        return out

    R = ct["registers"]
    parsed_tr = [
        (bytes.fromhex(t["before"]), unpack_stream(bytes.fromhex(t["packed_stream"])), bytes.fromhex(t["exported_after"]))
        for t in ct["traces"]
    ]
    prog_instrs = unpack_stream(prog_raw)
    init_canon, perm, opcodes, op_map = _recover_oracle_vm(R, parsed_tr, prog_instrs, exp_term)

    src_str = ",".join(str(x) for x in src_order)
    mask_str = ",".join(str(x) for x in masks)
    perm_str = ",".join(str(x) for x in perm)
    ops_str = ",".join(f"{op}:{op_map[op]}" for op in opcodes)
    return f"{init_canon.hex()}|{src_str}|{mask_str}|{perm_str}|{ops_str}"


def solve_triangular_function(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    W = data["width"]
    probes = data["probes"]
    target = data["target"]
    packing = data["packing"]
    ans_sha = data.get("answer_sha256")

    xs = [p[0] for p in probes]
    ys = [p[1] for p in probes]
    n_p = len(probes)

    # For each output bit i: y_i ^ x_i = const_i ^ parity(lin_i & x_{<i}) ^ (x_u & x_v if i>=2 else 0)
    # Build (const_i, lin_mask_i, pair_uv_or_None)
    rules = []
    for i in range(W):
        diffs = [((ys[k] >> i) ^ (xs[k] >> i)) & 1 for k in range(n_p)]
        if i == 0:
            assert len(set(diffs)) == 1
            rules.append((diffs[0], 0, None))
            continue
        # Low i bits of x plus constant 1 at bit i
        mask_low = (1 << i) - 1
        base_rows = [(xs[k] & mask_low) | (1 << i) for k in range(n_p)]
        if i == 1:
            sol = _solve_gf2(base_rows, diffs, i + 1)
            assert sol is not None
            rules.append(((sol >> i) & 1, sol & mask_low, None))
            continue
        # i >= 2: find unique pair (u, v) with 0 <= u < v < i
        # Pre-select a full-rank subset of i+10 rows for speed, then verify all n_p rows
        sub_n = min(n_p, i + 16)
        found = None
        for u in range(i):
            bu = 1 << u
            for v in range(u + 1, i):
                bv = 1 << v
                sub_rhs = [diffs[k] ^ (1 if ((xs[k] & bu) and (xs[k] & bv)) else 0) for k in range(sub_n)]
                sol = _solve_gf2(base_rows[:sub_n], sub_rhs, i + 1)
                if sol is None:
                    continue
                # Verify on ALL probes
                ok = True
                for k in range(n_p):
                    pred = ((base_rows[k] & sol).bit_count() & 1) ^ (1 if ((xs[k] & bu) and (xs[k] & bv)) else 0)
                    if pred != diffs[k]:
                        ok = False
                        break
                if ok:
                    found = ((sol >> i) & 1, sol & mask_low, (u, v))
                    break
            if found is not None:
                break
        assert found is not None, f"Triangular Function failed at bit {i}"
        rules.append(found)

    # Invert each target integer sequentially from bit 0 to W-1
    endian = "little" if "little" in packing.lower() else "big"
    nbytes = W // 8
    out = bytearray()
    for y in target:
        x = 0
        for i in range(W):
            const_i, lin_i, pair = rules[i]
            bit = ((y >> i) & 1) ^ const_i ^ ((lin_i & x).bit_count() & 1)
            if pair is not None:
                u, v = pair
                if ((x >> u) & 1) and ((x >> v) & 1):
                    bit ^= 1
            if bit:
                x |= 1 << i
        out.extend(x.to_bytes(nbytes, endian))

    ans = bytes(out).rstrip(b"\x00").decode("ascii")
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Triangular Function sha256 mismatch"
    return ans


def solve_carry_cipher(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    p = data["p"]
    probes = data["probes"]
    target = data["target"]
    ans_sha = data.get("answer_sha256")

    m_upd = re.search(r"S[←<-]+(\d+)\*S\+(\d+)\*x\+y", spec)
    assert m_upd, f"Cannot parse Carry Cipher update from spec: {spec}"
    cs, cx = int(m_upd.group(1)), int(m_upd.group(2))

    # Step 0 across probes: y0 = a*x0 + (b + S0) mod p
    ab_votes = Counter()
    for i in range(len(probes)):
        x0_i, y0_i = probes[i][0][0], probes[i][1][0]
        for j in range(i + 1, len(probes)):
            x0_j, y0_j = probes[j][0][0], probes[j][1][0]
            dx = (x0_j - x0_i) % p
            if dx == 0:
                continue
            a = ((y0_j - y0_i) * pow(dx, p - 2, p)) % p
            C = (y0_i - a * x0_i) % p  # b + S0
            # Step 1 of probe i: y1 = a*x1 + b + cs*S0 + cx*x0 + y0 -> b + cs*S0 = y1 - a*x1 - cx*x0 - y0
            x1_i, y1_i = probes[i][0][1], probes[i][1][1]
            D = (y1_i - a * x1_i - cx * x0_i - y0_i) % p
            S0 = ((D - C) * pow((cs - 1) % p, p - 2, p)) % p
            b = (C - S0) % p
            ab_votes[(a, b, S0)] += 1

    a, b, S0 = ab_votes.most_common(1)[0][0]
    # Verify on all probes
    for xs, ys in probes:
        S = S0
        for x, y in zip(xs, ys):
            assert (a * x + b + S) % p == y, "Carry Cipher probe verification failed"
            S = (cs * S + cx * x + y) % p

    inv_a = pow(a, p - 2, p)
    S = S0
    out = bytearray()
    for y in target:
        x = ((y - b - S) * inv_a) % p
        out.append(x)
        S = (cs * S + cx * x + y) % p

    ans = bytes(out).rstrip(b"\x00").decode("ascii")
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Carry Cipher sha256 mismatch"
    return ans


def solve_prism_matrix(cg):
    obs_map = load_obs_map(cg)
    cal = obs_map["calibration.json"]["json"]
    cap = obs_map["capture.json"]["json"]

    p = cal["modulus"]
    labels = cal["channel_labels"]
    samples = cal["samples"]
    sample_faults = cal["sample_faults"]
    d = len(labels[0]["canonical"])

    # Step 1: infer export perm[slot] = canonical_idx
    perm = []
    for slot in range(d):
        votes = Counter()
        for lb in labels:
            val = lb["exported"][slot]
            for ci, cv in enumerate(lb["canonical"]):
                if cv == val:
                    votes[ci] += 1
        best_ci, cnt = votes.most_common(1)[0]
        assert cnt >= len(labels) - cal["label_faults"]
        perm.append(best_ci)
    assert sorted(perm) == list(range(d))
    inv_perm = [0] * d
    for slot, ci in enumerate(perm):
        inv_perm[ci] = slot

    # Un-permute sample outputs
    unp = [(s["id"], s["stimulus"], [s["exported"][inv_perm[i]] for i in range(d)]) for s in samples]
    n_s = len(unp)
    need_good = n_s - sample_faults

    # RANSAC for full affine map (since all d channels of a good sample are clean!)
    rng = random.Random(98765)
    found = None
    for _ in range(3000):
        sub = rng.sample(unp, d + 1)
        rows = [x + [1] for _, x, _ in sub]
        # Solve all d output rows simultaneously using same subset
        A = []
        b = []
        ok_sol = True
        for j in range(d):
            sol = _solve_lin_mod(rows, [y[j] for _, _, y in sub], p)
            if sol is None:
                ok_sol = False
                break
            A.append(sol[:d])
            b.append(sol[d])
        if not ok_sol:
            continue
        bad_ids = []
        for sid, x, y in unp:
            pred = [(sum(A[j][k] * x[k] for k in range(d)) + b[j]) % p for j in range(d)]
            if pred != y:
                bad_ids.append(sid)
                if len(bad_ids) > sample_faults:
                    break
        if len(bad_ids) == sample_faults:
            found = (A, b, sorted(bad_ids))
            break
    assert found is not None, "Failed to recover Prism Matrix affine map"
    A, b, bad_ids = found
    A_inv = _inv_mat_mod(A, p)

    alphabet = cap["alphabet"]
    fb = list(cap["initial_feedback"])
    chars = []
    for eb in cap["blocks"]:
        cb = [eb[inv_perm[i]] for i in range(d)]
        yb = [(cb[i] - b[i]) % p for i in range(d)]
        pre = [sum(A_inv[i][k] * yb[k] for k in range(d)) % p for i in range(d)]
        pt = [(pre[i] - fb[i]) % p for i in range(d)]
        for sym in pt:
            chars.append(alphabet[sym])
        fb = cb

    msg = "".join(chars)
    assert (zlib.crc32(msg.encode("ascii")) & 0xFFFFFFFF) == cap["crc32"], "Prism Matrix CRC32 mismatch"
    return f"{msg}|{','.join(bad_ids)}"


def _solve_lin_mod_ring(rows, rhs, mod):
    m = len(rows[0])
    M = [[v % mod for v in r] + [y % mod] for r, y in zip(rows, rhs)]
    for col in range(m):
        piv = None
        for r in range(col, len(M)):
            if math.gcd(M[r][col], mod) == 1:
                piv = r
                break
        if piv is None:
            return None
        if piv != col:
            M[col], M[piv] = M[piv], M[col]
        iv = pow(M[col][col], -1, mod)
        row_c = M[col]
        for j in range(col, m + 1):
            row_c[j] = (row_c[j] * iv) % mod
        for r in range(len(M)):
            if r != col and M[r][col] != 0:
                fac = M[r][col]
                row_r = M[r]
                for j in range(col, m + 1):
                    row_r[j] = (row_r[j] - fac * row_c[j]) % mod
    return [M[i][m] for i in range(m)]


def _inv_mat_mod_ring(A, mod):
    n = len(A)
    M = [[A[i][j] % mod for j in range(n)] + [1 if i == j else 0 for j in range(n)] for i in range(n)]
    for col in range(n):
        piv = None
        for r in range(col, n):
            if math.gcd(M[r][col], mod) == 1:
                piv = r
                break
        assert piv is not None, f"Matrix not invertible mod {mod}"
        if piv != col:
            M[col], M[piv] = M[piv], M[col]
        iv = pow(M[col][col], -1, mod)
        M[col] = [(v * iv) % mod for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0:
                fac = M[r][col]
                M[r] = [(M[r][j] - fac * M[col][j]) % mod for j in range(2 * n)]
    return [row[n:] for row in M]


def solve_composite_ring_cipher(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    mod = data["modulus"]
    probes = data["probes"]
    target = data["target"]
    ans_sha = data.get("answer_sha256")
    d = len(probes[0][0])
    n_p = len(probes)

    rng = random.Random(65536)
    A = []
    b = []
    for j in range(d):
        best_cnt = -1
        best_sol = None
        for _ in range(1500):
            sub = rng.sample(probes, d + 1)
            rows = [x + [1] for x, _ in sub]
            rhs = [y[j] for _, y in sub]
            sol = _solve_lin_mod_ring(rows, rhs, mod)
            if sol is None:
                continue
            cnt = sum(1 for x, y in probes if (sum(a * xi for a, xi in zip(sol[:d], x)) + sol[d]) % mod == y[j])
            if cnt > best_cnt:
                best_cnt = cnt
                best_sol = sol
                if best_cnt == n_p:
                    break
        assert best_sol is not None and best_cnt >= n_p - 6, f"Composite-Ring row {j} low consensus {best_cnt}/{n_p}"
        A.append(best_sol[:d])
        b.append(best_sol[d])

    A_inv = _inv_mat_mod_ring(A, mod)
    out = bytearray()
    for y in target:
        yb = [(y[i] - b[i]) % mod for i in range(d)]
        for i in range(d):
            val = sum(A_inv[i][k] * yb[k] for k in range(d)) % mod
            out.extend(struct.pack(">H", val))
    ans = bytes(out).rstrip(b"\x00").decode("ascii")
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Composite-Ring Cipher sha256 mismatch"
    return ans


def solve_polyform_foundry(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["foundry.json"]["json"]
    W = data["width"]
    H = data["height"]
    holes = {tuple(h) for h in data["holes"]}
    pieces = data["pieces"]
    anchors = {k: tuple(v) for k, v in data.get("anchors", {}).items()}

    valid_cells = {(x, y) for x in range(W) for y in range(H) if (x, y) not in holes}
    all_anchors = set(anchors.values())

    def symmetries(cells):
        syms = set()
        for fx in (1, -1):
            for fy in (1, -1):
                for swap in (False, True):
                    pts = []
                    for x, y in cells:
                        nx, ny = x * fx, y * fy
                        if swap:
                            nx, ny = ny, nx
                        pts.append((nx, ny))
                    mx = min(p[0] for p in pts)
                    my = min(p[1] for p in pts)
                    norm = tuple(sorted((p[0] - mx, p[1] - my) for p in pts))
                    syms.add(norm)
        return list(syms)

    # Build exact cover options: each option covers (piece_id, cell_1, ..., cell_k)
    # Columns: piece_ids + valid_cells
    col_to_opts = {}
    for pid in pieces:
        col_to_opts[("P", pid)] = set()
    for cell in valid_cells:
        col_to_opts[("C", cell)] = set()

    opt_cols = []  # opt_id -> tuple of columns
    opt_info = []  # opt_id -> (pid, tuple of global cells)

    for pid, local_cells in pieces.items():
        anc = anchors.get(pid)
        other_anchors = all_anchors - ({anc} if anc is not None else set())
        seen_placements = set()
        for shape in symmetries(local_cells):
            if anc is not None:
                ax, ay = anc
                # Translate so each cell in shape lands on anc
                for sx, sy in shape:
                    dx, dy = ax - sx, ay - sy
                    placed = frozenset((x + dx, y + dy) for x, y in shape)
                    if placed in seen_placements:
                        continue
                    if not (placed <= valid_cells):
                        continue
                    if placed & other_anchors:
                        continue
                    seen_placements.add(placed)
            else:
                max_x = max(x for x, _ in shape)
                max_y = max(y for _, y in shape)
                for dx in range(W - max_x):
                    for dy in range(H - max_y):
                        placed = frozenset((x + dx, y + dy) for x, y in shape)
                        if placed in seen_placements:
                            continue
                        if not (placed <= valid_cells):
                            continue
                        if placed & other_anchors:
                            continue
                        seen_placements.add(placed)
        for placed in seen_placements:
            oid = len(opt_cols)
            cols = [("P", pid)] + [("C", c) for c in placed]
            opt_cols.append(cols)
            opt_info.append((pid, placed))
            for col in cols:
                col_to_opts[col].add(oid)

    # Algorithm X with MRV
    solutions = []

    def select(col_to_opts, chosen):
        if len(solutions) >= 2:
            return
        if not col_to_opts:
            solutions.append(list(chosen))
            return
        # Pick column with fewest options
        col = min(col_to_opts, key=lambda c: len(col_to_opts[c]))
        opts = list(col_to_opts[col])
        if not opts:
            return
        for oid in opts:
            chosen.append(oid)
            # Cover all columns in opt_cols[oid]
            saved = []
            for c in opt_cols[oid]:
                for r in list(col_to_opts[c]):
                    for c2 in opt_cols[r]:
                        if c2 != c and c2 in col_to_opts:
                            col_to_opts[c2].discard(r)
                saved.append((c, col_to_opts.pop(c)))
            select(col_to_opts, chosen)
            # Uncover in reverse order
            for c, rset in reversed(saved):
                col_to_opts[c] = rset
                for r in rset:
                    for c2 in opt_cols[r]:
                        if c2 != c and c2 in col_to_opts:
                            col_to_opts[c2].add(r)
            chosen.pop()

    select(col_to_opts, [])
    assert len(solutions) == 1, f"Expected 1 Polyform Foundry cover, got {len(solutions)}"

    placement = {}
    for oid in solutions[0]:
        pid, cells = opt_info[oid]
        # Sorted by row (y) then column (x), formatted x.y
        sorted_cells = sorted(cells, key=lambda pt: (pt[1], pt[0]))
        placement[pid] = ",".join(f"{x}.{y}" for x, y in sorted_cells)

    return "|".join(f"{pid}:{placement[pid]}" for pid in sorted(placement))


def solve_perspective_survey(cg):
    from fractions import Fraction

    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    control = [(x, y, Fraction(u), Fraction(v)) for x, y, u, v in data["control"]]
    pu, pv = Fraction(data["photograph"][0]), Fraction(data["photograph"][1])
    ans_sha = data.get("answer_sha256")

    m_c = re.search(r"constant (\d+)", spec)
    C = int(m_c.group(1)) if m_c else 101

    # RANSAC mod large prime P, then exact Fraction solve on inliers
    P = 1000000007

    def frac_mod(f):
        return (f.numerator * pow(f.denominator, P - 2, P)) % P

    ctrl_mod = [(x % P, y % P, frac_mod(u), frac_mod(v)) for x, y, u, v in control]
    n_c = len(control)
    rng = random.Random(202605)

    best_inliers = []
    for _ in range(1000):
        idxs = rng.sample(range(n_c), 4)
        rows = []
        rhs = []
        for idx in idxs:
            x, y, u, v = ctrl_mod[idx]
            rows.append([x, y, 1, 0, 0, 0, (-u * x) % P, (-u * y) % P])
            rhs.append((u * C) % P)
            rows.append([0, 0, 0, x, y, 1, (-v * x) % P, (-v * y) % P])
            rhs.append((v * C) % P)
        sol = _solve_lin_mod(rows, rhs, P)
        if sol is None:
            continue
        h00, h01, h02, h10, h11, h12, h20, h21 = sol
        inliers = []
        for idx, (x, y, u, v) in enumerate(ctrl_mod):
            den = (h20 * x + h21 * y + C) % P
            if den == 0:
                continue
            if (h00 * x + h01 * y + h02 - u * den) % P == 0 and (h10 * x + h11 * y + h12 - v * den) % P == 0:
                inliers.append(idx)
        if len(inliers) > len(best_inliers):
            best_inliers = inliers
            if len(best_inliers) >= n_c - 5:
                break
    assert len(best_inliers) >= n_c - 5, f"Low consensus on homography: {len(best_inliers)}/{n_c}"

    # Exact Fraction solve using first 4 inliers (with pivot fallback)
    def solve_lin_frac(M_in):
        n = len(M_in)
        M = [[Fraction(v) for v in r] for r in M_in]
        for col in range(n):
            piv = None
            for r in range(col, n):
                if M[r][col] != 0:
                    piv = r
                    break
            if piv is None:
                return None
            if piv != col:
                M[col], M[piv] = M[piv], M[col]
            pv = M[col][col]
            M[col] = [v / pv for v in M[col]]
            for r in range(n):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    M[r] = [M[r][j] - fac * M[col][j] for j in range(n + 1)]
        return [M[i][n] for i in range(n)]

    h_exact = None
    for _ in range(100):
        sub = rng.sample(best_inliers, 4)
        M = []
        for idx in sub:
            x, y, u, v = control[idx]
            M.append([x, y, 1, 0, 0, 0, -u * x, -u * y, u * C])
            M.append([0, 0, 0, x, y, 1, -v * x, -v * y, v * C])
        sol = solve_lin_frac(M)
        if sol is not None:
            h_exact = sol
            break
    assert h_exact is not None
    h00, h01, h02, h10, h11, h12, h20, h21 = h_exact

    # Invert homography on photograph (pu, pv):
    # (h00 - pu*h20)*x + (h01 - pu*h21)*y = pu*C - h02
    # (h10 - pv*h20)*x + (h11 - pv*h21)*y = pv*C - h12
    xy = solve_lin_frac([
        [h00 - pu * h20, h01 - pu * h21, pu * C - h02],
        [h10 - pv * h20, h11 - pv * h21, pv * C - h12],
    ])
    assert xy is not None and xy[0].denominator == 1 and xy[1].denominator == 1, f"Non-integer xy: {xy}"
    ans = f"{xy[0].numerator},{xy[1].numerator}"
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Perspective Survey sha256 mismatch"
    return ans


def solve_circular_multiplication(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    p = data["p"]
    probes = data["probes"]
    target = data["target"]
    ans_sha = data.get("answer_sha256")
    N = len(probes[0][0])

    # Solve circulant kernel h from probes (using consensus in case any probe is bad, or first invertible probe)
    kernel = None
    for x, y in probes:
        rows = [[x[(i - k) % N] for k in range(N)] for i in range(N)]
        sol = _solve_lin_mod(rows, y, p)
        if sol is None:
            continue
        # Verify on majority/all probes
        good = sum(
            1
            for px, py in probes
            if all(sum(sol[k] * px[(i - k) % N] for k in range(N)) % p == py[i] for i in range(N))
        )
        if good >= max(1, len(probes) // 2):
            kernel = sol
            break
    assert kernel is not None, "Failed to recover Circular Multiplication kernel"

    C = [[kernel[(i - j) % N] for j in range(N)] for i in range(N)]
    C_inv = _inv_mat_mod(C, p)

    out = bytearray()
    for y in target:
        for i in range(N):
            val = sum(C_inv[i][j] * y[j] for j in range(N)) % p
            out.append(val)
    ans = bytes(out).rstrip(b"\x00").decode("ascii")
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Circular Multiplication sha256 mismatch"
    return ans


def solve_weighted_syntax(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["parse.json"]["json"]
    symbols = data["symbols"]
    terms = data["terminals"]
    leaf_costs = data["leaf_costs"]
    rules = data["rules"]
    root = data["root"]
    n = len(terms)

    # dp[i][j] maps sym -> (cost, tree_str)
    dp = [[{} for _ in range(n + 1)] for _ in range(n)]
    for i in range(n):
        t = terms[i]
        for sym in symbols:
            dp[i][i + 1][sym] = (leaf_costs[sym][t], f"{sym}({t})")

    for length in range(2, n + 1):
        for i in range(n - length + 1):
            j = i + length
            cell = dp[i][j]
            for k in range(i + 1, j):
                left_d = dp[i][k]
                right_d = dp[k][j]
                if not left_d or not right_d:
                    continue
                for par, L, R, rcost in rules:
                    lv = left_d.get(L)
                    rv = right_d.get(R)
                    if lv is None or rv is None:
                        continue
                    c_new = lv[0] + rv[0] + rcost
                    prev = cell.get(par)
                    if prev is None or c_new < prev[0]:
                        cell[par] = (c_new, f"{par}({lv[1]},{rv[1]})")
                    elif c_new == prev[0]:
                        s_new = f"{par}({lv[1]},{rv[1]})"
                        if s_new < prev[1]:
                            cell[par] = (c_new, s_new)

    opt_cost, opt_tree = dp[0][n][root]
    return f"{opt_cost}|{opt_tree}"


def solve_trellis_echo(cg):
    obs_map = load_obs_map(cg)
    ke = obs_map["known-experiments.json"]["json"]
    cap = obs_map["capture.json"]["json"]

    mem = ke["memory"]
    n_ch = ke["output_channels"]
    training = ke["training"]
    n_states = 1 << mem
    state_mask = n_states - 1
    max_x = (1 << (mem + 1)) - 1

    # Precompute (x_val, out_ch_bits) across all training sequences
    xs_all = []
    outs_by_ch = [[] for _ in range(n_ch)]
    for tr in training:
        inp = tr["input"]
        out = tr["output"]
        hist = 0
        for t, ch_in in enumerate(inp):
            b = 1 if ch_in == "1" else 0
            x = (hist << 1) | b
            xs_all.append(x)
            for c in range(n_ch):
                outs_by_ch[c].append(1 if out[t * n_ch + c] == "1" else 0)
            hist = x & state_mask

    # Brute force (mask, pol) per output channel
    masks = []
    pols = []
    for c in range(n_ch):
        obs_c = outs_by_ch[c]
        best = (-1, None, None)
        for m in range(1, max_x + 1):
            for pol in (0, 1):
                agree = sum(1 for x, o in zip(xs_all, obs_c) if (((x & m).bit_count() & 1) ^ pol) == o)
                if agree > best[0]:
                    best = (agree, m, pol)
        assert best[0] > len(xs_all) * 0.75, f"Low agreement on Trellis channel {c}: {best}"
        masks.append(best[1])
        pols.append(best[2])

    # Precompute emitted bit-tuple for each x in 0..max_x
    emit = [
        tuple((((x & masks[c]).bit_count() & 1) ^ pols[c]) for c in range(n_ch))
        for x in range(max_x + 1)
    ]

    # Viterbi decoding on capture
    enc = cap["encoded"]
    payload_bytes = cap["payload_bytes"]
    tail_bits = cap["tail_bits"]
    n_steps = len(enc) // n_ch
    assert len(enc) == n_steps * n_ch
    assert n_steps == payload_bytes * 8 + tail_bits

    INF = 10**9
    dp = [INF] * n_states
    dp[0] = 0
    parent = [None] * n_steps

    for t in range(n_steps):
        obs_t = tuple(1 if enc[t * n_ch + c] == "1" else 0 for c in range(n_ch))
        ndp = [INF] * n_states
        par_t = [None] * n_states
        allowed_bits = (0,) if t >= n_steps - tail_bits else (0, 1)
        for st in range(n_states):
            cur = dp[st]
            if cur >= INF:
                continue
            for b in allowed_bits:
                x = (st << 1) | b
                em = emit[x]
                cost = cur + sum(1 for a, o in zip(em, obs_t) if a != o)
                nst = x & state_mask
                if cost < ndp[nst]:
                    ndp[nst] = cost
                    par_t[nst] = (st, b)
        dp = ndp
        parent[t] = par_t

    assert dp[0] < INF, "Viterbi failed to reach terminal state 0"
    bits = [0] * n_steps
    st = 0
    for t in range(n_steps - 1, -1, -1):
        pst, b = parent[t][st]
        bits[t] = b
        st = pst
    assert st == 0

    # Pack payload_bytes (try MSB-first first, then LSB-first, verified by CRC32)
    pay_bits = bits[: payload_bytes * 8]
    msg = None
    for msb in (True, False):
        buf = bytearray(payload_bytes)
        for bi in range(payload_bytes):
            v = 0
            for k in range(8):
                bit = pay_bits[bi * 8 + k]
                if msb:
                    v = (v << 1) | bit
                else:
                    v |= bit << k
            buf[bi] = v
        crc = struct.unpack(">I", buf[-4:])[0]
        if (zlib.crc32(buf[:-4]) & 0xFFFFFFFF) == crc:
            msg = bytes(buf[:-4]).decode("ascii")
            break
    assert msg is not None, "Trellis Echo CRC32 verification failed"
    return f"{msg}|{','.join(str(m) for m in masks)}|{''.join(str(p) for p in pols)}"


def solve_locked_circuit(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["labyrinth.json"]["json"]
    rows = data["rows"]
    time_limit = data["time_limit"]
    H = len(rows)
    W = len(rows[0])

    # Index walkable cells
    cell_id = {}
    id_to_rc = []
    id_to_ch = []
    start_cid = None
    goal_cid = None
    present_keys = set()
    present_doors = set()
    present_sw = set()
    for r in range(H):
        for c in range(W):
            ch = rows[r][c]
            if ch == "#":
                continue
            cid = len(id_to_rc)
            cell_id[(r, c)] = cid
            id_to_rc.append((r, c))
            id_to_ch.append(ch)
            if ch == "S":
                start_cid = cid
            elif ch == "X":
                goal_cid = cid
            elif ch in "abc":
                present_keys.add(ord(ch) - ord("a"))
            elif ch in "ABC":
                present_doors.add(ord(ch) - ord("A"))
            elif ch in "1234":
                present_sw.add(ord(ch) - ord("1"))

    V = len(id_to_rc)
    # Precompute orthogonal neighbors in exact lex order: D, L, R, U, W
    # D=(+1,0), L=(0,-1), R=(0,+1), U=(-1,0), W=(0,0)
    DIRS = [("D", 1, 0), ("L", 0, -1), ("R", 0, 1), ("U", -1, 0), ("W", 0, 0)]
    nbrs = [[] for _ in range(V)]
    for cid, (r, c) in enumerate(id_to_rc):
        for mch, dr, dc in DIRS:
            if mch == "W":
                nbrs[cid].append((mch, cid, 1, True))
            else:
                nr, nc = r + dr, c + dc
                ncid = cell_id.get((nr, nc))
                if ncid is not None:
                    cost = 3 if id_to_ch[ncid] == "~" else 1
                    nbrs[cid].append((mch, ncid, cost, False))

    # kd in 0..26 (base-3: 0=unpicked, 1=have key, 2=door opened)
    # Goal kd: for each k in 0..2, if k in present_doors -> 2, elif k in present_keys -> 1, else 0
    POW3 = (1, 3, 9)
    goal_kd = 0
    for k in range(3):
        if k in present_doors:
            goal_kd += 2 * POW3[k]
        elif k in present_keys:
            goal_kd += 1 * POW3[k]
    goal_sw = 0
    for s in present_sw:
        goal_sw |= 1 << s

    # Precompute kd transitions
    kd_pick = [[kd for kd in range(27)] for _ in range(3)]
    kd_door = [[-1 for kd in range(27)] for _ in range(3)]
    for kd in range(27):
        d0 = kd % 3
        d1 = (kd // 3) % 3
        d2 = kd // 9
        ds = [d0, d1, d2]
        for k in range(3):
            if ds[k] == 0:
                kd_pick[k][kd] = kd + POW3[k]
            else:
                kd_pick[k][kd] = kd
            if ds[k] == 1:
                kd_door[k][kd] = kd + POW3[k]
            elif ds[k] == 2:
                kd_door[k][kd] = kd
            else:
                kd_door[k][kd] = -1

    # State encoding: (((cid * 27 + kd) * 16 + sw) * 5 + tm)
    S_TOTAL = V * 27 * 16 * 5
    INF = time_limit + 10
    dist = [INF] * S_TOTAL
    buckets = [[] for _ in range(time_limit + 1)]

    start_st = ((start_cid * 27 + 0) * 16 + 0) * 5 + 0
    dist[start_st] = 0
    buckets[0].append(start_st)

    opt_time = None
    goal_states = []

    for t in range(time_limit + 1):
        if opt_time is not None and t > opt_time:
            break
        b_t = buckets[t]
        if not b_t:
            continue
        for st in b_t:
            if dist[st] != t:
                continue
            tmp = st // 5
            sw = tmp & 15
            tmp >>= 4
            kd = tmp % 27
            cid = tmp // 27
            if cid == goal_cid and kd == goal_kd and sw == goal_sw:
                opt_time = t
                goal_states.append(st)
                continue
            if opt_time is not None:
                continue
            for mch, ncid, cost, is_wait in nbrs[cid]:
                nt = t + cost
                if nt > time_limit:
                    continue
                if is_wait:
                    nkd = kd
                    nsw = sw
                else:
                    nch = id_to_ch[ncid]
                    nkd = kd
                    nsw = sw
                    if nch == "!":
                        if sw != 15:
                            continue
                    elif nch == "%":
                        if (sw & 5) != 5:
                            continue
                    elif nch == "?":
                        if (nt % 5) > 1:
                            continue
                    elif nch == "X":
                        if kd != goal_kd or sw != goal_sw:
                            continue
                    elif nch in "abc":
                        nkd = kd_pick[ord(nch) - ord("a")][kd]
                    elif nch in "ABC":
                        nkd = kd_door[ord(nch) - ord("A")][kd]
                        if nkd < 0:
                            continue
                    elif nch in "1234":
                        nsw = sw ^ (1 << (ord(nch) - ord("1")))
                nst = ((ncid * 27 + nkd) * 16 + nsw) * 5 + (nt % 5)
                if nt < dist[nst]:
                    dist[nst] = nt
                    buckets[nt].append(nst)

    assert opt_time is not None, "No valid route found within time_limit"

    # Backward pass over buckets[opt_time..0] to mark all states on any optimal-time path
    good = bytearray(S_TOTAL)
    for gs in goal_states:
        good[gs] = 1

    for t in range(opt_time - 1, -1, -1):
        for st in buckets[t]:
            if dist[st] != t:
                continue
            tmp = st // 5
            sw = tmp & 15
            tmp >>= 4
            kd = tmp % 27
            cid = tmp // 27
            for mch, ncid, cost, is_wait in nbrs[cid]:
                nt = t + cost
                if nt > opt_time:
                    continue
                if is_wait:
                    nkd, nsw = kd, sw
                else:
                    nch = id_to_ch[ncid]
                    nkd, nsw = kd, sw
                    if nch == "!":
                        if sw != 15:
                            continue
                    elif nch == "%":
                        if (sw & 5) != 5:
                            continue
                    elif nch == "?":
                        if (nt % 5) > 1:
                            continue
                    elif nch == "X":
                        if kd != goal_kd or sw != goal_sw:
                            continue
                    elif nch in "abc":
                        nkd = kd_pick[ord(nch) - ord("a")][kd]
                    elif nch in "ABC":
                        nkd = kd_door[ord(nch) - ord("A")][kd]
                        if nkd < 0:
                            continue
                    elif nch in "1234":
                        nsw = sw ^ (1 << (ord(nch) - ord("1")))
                nst = ((ncid * 27 + nkd) * 16 + nsw) * 5 + (nt % 5)
                if dist[nst] == nt and good[nst]:
                    good[st] = 1
                    break

    assert good[start_st], "Start state not marked good"

    # Greedy forward reconstruction in exact lex order D, L, R, U, W
    moves = []
    cur = start_st
    t = 0
    while t < opt_time:
        tmp = cur // 5
        sw = tmp & 15
        tmp >>= 4
        kd = tmp % 27
        cid = tmp // 27
        picked = False
        for mch, ncid, cost, is_wait in nbrs[cid]:
            nt = t + cost
            if nt > opt_time:
                continue
            if is_wait:
                nkd, nsw = kd, sw
            else:
                nch = id_to_ch[ncid]
                nkd, nsw = kd, sw
                if nch == "!":
                    if sw != 15:
                        continue
                elif nch == "%":
                    if (sw & 5) != 5:
                        continue
                elif nch == "?":
                    if (nt % 5) > 1:
                        continue
                elif nch == "X":
                    if kd != goal_kd or sw != goal_sw:
                        continue
                elif nch in "abc":
                    nkd = kd_pick[ord(nch) - ord("a")][kd]
                elif nch in "ABC":
                    nkd = kd_door[ord(nch) - ord("A")][kd]
                    if nkd < 0:
                        continue
                elif nch in "1234":
                    nsw = sw ^ (1 << (ord(nch) - ord("1")))
            nst = ((ncid * 27 + nkd) * 16 + nsw) * 5 + (nt % 5)
            if dist[nst] == nt and good[nst]:
                moves.append(mch)
                cur = nst
                t = nt
                picked = True
                break
        assert picked, f"Reconstruction stalled at t={t}"

    return f"{opt_time}|{''.join(moves)}"


def solve_integer_lifts(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    ops = data["operations"]
    vals = [int(v) for v in data["terminal"]]
    ans_sha = data.get("answer_sha256")

    for i, j, c in reversed(ops):
        assert i != j
        vals[i] -= c * vals[j] * vals[j]

    ans = ",".join(str(v) for v in vals)
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Integer Lifts sha256 mismatch"
    return ans


def solve_textile_codec(cg):
    obs_map = load_obs_map(cg)
    card = obs_map["archive-card.json"]["json"]
    cal = obs_map["codec-calibration.json"]["json"]

    parts = card["parts"]
    term_crc = card["terminal_crc32"]
    target_sha = card["archive_sha256"]

    # Step 1: recover initial MTF table from witness majority votes
    alpha_size = len(cal["possible_characters"])
    mtf_init = [None] * alpha_size
    for w in cal["witnesses"]:
        idx = w["index"]
        val, cnt = Counter(w["observations"]).most_common(1)[0]
        assert cnt >= 3, f"Weak witness consensus at MTF index {idx}: {w['observations']}"
        mtf_init[idx] = val
    assert sorted(mtf_init) == sorted(cal["possible_characters"]), "Invalid recovered MTF table"

    # Step 2: decode each weave file
    # Valid candidates indexed by (chunk_idx, prev_tag) -> list of (name, crc, full_bytes, msg_bytes)
    by_idx_ptag = {}
    for name, obs in obs_map.items():
        if name in ("archive-card.json", "codec-calibration.json"):
            continue
        raw = base64.b64decode(obs["base64"])
        if len(raw) < 7:
            continue
        pcrc, usize, ptag = struct.unpack(">IHB", raw[:7])
        rle = raw[7:]
        if len(rle) % 2 != 0:
            continue
        # Expand RLE (count, index)
        idxs = []
        ok = True
        for i in range(0, len(rle), 2):
            cnt, m_idx = rle[i], rle[i + 1]
            if cnt == 0 or m_idx >= alpha_size:
                ok = False
                break
            idxs.extend([m_idx] * cnt)
        if not ok or len(idxs) != usize:
            continue
        # Undo MTF
        tbl = list(mtf_init)
        L = bytearray(usize)
        for i, m_idx in enumerate(idxs):
            b = tbl.pop(m_idx)
            tbl.insert(0, b)
            L[i] = b
        # Undo cyclic BWT (try all primary rows / cycles of length usize)
        # next_row[r] = sorted_indices[r] walks forward through the string
        nxt = sorted(range(usize), key=lambda i: (L[i], i))
        # Check if nxt is a single cycle of length usize, or find cycles of length usize
        visited = [False] * usize
        found_pt = None
        for start_r in range(usize):
            if visited[start_r]:
                continue
            cyc = []
            r = start_r
            while not visited[r]:
                visited[r] = True
                r = nxt[r]
                cyc.append(L[r])
            if len(cyc) != usize:
                continue
            cyc_bytes = bytes(cyc)
            doubled = cyc_bytes + cyc_bytes
            for rot in range(usize):
                cand = doubled[rot : rot + usize]
                if cand[2:3] != b"|":
                    continue
                if (zlib.crc32(cand) & 0xFFFFFFFF) == pcrc:
                    found_pt = cand
                    break
            if found_pt is not None:
                break
        if found_pt is None:
            continue
        try:
            cidx = int(found_pt[:2].decode("ascii"))
            msg = found_pt[3:]
        except Exception:
            continue
        by_idx_ptag.setdefault((cidx, ptag), []).append((name, pcrc, found_pt, msg))

    # Chain chunks 0..parts-1 from prev_tag=0 to term_crc
    found = []

    def dfs(cidx, ptag, used, msgs, fulls):
        if cidx == parts:
            concat_msg = b"".join(msgs)
            concat_full = b"".join(fulls)
            if hashlib.sha256(concat_msg).hexdigest() == target_sha or hashlib.sha256(concat_full).hexdigest() == target_sha:
                found.append(concat_msg.decode("ascii"))
            return
        for name, crc, full_b, msg_b in by_idx_ptag.get((cidx, ptag), []):
            if name in used:
                continue
            if cidx == parts - 1 and crc != term_crc:
                continue
            used.add(name)
            msgs.append(msg_b)
            fulls.append(full_b)
            dfs(cidx + 1, crc & 0xFF, used, msgs, fulls)
            fulls.pop()
            msgs.pop()
            used.remove(name)

    dfs(0, 0, set(), [], [])
    found = sorted(set(found))
    assert len(found) == 1, f"Expected 1 Textile Codec message, found {len(found)}"
    return found[0]


def solve_parity_coupled_permutation(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    probes = data["probes"]
    target = data["target"]
    ans_sha = data.get("answer_sha256")
    W = 32
    n_p = len(probes)

    # Precompute bit arrays for fast comparison: x_bits[i] = n_p-bit int of input bit i across probes
    x_bits = [0] * W
    y_bits = [0] * W
    for k, (x, y) in enumerate(probes):
        bit_k = 1 << k
        for i in range(W):
            if (x >> i) & 1:
                x_bits[i] |= bit_k
            if (y >> i) & 1:
                y_bits[i] |= bit_k
    all_ones = (1 << n_p) - 1

    # Step 1: recover perm[0..W-1] and rel_c[j] = c_j ^ c_0
    # y_j ^ y_0 = x_{perm[j]} ^ x_{perm[0]} ^ (c_j ^ c_0)
    perm = None
    rel_c = None
    for p0 in range(W):
        cur_perm = [p0] + [None] * (W - 1)
        cur_rel = [0] * W
        ok = True
        for j in range(1, W):
            lhs = y_bits[j] ^ y_bits[0]
            best_agree = -1
            best_pj = None
            best_dj = 0
            for pj in range(W):
                if pj == p0:
                    continue
                diff = lhs ^ x_bits[pj] ^ x_bits[p0]
                mism = diff.bit_count()
                if n_p - mism > best_agree:
                    best_agree = n_p - mism
                    best_pj = pj
                    best_dj = 0
                if mism > best_agree:
                    best_agree = mism
                    best_pj = pj
                    best_dj = 1
            if best_agree < int(n_p * 0.75):
                ok = False
                break
            cur_perm[j] = best_pj
            cur_rel[j] = best_dj
        if ok and len(set(cur_perm)) == W:
            perm = cur_perm
            rel_c = cur_rel
            break
    assert perm is not None, "Failed to recover Parity-Coupled Permutation"

    # Step 2: for each probe k, take majority vote across j=0..W-1 of y_j ^ x_{perm[j]} ^ rel_c[j]
    # to get exact noise-free f(x) = parity(M & x) ^ c_0
    aug_rows = []
    rhs_bits = []
    for x, y in probes:
        ones = 0
        for j in range(W):
            v = ((y >> j) & 1) ^ ((x >> perm[j]) & 1) ^ rel_c[j]
            ones += v
        maj = 1 if ones > W // 2 else 0
        aug_rows.append(x | (1 << W))
        rhs_bits.append(maj)

    sol = _solve_gf2(aug_rows, rhs_bits, W + 1)
    assert sol is not None, "Failed to solve common linear parity M, c0"
    M_mask = sol & ((1 << W) - 1)
    c0 = (sol >> W) & 1

    # Construct full GF(2) affine map: row j of A is (1 << perm[j]) ^ M_mask, const c_j = rel_c[j] ^ c0
    A_rows = [(1 << perm[j]) ^ M_mask for j in range(W)]
    c_mask = 0
    for j in range(W):
        if rel_c[j] ^ c0:
            c_mask |= 1 << j

    A_inv = _inv_gf2_mat(A_rows, W)
    out = bytearray()
    for y in target:
        yb = y ^ c_mask
        x = 0
        for i in range(W):
            if (A_inv[i] & yb).bit_count() & 1:
                x |= 1 << i
        out.extend(struct.pack("<I", x))

    ans = bytes(out).rstrip(b"\x00").decode("ascii")
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Parity-Coupled Permutation sha256 mismatch"
    return ans


def solve_twofold_inventory(cg):
    import itertools

    obs_map = load_obs_map(cg)
    data = obs_map["inventory.json"]["json"]
    items = data["items"]
    target_mass = data["total_mass"]
    target_flux = data["total_flux"]
    class_counts = data["class_counts"]

    by_class = {}
    for it in items:
        by_class.setdefault(it["class"], []).append(it)
    classes = sorted(by_class.keys())
    if isinstance(class_counts, dict):
        counts = {c: class_counts[str(c)] if str(c) in class_counts else class_counts[c] for c in classes}
    else:
        counts = {c: class_counts[c] for c in classes}

    # Precompute combinations per class: list of (mass_sum, flux_sum, tuple_of_ids)
    per_class = {}
    for c in classes:
        cls_items = by_class[c]
        k = counts[c]
        per_class[c] = [
            (
                sum(it["mass"] for it in comb),
                sum(it["flux"] for it in comb),
                tuple(it["id"] for it in comb),
            )
            for comb in itertools.combinations(cls_items, k)
        ]

    # Choose optimal partition of classes into Left and Right minimizing max(size_L, size_R)
    best_split = None
    best_cost = 10**30
    C = len(classes)
    for mask in range(1, (1 << C) - 1):
        L_cls = [classes[i] for i in range(C) if (mask >> i) & 1]
        R_cls = [classes[i] for i in range(C) if not ((mask >> i) & 1)]
        sL = math.prod(len(per_class[c]) for c in L_cls)
        sR = math.prod(len(per_class[c]) for c in R_cls)
        if max(sL, sR) < best_cost:
            best_cost = max(sL, sR)
            best_split = (L_cls, R_cls)
    L_cls, R_cls = best_split

    # Build Left dict: (mass, flux) -> list of id tuples
    left_states = [(0, 0, ())]
    for c in L_cls:
        nxt = []
        for m0, f0, ids0 in left_states:
            for m1, f1, ids1 in per_class[c]:
                nxt.append((m0 + m1, f0 + f1, ids0 + ids1))
        left_states = nxt
    left_map = {}
    for m, f, ids in left_states:
        left_map.setdefault((m, f), []).append(ids)

    # Scan Right
    right_states = [(0, 0, ())]
    for c in R_cls:
        nxt = []
        for m0, f0, ids0 in right_states:
            for m1, f1, ids1 in per_class[c]:
                nxt.append((m0 + m1, f0 + f1, ids0 + ids1))
        right_states = nxt

    matches = []
    for m, f, r_ids in right_states:
        key = (target_mass - m, target_flux - f)
        if key in left_map:
            for l_ids in left_map[key]:
                matches.append(sorted(l_ids + r_ids))
    assert len(matches) == 1, f"Expected 1 Twofold Inventory match, got {len(matches)}"
    return ",".join(matches[0])


def _lcp(strings):
    if not strings:
        return ""
    s = list(strings)
    pref = s[0]
    for w in s[1:]:
        while not w.startswith(pref):
            pref = pref[:-1]
            if not pref:
                return ""
    return pref


def _lcs(strings):
    return _lcp([w[::-1] for w in strings])[::-1]


def solve_sable_grammar(cg):
    import itertools

    obs_map = load_obs_map(cg)
    data = obs_map["parallel-corpus.json"]["json"]
    examples = data["examples"]
    queries = data["queries"]

    tenses = sorted({ex["gloss"][5] for ex in examples if ex["gloss"][5] != "?"})

    # Step 1: infer word order (pos_S, pos_O, pos_V) for each tense using functional purity
    tense_order = {}
    for t in tenses:
        t_exs = [ex for ex in examples if ex["gloss"][5] == t]
        best_perm = None
        best_conflicts = 10**9
        for perm in itertools.permutations([0, 1, 2]):
            pos_s, pos_o, pos_v = perm
            conflicts = 0
            for pos, g_idx in ((pos_s, 0), (pos_o, 3), (pos_v, 2)):
                seen = {}
                for ex in t_exs:
                    g = ex["gloss"][g_idx]
                    if g == "?":
                        continue
                    w = ex["utterance"].split()[pos]
                    if w in seen and seen[w] != g:
                        conflicts += 1
                    else:
                        seen[w] = g
            if conflicts < best_conflicts:
                best_conflicts = conflicts
                best_perm = perm
        assert best_conflicts == 0, f"Word order conflict for tense {t}: {best_conflicts}"
        tense_order[t] = best_perm

    # Step 2: collect all S, O, V words
    words_S, words_O = set(), set()
    words_V = {t: set() for t in tenses}
    for ex in examples:
        ws = ex["utterance"].split()
        t = ex["gloss"][5]
        ps, po, pv = tense_order[t]
        words_S.add(ws[ps])
        words_O.add(ws[po])
        words_V[t].add(ws[pv])

    # Determine case affix (prefix vs suffix)
    lcp_S, lcp_O = _lcp(words_S), _lcp(words_O)
    lcs_S, lcs_O = _lcs(words_S), _lcs(words_O)
    if lcp_S and lcp_O and lcp_S != lcp_O:
        case_mode = "prefix"
        aff_S, aff_O = lcp_S, lcp_O
    elif lcs_S and lcs_O and lcs_S != lcs_O:
        case_mode = "suffix"
        aff_S, aff_O = lcs_S, lcs_O
    else:
        raise RuntimeError(f"Cannot identify S/O case affixes: lcp=({lcp_S},{lcp_O}) lcs=({lcs_S},{lcs_O})")

    def strip_aff(w, aff, mode):
        if mode == "prefix":
            return w[len(aff) :] if w.startswith(aff) else None
        return w[: -len(aff)] if w.endswith(aff) else None

    # Determine verb tense affixes (prefix vs suffix)
    lcp_V = {t: _lcp(words_V[t]) for t in tenses}
    lcs_V = {t: _lcs(words_V[t]) for t in tenses}
    if all(lcs_V.values()) and len(set(lcs_V.values())) == len(tenses):
        verb_mode = "suffix"
        aff_V = lcs_V
    elif all(lcp_V.values()) and len(set(lcp_V.values())) == len(tenses):
        verb_mode = "prefix"
        aff_V = lcp_V
    else:
        raise RuntimeError(f"Cannot identify verb tense affixes: lcp={lcp_V} lcs={lcs_V}")

    # Build verb stem -> lemma
    verb_stem_to_lemma = {}
    for ex in examples:
        ws = ex["utterance"].split()
        t = ex["gloss"][5]
        v_lem = ex["gloss"][2]
        if v_lem == "?":
            continue
        pv = tense_order[t][2]
        stem = strip_aff(ws[pv], aff_V[t], verb_mode)
        assert stem is not None
        verb_stem_to_lemma[stem] = v_lem

    # Build case-stripped noun core -> (lemma, number), AND collect cores per (lemma, number)
    core_to_noun = {}
    cores_by_num = {"one": set(), "many": set()}
    lemma_cores = {}  # lemma -> {'one': set, 'many': set}
    for ex in examples:
        ws = ex["utterance"].split()
        s_lem, s_num, _, o_lem, o_num, t = ex["gloss"]
        ps, po, _ = tense_order[t]
        for w, aff, lem, num in ((ws[ps], aff_S, s_lem, s_num), (ws[po], aff_O, o_lem, o_num)):
            core = strip_aff(w, aff, case_mode)
            assert core is not None
            cores_by_num[num].add(core)
            if lem != "?":
                core_to_noun[core] = (lem, num)
                lemma_cores.setdefault(lem, {"one": set(), "many": set()})[num].add(core)

    # Also learn regular number affixes (so if a noun only appeared in 'one' or only in 'many', we can still recognize its regular counterpart!)
    # Find regular one/many suffix or prefix from lemmas that have both and share a long stem
    reg_one_sufs, reg_many_sufs = Counter(), Counter()
    reg_one_pres, reg_many_pres = Counter(), Counter()
    for lem, d in lemma_cores.items():
        if len(d["one"]) == 1 and len(d["many"]) == 1:
            c1 = next(iter(d["one"]))
            cm = next(iter(d["many"]))
            cp = _lcp([c1, cm])
            if len(cp) >= 2:
                reg_one_sufs[c1[len(cp) :]] += 1
                reg_many_sufs[cm[len(cp) :]] += 1
            cs = _lcs([c1, cm])
            if len(cs) >= 2:
                reg_one_pres[c1[: len(c1) - len(cs)]] += 1
                reg_many_pres[cm[: len(cm) - len(cs)]] += 1

    # Add regular stem->lemma fallback
    reg_num_mode = None
    reg_aff_one = reg_aff_many = None
    stem_to_noun_lemma = {}
    if reg_one_sufs and reg_one_sufs.most_common(1)[0][1] >= 3:
        reg_num_mode = "suffix"
        reg_aff_one = reg_one_sufs.most_common(1)[0][0]
        reg_aff_many = reg_many_sufs.most_common(1)[0][0]
    elif reg_one_pres and reg_one_pres.most_common(1)[0][1] >= 3:
        reg_num_mode = "prefix"
        reg_aff_one = reg_one_pres.most_common(1)[0][0]
        reg_aff_many = reg_many_pres.most_common(1)[0][0]

    if reg_num_mode:
        for core, (lem, num) in core_to_noun.items():
            aff = reg_aff_one if num == "one" else reg_aff_many
            st = strip_aff(core, aff, reg_num_mode)
            if st is not None:
                stem_to_noun_lemma[st] = lem

    def decode_noun(w, expected_aff):
        core = strip_aff(w, expected_aff, case_mode)
        if core is None:
            return None
        if core in core_to_noun:
            return core_to_noun[core]
        if reg_num_mode:
            for num, naff in (("one", reg_aff_one), ("many", reg_aff_many)):
                st = strip_aff(core, naff, reg_num_mode)
                if st is not None and st in stem_to_noun_lemma:
                    return (stem_to_noun_lemma[st], num)
        return None

    def decode_verb(w, t):
        st = strip_aff(w, aff_V[t], verb_mode)
        if st is None:
            return None
        return verb_stem_to_lemma.get(st)

    # Step 3: interpret all queries
    results = []
    for q in queries:
        ws = q.split()
        cands = []
        for t in tenses:
            ps, po, pv = tense_order[t]
            s_dec = decode_noun(ws[ps], aff_S)
            o_dec = decode_noun(ws[po], aff_O)
            v_dec = decode_verb(ws[pv], t)
            if s_dec is not None and o_dec is not None and v_dec is not None:
                cands.append(f"{s_dec[0]}-{s_dec[1]}-{v_dec}-{o_dec[0]}-{o_dec[1]}-{t}")
        assert len(cands) == 1, f"Ambiguous or failed query {q!r}: {cands}"
        results.append(cands[0].lower())
    return "|".join(results)


def solve_field_of_mirrors(cg):
    obs_map = load_obs_map(cg)
    bench = obs_map["bench.json"]["json"]
    mirrors = obs_map["mirrors.json"]["json"]

    # Step 1: recover prime p in prime_interval from register_tests
    p_lo, p_hi = bench["prime_interval"]
    reg_tests = bench["register_tests"]
    reg_faults = bench["register_faults"]
    need_reg = len(reg_tests) - reg_faults

    diffs = [a * b + c - res for a, b, c, res in reg_tests]

    def is_prime(n):
        if n < 2:
            return False
        if n % 2 == 0:
            return n == 2
        d = 3
        while d * d <= n:
            if n % d == 0:
                return False
            d += 2
        return True

    cand_ps = []
    for cand_p in range(p_lo, p_hi + 1):
        if not is_prime(cand_p):
            continue
        good = sum(1 for v in diffs if v % cand_p == 0)
        if good == need_reg:
            cand_ps.append(cand_p)
    assert len(cand_ps) == 1, f"Expected 1 prime in interval, got {cand_ps}"
    p = cand_ps[0]

    # Step 2: recover affine tag map tag = gain*x + bias mod p
    tag_cal = bench["tag_calibration"]
    need_tag = len(tag_cal) - bench["tag_faults"]
    gain = bias = None
    for i in range(len(tag_cal)):
        x1, t1 = tag_cal[i]
        for j in range(i + 1, len(tag_cal)):
            x2, t2 = tag_cal[j]
            dx = (x2 - x1) % p
            if dx == 0:
                continue
            g = ((t2 - t1) * pow(dx, p - 2, p)) % p
            if g == 0:
                continue
            b = (t1 - g * x1) % p
            if sum(1 for x, t in tag_cal if (g * x + b) % p == t % p) == need_tag:
                gain, bias = g, b
                break
        if gain is not None:
            break
    assert gain is not None, "Failed to recover Field of Mirrors tag calibration"

    # Step 3: un-tag rows and recover twin polynomials P, Q
    inv_g = pow(gain, p - 2, p)
    deg = mirrors["degree"]
    corrupt = mirrors["corrupted_pairs"]
    rows = mirrors["rows"]

    xs = [((r["tag"] - bias) * inv_g) % p for r in rows]
    sums = [(r["pair"][0] + r["pair"][1]) % p for r in rows]
    prods = [(r["pair"][0] * r["pair"][1]) % p for r in rows]

    S = bw_decode_fp(xs, sums, deg, p)
    assert S is not None, "BW failed on Field of Mirrors sum"
    M = bw_decode_fp(xs, prods, 2 * deg, p)
    assert M is not None, "BW failed on Field of Mirrors prod"

    S2 = _poly_mul_fp(S, S, p)
    n_disc = max(len(S2), len(M))
    disc = [((S2[i] if i < len(S2) else 0) - 4 * (M[i] if i < len(M) else 0)) % p for i in range(n_disc)]
    D = _poly_sqrt_fp(disc, p)
    if len(D) < deg + 1:
        D = D + [0] * (deg + 1 - len(D))

    inv2 = pow(2, p - 2, p)
    P = [((s + d) * inv2) % p for s, d in zip(S, D)]
    Q = [((s - d) * inv2) % p for s, d in zip(S, D)]
    if Q < P:
        P, Q = Q, P

    def peval(poly, x):
        r = 0
        for c in reversed(poly):
            r = (r * x + c) % p
        return r

    bad_xs = []
    for x, r in zip(xs, rows):
        u, v = r["pair"]
        pv, qv = peval(P, x), peval(Q, x)
        if {u % p, v % p} != {pv, qv} or (u + v) % p != (pv + qv) % p or (u * v) % p != (pv * qv) % p:
            bad_xs.append(x)
    assert len(bad_xs) == corrupt, f"Expected {corrupt} corrupt rows, got {len(bad_xs)}"
    bad_xs.sort()

    return f"{p},{gain},{bias}|{','.join(str(c) for c in P)}|{','.join(str(c) for c in Q)}|{','.join(str(x) for x in bad_xs)}"


def solve_exponent_ledger(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    p = data["p"]
    cals = data["calibration"]
    target = data["target"]
    ans_sha = data.get("answer_sha256")
    phi = p - 1

    # Recover odd exponents e_j such that g^e_j == y mod p
    exps = []
    # Cache discrete log table per distinct generator g
    dlog_tables = {}
    for g, y in cals:
        if g not in dlog_tables:
            tbl = {}
            val = g % p
            g2 = (g * g) % p
            for e in range(1, phi, 2):
                tbl[val] = e
                val = (val * g2) % p
            dlog_tables[g] = tbl
        exps.append(dlog_tables[g][y])

    inv_exps = [pow(e, -1, phi) for e in exps]
    n_ch = len(exps)
    out = bytearray(pow(y, inv_exps[j % n_ch], p) for j, y in enumerate(target))
    ans = bytes(out).decode("ascii")
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Exponent Ledger sha256 mismatch"
    return ans


def _parse_ppm(b64_str):
    raw = base64.b64decode(b64_str)
    i = 0
    tokens = []
    while len(tokens) < 4:
        while i < len(raw) and raw[i] in b" \t\r\n":
            i += 1
        if raw[i : i + 1] == b"#":
            while i < len(raw) and raw[i] != ord("\n"):
                i += 1
            continue
        j = i
        while j < len(raw) and raw[j] not in b" \t\r\n#":
            j += 1
        tokens.append(raw[i:j].decode("ascii"))
        i = j
    magic, w_s, h_s, _ = tokens
    w, h = int(w_s), int(h_s)
    if magic == "P6":
        i += 1
        pix = raw[i:]
        assert len(pix) == w * h * 3
        grid = [[(pix[(y * w + x) * 3], pix[(y * w + x) * 3 + 1], pix[(y * w + x) * 3 + 2]) for x in range(w)] for y in range(h)]
    elif magic == "P3":
        vals = [int(t) for t in raw[i:].decode("ascii").split()]
        grid = [[(vals[(y * w + x) * 3], vals[(y * w + x) * 3 + 1], vals[(y * w + x) * 3 + 2]) for x in range(w)] for y in range(h)]
    else:
        raise ValueError(f"Unsupported PPM magic {magic}")
    return w, h, grid


def solve_mosaic_of_salt(cg):
    import numpy as np

    obs_map = load_obs_map(cg)
    card = obs_map["mural-card.json"]["json"]
    N = card["size"]
    anchor_id = card["anchor"]
    thresh = card["threshold"]

    tile_ids = []
    edges_arr = []  # list of 4 edges per tile, each shape (L, 3) int16
    is_dark = []    # list of 4 bools per tile

    for name in sorted(obs_map.keys()):
        if name == "mural-card.json":
            continue
        tid = os.path.splitext(os.path.basename(name))[0]
        w, h, grid = _parse_ppm(obs_map[name]["base64"])
        assert w == h
        e0 = [grid[0][x] for x in range(1, w - 1)]            # Top: L->R
        e1 = [grid[y][w - 1] for y in range(1, h - 1)]        # Right: T->B
        e2 = [grid[h - 1][x] for x in range(w - 2, 0, -1)]    # Bottom: R->L
        e3 = [grid[y][0] for y in range(h - 2, 0, -1)]        # Left: B->T
        es = [np.array(e, dtype=np.int16) for e in (e0, e1, e2, e3)]
        dk = [bool(np.all(e <= 6)) for e in es]
        tile_ids.append(tid)
        edges_arr.append(es)
        is_dark.append(dk)

    T = len(tile_ids)
    assert T == N * N
    anchor_idx = tile_ids.index(anchor_id)

    # Precompute all 4*T oriented edges and their pairwise reversed L1 distances
    # Orientation (t, k): side s uses original edge (s - k) % 4
    E_flat = np.stack([edges_arr[t][e] for t in range(T) for e in range(4)], axis=0)  # (4T, L, 3)
    E_rev = E_flat[:, ::-1, :]
    dark_flat = [is_dark[t][e] for t in range(T) for e in range(4)]

    # Pairwise distance matrix (4T, 4T): dist[a, b] = sum |E_flat[a] - E_rev[b]|
    # Compute in chunks to keep memory tiny
    compat_edge = [[False] * (4 * T) for _ in range(4 * T)]
    for a in range(4 * T):
        if dark_flat[a]:
            continue
        diffs = np.abs(E_rev - E_flat[a]).sum(axis=(1, 2))
        for b in range(4 * T):
            if not dark_flat[b] and (a // 4) != (b // 4) and diffs[b] <= thresh:
                compat_edge[a][b] = True

    # Classify valid (t, k) placements for each board position (r, c)
    # Needed dark mask for (r, c): (top_dark, right_dark, bottom_dark, left_dark)
    pos_cands = {}
    for r in range(N):
        for c in range(N):
            need = (r == 0, c == N - 1, r == N - 1, c == 0)
            cands = []
            for t in range(T):
                if r == 0 and c == 0 and t != anchor_idx:
                    continue
                if (r != 0 or c != 0) and t == anchor_idx:
                    continue
                for k in range(4):
                    dk = tuple(is_dark[t][(s - k) % 4] for s in range(4))
                    if dk == need:
                        cands.append((t, k))
            pos_cands[(r, c)] = cands

    # Precompute right-neighbor and down-neighbor adjacency lists between states (t, k)
    # State id = t * 4 + k
    def right_ok(st1, st2):
        t1, k1 = st1 >> 2, st1 & 3
        t2, k2 = st2 >> 2, st2 & 3
        e1 = t1 * 4 + ((1 - k1) & 3)  # Right of st1
        e2 = t2 * 4 + ((3 - k2) & 3)  # Left of st2
        return compat_edge[e1][e2]

    def down_ok(st1, st2):
        t1, k1 = st1 >> 2, st1 & 3
        t2, k2 = st2 >> 2, st2 & 3
        e1 = t1 * 4 + ((2 - k1) & 3)  # Bottom of st1
        e2 = t2 * 4 + ((0 - k2) & 3)  # Top of st2
        return compat_edge[e1][e2]

    # Convert pos_cands to state ids and precompute compatibility sets per position
    pos_states = {(r, c): [t * 4 + k for t, k in cands] for (r, c), cands in pos_cands.items()}

    # AC-3 arc consistency on the 7x7 grid to prune massively before search
    domains = {(r, c): set(sts) for (r, c), sts in pos_states.items()}
    changed = True
    while changed:
        changed = False
        for r in range(N):
            for c in range(N):
                dom = domains[(r, c)]
                new_dom = set()
                for st in dom:
                    ok = True
                    if c > 0 and not any(right_ok(p, st) for p in domains[(r, c - 1)]):
                        ok = False
                    if ok and c + 1 < N and not any(right_ok(st, n) for n in domains[(r, c + 1)]):
                        ok = False
                    if ok and r > 0 and not any(down_ok(p, st) for p in domains[(r - 1, c)]):
                        ok = False
                    if ok and r + 1 < N and not any(down_ok(st, n) for n in domains[(r + 1, c)]):
                        ok = False
                    if ok:
                        new_dom.add(st)
                if len(new_dom) < len(dom):
                    domains[(r, c)] = new_dom
                    changed = True

    # Row-major backtracking with prefiltered right/down tables
    right_map = {}
    down_map = {}
    for r in range(N):
        for c in range(N):
            for st in domains[(r, c)]:
                if c + 1 < N:
                    right_map[(r, c, st)] = [n for n in domains[(r, c + 1)] if right_ok(st, n)]
                if r + 1 < N:
                    down_map[(r, c, st)] = [n for n in domains[(r + 1, c)] if down_ok(st, n)]

    grid = [[None] * N for _ in range(N)]
    used = [False] * T
    solutions = []

    def bt(idx):
        if len(solutions) >= 2:
            return
        if idx == T:
            solutions.append([row[:] for row in grid])
            return
        r, c = divmod(idx, N)
        if r == 0 and c == 0:
            cands = list(domains[(0, 0)])
        elif r == 0:
            cands = right_map[(0, c - 1, grid[0][c - 1])]
        elif c == 0:
            cands = down_map[(r - 1, 0, grid[r - 1][0])]
        else:
            r_cands = right_map[(r, c - 1, grid[r][c - 1])]
            d_set = set(down_map[(r - 1, c, grid[r - 1][c])])
            cands = [st for st in r_cands if st in d_set]
        for st in cands:
            t = st >> 2
            if used[t]:
                continue
            used[t] = True
            grid[r][c] = st
            bt(idx + 1)
            used[t] = False

    bt(0)
    assert len(solutions) == 1, f"Expected 1 Mosaic of Salt solution, got {len(solutions)}"
    sol = solutions[0]
    parts = [f"{tile_ids[sol[r][c] >> 2]}:{sol[r][c] & 3}" for r in range(N) for c in range(N)]
    return ",".join(parts)


def solve_signed_road_register(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    constraints = data["constraints"]
    ans_sha = data.get("answer_sha256")
    m_f = re.search(r"Exactly ([a-zA-Z0-9]+) extra constraints", spec)
    faults = parse_num_word(m_f.group(1)) if m_f else 6

    nodes = sorted({c[0] for c in constraints} | {c[1] for c in constraints})
    n = len(nodes)
    idx_of = {nd: i for i, nd in enumerate(nodes)}
    edges = [(idx_of[u], idx_of[v], d) for u, v, d in constraints]

    rng = random.Random(202629)
    pos = None
    for _ in range(1000):
        # Build random spanning tree using Union-Find
        order = list(range(len(edges)))
        rng.shuffle(order)
        parent = list(range(n))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        adj = [[] for _ in range(n)]
        used = 0
        for ei in order:
            u, v, d = edges[ei]
            ru, rv = find(u), find(v)
            if ru != rv:
                parent[ru] = rv
                adj[u].append((v, d))
                adj[v].append((u, -d))
                used += 1
                if used == n - 1:
                    break
        if used != n - 1:
            continue
        p_arr = [None] * n
        p_arr[0] = 0
        stack = [0]
        while stack:
            u = stack.pop()
            for v, d in adj[u]:
                if p_arr[v] is None:
                    p_arr[v] = p_arr[u] + d
                    stack.append(v)
        bad = sum(1 for u, v, d in edges if p_arr[v] - p_arr[u] != d)
        if bad == faults:
            pos = p_arr
            break
    assert pos is not None, "Failed to recover Signed Road Register positions"

    asc = ",".join(nodes[i] for i in sorted(range(n), key=lambda i: pos[i]))
    if not ans_sha or hashlib.sha256(asc.encode("utf-8")).hexdigest() == ans_sha:
        return asc
    desc = ",".join(nodes[i] for i in sorted(range(n), key=lambda i: -pos[i]))
    assert hashlib.sha256(desc.encode("utf-8")).hexdigest() == ans_sha, "Signed Road Register sha256 mismatch"
    return desc


def solve_unwritten_parities(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["parity-card.json"]["json"]
    W = data["width"]
    N = W * W
    known = {int(k): v for k, v in data["known"].items()}
    parities = data["parities"]
    target_crc = data["checksum"]

    unknowns = [i for i in range(N) if i not in known]
    unk_idx = {cell: i for i, cell in enumerate(unknowns)}
    m = len(unknowns)

    row_masks = []
    rhs_bits = []
    for eq in parities:
        rhs = eq["parity"]
        mask = 0
        for c in eq["cells"]:
            if c in known:
                rhs ^= known[c]
            else:
                mask |= 1 << unk_idx[c]
        row_masks.append(mask)
        rhs_bits.append(rhs)

    sol = _solve_gf2(row_masks, rhs_bits, m)
    assert sol is not None, "Unwritten Parities GF(2) solve failed"

    bits = [0] * N
    for c, v in known.items():
        bits[c] = v
    for i, c in enumerate(unknowns):
        bits[c] = (sol >> i) & 1

    ans = "".join(str(b) for b in bits)
    assert (zlib.crc32(ans.encode("ascii")) & 0xFFFFFFFF) == target_crc, "Unwritten Parities CRC32 mismatch"
    return ans


def solve_phase_mesh(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["phase-mesh.json"]["json"]
    p = data["modulus"]
    anc_id, anc_val = data["anchor"]
    nodes = data["nodes"]
    readings = data["readings"]
    faults = data["faults"]
    n = len(nodes)
    idx_of = {nd: i for i, nd in enumerate(nodes)}
    anc_i = idx_of[anc_id]

    # diff[u][v] = phase[v] - phase[u] mod p
    diff = [[None] * n for _ in range(n)]
    for r in readings:
        u = idx_of[r["a"]]
        v = idx_of[r["b"]]
        d = r["delta"] % p
        diff[u][v] = d
        diff[v][u] = (-d) % p

    # Recover phase[v] by 2-hop majority vote from anchor
    phases = [None] * n
    phases[anc_i] = anc_val % p
    for v in range(n):
        if v == anc_i:
            continue
        votes = Counter()
        if diff[anc_i][v] is not None:
            votes[(anc_val + diff[anc_i][v]) % p] += 1
        for w in range(n):
            if w != anc_i and w != v and diff[anc_i][w] is not None and diff[w][v] is not None:
                votes[(anc_val + diff[anc_i][w] + diff[w][v]) % p] += 1
        phases[v] = votes.most_common(1)[0][0]

    # Iterative polish (1 pass of all-neighbor majority vote just in case)
    for _ in range(2):
        for v in range(n):
            if v == anc_i:
                continue
            votes = Counter((phases[w] + diff[w][v]) % p for w in range(n) if w != v and diff[w][v] is not None)
            phases[v] = votes.most_common(1)[0][0]

    bad_ids = []
    for r in readings:
        u = idx_of[r["a"]]
        v = idx_of[r["b"]]
        if (phases[v] - phases[u]) % p != r["delta"] % p:
            bad_ids.append(r["id"])
    assert len(bad_ids) == faults, f"Phase Mesh fault count mismatch: {len(bad_ids)} vs {faults}"
    bad_ids.sort()
    return f"{','.join(str(x) for x in phases)}|{','.join(bad_ids)}"


def solve_hidden_dendrite(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["echo-ranges.json"]["json"]
    leaves = data["leaves"]
    reps = data["replicates"]

    pair_votes = {}
    for u, v, d in reps:
        key = (u, v) if u < v else (v, u)
        pair_votes.setdefault(key, Counter())[d] += 1

    dist = {}
    for key, ctr in pair_votes.items():
        val, cnt = ctr.most_common(1)[0]
        assert cnt >= 4, f"Weak consensus for pair {key}: {ctr}"
        dist[key] = val

    def get_d(a, b):
        return dist[(a, b) if a < b else (b, a)]

    # Agglomerative ultrametric reconstruction
    clusters = [[lf] for lf in leaves]
    merges = []
    while len(clusters) > 1:
        best_h = None
        best_pair = None
        for i in range(len(clusters)):
            for j in range(i + 1, len(clusters)):
                h = get_d(clusters[i][0], clusters[j][0])
                if best_h is None or h < best_h:
                    best_h = h
                    best_pair = (i, j)
        i, j = best_pair
        # Verify exact ultrametric equality for all cross pairs
        for a in clusters[i]:
            for b in clusters[j]:
                assert get_d(a, b) == best_h, f"Ultrametric violation between {a} and {b}"
        merged = sorted(clusters[i] + clusters[j])
        merges.append((best_h, merged))
        clusters[i] = merged
        clusters.pop(j)

    merges.sort(key=lambda m: m[0])
    return ";".join(f"{h}:{','.join(m)}" for h, m in merges)


def solve_feedback_cell(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    p = data["p"]
    probes = data["probes"]
    inputs = data["inputs"]
    terminal = data["terminal"]
    ans_sha = data.get("answer_sha256")

    votes = Counter()
    for i in range(len(probes)):
        s1, x1, n1 = probes[i]
        for j in range(i + 1, len(probes)):
            s2, x2, n2 = probes[j]
            det = (s1 * x2 - s2 * x1) % p
            if det == 0:
                continue
            idet = pow(det, p - 2, p)
            a = ((n1 * x2 - n2 * x1) * idet) % p
            b = ((s1 * n2 - s2 * n1) * idet) % p
            votes[(a, b)] += 1
    a, b = votes.most_common(1)[0][0]

    inv_a = pow(a, p - 2, p)
    S = terminal
    for inp in reversed(inputs):
        S = ((S - b * inp) * inv_a) % p

    ans = str(S)
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Feedback Cell sha256 mismatch"
    return ans


def solve_feedback_alphabet(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    probes = data["probes"]
    target = data["target"]
    ans_sha = data.get("answer_sha256")

    m_p = re.search(r"mod (\d+)", spec)
    p = int(m_p.group(1)) if m_p else 251
    m_per = re.search(r"period (\d+)[–-](\d+)", spec)
    per_lo, per_hi = (int(m_per.group(1)), int(m_per.group(2))) if m_per else (5, 10)

    # Collect all (i, m[i], c[i], c[i-1]) for i >= 1 across all probes
    pts = []
    for ms, cs in probes:
        for i in range(1, len(ms)):
            pts.append((i, ms[i], cs[i], cs[i - 1]))
    total_pts = len(pts)

    best = None  # (mismatches, period, a, k_vec)
    for period in range(per_lo, per_hi + 1):
        for a in range(p):
            buckets = [Counter() for _ in range(period)]
            for i, mi, ci, cprev in pts:
                buckets[i % period][(ci - mi - a * cprev) % p] += 1
            mism = sum(sum(b.values()) - b.most_common(1)[0][1] for b in buckets)
            if mism <= 4:
                k_vec = [b.most_common(1)[0][0] for b in buckets]
                if best is None or mism < best[0]:
                    best = (mism, period, a, k_vec)
    assert best is not None, "Failed to recover Feedback Alphabet parameters"
    _, period, a, k_vec = best

    # Recover a*IV mod p from i=0 across all probes
    aiv_votes = Counter((cs[0] - ms[0] - k_vec[0]) % p for ms, cs in probes)
    a_iv = aiv_votes.most_common(1)[0][0]

    # Decrypt target
    out = bytearray(len(target))
    out[0] = (target[0] - k_vec[0] - a_iv) % p
    for i in range(1, len(target)):
        out[i] = (target[i] - k_vec[i % period] - a * target[i - 1]) % p
    ans = bytes(out).decode("ascii")
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Feedback Alphabet sha256 mismatch"
    return ans


def solve_circular_bloom(cg):
    obs_map = load_obs_map(cg)
    sr = obs_map["short-reads.json"]["json"]
    pr = obs_map["paired-reads.json"]["json"]

    L = sr["length"]
    k = sr["k"]
    nd = sr["nominal_depth"]
    anchor = sr["anchor"]
    reads = sr["reads"]
    bridges = pr["bridges"]

    tr_tbl = str.maketrans("ACGT", "TGCA")

    def rc(s):
        return s.translate(tr_tbl)[::-1]

    def canon(s):
        r = rc(s)
        return s if s <= r else r

    cnts = Counter(canon(r) for r in reads)
    mult = {ck: round(v / nd) for ck, v in cnts.items() if round(v / nd) > 0}
    assert sum(mult.values()) == L, f"Sum of multiplicities {sum(mult.values())} != {L}"

    # Build directed adjacency from (k-1)-mers to list of (k-mer, canon_kmer)
    adj = {}
    for ck in mult:
        for s in {ck, rc(ck)}:
            adj.setdefault(s[:-1], []).append((s, ck))

    # Build bridge constraints
    # For fast mid-DFS pruning: if mult[canon(left)] == 1, whenever `left` appears at pos,
    # at pos+dist we MUST see `right` (if pos+dist+k <= L, or wrapped once complete).
    # Same for reverse-complement swapped (rc(right) -> rc(left)).
    bridge_checks = []
    unique_bridge_from = {}  # kmer -> list of (expected_kmer, dist)
    for b in bridges:
        bl, br, bd = b["left"], b["right"], b["start_distance"]
        rbr, rbl = rc(br), rc(bl)
        bridge_checks.append((bl, br, rbr, rbl, bd))
        if mult.get(canon(bl), 0) == 1:
            unique_bridge_from.setdefault(bl, []).append((br, bd))
        if mult.get(canon(br), 0) == 1:
            unique_bridge_from.setdefault(rbr, []).append((rbl, bd))

    # Pre-check start anchor
    rem = dict(mult)
    c_anc = canon(anchor)
    assert rem.get(c_anc, 0) >= 1
    rem[c_anc] -= 1

    # Collapse non-branching chains dynamically inside DFS (very clean & handles canon budgets accurately!)
    solutions = []
    target_end = anchor[:-1]
    max_d = max((b["start_distance"] for b in bridges), default=0)

    # Track pending bridge checks: dict[trigger_pos -> list of expected_kmer]
    # Note: a kmer at start index p ends at sequence length p + k.
    def dfs(seq_chars, cur_node, steps_taken, pending):
        if len(solutions) >= 2:
            return
        # Fast-forward forced unique moves (only 1 outgoing edge with rem > 0)
        undo_c = []
        undo_p = []
        added = 0
        ok = True
        while steps_taken < L:
            # Check if any pending bridge ends right now at start pos = steps_taken - 1 (last kmer added)
            last_start = steps_taken - 1
            if last_start in pending:
                last_kmer = "".join(seq_chars[last_start : last_start + k])
                for exp_k in pending[last_start]:
                    if last_kmer != exp_k:
                        ok = False
                        break
                if not ok:
                    break
            # Register any unique_bridge triggered at last_start
            if steps_taken >= 1:
                last_kmer = "".join(seq_chars[last_start : last_start + k])
                if last_kmer in unique_bridge_from:
                    for exp_k, bd in unique_bridge_from[last_kmer]:
                        tpos = last_start + bd
                        if tpos + k <= L + k - 1:  # within linear build
                            if tpos <= last_start:
                                if "".join(seq_chars[tpos : tpos + k]) != exp_k:
                                    ok = False
                                    break
                            else:
                                pending.setdefault(tpos, []).append(exp_k)
                                undo_p.append(tpos)
                    if not ok:
                        break

            # Available outgoing edges
            avail = [(edge, ck) for edge, ck in adj.get(cur_node, ()) if rem[ck] > 0]
            if not avail:
                ok = False
                break
            if len(avail) == 1:
                edge, ck = avail[0]
                rem[ck] -= 1
                undo_c.append(ck)
                seq_chars.append(edge[-1])
                cur_node = edge[1:]
                steps_taken += 1
                added += 1
            else:
                # Branch!
                for edge, ck in avail:
                    rem[ck] -= 1
                    seq_chars.append(edge[-1])
                    dfs(seq_chars, edge[1:], steps_taken + 1, pending)
                    seq_chars.pop()
                    rem[ck] += 1
                ok = False  # handled by branches
                break

        if ok and steps_taken == L and cur_node == target_end:
            circ = "".join(seq_chars[:L])
            ext = circ + circ[: max_d + k]
            # Index all k-mer positions in circ for fast bridge check
            pos_map = {}
            for i in range(L):
                pos_map.setdefault(ext[i : i + k], []).append(i)
            all_b_ok = True
            for bl, br, rbr, rbl, bd in bridge_checks:
                hit = False
                for p in pos_map.get(bl, ()):
                    if ext[p + bd : p + bd + k] == br:
                        hit = True
                        break
                if not hit:
                    for p in pos_map.get(rbr, ()):
                        if ext[p + bd : p + bd + k] == rbl:
                            hit = True
                            break
                if not hit:
                    all_b_ok = False
                    break
            if all_b_ok:
                solutions.append(circ)

        # Undo fast-forward
        for tpos in reversed(undo_p):
            pending[tpos].pop()
            if not pending[tpos]:
                del pending[tpos]
        for _ in range(added):
            seq_chars.pop()
        for ck in undo_c:
            rem[ck] += 1

    init_pending = {}
    if anchor in unique_bridge_from:
        for exp_k, bd in unique_bridge_from[anchor]:
            init_pending.setdefault(bd, []).append(exp_k)
    dfs(list(anchor), anchor[1:], 1, init_pending)
    solutions = sorted(set(solutions))
    assert len(solutions) == 1, f"Expected 1 Circular Bloom assembly, got {len(solutions)}"
    return solutions[0]


def solve_affine_transport(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    card = obs_map["card.json"]["json"]
    raw = base64.b64decode(obs_map["capture.bin"]["base64"])

    m_ans = re.search(r"the (\d+) ASCII bytes at zero-based offset (\d+)", spec)
    assert m_ans, f"Cannot parse answer format from spec: {spec}"
    ans_len, ans_off = int(m_ans.group(1)), int(m_ans.group(2))

    cal = card["calibration"]
    need = len(cal) - card["faults"]
    mult = bias = None
    for m in range(1, 256, 2):
        ctr = Counter((y - m * x) & 0xFF for x, y in cal)
        b, cnt = ctr.most_common(1)[0]
        if cnt == need:
            mult, bias = m, b
            break
    assert mult is not None, "Failed to recover Affine Transport (mult, bias)"

    inv_m = pow(mult, -1, 256)
    fb = card["initial_feedback"]
    pt = bytearray(len(raw))
    for i, c in enumerate(raw):
        pre = ((c - bias) * inv_m) & 0xFF
        pt[i] = pre ^ fb
        fb = c

    size = card["size"]
    payload = bytes(pt[:size])
    assert hashlib.sha256(payload).hexdigest() == card["archive_sha256"], "Affine Transport sha256 mismatch"
    return payload[ans_off : ans_off + ans_len].decode("ascii")


def solve_lane_permutation(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    card = obs_map["card.json"]["json"]
    m_ans = re.search(r"the (\d+) ASCII bytes at zero-based offset (\d+)", spec)
    assert m_ans, f"Cannot parse answer format from spec: {spec}"
    ans_len, ans_off = int(m_ans.group(1)), int(m_ans.group(2))

    W = card["width"]
    faults = card["faults"]
    cals = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in card["calibration"]]
    need = len(cals) - faults

    # For each emitted column j, find (orig_col i, mask m)
    col_map = []
    for j in range(W):
        found = None
        for i in range(W):
            ctr = Counter(eb[j] ^ ob[i] for ob, eb in cals)
            m, cnt = ctr.most_common(1)[0]
            if cnt >= need:
                found = (i, m)
                break
        assert found is not None, f"Failed Lane Permutation col {j}"
        col_map.append(found)
    assert sorted(i for i, _ in col_map) == list(range(W))

    lanes = [base64.b64decode(obs_map[f"lanes/{j}.bin"]["base64"]) for j in range(W)]
    n_words = len(lanes[0])
    out = bytearray(n_words * W)
    for r in range(n_words):
        base = r * W
        for j in range(W):
            orig_i, m = col_map[j]
            out[base + orig_i] = lanes[j][r] ^ m

    size = card["size"]
    assert all(b == 0 for b in out[size:]), "Nonzero padding in Lane Permutation"
    payload = bytes(out[:size])
    assert hashlib.sha256(payload).hexdigest() == card["archive_sha256"], "Lane Permutation sha256 mismatch"
    return payload[ans_off : ans_off + ans_len].decode("ascii")


def solve_nonlinear_parity(cg):
    import itertools

    obs_map = load_obs_map(cg)
    data = obs_map["logic-samples.json"]["json"]
    W = data["width"]
    deg = data["algebraic_degree_bound"]
    examples = data["examples"]
    ct = data["ciphertext"]
    if isinstance(ct, str):
        ct = list(bytes.fromhex(ct))
    target_crc = data["crc32"]

    # Generate all monomials of degree <= deg over W bits
    monomials = []
    for d in range(deg + 1):
        for comb in itertools.combinations(range(W), d):
            m = 0
            for b in comb:
                m |= 1 << b
            monomials.append(m)
    M = len(monomials)

    def feat_mask(x):
        row = 0
        for idx, mon in enumerate(monomials):
            if (x & mon) == mon:
                row |= 1 << idx
        return row

    ex_rows = [feat_mask(x) for x, _ in examples]
    n_ex = len(examples)
    rng = random.Random(33333)

    anfs = []
    for j in range(W):
        ys = [(y >> j) & 1 for _, y in examples]
        best_sol = None
        best_agree = -1
        for _ in range(1000):
            idxs = rng.sample(range(n_ex), M)
            sol = _solve_gf2([ex_rows[k] for k in idxs], [ys[k] for k in idxs], M)
            if sol is None:
                continue
            agree = sum(1 for k in range(n_ex) if ((ex_rows[k] & sol).bit_count() & 1) == ys[k])
            if agree > best_agree:
                best_agree = agree
                best_sol = sol
                if best_agree >= n_ex - 6:
                    break
        assert best_sol is not None and best_agree >= int(n_ex * 0.85), f"Nonlinear Parity bit {j} low consensus {best_agree}/{n_ex}"
        anfs.append(best_sol)

    # Evaluate full S-box perm[0..255]
    perm = []
    for x in range(1 << W):
        fm = feat_mask(x)
        y = 0
        for j in range(W):
            if (fm & anfs[j]).bit_count() & 1:
                y |= 1 << j
        perm.append(y)
    assert len(set(perm)) == (1 << W), "Recovered Nonlinear Parity map is not a bijection"

    inv_perm = [0] * (1 << W)
    for x, y in enumerate(perm):
        inv_perm[y] = x

    pt = bytes(inv_perm[c] for c in ct)
    assert (zlib.crc32(pt) & 0xFFFFFFFF) == target_crc, "Nonlinear Parity CRC32 mismatch"
    return f"{pt.decode('ascii')}|{bytes(perm).hex()}"


def solve_sequence_alignment(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["alignment.json"]["json"]
    first = data["first"]
    second = data["second"]
    sub = data["substitution"]
    dele = data["deletion"]
    ins = data["insertion"]
    n, m = len(first), len(second)

    # Backward DP: dp[i][j] = min cost to align first[i:] with second[j:]
    INF = 10**18
    dp = [[INF] * (m + 1) for _ in range(n + 1)]
    dp[n][m] = 0
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i == n and j == m:
                continue
            best = INF
            if i < n:
                c = dele[first[i]] + dp[i + 1][j]
                if c < best:
                    best = c
            if j < m:
                c = ins[second[j]] + dp[i][j + 1]
                if c < best:
                    best = c
            if i < n and j < m:
                c = sub[first[i]][second[j]] + dp[i + 1][j + 1]
                if c < best:
                    best = c
            dp[i][j] = best

    # Greedy forward reconstruction in exact lex order D, I, M
    ops = []
    i = j = 0
    while i < n or j < m:
        cur = dp[i][j]
        if i < n and dele[first[i]] + dp[i + 1][j] == cur:
            ops.append("D")
            i += 1
        elif j < m and ins[second[j]] + dp[i][j + 1] == cur:
            ops.append("I")
            j += 1
        else:
            assert i < n and j < m and sub[first[i]][second[j]] + dp[i + 1][j + 1] == cur
            ops.append("M")
            i += 1
            j += 1
    return f"{dp[0][0]}|{''.join(ops)}"


def solve_numbered_shares(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    p = data["p"]
    shares = data["shares"]
    ans_sha = data.get("answer_sha256")

    m_deg = re.search(r"degree-([a-zA-Z0-9]+)", spec)
    deg = parse_num_word(m_deg.group(1))
    m_rng = re.search(r"x in \[(\d+),(\d+)\]", spec)
    x_lo, x_hi = (int(m_rng.group(1)), int(m_rng.group(2))) if m_rng else (1, 100)
    m_f1 = re.search(r"x²\+(\d+)x\+(\d+)", spec)
    a1, b1 = (int(m_f1.group(1)), int(m_f1.group(2))) if m_f1 else (17, 9)
    m_f2 = re.search(r"x³\+(\d+)x", spec)
    a2 = int(m_f2.group(1)) if m_f2 else 3

    lut = {}
    for x in range(x_lo, x_hi + 1):
        k = ((x * x + a1 * x + b1) % p, (x * x * x + a2 * x) % p)
        lut[k] = x

    xs, ys = [], []
    for f1, f2, y in shares:
        xs.append(lut[(f1 % p, f2 % p)])
        ys.append(y % p)

    P = bw_decode_fp(xs, ys, deg, p)
    assert P is not None, "Numbered Shares BW decode failed"
    ans = ",".join(str(c) for c in P)
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Numbered Shares sha256 mismatch"
    return ans


def solve_ghost_instrument(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    cal = obs_map["calibration.json"]["json"]
    ia = obs_map["instrument-a.json"]["json"]
    ib = obs_map["instrument-b.json"]["json"]

    m_bnd = re.search(r"\[-(\d+),(\d+)\]", spec)
    bound = int(m_bnd.group(2)) if m_bnd else 27

    # Step 1: infer perm[b_idx] = canonical_idx from feature_pairs
    fpairs = cal["feature_pairs"]
    d = len(fpairs[0]["canonical"])
    need_fp = len(fpairs) - cal["feature_pair_faults"]
    perm = []
    for slot in range(d):
        votes = Counter()
        for fp in fpairs:
            val = fp["sensor_b"][slot]
            for ci, cv in enumerate(fp["canonical"]):
                if cv == val:
                    votes[ci] += 1
        best_ci, cnt = votes.most_common(1)[0]
        assert cnt >= need_fp, f"Weak feature_pair consensus at slot {slot}: {cnt}/{len(fpairs)}"
        perm.append(best_ci)
    assert sorted(perm) == list(range(d))
    inv_perm = [0] * d
    for slot, ci in enumerate(perm):
        inv_perm[ci] = slot

    # Step 2: infer candidate (gain, bias) pairs from gain_calibration
    gcal = cal["gain_calibration"]
    need_gc = len(gcal) - cal["gain_faults"]
    q = cal["quantum"]
    b_lo, b_hi = cal["bias_bounds"]
    gb_cands = []
    for g in cal["gain_options"]:
        for b in range(b_lo, b_hi + 1):
            good = sum(1 for row in gcal if ((g * row["level"] + b) // q) * q == row["reading"])
            if good == need_gc:
                gb_cands.append((g, b))
    assert gb_cands, "No valid (gain, bias) candidates found"

    # Step 3: peel all coherent affine models (coeffs in [-bound, bound]) from Instrument A
    rows_a = ia["rows"]
    bad_a_target = ia["bad_count"]
    P = 1000000007
    rng = random.Random(35001)

    candidate_models = set()
    pool = list(range(len(rows_a)))
    for _round in range(6):
        if len(pool) < d + 1:
            break
        found_m = None
        for _ in range(3000):
            idxs = rng.sample(pool, d + 1)
            M_rows = [[1] + rows_a[i]["features"] for i in idxs]
            M_rhs = [rows_a[i]["reading"] for i in idxs]
            sol = _solve_lin_mod(M_rows, M_rhs, P)
            if sol is None:
                continue
            coeffs = tuple(v - P if v > P // 2 else v for v in sol)
            if not all(-bound <= c <= bound for c in coeffs):
                continue
            inliers = [
                i for i in pool
                if coeffs[0] + sum(c * x for c, x in zip(coeffs[1:], rows_a[i]["features"])) == rows_a[i]["reading"]
            ]
            if len(inliers) >= d + 3:
                found_m = (coeffs, set(inliers))
                break
        if found_m is None:
            break
        coeffs, inl_set = found_m
        # Check total matches across ALL of rows_a
        bad_a = [r["id"] for r in rows_a if coeffs[0] + sum(c * x for c, x in zip(coeffs[1:], r["features"])) != r["reading"]]
        if len(bad_a) == bad_a_target:
            candidate_models.add(coeffs)
        pool = [i for i in pool if i not in inl_set]

    assert candidate_models, "No candidate models matched bad_count on Instrument A"

    # Step 4: cross-validate (model, gain, bias) on Instrument B (un-permuted via inv_perm)
    rows_b = ib["rows"]
    bad_b_target = ib["bad_count"]
    b_canon = [(r["id"], [r["features"][inv_perm[i]] for i in range(d)], r["reading"]) for r in rows_b]

    full_matches = []
    for coeffs in candidate_models:
        bad_a = [r["id"] for r in rows_a if coeffs[0] + sum(c * x for c, x in zip(coeffs[1:], r["features"])) != r["reading"]]
        b_models = [coeffs[0] + sum(c * x for c, x in zip(coeffs[1:], feat)) for _, feat, _ in b_canon]
        for g, b in gb_cands:
            bad_b = []
            for (rid, _, reading), mv in zip(b_canon, b_models):
                if ((g * mv + b) // q) * q != reading:
                    bad_b.append(rid)
                    if len(bad_b) > bad_b_target:
                        break
            if len(bad_b) == bad_b_target:
                full_matches.append((coeffs, g, b, sorted(bad_a + bad_b)))
    assert len(full_matches) == 1, f"Expected 1 Ghost Instrument match, got {len(full_matches)}"
    coeffs, g, b, bad_all = full_matches[0]
    return f"{','.join(str(c) for c in coeffs)}|{','.join(str(x) for x in perm)}|{g},{b}|{','.join(bad_all)}"


def solve_sheared_codebook(cg):
    obs_map = load_obs_map(cg)
    cal = obs_map["codebook-calibration.json"]["json"]
    cap = obs_map["capture.json"]["json"]

    # Hamming(7,4): pos 1,2,4 parity (idx 0,1,3); pos 3,5,6,7 nibble MSB-first (idx 2,4,5,6)
    def hamming74(nib):
        d3 = (nib >> 3) & 1
        d2 = (nib >> 2) & 1
        d1 = (nib >> 1) & 1
        d0 = nib & 1
        p1 = d3 ^ d2 ^ d0
        p2 = d3 ^ d1 ^ d0
        p4 = d2 ^ d1 ^ d0
        return [p1, p2, d3, p4, d2, d1, d0]

    cw_tbl = [hamming74(n) for n in range(16)]
    training = cal["training"]

    # Step 1: recover perm[exported_j] = canonical_i and pol[exported_j]
    perm = []
    pol = []
    for j in range(7):
        best = (-1, None, None)
        for i in range(7):
            for pbit in (0, 1):
                agree = sum(1 for nib, obs in training if (cw_tbl[nib][i] ^ pbit) == obs[j])
                if agree > best[0]:
                    best = (agree, i, pbit)
        assert best[0] > len(training) * 0.75, f"Low consensus on Sheared Codebook bit {j}: {best}"
        perm.append(best[1])
        pol.append(best[2])
    assert sorted(perm) == list(range(7)), f"Invalid perm: {perm}"

    # Step 2: map tagged planes in capture.json to exported bit positions 0..6
    tag_to_plane = {item["tag"]: item["actual_plane"] for item in cal["plane_tags"]}
    wc = cap["word_count"]
    bits_str = cap["bits"]
    assert len(bits_str) == 7 * wc

    exp_planes = [None] * 7
    for idx, tag in enumerate(cap["planes"]):
        actual_p = tag_to_plane[tag]
        exp_planes[actual_p] = bits_str[idx * wc : (idx + 1) * wc]

    # Step 3: reconstruct canonical 7-bit words, syndrome-correct, extract nibbles
    nibbles = []
    for w in range(wc):
        cw = [0] * 7
        for j in range(7):
            eb = 1 if exp_planes[j][w] == "1" else 0
            cw[perm[j]] = eb ^ pol[j]
        # Compute 1-based syndrome (even parity over positions with bit k set)
        s1 = cw[0] ^ cw[2] ^ cw[4] ^ cw[6]
        s2 = cw[1] ^ cw[2] ^ cw[5] ^ cw[6]
        s4 = cw[3] ^ cw[4] ^ cw[5] ^ cw[6]
        syn = s1 | (s2 << 1) | (s4 << 2)
        if syn != 0:
            cw[syn - 1] ^= 1
        nib = (cw[2] << 3) | (cw[4] << 2) | (cw[5] << 1) | cw[6]
        nibbles.append(nib)

    assert len(nibbles) % 2 == 0
    msg = None
    for high_first in (True, False):
        buf = bytearray(len(nibbles) // 2)
        for i in range(len(buf)):
            if high_first:
                buf[i] = (nibbles[2 * i] << 4) | nibbles[2 * i + 1]
            else:
                buf[i] = (nibbles[2 * i + 1] << 4) | nibbles[2 * i]
        crc = struct.unpack(">I", buf[-4:])[0]
        if (zlib.crc32(buf[:-4]) & 0xFFFFFFFF) == crc:
            msg = bytes(buf[:-4]).decode("ascii")
            break
    assert msg is not None, "Sheared Codebook CRC32 mismatch"
    return f"{msg}|{','.join(str(x) for x in perm)}|{''.join(str(p) for p in pol)}"


def solve_rotated_bit_bus(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    probes = data["probes"]
    target = data["target"]
    ans_sha = data.get("answer_sha256")
    W = 32
    n_p = len(probes)

    x_bits = [0] * W
    y_bits = [0] * W
    for k, (x, y) in enumerate(probes):
        bk = 1 << k
        for i in range(W):
            if (x >> i) & 1:
                x_bits[i] |= bk
            if (y >> i) & 1:
                y_bits[i] |= bk

    perm = []
    pol = []
    for j in range(W):
        best = (-1, None, None)
        yb = y_bits[j]
        for i in range(W):
            mism = (yb ^ x_bits[i]).bit_count()
            if n_p - mism > best[0]:
                best = (n_p - mism, i, 0)
            if mism > best[0]:
                best = (mism, i, 1)
        perm.append(best[1])
        pol.append(best[2])
    assert sorted(perm) == list(range(W)), f"Rotated Bit Bus perm invalid: {perm}"

    out = bytearray()
    for y in target:
        x = 0
        for j in range(W):
            b = ((y >> j) & 1) ^ pol[j]
            if b:
                x |= 1 << perm[j]
        out.extend(struct.pack("<I", x))
    ans = bytes(out).rstrip(b"\x00").decode("ascii")
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Rotated Bit Bus sha256 mismatch"
    return ans


def solve_latent_channel(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["automaton.json"]["json"]
    states = data["states"]
    tc = data["transition_cost"]
    ec = data["emission_cost"]
    obs = data["observations"]
    S = len(states)
    T = len(obs)

    def to_idx(v):
        return states.index(v) if isinstance(v, str) else int(v)

    start_i = to_idx(data["start"])
    term_i = to_idx(data["terminal"])

    INF = 10**18
    dp = [[INF] * S for _ in range(T)]
    dp[T - 1][term_i] = ec[term_i][obs[T - 1]]
    for t in range(T - 2, -1, -1):
        ot = obs[t]
        nxt = dp[t + 1]
        for s in range(S):
            best = INF
            tcs = tc[s]
            for ns in range(S):
                c = tcs[ns] + nxt[ns]
                if c < best:
                    best = c
            dp[t][s] = ec[s][ot] + best

    opt_cost = min(tc[start_i][s] + dp[0][s] for s in range(S))
    lex_order = sorted(range(S), key=lambda i: states[i])

    path = []
    prev = start_i
    rem = opt_cost
    for t in range(T):
        picked = None
        for s in lex_order:
            if tc[prev][s] + dp[t][s] == rem:
                picked = s
                break
        assert picked is not None
        path.append(states[picked])
        rem -= tc[prev][picked] + ec[picked][obs[t]]
        prev = picked
    assert prev == term_i and rem == 0
    return f"{opt_cost}|{''.join(path)}"


def solve_causal_order(cg):
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp

    obs_map = load_obs_map(cg)
    data = obs_map["chronology.json"]["json"]
    events = data["events"]
    prec = data["precedence"]
    groups = data["groups"]
    target_crc = data["order_crc32"]
    N = len(events)
    idx_of = {ev: i for i, ev in enumerate(events)}

    # Variables: x[e * N + pos] in {0, 1}
    nvars = N * N
    A_rows = []
    lbs = []
    ubs = []

    # Each event has 1 position
    for e in range(N):
        r = [0.0] * nvars
        for pos in range(N):
            r[e * N + pos] = 1.0
        A_rows.append(r)
        lbs.append(1.0)
        ubs.append(1.0)
    # Each position has 1 event
    for pos in range(N):
        r = [0.0] * nvars
        for e in range(N):
            r[e * N + pos] = 1.0
        A_rows.append(r)
        lbs.append(1.0)
        ubs.append(1.0)
    # Precedence: pos[a] - pos[b] <= -1
    for a, b in prec:
        ea, eb = idx_of[a], idx_of[b]
        r = [0.0] * nvars
        for pos in range(N):
            r[ea * N + pos] = float(pos)
            r[eb * N + pos] = -float(pos)
        A_rows.append(r)
        lbs.append(-np.inf)
        ubs.append(-1.0)
    # Group slot_sum and weighted
    for g in groups:
        mems = sorted(g["members"])
        r_sum = [0.0] * nvars
        r_wt = [0.0] * nvars
        for rank, ev in enumerate(mems, start=1):
            e = idx_of[ev]
            for pos in range(N):
                r_sum[e * N + pos] = float(pos)
                r_wt[e * N + pos] = float(rank * pos)
        A_rows.append(r_sum)
        lbs.append(float(g["slot_sum"]))
        ubs.append(float(g["slot_sum"]))
        A_rows.append(r_wt)
        lbs.append(float(g["weighted"]))
        ubs.append(float(g["weighted"]))

    integrality = np.ones(nvars, dtype=int)
    for _ in range(50):
        res = milp(
            c=np.zeros(nvars),
            integrality=integrality,
            bounds=Bounds(0, 1),
            constraints=LinearConstraint(np.array(A_rows, dtype=float), np.array(lbs, dtype=float), np.array(ubs, dtype=float)),
        )
        assert res.success, f"Causal Order MILP failed: {res.message}"
        sol = [int(round(v)) for v in res.x]
        order = [None] * N
        for e in range(N):
            pos = max(range(N), key=lambda p: sol[e * N + p])
            order[pos] = events[e]
        ans = ",".join(order)
        if (zlib.crc32(ans.encode("ascii")) & 0xFFFFFFFF) == target_crc:
            return ans
        # Add no-good cut
        cut = [1.0 if sol[i] == 1 else 0.0 for i in range(nvars)]
        A_rows.append(cut)
        lbs.append(-np.inf)
        ubs.append(float(N - 1))
    raise RuntimeError("Causal Order failed to find CRC-matching order")


def solve_mixed_radix(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    bases = data["bases"]
    probes = data["probes"]
    target = data["target"]
    ans_sha = data.get("answer_sha256")
    d = len(bases)

    def to_digits(n):
        ds = []
        for b in bases:
            ds.append(n % b)
            n //= b
        assert n == 0
        return ds

    canon_probes = [(to_digits(n), exp) for n, exp in probes]
    # Infer perm[slot] = canonical_idx
    perm = []
    for slot in range(d):
        cands = [i for i in range(d) if all(exp[slot] == can[i] for can, exp in canon_probes)]
        assert len(cands) == 1, f"Ambiguous Mixed Radix perm at slot {slot}: {cands}"
        perm.append(cands[0])
    assert sorted(perm) == list(range(d))

    inv_perm = [0] * d
    for slot, ci in enumerate(perm):
        inv_perm[ci] = slot

    td = [target[inv_perm[i]] for i in range(d)]
    val = 0
    mult = 1
    for digit, b in zip(td, bases):
        assert 0 <= digit < b
        val += digit * mult
        mult *= b
    ans = str(val)
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Mixed Radix sha256 mismatch"
    return ans


def solve_residue_mirror(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    rows = data["rows"]
    ans_sha = data.get("answer_sha256")
    m_c = re.search(r"v³\+(\d+)\*v\+(\d+)", spec)
    c1, c0 = (int(m_c.group(1)), int(m_c.group(2))) if m_c else (3, 5)

    good = []
    for p, s, prod, a, b, qtag, ctag in rows:
        disc = (s * s - 4 * prod) % p
        if pow(disc, (p - 1) // 2, p) not in (0, 1):
            continue
        r = _mod_sqrt(disc, p)
        inv2 = pow(2, p - 2, p)
        roots = {((s + r) * inv2) % p, ((s - r) * inv2) % p}
        cands = [
            v for v in roots
            if (a * v * v + b * v) % p == qtag % p and (v * v * v + c1 * v + c0) % p == ctag % p
        ]
        if len(cands) == 1:
            good.append((p, cands[0]))

    M = 1
    for p, _ in good:
        M *= p
    N = 0
    for p, v in good:
        Mi = M // p
        N += v * Mi * pow(Mi, p - 2, p)
    N %= M
    ans = str(N)
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Residue Mirror sha256 mismatch"
    return ans


def solve_two_half_rounds(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    probes = data["probes"]
    target = data["target"]
    ans_sha = data.get("answer_sha256")

    for high_L in (True, False):
        f_votes = [Counter() for _ in range(16)]
        g_votes = [Counter() for _ in range(16)]
        for x, y in probes:
            if high_L:
                li, ri = x >> 4, x & 0xF
                lo, ro = y >> 4, y & 0xF
            else:
                ri, li = x >> 4, x & 0xF
                ro, lo = y >> 4, y & 0xF
            f_votes[ri][li ^ lo] += 1
            g_votes[lo][ri ^ ro] += 1
        if not all(f_votes) or not all(g_votes):
            continue
        F = [c.most_common(1)[0][0] for c in f_votes]
        G = [c.most_common(1)[0][0] for c in g_votes]
        out = bytearray()
        for y in target:
            if high_L:
                lo, ro = y >> 4, y & 0xF
                ri = ro ^ G[lo]
                li = lo ^ F[ri]
                out.append((li << 4) | ri)
            else:
                ro, lo = y >> 4, y & 0xF
                ri = ro ^ G[lo]
                li = lo ^ F[ri]
                out.append((ri << 4) | li)
        try:
            cand = bytes(out).decode("ascii")
        except UnicodeDecodeError:
            continue
        if not ans_sha or hashlib.sha256(cand.encode("utf-8")).hexdigest() == ans_sha:
            return cand
    raise RuntimeError("Two Half-Rounds failed")


def solve_reordered_alphabet(cg):
    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    card = obs_map["card.json"]["json"]
    recs = obs_map["records.json"]["json"]
    m_ans = re.search(r"the (\d+) ASCII bytes at zero-based offset (\d+)", spec)
    assert m_ans, f"Cannot parse answer format from spec: {spec}"
    ans_len, ans_off = int(m_ans.group(1)), int(m_ans.group(2))

    # Build enc_char -> std_b32_char mapping via majority vote
    std_alpha = card["canonical_alphabet"]
    votes = {}
    for ex in card["examples"]:
        raw_b = bytes.fromhex(ex["raw"])
        std_s = base64.b32encode(raw_b).decode("ascii").rstrip("=")
        # If canonical_alphabet differs from RFC4648 base32, map through std_alpha
        enc_s = ex["encoded"]
        assert len(std_s) == len(enc_s)
        for ec, sc in zip(enc_s, std_s):
            votes.setdefault(ec, Counter())[sc] += 1

    enc_to_std = {ec: ctr.most_common(1)[0][0] for ec, ctr in votes.items()}
    assert len(enc_to_std) == 32 and len(set(enc_to_std.values())) == 32

    valid_by_ord = {}
    for r in recs:
        content = r["content"]
        if (zlib.crc32(content.encode("ascii")) & 0xFFFFFFFF) != r["crc32"]:
            continue
        valid_by_ord[r["order"]] = content

    joined = "".join(valid_by_ord[k] for k in sorted(valid_by_ord.keys()))
    std_joined = "".join(enc_to_std[c] for c in joined)
    pad = (-len(std_joined)) % 8
    decoded = base64.b32decode(std_joined + "=" * pad)
    assert len(decoded) == card["size"], f"Decoded size {len(decoded)} != {card['size']}"
    assert hashlib.sha256(decoded).hexdigest() == card["archive_sha256"], "Reordered Alphabet sha256 mismatch"
    return decoded[ans_off : ans_off + ans_len].decode("ascii")


def solve_sparse_quadratic_instrument(cg):
    import numpy as np

    spec = cg["specification"]
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    p = data["p"]
    probes = data["probes"]
    ans_sha = data.get("answer_sha256")
    d = len(probes[0][0])

    m_f = re.search(r"([a-zA-Z0-9]+) observations are false", spec)
    faults = parse_num_word(m_f.group(1)) if m_f else 18
    m_nz = re.search(r"and ([a-zA-Z0-9]+) nonzero cross products", spec)
    nz_cross = parse_num_word(m_nz.group(1)) if m_nz else 8

    # Feature matrix: [1, x0..x_{d-1}, x_i*x_j for 0<=i<j<d]
    pairs = [(i, j) for i in range(d) for j in range(i + 1, d)]
    M_cols = 1 + d + len(pairs)
    n_p = len(probes)
    need_good = n_p - faults

    X_np = np.zeros((n_p, M_cols), dtype=np.int64)
    Y_np = np.zeros(n_p, dtype=np.int64)
    for idx, (xv, yv) in enumerate(probes):
        X_np[idx, 0] = 1
        for i in range(d):
            X_np[idx, 1 + i] = xv[i] % p
        for k, (i, j) in enumerate(pairs):
            X_np[idx, 1 + d + k] = (xv[i] * xv[j]) % p
        Y_np[idx] = yv % p

    inv_tbl = [0] + [pow(a, p - 2, p) for a in range(1, p)]

    def solve_np(idxs):
        mat = np.empty((M_cols, M_cols + 1), dtype=np.int64)
        mat[:, :M_cols] = X_np[idxs]
        mat[:, M_cols] = Y_np[idxs]
        for col in range(M_cols):
            nz = np.nonzero(mat[col:, col])[0]
            if nz.size == 0:
                return None
            piv = col + int(nz[0])
            if piv != col:
                mat[[col, piv]] = mat[[piv, col]]
            iv = inv_tbl[int(mat[col, col])]
            mat[col, col:] = (mat[col, col:] * iv) % p
            factors = mat[:, col].copy()
            factors[col] = 0
            rows_nz = np.nonzero(factors)[0]
            if rows_nz.size:
                mat[rows_nz, col:] = (mat[rows_nz, col:] - np.outer(factors[rows_nz], mat[col, col:])) % p
        return mat[:, M_cols]

    rng = random.Random(39001)
    for _ in range(5000):
        idxs = rng.sample(range(n_p), M_cols)
        sol = solve_np(idxs)
        if sol is None:
            continue
        if int(np.count_nonzero(sol[1 + d :])) != nz_cross:
            continue
        preds = (X_np @ sol) % p
        good = int(np.sum(preds == Y_np))
        if good == need_good:
            ans = ",".join(str(int(v)) for v in sol)
            if not ans_sha or hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha:
                return ans
    raise RuntimeError("Sparse Quadratic Instrument RANSAC failed")


def solve_scarred_inscription(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["inscriptions.json"]["json"]
    alphabet = data["alphabet"]
    L = data["original_length"]
    records = sorted(data["records"], key=lambda r: r["index"])

    def edit_dist_le2(a, b):
        # Fast exact Levenshtein distance
        n, m = len(a), len(b)
        if abs(n - m) > 2:
            return False
        dp = list(range(m + 1))
        for i in range(1, n + 1):
            ndp = [i] + [0] * m
            ai = a[i - 1]
            for j in range(1, m + 1):
                ndp[j] = min(dp[j] + 1, ndp[j - 1] + 1, dp[j - 1] + (0 if ai == b[j - 1] else 1))
            dp = ndp
        return dp[m] <= 2

    def check_cand(s, copies, crc):
        if (zlib.crc32(s.encode("ascii")) & 0xFFFFFFFF) != crc:
            return False
        return all(edit_dist_le2(s, c) for c in copies)

    out_parts = []
    for rec in records:
        copies = rec["copies"]
        crc = rec["crc32"]
        # Initial estimate: prefix vote for left half, suffix vote for right half
        est = []
        for i in range(L):
            if i < L // 2:
                ch = Counter(c[i] for c in copies if i < len(c)).most_common(1)[0][0]
            else:
                off_from_end = L - i
                ch = Counter(c[-off_from_end] for c in copies if off_from_end <= len(c)).most_common(1)[0][0]
            est.append(ch)
        est = "".join(est)

        # Iterative alignment refinement (3 rounds)
        for _ in range(4):
            if check_cand(est, copies, crc):
                break
            aligned = []
            for c in copies:
                if len(c) == L + 1:
                    # Delete 1 char from c to best match est
                    best = None
                    for k in range(L + 1):
                        cand = c[:k] + c[k + 1 :]
                        d = sum(1 for a, b in zip(cand, est) if a != b)
                        if best is None or d < best[0]:
                            best = (d, cand)
                    aligned.append(best[1])
                elif len(c) == L - 1:
                    # Insert 1 gap '?' into c to best match est
                    best = None
                    for k in range(L):
                        cand = c[:k] + "?" + c[k:]
                        d = sum(1 for a, b in zip(cand, est) if a != "?" and a != b)
                        if best is None or d < best[0]:
                            best = (d, cand)
                    aligned.append(best[1])
                else:
                    aligned.append(c[:L])
            new_est = []
            for i in range(L):
                ctr = Counter(a[i] for a in aligned if a[i] != "?")
                new_est.append(ctr.most_common(1)[0][0])
            est = "".join(new_est)

        if not check_cand(est, copies, crc):
            # Try 1-char mutations
            found = None
            for i in range(L):
                for ch in alphabet:
                    if ch == est[i]:
                        continue
                    cand = est[:i] + ch + est[i + 1 :]
                    if check_cand(cand, copies, crc):
                        found = cand
                        break
                if found:
                    break
            assert found is not None, f"Failed Scarred Inscription index {rec['index']} (est={est})"
            est = found
        out_parts.append(est)
    return "".join(out_parts)


def solve_cipher_cages(cg):
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp

    obs_map = load_obs_map(cg)
    data = obs_map["cages.json"]["json"]
    N = data["size"]
    cages = data["cages"]
    givens = data["givens"]

    # Binary vars x[cell * N + (d - 1)] for cell in 0..N*N-1, d in 1..N
    nvars = N * N * N
    lb_v = np.zeros(nvars)
    ub_v = np.ones(nvars)

    for cell, val in givens:
        for d in range(1, N + 1):
            idx = cell * N + (d - 1)
            if d == val:
                lb_v[idx] = 1.0
            else:
                ub_v[idx] = 0.0

    A_rows = []
    lbs = []
    ubs = []

    # 1. Each cell has exactly 1 digit
    for cell in range(N * N):
        r = [0.0] * nvars
        for d in range(N):
            r[cell * N + d] = 1.0
        A_rows.append(r)
        lbs.append(1.0)
        ubs.append(1.0)
    # 2. Each row has each digit once
    for row in range(N):
        for d in range(N):
            r = [0.0] * nvars
            for col in range(N):
                r[(row * N + col) * N + d] = 1.0
            A_rows.append(r)
            lbs.append(1.0)
            ubs.append(1.0)
    # 3. Each col has each digit once
    for col in range(N):
        for d in range(N):
            r = [0.0] * nvars
            for row in range(N):
                r[(row * N + col) * N + d] = 1.0
            A_rows.append(r)
            lbs.append(1.0)
            ubs.append(1.0)
    # 4. Cage sums
    for cage in cages:
        r = [0.0] * nvars
        for cell in cage["cells"]:
            for d in range(N):
                r[cell * N + d] = float(d + 1)
        A_rows.append(r)
        lbs.append(float(cage["sum"]))
        ubs.append(float(cage["sum"]))

    res = milp(
        c=np.zeros(nvars),
        integrality=np.ones(nvars, dtype=int),
        bounds=Bounds(lb_v, ub_v),
        constraints=LinearConstraint(np.array(A_rows, dtype=float), np.array(lbs, dtype=float), np.array(ubs, dtype=float)),
    )
    assert res.success, f"Cipher Cages MILP failed: {res.message}"
    sol = [int(round(v)) for v in res.x]
    digits = []
    for cell in range(N * N):
        d = max(range(N), key=lambda k: sol[cell * N + k]) + 1
        digits.append(str(d))
    return "".join(digits)


def solve_drifted_public_clocks(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    tie_points = data["tie_points"]
    targets = data["targets"]
    ans_sha = data.get("answer_sha256")

    by_ch = {}
    for ch, utc, loc in tie_points:
        by_ch.setdefault(ch, []).append((utc, loc))

    quads = {}
    for ch, pts in by_ch.items():
        n = len(pts)
        best = (-1, None)
        for i in range(n):
            x1, y1 = pts[i]
            for j in range(i + 1, n):
                x2, y2 = pts[j]
                if x1 == x2:
                    continue
                for k in range(j + 1, n):
                    x3, y3 = pts[k]
                    if x3 == x1 or x3 == x2:
                        continue
                    # Exact integer solve for a*x^2 + b*x + c = y
                    # (y2-y1)/(x2-x1) = a*(x1+x2) + b
                    # (y3-y1)/(x3-x1) = a*(x1+x3) + b
                    if (y2 - y1) % (x2 - x1) != 0 or (y3 - y1) % (x3 - x1) != 0:
                        continue
                    s12 = (y2 - y1) // (x2 - x1)
                    s13 = (y3 - y1) // (x3 - x1)
                    if (s13 - s12) % (x3 - x2) != 0:
                        continue
                    a = (s13 - s12) // (x3 - x2)
                    if a <= 0:
                        continue
                    b = s12 - a * (x1 + x2)
                    c = y1 - a * x1 * x1 - b * x1
                    good = sum(1 for x, y in pts if a * x * x + b * x + c == y)
                    if good > best[0]:
                        best = (good, (a, b, c))
                if best[0] >= n - 2:
                    break
            if best[0] >= n - 2:
                break
        assert best[1] is not None, f"Failed quadratic fit for channel {ch}"
        quads[ch] = best[1]

    res = []
    for ch, loc in targets:
        a, b, c = quads[ch]
        disc = b * b - 4 * a * (c - loc)
        assert disc >= 0
        sq = math.isqrt(disc)
        assert sq * sq == disc
        roots = []
        for num in (-b + sq, -b - sq):
            if num % (2 * a) == 0:
                t = num // (2 * a)
                if 0 <= t < 100000:
                    roots.append(t)
        roots = sorted(set(roots))
        assert len(roots) == 1, f"Ambiguous root for ({ch}, {loc}): {roots}"
        res.append(str(roots[0]))

    ans = ",".join(res)
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Drifted Public Clocks sha256 mismatch"
    return ans


def solve_mutual_preference(cg):
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp

    obs_map = load_obs_map(cg)
    data = obs_map["preferences.json"]["json"]
    lp = data["left_preferences"]
    rp = data["right_preferences"]
    costs = data["costs"]
    N = len(lp)
    nvars = N * N

    # Ranks: l_rank[i][j] = rank of right j in left i's list (smaller = better)
    l_rank = [[0] * N for _ in range(N)]
    r_rank = [[0] * N for _ in range(N)]
    for i in range(N):
        for rk, j in enumerate(lp[i]):
            l_rank[i][j] = rk
    for j in range(N):
        for rk, i in enumerate(rp[j]):
            r_rank[j][i] = rk

    c_obj = np.array([costs[i][j] for i in range(N) for j in range(N)], dtype=float)
    A_rows = []
    lbs = []
    ubs = []

    for i in range(N):
        r = [0.0] * nvars
        for j in range(N):
            r[i * N + j] = 1.0
        A_rows.append(r)
        lbs.append(1.0)
        ubs.append(1.0)
    for j in range(N):
        r = [0.0] * nvars
        for i in range(N):
            r[i * N + j] = 1.0
        A_rows.append(r)
        lbs.append(1.0)
        ubs.append(1.0)
    # Stability: for each (i, j), x[i,j] + sum_{j' preferred by i to j} x[i,j'] + sum_{i' preferred by j to i} x[i',j] >= 1
    for i in range(N):
        for j in range(N):
            r = [0.0] * nvars
            r[i * N + j] = 1.0
            for j2 in range(N):
                if l_rank[i][j2] < l_rank[i][j]:
                    r[i * N + j2] = 1.0
            for i2 in range(N):
                if r_rank[j][i2] < r_rank[j][i]:
                    r[i2 * N + j] = 1.0
            A_rows.append(r)
            lbs.append(1.0)
            ubs.append(np.inf)

    A_mat = np.array(A_rows, dtype=float)
    lb_arr = np.array(lbs, dtype=float)
    ub_arr = np.array(ubs, dtype=float)
    integrality = np.ones(nvars, dtype=int)

    res = milp(
        c=c_obj,
        integrality=integrality,
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(A_mat, lb_arr, ub_arr),
    )
    assert res.success, f"Mutual Preference MILP failed: {res.message}"
    sol_x = [int(round(v)) for v in res.x]
    partner = [max(range(N), key=lambda j: sol_x[i * N + j]) for i in range(N)]
    opt_cost = sum(costs[i][partner[i]] for i in range(N))

    # Lexicographic tie-break check
    A_opt = np.vstack([A_mat, c_obj.reshape(1, -1)])
    lb_opt = np.concatenate([lb_arr, [opt_cost - 0.5]])
    ub_opt = np.concatenate([ub_arr, [opt_cost + 0.5]])
    cut = np.array([[1.0 if sol_x[k] == 1 else 0.0 for k in range(nvars)]])
    r2 = milp(
        c=np.zeros(nvars),
        integrality=integrality,
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(np.vstack([A_opt, cut]), np.concatenate([lb_opt, [-np.inf]]), np.concatenate([ub_opt, [N - 0.5]])),
    )
    if r2.success:
        lb_v = np.zeros(nvars)
        ub_v = np.ones(nvars)
        lex_p = []
        for i in range(N):
            picked = None
            for j in range(N):
                lb_t = lb_v.copy()
                ub_t = ub_v.copy()
                for j2 in range(N):
                    if j2 == j:
                        lb_t[i * N + j2] = 1.0
                    else:
                        ub_t[i * N + j2] = 0.0
                rt = milp(
                    c=np.zeros(nvars),
                    integrality=integrality,
                    bounds=Bounds(lb_t, ub_t),
                    constraints=LinearConstraint(A_opt, lb_opt, ub_opt),
                )
                if rt.success:
                    lb_v, ub_v = lb_t, ub_t
                    picked = j
                    break
            assert picked is not None
            lex_p.append(picked)
        partner = lex_p

    # Verify stability explicitly
    inv_p = [0] * N
    for i, j in enumerate(partner):
        inv_p[j] = i
    for i in range(N):
        for j in range(N):
            if l_rank[i][j] < l_rank[i][partner[i]] and r_rank[j][i] < r_rank[j][inv_p[j]]:
                raise AssertionError(f"Unstable pair ({i},{j})")

    return f"{opt_cost}|{','.join(str(j) for j in partner)}"


def solve_postfix_scriptorium(cg):
    import itertools

    obs_map = load_obs_map(cg)
    data = obs_map["experiments.json"]["json"]
    ops = data["operators"]
    faults = data["faults"]
    cal = data["calibration"]
    prog = data["program"]
    target_crc = data["crc32"]
    need = len(cal) - faults

    op_names = ["ADD", "SUB", "MUL", "XOR", "ROL", "MIX"]

    def eval_expr(expr, op_map):
        st = []
        for tok in expr:
            if isinstance(tok, int):
                st.append(tok & 0xFF)
            else:
                b = st.pop()
                a = st.pop()
                nm = op_map[tok]
                if nm == "ADD":
                    st.append((a + b) & 0xFF)
                elif nm == "SUB":
                    st.append((a - b) & 0xFF)
                elif nm == "MUL":
                    st.append((a * b) & 0xFF)
                elif nm == "XOR":
                    st.append(a ^ b)
                elif nm == "ROL":
                    sh = b & 7
                    st.append(((a << sh) | (a >> (8 - sh))) & 0xFF)
                elif nm == "MIX":
                    st.append((3 * a + 5 * b) & 0xFF)
        assert len(st) == 1
        return st[0]

    found = []
    for perm in itertools.permutations(op_names):
        op_map = dict(zip(ops, perm))
        bad = 0
        for item in cal:
            if eval_expr(item["expression"], op_map) != item["result"]:
                bad += 1
                if bad > faults:
                    break
        if bad == faults:
            found.append(op_map)
    assert len(found) == 1, f"Expected 1 Postfix Scriptorium map, got {len(found)}"
    op_map = found[0]

    out = bytes(eval_expr(expr, op_map) for expr in prog)
    assert (zlib.crc32(out) & 0xFFFFFFFF) == target_crc, "Postfix Scriptorium CRC32 mismatch"
    pairs = ",".join(f"{t}:{op_map[t]}" for t in sorted(ops))
    return f"{out.decode('ascii')}|{pairs}"


def solve_coupled_placement(cg):
    import subprocess

    obs_map = load_obs_map(cg)
    data = obs_map["placement.json"]["json"]
    D = data["distance"]
    P = data["placement"]
    W = data["interaction"]
    N = len(D)

    lines = [str(N)]
    for row in D:
        lines.append(" ".join(str(x) for x in row))
    for row in P:
        lines.append(" ".join(str(-1 if x is None else x) for x in row))
    for row in W:
        lines.append(" ".join(str(x) for x in row))
    inp = "\n".join(lines) + "\n"

    bin_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "qap_solve")
    res = subprocess.run([bin_path], input=inp, text=True, capture_output=True, check=True)
    toks = res.stdout.strip().split()
    opt_cost = int(toks[0])
    assign = [int(x) for x in toks[1:]]
    assert len(assign) == N and sorted(assign) == list(range(N))
    # Verify exact cost
    calc = sum(P[i][assign[i]] for i in range(N))
    for i in range(N):
        for j in range(i + 1, N):
            calc += W[i][j] * D[assign[i]][assign[j]]
    assert calc == opt_cost, f"QAP cost mismatch {calc} != {opt_cost}"
    return f"{','.join(str(x) for x in assign)}|{opt_cost}"


def solve_extension_field_bus(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    probes = data["probes"]
    target = data["target"]
    ans_sha = data.get("answer_sha256")
    d = len(probes[0][0])
    n_p = len(probes)

    # GF(2^8) mod x^8 + x^4 + x^3 + x + 1 (0x11b)
    def gf_mul(a, b):
        res = 0
        while b:
            if b & 1:
                res ^= a
            a <<= 1
            if a & 0x100:
                a ^= 0x11B
            b >>= 1
        return res

    mul_tbl = [[gf_mul(a, b) for b in range(256)] for a in range(256)]
    inv_tbl = [0] * 256
    for a in range(1, 256):
        for b in range(1, 256):
            if mul_tbl[a][b] == 1:
                inv_tbl[a] = b
                break

    def solve_gf256(rows, rhs):
        m = len(rows[0])
        M = [r[:] + [y] for r, y in zip(rows, rhs)]
        for col in range(m):
            piv = None
            for r in range(col, len(M)):
                if M[r][col] != 0:
                    piv = r
                    break
            if piv is None:
                return None
            if piv != col:
                M[col], M[piv] = M[piv], M[col]
            iv = inv_tbl[M[col][col]]
            row_c = M[col]
            mt_iv = mul_tbl[iv]
            for j in range(col, m + 1):
                row_c[j] = mt_iv[row_c[j]]
            for r in range(len(M)):
                if r != col and M[r][col] != 0:
                    mt_f = mul_tbl[M[r][col]]
                    row_r = M[r]
                    for j in range(col, m + 1):
                        row_r[j] ^= mt_f[row_c[j]]
        return [M[i][m] for i in range(m)]

    def inv_mat_gf256(A):
        n = len(A)
        M = [A[i][:] + [1 if i == j else 0 for j in range(n)] for i in range(n)]
        for col in range(n):
            piv = None
            for r in range(col, n):
                if M[r][col] != 0:
                    piv = r
                    break
            assert piv is not None, "GF(256) matrix not invertible"
            if piv != col:
                M[col], M[piv] = M[piv], M[col]
            iv = inv_tbl[M[col][col]]
            mt_iv = mul_tbl[iv]
            M[col] = [mt_iv[v] for v in M[col]]
            for r in range(n):
                if r != col and M[r][col] != 0:
                    mt_f = mul_tbl[M[r][col]]
                    M[r] = [M[r][j] ^ mt_f[M[col][j]] for j in range(2 * n)]
        return [row[n:] for row in M]

    rng = random.Random(43001)
    A = []
    b = []
    for j in range(d):
        best_cnt = -1
        best_sol = None
        for _ in range(800):
            sub = rng.sample(probes, d + 1)
            rows = [x + [1] for x, _ in sub]
            rhs = [y[j] for _, y in sub]
            sol = solve_gf256(rows, rhs)
            if sol is None:
                continue
            cnt = 0
            for x, y in probes:
                acc = sol[d]
                for a_k, x_k in zip(sol[:d], x):
                    acc ^= mul_tbl[a_k][x_k]
                if acc == y[j]:
                    cnt += 1
            if cnt > best_cnt:
                best_cnt = cnt
                best_sol = sol
                if best_cnt == n_p:
                    break
        assert best_sol is not None and best_cnt >= n_p - 12, f"Extension Field Bus row {j} low consensus {best_cnt}/{n_p}"
        A.append(best_sol[:d])
        b.append(best_sol[d])

    A_inv = inv_mat_gf256(A)
    out = bytearray()
    for y in target:
        yb = [y[i] ^ b[i] for i in range(d)]
        for i in range(d):
            val = 0
            for k in range(d):
                val ^= mul_tbl[A_inv[i][k]][yb[k]]
            out.append(val)

    ans = bytes(out).rstrip(b"\x00").decode("ascii")
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Extension Field Bus sha256 mismatch"
    return ans


def solve_broken_telegraph(cg):
    import itertools

    obs_map = load_obs_map(cg)
    data = obs_map["telegraph.json"]["json"]
    partial = data["partial_lengths"]
    erased_ms = data["erased_length_multiset"]
    lanes = data["lanes"]
    tx_bits_str = data["transmitted_bits"]
    windows = data["burst_windows"]
    blens = data["burst_lengths"]
    pt_len = data["plaintext_length"]
    target_crc = data["crc32"]

    N = len(tx_bits_str)
    tx_bits = [1 if c == "1" else 0 for c in tx_bits_str]

    # Map transmitted index -> raw deinterleaved index
    lane_counts = [(N - l + lanes - 1) // lanes for l in range(lanes)]
    tx_to_raw = [0] * N
    raw_base = [0] * N
    pos = 0
    for l in range(lanes):
        for k in range(lane_counts[l]):
            r_idx = k * lanes + l
            tx_to_raw[pos] = r_idx
            raw_base[r_idx] = tx_bits[pos]
            pos += 1
    assert pos == N

    # Build candidate bursts for each window: list of (start, blen, tuple_of_raw_indices)
    win_bursts = []
    for w_start, w_end in windows:
        bs = []
        for bl in blens:
            for s in range(w_start, w_end - bl + 1):
                raw_flips = tuple(tx_to_raw[p] for p in range(s, s + bl))
                bs.append((s, bl, raw_flips))
        win_bursts.append(bs)

    # Check if windows are disjoint in raw index space to allow 2-stage fast decoding
    r0_min = min(r for _, _, rfs in win_bursts[0] for r in rfs)
    r0_max = max(r for _, _, rfs in win_bursts[0] for r in rfs)
    r1_min = min(r for _, _, rfs in win_bursts[1] for r in rfs)
    r1_max = max(r for _, _, rfs in win_bursts[1] for r in rfs)

    missing_chars = sorted(ch for ch, ln in partial.items() if ln is None)
    unique_perms = sorted(set(itertools.permutations(erased_ms)))

    def build_trie(lengths_dict):
        items = sorted(lengths_dict.items(), key=lambda kv: (kv[1], ord(kv[0])))
        code = 0
        prev_len = 0
        # Flat array trie: left[node], right[node], leaf[node] (char or None)
        left = [-1]
        right = [-1]
        leaf = [None]
        for ch, ln in items:
            if prev_len > 0:
                code <<= ln - prev_len
            prev_len = ln
            node = 0
            for shift in range(ln - 1, -1, -1):
                b = (code >> shift) & 1
                nxt = right[node] if b else left[node]
                if nxt == -1:
                    nxt = len(left)
                    left.append(-1)
                    right.append(-1)
                    leaf.append(None)
                    if b:
                        right[node] = nxt
                    else:
                        left[node] = nxt
                node = nxt
            leaf[node] = ch
            code += 1
        return left, right, leaf

    # Order the two windows by earliest affected raw bit
    if r0_max < r1_min:
        disjoint = True
        first_w, second_w = 0, 1
        cut1, cut2 = r0_min, r1_min
    elif r1_max < r0_min:
        disjoint = True
        first_w, second_w = 1, 0
        cut1, cut2 = r1_min, r0_min
    else:
        disjoint = False

    def run_range(bits, start_i, end_i, node, chars, left, right, leaf):
        for i in range(start_i, end_i):
            node = right[node] if bits[i] else left[node]
            if node == -1:
                return -1, False
            ch = leaf[node]
            if ch is not None:
                chars.append(ch)
                if len(chars) > pt_len:
                    return -1, False
                node = 0
        return node, True

    matches = []
    bits = raw_base[:]

    for perm in unique_perms:
        ldict = dict(partial)
        for ch, ln in zip(missing_chars, perm):
            ldict[ch] = ln
        left, right, leaf = build_trie(ldict)

        if disjoint:
            # Stage 0: decode clean prefix [0, cut1)
            chars0 = []
            node0, ok0 = run_range(bits, 0, cut1, 0, chars0, left, right, leaf)
            if not ok0:
                continue
            # Stage 1: try bursts in first_w, decode [cut1, cut2)
            stage1 = []
            for s1, bl1, rfs1 in win_bursts[first_w]:
                for r in rfs1:
                    bits[r] ^= 1
                chars1 = list(chars0)
                node1, ok1 = run_range(bits, cut1, cut2, node0, chars1, left, right, leaf)
                for r in rfs1:
                    bits[r] ^= 1
                if ok1:
                    stage1.append((s1, bl1, node1, chars1))
            if not stage1:
                continue
            # Stage 2: for each burst in second_w, decode [cut2, N) from each surviving (node1, len(chars1))
            # Group stage1 by node1 to avoid redundant decoding!
            by_node1 = {}
            for s1, bl1, node1, chars1 in stage1:
                by_node1.setdefault(node1, []).append((s1, bl1, chars1))
            for s2, bl2, rfs2 in win_bursts[second_w]:
                for r in rfs2:
                    bits[r] ^= 1
                for node1, s1_list in by_node1.items():
                    tail_chars = []
                    node2, ok2 = run_range(bits, cut2, N, node1, tail_chars, left, right, leaf)
                    if ok2 and node2 == 0:
                        tlen = len(tail_chars)
                        for s1, bl1, chars1 in s1_list:
                            if len(chars1) + tlen == pt_len:
                                msg = "".join(chars1) + "".join(tail_chars)
                                if (zlib.crc32(msg.encode("ascii")) & 0xFFFFFFFF) == target_crc:
                                    b_pair = [(s1, bl1), (s2, bl2)] if first_w == 0 else [(s2, bl2), (s1, bl1)]
                                    matches.append((msg, b_pair, dict(zip(missing_chars, perm))))
                for r in rfs2:
                    bits[r] ^= 1
        else:
            for s0, bl0, rfs0 in win_bursts[0]:
                for r in rfs0:
                    bits[r] ^= 1
                for s1, bl1, rfs1 in win_bursts[1]:
                    for r in rfs1:
                        bits[r] ^= 1
                    chars = []
                    node, ok = run_range(bits, 0, N, 0, chars, left, right, leaf)
                    if ok and node == 0 and len(chars) == pt_len:
                        msg = "".join(chars)
                        if (zlib.crc32(msg.encode("ascii")) & 0xFFFFFFFF) == target_crc:
                            matches.append((msg, [(s0, bl0), (s1, bl1)], dict(zip(missing_chars, perm))))
                    for r in rfs1:
                        bits[r] ^= 1
                for r in rfs0:
                    bits[r] ^= 1

    assert len(matches) == 1, f"Expected 1 Broken Telegraph match, got {len(matches)}"
    msg, b_pair, miss_map = matches[0]
    b_str = ",".join(f"{s}:{bl}" for s, bl in b_pair)
    m_str = ",".join(f"{ch}:{miss_map[ch]}" for ch in missing_chars)
    return f"{msg}|{b_str}|{m_str}"


def solve_serial_operators(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    p = data["p"]
    probes = data["probes"]
    prog = data["program"]
    term = data["terminal"]
    ans_sha = data.get("answer_sha256")

    by_op = {}
    for op, x, y in probes:
        by_op.setdefault(op, []).append((x, y))

    op_ab = {}
    for op, pts in by_op.items():
        votes = Counter()
        for i in range(len(pts)):
            x1, y1 = pts[i]
            for j in range(i + 1, len(pts)):
                x2, y2 = pts[j]
                dx = (x2 - x1) % p
                if dx == 0:
                    continue
                a = ((y2 - y1) * pow(dx, p - 2, p)) % p
                b = (y1 - a * x1) % p
                votes[(a, b)] += 1
        op_ab[op] = votes.most_common(1)[0][0]

    val = term
    for op in reversed(prog):
        a, b = op_ab[op]
        val = ((val - b) * pow(a, p - 2, p)) % p

    ans = str(val)
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Serial Operators sha256 mismatch"
    return ans


def solve_projective_alphabet(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    p = data["p"]
    probes = data["probes"]
    target = data["target"]
    ans_sha = data.get("answer_sha256")

    def to_proj(v):
        return (1, 0) if v == p else (v % p, 1)

    def from_proj(u0, u1):
        u0 %= p
        u1 %= p
        if u1 == 0:
            return p
        return (u0 * pow(u1, p - 2, p)) % p

    proj_probes = [(to_proj(x), to_proj(y)) for x, y in probes]
    n_p = len(probes)
    rng = random.Random(44002)

    best_cnt = -1
    best_abcd = None
    for _ in range(1000):
        sub = rng.sample(proj_probes, 3)
        # Equation: y1*x0*a + y1*x1*b - y0*x0*c - y0*x1*d = 0
        # Try fixing d = 1 first, else c = 1
        for fix_idx in (3, 2):
            rows = []
            rhs = []
            for (x0, x1), (y0, y1) in sub:
                full = [(y1 * x0) % p, (y1 * x1) % p, (-y0 * x0) % p, (-y0 * x1) % p]
                r = [full[k] for k in range(4) if k != fix_idx]
                rows.append(r)
                rhs.append((-full[fix_idx]) % p)
            sol = _solve_lin_mod(rows, rhs, p)
            if sol is None:
                continue
            abcd = []
            si = 0
            for k in range(4):
                if k == fix_idx:
                    abcd.append(1)
                else:
                    abcd.append(sol[si])
                    si += 1
            a, b, c, d = abcd
            if (a * d - b * c) % p == 0:
                continue
            cnt = 0
            for (x0, x1), (y0, y1) in proj_probes:
                ny0 = (a * x0 + b * x1) % p
                ny1 = (c * x0 + d * x1) % p
                if (ny0 * y1 - ny1 * y0) % p == 0:
                    cnt += 1
            if cnt > best_cnt:
                best_cnt = cnt
                best_abcd = abcd
        if best_cnt >= n_p - 9:
            break

    assert best_abcd is not None and best_cnt >= n_p - 12, f"Projective Alphabet low consensus {best_cnt}/{n_p}"
    a, b, c, d = best_abcd
    # Inverse of [[a, b], [c, d]] is [[d, -b], [-c, a]]
    out = bytearray()
    for y in target:
        y0, y1 = to_proj(y)
        x0 = (d * y0 - b * y1) % p
        x1 = (-c * y0 + a * y1) % p
        xv = from_proj(x0, x1)
        assert 0 <= xv < 256
        out.append(xv)
    ans = bytes(out).decode("ascii")
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Projective Alphabet sha256 mismatch"
    return ans


def solve_fragmented_seating(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["seating.json"]["json"]
    names = data["names"]
    N = len(names)
    idx_of = {nm: i for i, nm in enumerate(names)}

    # Build adjacency constraints: cons[u] = list of (v, kind, val, is_a)
    cons = [[] for _ in range(N)]
    for c in data["constraints"]:
        a = idx_of[c["a"]]
        b = idx_of[c["b"]]
        k = c["kind"]
        v = c["value"]
        cons[a].append((b, k, v, True))
        cons[b].append((a, k, v, False))

    # Order variables by highest constraint degree
    order = sorted(range(N), key=lambda u: -len(cons[u]))
    pos = [-1] * N
    used = [False] * N
    solutions = []

    def check(u, pu):
        for v, k, val, is_a in cons[u]:
            pv = pos[v]
            if pv == -1:
                continue
            pa, pb = (pu, pv) if is_a else (pv, pu)
            if k == "before":
                if not (pa < pb):
                    return False
            elif k == "distance":
                if abs(pa - pb) != val:
                    return False
            elif k == "parity":
                if (abs(pa - pb) & 1) != val:
                    return False
            elif k == "gap":
                if abs(pa - pb) < val:
                    return False
            else:
                raise ValueError(f"Unknown seating constraint kind: {k}")
        return True

    def bt(depth):
        if len(solutions) >= 2:
            return
        if depth == N:
            arr = [None] * N
            for u, pu in enumerate(pos):
                arr[pu] = names[u]
            solutions.append(arr)
            return
        u = order[depth]
        for slot in range(N):
            if used[slot]:
                continue
            if check(u, slot):
                pos[u] = slot
                used[slot] = True
                bt(depth + 1)
                used[slot] = False
                pos[u] = -1

    bt(0)
    assert len(solutions) == 1, f"Expected 1 Fragmented Seating solution, got {len(solutions)}"
    return ",".join(solutions[0])


def solve_fracture_plane(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["polygon.json"]["json"]
    N = data["vertices"]
    C = data["diagonal_cost"]

    # dp[i][j] = (min_internal_cost, sorted_tuple_of_internal_diagonals) for sub-polygon i..j (excluding edge i-j)
    INF = 10**18
    dp = [[(0, ()) for _ in range(N)] for _ in range(N)]

    for length in range(2, N):
        for i in range(N - length):
            j = i + length
            best_c = INF
            best_d = None
            for k in range(i + 1, j):
                c1, d1 = dp[i][k]
                c2, d2 = dp[k][j]
                add_c = (C[i][k] if k > i + 1 else 0) + (C[k][j] if j > k + 1 else 0)
                tot = c1 + c2 + add_c
                if tot < best_c:
                    best_c = tot
                    extra = []
                    if k > i + 1:
                        extra.append((i, k))
                    if j > k + 1:
                        extra.append((k, j))
                    best_d = tuple(sorted(d1 + d2 + tuple(extra)))
                elif tot == best_c:
                    extra = []
                    if k > i + 1:
                        extra.append((i, k))
                    if j > k + 1:
                        extra.append((k, j))
                    cand_d = tuple(sorted(d1 + d2 + tuple(extra)))
                    if cand_d < best_d:
                        best_d = cand_d
            dp[i][j] = (best_c, best_d)

    opt_cost, diags = dp[0][N - 1]
    assert len(diags) == N - 3
    return f"{opt_cost}|{','.join(f'{a}-{b}' for a, b in diags)}"


def solve_quiet_carrier(cg):
    import numpy as np

    obs_map = load_obs_map(cg)
    rc = obs_map["receiver.json"]["json"]
    pilot_raw = base64.b64decode(obs_map["pilot.i16"]["base64"])
    cap_raw = base64.b64decode(obs_map["capture.i16"]["base64"])
    pilot = np.frombuffer(pilot_raw, dtype="<i2").astype(np.int64)
    cap = np.frombuffer(cap_raw, dtype="<i2").astype(np.int64)

    base_cands = rc["base_candidates"]
    per_cands = rc["extra_period_candidates"]
    chip_cands = rc["chip_candidates"]
    sync_str = rc["sync"]
    s_lo, s_hi = rc["start_interval"]
    payload_bytes = rc["payload_bytes"]
    chip_len = len(chip_cands[0])

    # Step 1: infer (base, extra_period) from pilot (alternating signs +1,-1,+1,-1,...)
    best_bp = (-1, None, None)
    n_pilot = len(pilot)
    for base in base_cands:
        for per in per_cands:
            # Generate expected alternating-sign waveform of length n_pilot
            wave = []
            c_idx = 0
            while len(wave) < n_pilot:
                sign = 1 if (c_idx % 2 == 0) else -1
                dur = base + (1 if (c_idx + 1) % per == 0 else 0)
                wave.extend([sign] * dur)
                c_idx += 1
            w_arr = np.array(wave[:n_pilot], dtype=np.int64)
            score = abs(int(np.dot(pilot, w_arr)))
            if score > best_bp[0]:
                best_bp = (score, base, per)
    _, base, per = best_bp

    # Step 2: compute exact sample offsets for every chip in a frame
    n_sync = len(sync_str)
    n_cw = payload_bytes * 2
    n_pay_bits = n_cw * 7
    total_bits = n_sync + n_pay_bits
    total_chips = total_bits * chip_len

    chip_starts = [0] * (total_chips + 1)
    for c in range(total_chips):
        chip_starts[c + 1] = chip_starts[c] + base + (1 if (c + 1) % per == 0 else 0)
    frame_samples = chip_starts[total_chips]
    sync_chips = n_sync * chip_len
    sync_samples = chip_starts[sync_chips]

    # Prefix sums of capture for O(1) chip integration
    pref = np.zeros(len(cap) + 1, dtype=np.int64)
    pref[1:] = np.cumsum(cap)

    sync_signs = [1 if ch == "1" else -1 for ch in sync_str]
    max_start = min(s_hi, len(cap) - frame_samples)

    # Correlate sync waveform for each chip candidate across [s_lo, max_start]
    peaks = []
    for ci, code in enumerate(chip_cands):
        # Expand sync waveform
        sw = []
        for bi, bsign in enumerate(sync_signs):
            for k in range(chip_len):
                c_idx = bi * chip_len + k
                val = bsign * code[k]
                dur = base + (1 if (c_idx + 1) % per == 0 else 0)
                sw.extend([val] * dur)
        sw_arr = np.array(sw, dtype=np.int64)
        assert len(sw_arr) == sync_samples
        seg = cap[s_lo : max_start + sync_samples]
        corr = np.correlate(seg, sw_arr, mode="valid")
        abs_corr = np.abs(corr)
        # Keep top 5 peaks per chip candidate
        top_idxs = np.argsort(abs_corr)[-5:][::-1]
        for idx in top_idxs:
            st = s_lo + int(idx)
            pol = 1 if corr[idx] >= 0 else -1
            peaks.append((int(abs_corr[idx]), ci, st, pol))

    peaks.sort(reverse=True)
    # Try top peaks (there are 2 overlapping frames, 1 genuine + 1 decoy)
    valid_msgs = set()
    chip_starts_np = np.array(chip_starts[:-1], dtype=np.int64)
    chip_ends_np = np.array(chip_starts[1:], dtype=np.int64)

    for score, ci, st, pol in peaks[:20]:
        code = np.array(chip_cands[ci], dtype=np.int64) * pol
        # Integrate all chips in one vectorized op
        chip_sums = pref[st + chip_ends_np] - pref[st + chip_starts_np]
        bit_corrs = chip_sums.reshape(total_bits, chip_len) @ code
        bits = [1 if v > 0 else 0 for v in bit_corrs]
        # Verify sync bits match (either direct or inverted if bit mapping was 0->+1, 1->-1)
        for invert_bits in (False, True):
            b_try = [1 - b for b in bits] if invert_bits else bits
            if "".join(str(b) for b in b_try[:n_sync]) != sync_str:
                continue
            p_bits = b_try[n_sync:]
            # Deinterleave column-major: 7 rows of n_cw bits -> n_cw codewords of 7 bits
            nibbles = []
            for w in range(n_cw):
                cw = [p_bits[j * n_cw + w] for j in range(7)]
                s1 = cw[0] ^ cw[2] ^ cw[4] ^ cw[6]
                s2 = cw[1] ^ cw[2] ^ cw[5] ^ cw[6]
                s4 = cw[3] ^ cw[4] ^ cw[5] ^ cw[6]
                syn = s1 | (s2 << 1) | (s4 << 2)
                if syn != 0:
                    cw[syn - 1] ^= 1
                nib = (cw[2] << 3) | (cw[4] << 2) | (cw[5] << 1) | cw[6]
                nibbles.append(nib)
            for high_first in (True, False):
                buf = bytearray(payload_bytes)
                for i in range(payload_bytes):
                    if high_first:
                        buf[i] = (nibbles[2 * i] << 4) | nibbles[2 * i + 1]
                    else:
                        buf[i] = (nibbles[2 * i + 1] << 4) | nibbles[2 * i]
                crc = struct.unpack(">I", buf[-4:])[0]
                if (zlib.crc32(buf[:-4]) & 0xFFFFFFFF) == crc:
                    try:
                        valid_msgs.add(bytes(buf[:-4]).decode("ascii"))
                    except UnicodeDecodeError:
                        pass

    assert len(valid_msgs) == 1, f"Expected 1 Quiet Carrier message, got {valid_msgs}"
    return valid_msgs.pop()


def solve_fractional_press(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["press.json"]["json"]
    alphabet = data["alphabet"]
    weights = data["weights"]
    length = data["length"]
    tag = int(data["tag_hex"], 16)
    den = 1 << data["denominator_power"]
    target_crc = data["crc32"]

    cum = [0]
    for w in weights:
        cum.append(cum[-1] + w)
    W = cum[-1]

    r_num = tag
    r_den = den
    chars = []
    for _ in range(length):
        pos = (r_num * W) // r_den
        # Binary search or scan cum
        lo, hi = 0, len(weights) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if cum[mid + 1] <= pos:
                lo = mid + 1
            else:
                hi = mid
        i = lo
        assert cum[i] <= pos < cum[i + 1]
        chars.append(alphabet[i])
        r_num = r_num * W - cum[i] * r_den
        r_den = r_den * weights[i]

    msg = "".join(chars)
    assert (zlib.crc32(msg.encode("ascii")) & 0xFFFFFFFF) == target_crc, "Fractional Press CRC32 mismatch"
    return msg


def solve_root_register(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["observations.json"]["json"]
    p = data["p"]
    coeffs = [c % p for c in data["coefficients"]]
    ans_sha = data.get("answer_sha256")

    def trim(A):
        A = A[:]
        while len(A) > 1 and A[-1] == 0:
            A.pop()
        return A

    def poly_mod(A, B):
        _, rem = _poly_gcd_fp(B, B, p)[1](A, B)
        return rem

    def poly_mul_mod(A, B, M):
        prod = _poly_mul_fp(A, B, p)
        return poly_mod(prod, M)

    def poly_pow_mod(base, exp, M):
        res = [1]
        b = poly_mod(base, M)
        while exp > 0:
            if exp & 1:
                res = poly_mul_mod(res, b, M)
            b = poly_mul_mod(b, b, M)
            exp >>= 1
        return res

    # Normalize monic
    coeffs = trim(coeffs)
    iv = pow(coeffs[-1], p - 2, p)
    coeffs = [(c * iv) % p for c in coeffs]

    rng = random.Random(47001)
    roots = []

    def split(F):
        F = trim(F)
        deg = len(F) - 1
        if deg == 0:
            return
        if deg == 1:
            roots.append((-F[0] * pow(F[1], p - 2, p)) % p)
            return
        # Check if 0 is a root
        if F[0] == 0:
            roots.append(0)
            split(F[1:])
            return
        while True:
            a = rng.randrange(p)
            # compute (x + a)^((p-1)//2) - 1 mod F
            h = poly_pow_mod([a, 1], (p - 1) // 2, F)
            h[0] = (h[0] - 1) % p
            G, divmod_fp = _poly_gcd_fp(F, h, p)
            if 0 < len(G) - 1 < deg:
                Q, rem = divmod_fp(F, G)
                assert rem == [0]
                split(G)
                split(Q)
                return

    split(coeffs)
    roots.sort()
    ans = ",".join(str(r) for r in roots)
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha, "Root Register sha256 mismatch"
    return ans


def solve_sealed_cargo(cg):
    obs_map = load_obs_map(cg)
    data = obs_map["cargo.json"]["json"]
    weights = data["weights"]
    cap = data["capacity"]
    incomp = data["incompatibilities"]
    N = len(weights)

    incomp_mask = [0] * N
    for u, v in incomp:
        incomp_mask[u] |= 1 << v
        incomp_mask[v] |= 1 << u

    # Enumerate all valid non-empty single-container bitmasks grouped by lowest set bit
    bins_by_lsb = [[] for _ in range(N)]
    valid_weight = [0] * (1 << N)
    valid_ok = bytearray(1 << N)
    valid_ok[0] = 1
    for m in range(1, 1 << N):
        lsb = (m & -m).bit_length() - 1
        prev = m ^ (1 << lsb)
        if valid_ok[prev] and (prev & incomp_mask[lsb]) == 0:
            w = valid_weight[prev] + weights[lsb]
            if w <= cap:
                valid_ok[m] = 1
                valid_weight[m] = w
                tup = tuple(i for i in range(N) if (m >> i) & 1)
                bins_by_lsb[lsb].append((tup, m))

    # Sort each bucket lexicographically by sorted item tuple
    for lsb in range(N):
        bins_by_lsb[lsb].sort(key=lambda x: x[0])

    # DP for min bins on every mask
    INF = N + 5
    dp = [INF] * (1 << N)
    dp[0] = 0
    for m in range(1, 1 << N):
        lsb = (m & -m).bit_length() - 1
        best = INF
        for _, bm in bins_by_lsb[lsb]:
            if (bm & m) == bm:
                c = 1 + dp[m ^ bm]
                if c < best:
                    best = c
        dp[m] = best

    full = (1 << N) - 1
    opt_cnt = dp[full]
    assert opt_cnt <= N

    # Reconstruct lexicographically smallest container sequence
    containers = []
    rem = full
    while rem:
        lsb = (rem & -rem).bit_length() - 1
        picked = None
        for tup, bm in bins_by_lsb[lsb]:
            if (bm & rem) == bm and 1 + dp[rem ^ bm] == dp[rem]:
                picked = (tup, bm)
                break
        assert picked is not None
        containers.append(picked[0])
        rem ^= picked[1]

    assert len(containers) == opt_cnt
    c_str = ";".join(",".join(str(i) for i in c) for c in containers)
    return f"{opt_cnt}|{c_str}"


SOLVERS = {
    "Differential Stream": solve_differential_stream,
    "Residue Chronicle": solve_residue_chronicle,
    "State Bus": solve_state_bus,
    "Network Projection": solve_network_projection,
    "Split Codeword": solve_split_codeword,
    "Adjacent Powers": solve_adjacent_powers,
    "Black Pendulum: Phantom Clock": solve_black_pendulum,
    "Stripe Morgue": solve_stripe_morgue,
    "Transposed Bitplanes": solve_transposed_bitplanes,
    "Reversible Loom": solve_reversible_loom,
    "Serpentine Film": solve_serpentine_film,
    "Ivory Mosaic: Missing Runs": solve_ivory_mosaic,
    "Subset Transcript": solve_subset_transcript,
    "Overlapping Export": solve_overlapping_export,
    "Glass Orchard: False Plates": solve_glass_orchard,
    "Matching Vault": solve_matching_vault,
    "Composite Register": solve_composite_register,
    "Resonance Kernel": solve_resonance_kernel,
    "State Echo": solve_state_echo,
    "Orphan Recurrence": solve_orphan_recurrence,
    "Column Cipher": solve_column_cipher,
    "Threefold Budget": solve_threefold_budget,
    "Erased Stripes": solve_erased_stripes,
    "Parity Cathedral: Twin Choirs": solve_parity_cathedral,
    "Calibration Film": solve_calibration_film,
    "Reservoir Relay": solve_reservoir_relay,
    "Projection Calc": solve_projection_calc,
    "Unglossed Register": solve_unglossed_register,
    "Interaction Ghost": solve_interaction_ghost,
    "Frozen Recurrence": solve_frozen_recurrence,
    "Archive of Echoes: Broken Directory": solve_archive_of_echoes,
    "Rational Refraction": solve_rational_refraction,
    "Interference Spectrum": solve_interference_spectrum,
    "Binary Lattice": solve_binary_lattice,
    "Clockwork Oracle: Scrambled Register Bus": solve_clockwork_oracle,
    "Balanced Severance": solve_balanced_severance,
    "Congruence Matrix": solve_congruence_matrix,
    "Packed Oracle": solve_packed_oracle,
    "Triangular Function": solve_triangular_function,
    "Carry Cipher": solve_carry_cipher,
    "Prism Matrix": solve_prism_matrix,
    "Composite-Ring Cipher": solve_composite_ring_cipher,
    "Polyform Foundry": solve_polyform_foundry,
    "Perspective Survey": solve_perspective_survey,
    "Circular Multiplication": solve_circular_multiplication,
    "Weighted Syntax": solve_weighted_syntax,
    "Trellis Echo": solve_trellis_echo,
    "Locked Circuit: Clockwork Labyrinth": solve_locked_circuit,
    "Integer Lifts": solve_integer_lifts,
    "Textile Codec": solve_textile_codec,
    "Parity-Coupled Permutation": solve_parity_coupled_permutation,
    "Twofold Inventory": solve_twofold_inventory,
    "Sable Grammar: Fractured Dialects": solve_sable_grammar,
    "Field of Mirrors": solve_field_of_mirrors,
    "Exponent Ledger": solve_exponent_ledger,
    "Mosaic of Salt: Damaged Tesserae": solve_mosaic_of_salt,
    "Signed Road Register": solve_signed_road_register,
    "Unwritten Parities": solve_unwritten_parities,
    "Phase Mesh": solve_phase_mesh,
    "Hidden Dendrite": solve_hidden_dendrite,
    "Feedback Cell": solve_feedback_cell,
    "Feedback Alphabet": solve_feedback_alphabet,
    "Circular Bloom: Repeated Islands": solve_circular_bloom,
    "Affine Transport": solve_affine_transport,
    "Lane Permutation": solve_lane_permutation,
    "Nonlinear Parity": solve_nonlinear_parity,
    "Sequence Alignment": solve_sequence_alignment,
    "Numbered Shares": solve_numbered_shares,
    "Ghost Instrument: Coupled Sensors": solve_ghost_instrument,
    "Sheared Codebook": solve_sheared_codebook,
    "Rotated Bit Bus": solve_rotated_bit_bus,
    "Latent Channel": solve_latent_channel,
    "Causal Order": solve_causal_order,
    "Mixed Radix": solve_mixed_radix,
    "Residue Mirror": solve_residue_mirror,
    "Two Half-Rounds": solve_two_half_rounds,
    "Reordered Alphabet": solve_reordered_alphabet,
    "Sparse Quadratic Instrument": solve_sparse_quadratic_instrument,
    "Scarred Inscription": solve_scarred_inscription,
    "Cipher Cages": solve_cipher_cages,
    "Drifted Public Clocks": solve_drifted_public_clocks,
    "Mutual Preference": solve_mutual_preference,
    "Postfix Scriptorium": solve_postfix_scriptorium,
    "Coupled Placement": solve_coupled_placement,
    "Extension Field Bus": solve_extension_field_bus,
    "Broken Telegraph: Lost Codebook": solve_broken_telegraph,
    "Serial Operators": solve_serial_operators,
    "Projective Alphabet": solve_projective_alphabet,
    "Fragmented Seating": solve_fragmented_seating,
    "Fracture Plane": solve_fracture_plane,
    "Quiet Carrier: Overlapping Frames": solve_quiet_carrier,
    "Fractional Press": solve_fractional_press,
    "Root Register": solve_root_register,
    "Sealed Cargo": solve_sealed_cargo,
}


def decrypt_entry(entries, seq_1based, prev_str):
    ct = bytes.fromhex(entries[seq_1based - 1])
    seed = b"OL" + struct.pack(">I", seq_1based) + prev_str.encode("utf-8")
    ks = hashlib.shake_256(seed).digest(len(ct))
    pt_comp = bytes(a ^ b for a, b in zip(ct, ks))
    return zlib.decompress(pt_comp).decode("utf-8")


def main():
    with open(CHALL_PATH) as f:
        data = json.load(f)
    entries = data["archive"]["entries"]
    total = len(entries)
    prev = "DISPATCH-5A8F7C43DF5FAB6B4A1B5560EFD573BBFCB4A3488276062B"

    for seq in range(1, total + 1):
        cache_pt = os.path.join(CACHE_DIR, f"entry_{seq:02d}.txt")
        cache_ans = os.path.join(CACHE_DIR, f"ans_{seq:02d}.txt")
        if os.path.exists(cache_pt):
            with open(cache_pt) as f:
                pt = f.read()
        else:
            pt = decrypt_entry(entries, seq, prev)
            with open(cache_pt, "w") as f:
                f.write(pt)
            print(f"[+] Decrypted entry {seq}/{total} (len={len(pt)})")

        if seq == total:
            print("\n=== TERMINAL ENTRY ===")
            print(pt)
            return

        obj = json.loads(pt)
        if os.path.exists(cache_ans):
            with open(cache_ans) as f:
                prev = f.read()
            records = [cg["record"] for cg in obj["cryptograms"]]
            print(f"[cached] Folio {seq}: {records}")
            continue

        answers = []
        missing = [cg for cg in obj["cryptograms"] if cg["record"] not in SOLVERS]
        if missing:
            for idx, cg in enumerate(obj["cryptograms"]):
                rec = cg["record"]
                if rec not in SOLVERS:
                    print(f"\n[!] UNIMPLEMENTED RECORD TYPE in Folio {seq} cryptogram {idx}: {rec!r}")
                    print("SPEC:\n", cg["specification"])
                    obs_list = cg["observations"]
                    if len(obs_list) > 12:
                        print(f"  ({len(obs_list)} observations; showing first 8 and last 2)")
                        show_obs = obs_list[:8] + obs_list[-2:]
                    else:
                        show_obs = obs_list
                    for obs in show_obs:
                        name = obs["name"]
                        if "base64" in obs:
                            print(f"  obs {name}: base64 len={len(obs['base64'])}")
                        elif "json" in obs:
                            s = json.dumps(obs["json"])
                            keys = list(obs["json"].keys()) if isinstance(obs["json"], dict) else type(obs["json"])
                            print(f"  obs {name}: json len={len(s)} keys={keys} preview={s[:350]}")
                        elif "text" in obs:
                            print(f"  obs {name}: text len={len(obs['text'])} preview={obs['text'][:350]!r}")
                        else:
                            print(f"  obs {name}: {str(obs)[:350]}")
            return
        for idx, cg in enumerate(obj["cryptograms"]):
            rec = cg["record"]
            ans = SOLVERS[rec](cg)
            print(f"  Folio {seq} [{idx}] {rec} -> {ans[:120]}{'...' if len(ans)>120 else ''}")
            answers.append(ans)
        prev = "\n".join(answers)
        with open(cache_ans, "w") as f:
            f.write(prev)


if __name__ == "__main__":
    main()
