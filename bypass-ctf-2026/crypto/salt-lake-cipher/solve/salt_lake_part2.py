#!/usr/bin/env python3
import hashlib
import json
import os
import struct
import zlib

RESTORED_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "restored_salt_lake.json")
CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "salt_lake_part2_cache.json")
DISPATCH = "DISPATCH-7273EA76C863A0149C0EB719A07BD38D95FB37F7FB16FD30"

with open(RESTORED_PATH) as f:
    DATA = json.load(f)

ARCHIVE = DATA["archive"]
DOMAIN = ARCHIVE["control"]["domain"].encode("ascii")
ENTRIES = ARCHIVE["entries"]

def decrypt_entry(seq_1based, prev_utf8):
    ct = bytes.fromhex(ENTRIES[seq_1based - 1])
    seed = DOMAIN + struct.pack(">I", seq_1based) + prev_utf8.encode("utf-8")
    stream = hashlib.shake_256(seed).digest(len(ct))
    raw_z = bytes(a ^ b for a, b in zip(ct, stream))
    plain = zlib.decompress(raw_z)
    return plain.decode("utf-8")

import random

def rref_mod(mat, p):
    m = len(mat)
    n = len(mat[0])
    A = [[x % p for x in row] for row in mat]
    pivots = []
    r = 0
    for c in range(n):
        piv = next((i for i in range(r, m) if A[i][c] != 0), None)
        if piv is None:
            continue
        A[r], A[piv] = A[piv], A[r]
        inv = pow(A[r][c], p - 2, p)
        A[r] = [(x * inv) % p for x in A[r]]
        for i in range(m):
            if i != r and A[i][c] != 0:
                f = A[i][c]
                A[i] = [(A[i][j] - f * A[r][j]) % p for j in range(n)]
        pivots.append(c)
        r += 1
        if r == m:
            break
    return A, pivots

def det_and_inv_mod(M, p):
    n = len(M)
    A = [row[:] + [1 if i == j else 0 for j in range(n)] for i, row in enumerate(M)]
    det = 1
    for c in range(n):
        piv = next((r for r in range(c, n) if A[r][c] % p != 0), None)
        if piv is None:
            return 0, None
        if piv != c:
            A[c], A[piv] = A[piv], A[c]
            det = (-det) % p
        val = A[c][c] % p
        det = (det * val) % p
        inv = pow(val, p - 2, p)
        A[c] = [(x * inv) % p for x in A[c]]
        for r in range(n):
            if r != c and A[r][c] != 0:
                f = A[r][c]
                A[r] = [(A[r][j] - f * A[c][j]) % p for j in range(2 * n)]
    return det, [row[n:] for row in A]

def solve_composite_register(c):
    obs = c["observations"][0]["json"]
    p = obs["p"]
    probes = obs["probes"]
    target = obs["target"]
    n = len(probes[0][0])
    rng = random.Random(123)
    A = []
    b = []
    for coord in range(n):
        eqs = [x[:] + [1, y[coord] % p] for x, y in probes]
        best = None
        for _ in range(500):
            sub = [eqs[i] for i in rng.sample(range(len(eqs)), n + 1)]
            R, piv = rref_mod(sub, p)
            if len(piv) != n + 1 or (n + 1) in piv:
                continue
            sol = [R[i][n + 1] for i in range(n + 1)]
            hits = sum(1 for row in eqs if sum(row[j] * sol[j] for j in range(n + 1)) % p == row[n + 1])
            if hits >= len(eqs) - 5:
                best = sol
                break
        assert best is not None
        A.append(best[:n])
        b.append(best[n])
    # Verify total erroneous probes == 5
    bad_probes = 0
    bad_cells = 0
    for x, y in probes:
        pred = [(sum(A[i][j] * x[j] for j in range(n)) + b[i]) % p for i in range(n)]
        diffs = sum(1 for i in range(n) if pred[i] != y[i])
        if diffs:
            bad_probes += 1
            bad_cells += diffs
    assert bad_probes == 5 and bad_cells == 5, f"bad_probes={bad_probes}, bad_cells={bad_cells}"
    det, invA = det_and_inv_mod(A, p)
    assert det != 0
    vals = []
    for y in target:
        yb = [(y[i] - b[i]) % p for i in range(n)]
        x = [sum(invA[i][j] * yb[j] for j in range(n)) % p for i in range(n)]
        vals.extend(x)
    while vals and vals[-1] == 0:
        vals.pop()
    msg = bytes(vals).decode("ascii")
    if "answer_sha256" in obs:
        assert hashlib.sha256(msg.encode()).hexdigest() == obs["answer_sha256"]
    return msg

def solve_sheared_codebook(c):
    by_name = {o["name"]: o["json"] for o in c["observations"]}
    cap = by_name["capture.json"]
    cal = by_name["codebook-calibration.json"]

    def hamming_encode(nib):
        d3 = (nib >> 3) & 1
        d2 = (nib >> 2) & 1
        d1 = (nib >> 1) & 1
        d0 = nib & 1
        p1 = d3 ^ d2 ^ d0
        p2 = d3 ^ d1 ^ d0
        p4 = d2 ^ d1 ^ d0
        return [p1, p2, d3, p4, d2, d1, d0]

    def hamming_decode(bits7):
        # 1-based positions 1..7 -> indices 0..6
        s1 = bits7[0] ^ bits7[2] ^ bits7[4] ^ bits7[6]
        s2 = bits7[1] ^ bits7[2] ^ bits7[5] ^ bits7[6]
        s4 = bits7[3] ^ bits7[4] ^ bits7[5] ^ bits7[6]
        syn = s1 + 2 * s2 + 4 * s4
        b = list(bits7)
        if syn != 0:
            b[syn - 1] ^= 1
        return (b[2] << 3) | (b[4] << 2) | (b[5] << 1) | b[6]

    training = cal["training"]
    canon_rows = [hamming_encode(nib) for nib, _ in training]
    obs_rows = [bits for _, bits in training]
    # For each exported bit j, find (k, pol) maximizing agreement
    perm = []
    pol = []
    for j in range(7):
        best = (-1, None, None)
        for k in range(7):
            for pol_b in (0, 1):
                matches = sum(1 for r in range(len(training)) if (canon_rows[r][k] ^ pol_b) == obs_rows[r][j])
                if matches > best[0]:
                    best = (matches, k, pol_b)
        perm.append(best[1])
        pol.append(best[2])
    assert sorted(perm) == list(range(7)), f"Bad perm: {perm}"
    # Verify training errors <= 1 per row
    for nib, ob in training:
        can = hamming_encode(nib)
        exp = [can[perm[j]] ^ pol[j] for j in range(7)]
        assert sum(a != b for a, b in zip(exp, ob)) <= 1

    # Reconstruct words from capture
    wc = cap["word_count"]
    bits_str = cap["bits"]
    assert len(bits_str) == 7 * wc
    tag_to_plane = {e["tag"]: e["actual_plane"] for e in cal["plane_tags"]}
    plane_bits = {}
    for idx, tag in enumerate(cap["planes"]):
        ap = tag_to_plane[tag]
        plane_bits[ap] = [int(ch) for ch in bits_str[idx * wc : (idx + 1) * wc]]

    nibbles = []
    for w in range(wc):
        exp_word = [plane_bits[j][w] for j in range(7)]
        # Un-xor and un-permute to canonical order
        can_word = [0] * 7
        for j in range(7):
            can_word[perm[j]] = exp_word[j] ^ pol[j]
        nibbles.append(hamming_decode(can_word))

    # Try big-endian nibble packing (high nibble first)
    raw = bytes((nibbles[2*i] << 4) | nibbles[2*i + 1] for i in range(len(nibbles) // 2))
    msg_bytes, crc_bytes = raw[:-4], raw[-4:]
    assert (zlib.crc32(msg_bytes) & 0xFFFFFFFF) == struct.unpack(">I", crc_bytes)[0]
    msg = msg_bytes.decode("ascii")
    perm_str = ",".join(str(x) for x in perm)
    pol_str = "".join(str(x) for x in pol)
    return f"{msg}|{perm_str}|{pol_str}"

def solve_entry_1(rec):
    a0 = solve_composite_register(rec["cryptograms"][0])
    a1 = solve_sheared_codebook(rec["cryptograms"][1])
    return a0 + "\n" + a1

def solve_residue_chronicle(c):
    import itertools
    from sympy.ntheory.modular import crt
    by_name = {o["name"]: o["json"] for o in c["observations"]}
    caps = by_name["captures.json"]
    cal = by_name["channel-calibration.json"]
    cap_map = {r["channel"]: r["captured"] for r in caps["records"]}
    bit_limit = caps["bit_limit"]
    faults = caps["faults"]
    target_sha = caps["sha256"]
    fpc = cal["faults_per_channel"]

    ch_ids = []
    mods = []
    rems = []
    for ch in cal["channels"]:
        cid = ch["channel"]
        p = ch["modulus"]
        tvs = ch["test_vectors"]
        found_ab = None
        for i, j in itertools.combinations(range(len(tvs)), 2):
            x0, y0 = tvs[i]
            x1, y1 = tvs[j]
            if (x1 - x0) % p == 0:
                continue
            g = ((y1 - y0) * pow((x1 - x0) % p, p - 2, p)) % p
            if g == 0:
                continue
            b = (y0 - g * x0) % p
            hits = sum(1 for x, y in tvs if (g * x + b) % p == y % p)
            if hits == len(tvs) - fpc:
                found_ab = (g, b)
                break
        assert found_ab is not None, f"Failed calibration for {cid}"
        g, b = found_ab
        r = ((cap_map[cid] - b) * pow(g, p - 2, p)) % p
        ch_ids.append(cid)
        mods.append(p)
        rems.append(r)

    # Precompute pairwise CRT or random subset of 15 channels (product > 2^150)
    limit = 1 << bit_limit
    # Pick smallest k such that product of smallest k moduli >= limit
    smods = sorted(mods)
    k = 0
    prod = 1
    while prod < limit:
        prod *= smods[k]
        k += 1
    rng = random.Random(7)
    n_ch = len(mods)
    sol = None
    for _ in range(50000):
        idxs = rng.sample(range(n_ch), k)
        val, _ = crt([mods[i] for i in idxs], [rems[i] for i in idxs])
        val = int(val)
        if val >= limit:
            continue
        bad = [ch_ids[i] for i in range(n_ch) if val % mods[i] != rems[i]]
        if len(bad) == faults:
            h = hashlib.sha256(val.to_bytes(19, "big")).hexdigest()
            if h == target_sha:
                sol = (val, sorted(bad))
                break
    assert sol is not None, "Failed to recover Residue Chronicle integer"
    val, bad = sol
    return f"{val}|{','.join(bad)}"

def solve_two_half_rounds(c):
    obs = c["observations"][0]["json"]
    probes = obs["probes"]
    target = obs["target"]
    want_sha = obs.get("answer_sha256")
    for swap in (False, True):
        F = {}
        G = {}
        ok = True
        for x, y in probes:
            if not swap:
                L0, R0 = (x >> 4) & 0xF, x & 0xF
                L1, R1 = (y >> 4) & 0xF, y & 0xF
            else:
                R0, L0 = (x >> 4) & 0xF, x & 0xF
                R1, L1 = (y >> 4) & 0xF, y & 0xF
            fv = L0 ^ L1
            gv = R0 ^ R1
            if R0 in F and F[R0] != fv:
                ok = False; break
            if L1 in G and G[L1] != gv:
                ok = False; break
            F[R0] = fv
            G[L1] = gv
        if not ok or len(F) < 16 or len(G) < 16:
            continue
        out = []
        for y in target:
            if not swap:
                L1, R1 = (y >> 4) & 0xF, y & 0xF
                R0 = R1 ^ G[L1]
                L0 = L1 ^ F[R0]
                out.append((L0 << 4) | R0)
            else:
                R1, L1 = (y >> 4) & 0xF, y & 0xF
                R0 = R1 ^ G[L1]
                L0 = L1 ^ F[R0]
                out.append((R0 << 4) | L0)
        try:
            msg = bytes(out).decode("ascii")
        except UnicodeDecodeError:
            continue
        if want_sha is None or hashlib.sha256(msg.encode()).hexdigest() == want_sha:
            return msg
    raise RuntimeError("Failed Two Half-Rounds")

def solve_entry_2(rec):
    a0 = solve_residue_chronicle(rec["cryptograms"][0])
    a1 = solve_two_half_rounds(rec["cryptograms"][1])
    return a0 + "\n" + a1

def solve_unwritten_parities(c):
    obs = c["observations"][0]["json"]
    w = obs["width"]
    N = w * w
    known = {int(k): int(v) for k, v in obs["known"].items()}
    unknowns = [i for i in range(N) if i not in known]
    u_idx = {cell: i for i, cell in enumerate(unknowns)}
    m = len(unknowns)
    mat = []
    for pe in obs["parities"]:
        row = [0] * (m + 1)
        rhs = pe["parity"] & 1
        for cell in pe["cells"]:
            if cell in known:
                rhs ^= known[cell]
            else:
                row[u_idx[cell]] ^= 1
        row[m] = rhs
        mat.append(row)
    R, piv = rref_mod(mat, 2)
    assert len(piv) == m
    grid = [0] * N
    for cell, val in known.items():
        grid[cell] = val
    for i, cell in enumerate(unknowns):
        grid[cell] = R[i][m]
    s = "".join(str(x) for x in grid)
    assert (zlib.crc32(s.encode("ascii")) & 0xFFFFFFFF) == obs["checksum"]
    return s

def solve_cipher_cages(c):
    import z3
    obs = c["observations"][0]["json"]
    n = obs["size"]
    s = z3.Solver()
    cells = [z3.Int(f"c{i}") for i in range(n * n)]
    for v in cells:
        s.add(v >= 1, v <= n)
    for r in range(n):
        s.add(z3.Distinct([cells[r * n + col] for col in range(n)]))
    for col in range(n):
        s.add(z3.Distinct([cells[r * n + col] for r in range(n)]))
    for idx, val in obs["givens"]:
        s.add(cells[idx] == val)
    for cage in obs["cages"]:
        s.add(z3.Sum([cells[idx] for idx in cage["cells"]]) == cage["sum"])
    assert s.check() == z3.sat
    m = s.model()
    vals = [m[v].as_long() for v in cells]
    return "".join(str(x) for x in vals)

def solve_entry_3(rec):
    return solve_unwritten_parities(rec["cryptograms"][0]) + "\n" + solve_cipher_cages(rec["cryptograms"][1])

def solve_gf2_bitmask(rows_mask, rhs_bits, nvars):
    # rows_mask: list of int masks of width nvars; rhs_bits: list of 0/1
    # returns solution mask or None
    aug = [(m << 1) | r for m, r in zip(rows_mask, rhs_bits)]
    m = len(aug)
    r = 0
    piv_cols = []
    for c in range(nvars):
        bit = 1 << (nvars - c) # wait let's put bit c at position (c+1) and rhs at bit 0
        # Use bit position (c+1) for variable c
        piv = None
        for i in range(r, m):
            if aug[i] & (1 << (c + 1)):
                piv = i
                break
        if piv is None:
            continue
        aug[r], aug[piv] = aug[piv], aug[r]
        pr = aug[r]
        for i in range(m):
            if i != r and (aug[i] & (1 << (c + 1))):
                aug[i] ^= pr
        piv_cols.append(c)
        r += 1
        if r == nvars:
            break
    if len(piv_cols) != nvars:
        return None
    # Check consistency of remaining rows
    for i in range(r, m):
        if aug[i] & 1:
            return None
    sol = 0
    for i, c in enumerate(piv_cols):
        if aug[i] & 1:
            sol |= (1 << c)
    return sol

def solve_binary_lattice(c):
    obs = c["observations"][0]["json"]
    w = obs["width"]
    traces = obs["traces"]
    capture = obs["capture"]
    max_f = obs["max_faults_per_output_bit"]
    rng = random.Random(99)
    # Input mask with constant 1 bit at position w
    x_masks = [x | (1 << w) for x, _ in traces]
    row_masks = []
    b_bits = []
    for bit_j in range(w):
        y_bits = [(y >> bit_j) & 1 for _, y in traces]
        found = None
        for _ in range(1000):
            idxs = rng.sample(range(len(traces)), w + 1)
            sol = solve_gf2_bitmask([x_masks[i] for i in idxs], [y_bits[i] for i in idxs], w + 1)
            if sol is None:
                continue
            # Count mismatches
            mism = 0
            for xm, yb in zip(x_masks, y_bits):
                if ((xm & sol).bit_count() & 1) != yb:
                    mism += 1
                    if mism > max_f:
                        break
            if mism <= max_f:
                found = sol
                break
        assert found is not None, f"Failed bit {bit_j}"
        row_masks.append(found & ((1 << w) - 1))
        b_bits.append((found >> w) & 1)

    b_int = sum(b_bits[j] << j for j in range(w))
    # Invert A (w x w) over GF(2)
    A_mat = [[(row_masks[i] >> j) & 1 for j in range(w)] for i in range(w)]
    det, invA = det_and_inv_mod(A_mat, 2)
    assert det == 1
    inv_masks = [sum(invA[i][j] << j for j in range(w)) for i in range(w)]
    out_hex = []
    for y in capture:
        yb = y ^ b_int
        x = 0
        for i in range(w):
            if (yb & inv_masks[i]).bit_count() & 1:
                x |= (1 << i)
        # Verify forward
        y_chk = b_int
        for j in range(w):
            if (x & row_masks[j]).bit_count() & 1:
                y_chk ^= (1 << j)
        assert y_chk == y
        out_hex.append(f"{x:05x}")
    return ",".join(out_hex)

def solve_mixed_radix(c):
    obs = c["observations"][0]["json"]
    bases = obs["bases"]
    probes = obs["probes"]
    target = obs["target"]
    want_sha = obs.get("answer_sha256")
    n = len(bases)
    def to_digits(val):
        ds = []
        v = val
        for b in bases:
            ds.append(v % b)
            v //= b
        assert v == 0
        return ds
    true_rows = [to_digits(val) for val, _ in probes]
    obs_rows = [vec for _, vec in probes]
    perm = []
    for j in range(n):
        cands = [k for k in range(n) if all(obs_rows[r][j] == true_rows[r][k] for r in range(len(probes)))]
        assert len(cands) == 1, f"j={j} cands={cands}"
        perm.append(cands[0])
    assert sorted(perm) == list(range(n))
    # Unpermute target
    true_target = [0] * n
    for j in range(n):
        true_target[perm[j]] = target[j]
    # Reconstruct integer
    val = 0
    mult = 1
    for d, b in zip(true_target, bases):
        val += d * mult
        mult *= b
    s = str(val)
    if want_sha:
        assert hashlib.sha256(s.encode()).hexdigest() == want_sha
    return s

def solve_entry_4(rec):
    return solve_binary_lattice(rec["cryptograms"][0]) + "\n" + solve_mixed_radix(rec["cryptograms"][1])

def poly_divmod_mod(num, den, p):
    num = list(num)
    while len(num) > 1 and num[-1] % p == 0: num.pop()
    den = list(den)
    while len(den) > 1 and den[-1] % p == 0: den.pop()
    if len(num) < len(den): return [0], [c % p for c in num]
    inv_lead = pow(den[-1], p - 2, p)
    q = [0] * (len(num) - len(den) + 1)
    r = [c % p for c in num]
    dlen = len(den)
    for i in range(len(num) - dlen, -1, -1):
        coeff = (r[i + dlen - 1] * inv_lead) % p
        q[i] = coeff
        if coeff:
            for j in range(dlen):
                r[i + j] = (r[i + j] - coeff * den[j]) % p
    while len(r) > 1 and r[-1] == 0: r.pop()
    while len(q) > 1 and q[-1] == 0: q.pop()
    return q, r

def poly_eval_mod(coeffs, x, p):
    acc = 0
    for c in reversed(coeffs):
        acc = (acc * x + c) % p
    return acc

def berlekamp_welch(points, deg, e, p):
    nvars = (deg + e + 1) + e
    mat = []
    for x, y in points:
        row = [pow(x, j, p) for j in range(deg + e + 1)]
        row += [(-y * pow(x, j, p)) % p for j in range(e)]
        row.append((y * pow(x, e, p)) % p)
        mat.append(row)
    R, piv = rref_mod(mat, p)
    sol = [0] * nvars
    for r, pc in enumerate(piv):
        if pc < nvars:
            sol[pc] = R[r][nvars]
    Q = sol[:deg + e + 1]
    E = sol[deg + e + 1:] + [1]
    F, rem = poly_divmod_mod(Q, E, p)
    assert rem == [0]
    while len(F) < deg + 1: F.append(0)
    return F

def solve_split_codeword(c):
    obs = c["observations"][0]["json"]
    p = obs["p"]
    pts = obs["observations"]
    F = berlekamp_welch(pts, 9, 5, p)
    assert F[9] == 1
    errs = sum(1 for x, y in pts if poly_eval_mod(F, x, p) != y % p)
    assert errs == 5
    roots = [x for x in range(p) if poly_eval_mod(F, x, p) == 0]
    assert len(roots) == 9
    s = ",".join(str(r) for r in sorted(roots))
    if "answer_sha256" in obs:
        assert hashlib.sha256(s.encode()).hexdigest() == obs["answer_sha256"]
    return s

def solve_adjacent_powers(c):
    obs = c["observations"][0]["json"]
    # probes: [x, p^k(x), p^(k+1)(x)] => p(col1) = col2 => preimage(col2) = col1
    inv_p = {}
    for _, y, z in obs["probes"]:
        inv_p[z] = y
    res = [inv_p[t] for t in obs["target"]]
    s = ",".join(str(x) for x in res)
    if "answer_sha256" in obs:
        assert hashlib.sha256(s.encode()).hexdigest() == obs["answer_sha256"]
    return s

def solve_entry_5(rec):
    return solve_split_codeword(rec["cryptograms"][0]) + "\n" + solve_adjacent_powers(rec["cryptograms"][1])

def solve_broken_telegraph(c):
    import itertools
    obs = c["observations"][0]["json"]
    partial = obs["partial_lengths"]
    erased_ms = obs["erased_length_multiset"]
    lanes = obs["lanes"]
    tx = obs["transmitted_bits"]
    windows = obs["burst_windows"]
    blens = obs["burst_lengths"]
    pt_len = obs["plaintext_length"]
    want_crc = obs["crc32"]

    N = len(tx)
    missing_syms = sorted([k for k, v in partial.items() if v is None])
    assert len(missing_syms) == len(erased_ms)

    # Precompute lane offsets and mapping from tx index -> raw index
    lane_lens = [(N - l + lanes - 1) // lanes for l in range(lanes)]
    assert sum(lane_lens) == N
    lane_starts = []
    acc = 0
    for ll in lane_lens:
        lane_starts.append(acc)
        acc += ll
    tx_to_raw = [0] * N
    for l in range(lanes):
        base = lane_starts[l]
        for k in range(lane_lens[l]):
            tx_to_raw[base + k] = k * lanes + l

    # Raw baseline bit array
    base_raw = bytearray(N)
    for ti, ch in enumerate(tx):
        base_raw[tx_to_raw[ti]] = 1 if ch == "1" else 0

    # Generate candidate bursts per window as list of (start, length, raw_indices)
    win_cands = []
    for ws, we in windows:
        cands = []
        for bl in blens:
            for st in range(ws, we - bl + 1):
                raw_idxs = tuple(tx_to_raw[p] for p in range(st, st + bl))
                cands.append((st, bl, raw_idxs))
        win_cands.append(cands)

    # Unique permutations of erased_ms
    unique_perms = sorted(set(itertools.permutations(erased_ms)))

    def build_huffman_tree(lengths_dict):
        items = sorted(lengths_dict.items(), key=lambda kv: (kv[1], kv[0]))
        code = 0
        prev_len = 0
        # Build trie as flat arrays for speed
        left = [-1]
        right = [-1]
        sym = [None]
        for ch, ln in items:
            code <<= (ln - prev_len)
            prev_len = ln
            node = 0
            for shift in range(ln - 1, -1, -1):
                b = (code >> shift) & 1
                nxt = right[node] if b else left[node]
                if nxt == -1:
                    nxt = len(left)
                    left.append(-1); right.append(-1); sym.append(None)
                    if b: right[node] = nxt
                    else: left[node] = nxt
                node = nxt
            sym[node] = ch
            code += 1
        return left, right, sym

    def decode_raw(raw_arr, left, right, sym):
        out = []
        node = 0
        for b in raw_arr:
            node = right[node] if b else left[node]
            if node == -1:
                return None
            s = sym[node]
            if s is not None:
                out.append(s)
                node = 0
                if len(out) > pt_len:
                    return None
        if node != 0 or len(out) != pt_len:
            return None
        return "".join(out)

    # Even faster: notice the burst windows in tx map to specific ranges in raw!
    # Wait: 24 * 48 * 48 = 55k is tiny; let's check first!
    # Optimization: compute prefix where raw bits before min(raw_idxs) are untouched!
    min_raw_affected = min(min(r for _, _, rs in wc for r in rs) for wc in win_cands)

    for perm in unique_perms:
        ld = dict(partial)
        for ch, ln in zip(missing_syms, perm):
            ld[ch] = ln
        left, right, sym = build_huffman_tree(ld)
        # Pre-decode up to min_raw_affected
        p_out = []
        p_node = 0
        ok_pre = True
        for i in range(min_raw_affected):
            p_node = right[p_node] if base_raw[i] else left[p_node]
            if p_node == -1:
                ok_pre = False; break
            s = sym[p_node]
            if s is not None:
                p_out.append(s)
                p_node = 0
        if not ok_pre or len(p_out) > pt_len:
            continue

        raw_arr = bytearray(base_raw)
        for st0, bl0, rs0 in win_cands[0]:
            for ri in rs0: raw_arr[ri] ^= 1
            for st1, bl1, rs1 in win_cands[1]:
                for ri in rs1: raw_arr[ri] ^= 1
                # Decode from min_raw_affected
                node = p_node
                out_len = len(p_out)
                rem_out = []
                valid = True
                for i in range(min_raw_affected, N):
                    node = right[node] if raw_arr[i] else left[node]
                    if node == -1:
                        valid = False; break
                    s = sym[node]
                    if s is not None:
                        rem_out.append(s)
                        out_len += 1
                        node = 0
                        if out_len > pt_len:
                            valid = False; break
                if valid and node == 0 and out_len == pt_len:
                    msg = "".join(p_out) + "".join(rem_out)
                    if (zlib.crc32(msg.encode("ascii")) & 0xFFFFFFFF) == want_crc:
                        bursts_str = f"{st0}:{bl0},{st1}:{bl1}"
                        miss_str = ",".join(f"{ch}:{ln}" for ch, ln in zip(missing_syms, perm))
                        return f"{msg}|{bursts_str}|{miss_str}"
                for ri in rs1: raw_arr[ri] ^= 1
            for ri in rs0: raw_arr[ri] ^= 1
    raise RuntimeError("Failed Broken Telegraph")

def solve_root_register(c):
    import sympy as sp
    obs = c["observations"][0]["json"]
    p = obs["p"]
    coeffs = obs["coefficients"]
    x = sp.Symbol("x")
    # Constant-first check: coeffs[-1] == 1
    poly_hi = list(reversed(coeffs)) if coeffs[-1] == 1 else list(coeffs)
    poly = sp.Poly(poly_hi, x, modulus=p)
    _, factors = poly.factor_list()
    roots = []
    for f, mult in factors:
        assert mult == 1 and f.degree() == 1
        c1, c0 = [int(v) % p for v in f.all_coeffs()]
        r = (-c0 * pow(c1, p - 2, p)) % p
        roots.append(r)
    roots.sort()
    s = ",".join(str(r) for r in roots)
    if "answer_sha256" in obs:
        assert hashlib.sha256(s.encode()).hexdigest() == obs["answer_sha256"]
    return s

def solve_entry_6(rec):
    return solve_broken_telegraph(rec["cryptograms"][0]) + "\n" + solve_root_register(rec["cryptograms"][1])

def solve_orphan_recurrence(c):
    from collections import Counter
    obs = c["observations"][0]["json"]
    p = obs["p"]
    probes = obs["probes"]
    term = obs["terminal"]
    order = 9
    cands = Counter()
    for s in probes:
        mat = [s[i : i + order] + [s[i + order] % p] for i in range(len(s) - order)]
        R, piv = rref_mod(mat, p)
        if len(piv) == order and order not in piv:
            coeffs = tuple(R[i][order] for i in range(order))
            if coeffs[0] != 0:
                cands[coeffs] += 1
    coeffs, cnt = cands.most_common(1)[0]
    assert cnt == 11, f"Expected 11 matching streams, got {cnt}"
    # Verify terminal satisfies recurrence
    for i in range(len(term) - order):
        assert sum(coeffs[j] * term[i + j] for j in range(order)) % p == term[i + order] % p
    # Reverse from indices 96..119 back to 0..119 (total length 120)
    total_len = 120
    full = [None] * (total_len - len(term)) + list(term)
    inv_c0 = pow(coeffs[0], p - 2, p)
    for idx in range(total_len - len(term) - 1, -1, -1):
        # full[idx + order] = c0 * full[idx] + sum_{j=1}^{order-1} c_j * full[idx + j]
        rhs = (full[idx + order] - sum(coeffs[j] * full[idx + j] for j in range(1, order))) % p
        full[idx] = (rhs * inv_c0) % p
    ans = ",".join(str(x) for x in full[:order])
    if "answer_sha256" in obs:
        assert hashlib.sha256(ans.encode()).hexdigest() == obs["answer_sha256"]
    return ans

def solve_weighted_syntax(c):
    obs = c["observations"][0]["json"]
    syms = obs["symbols"]
    terms = obs["terminals"]
    lcosts = obs["leaf_costs"]
    rules = obs["rules"]
    root = obs["root"]
    n = len(terms)
    # dp[i][j][sym] = (cost, tree_str)
    INF = 10**18
    dp = [[{s: (INF, "") for s in syms} for _ in range(n + 1)] for _ in range(n)]
    for i in range(n):
        t = terms[i]
        for s in syms:
            dp[i][i + 1][s] = (lcosts[s][t], f"{s}({t})")
    for length in range(2, n + 1):
        for i in range(n - length + 1):
            j = i + length
            cell = dp[i][j]
            for k in range(i + 1, j):
                left_cell = dp[i][k]
                right_cell = dp[k][j]
                for P, L, R, w in rules:
                    cl, tl = left_cell[L]
                    cr, tr = right_cell[R]
                    if cl >= INF or cr >= INF:
                        continue
                    cand_cost = cl + cr + w
                    cur_cost, cur_tree = cell[P]
                    if cand_cost < cur_cost:
                        cell[P] = (cand_cost, f"{P}({tl},{tr})")
                    elif cand_cost == cur_cost:
                        cand_tree = f"{P}({tl},{tr})"
                        if cand_tree < cur_tree:
                            cell[P] = (cand_cost, cand_tree)
    best_cost, best_tree = dp[0][n][root]
    assert best_cost < INF
    return f"{best_cost}|{best_tree}"

def solve_entry_7(rec):
    return solve_orphan_recurrence(rec["cryptograms"][0]) + "\n" + solve_weighted_syntax(rec["cryptograms"][1])

def solve_unglossed_register(c):
    import z3
    by_name = {o["name"]: o["json"] for o in c["observations"]}
    lex = by_name["compound-lexicon.json"]
    long_ins = by_name["long-inscription.json"]
    syms = lex["symbols"]
    mn, mx = lex["minimum_lexeme_length"], lex["maximum_lexeme_length"]
    s = z3.Solver()
    L = {ch: z3.Int(f"L_{ch}") for ch in syms}
    for ch in syms:
        s.add(L[ch] >= mn, L[ch] <= mx)
    for ex in lex["examples"]:
        g = ex["gloss"]
        s.add(z3.Sum([L[ch] for ch in g]) == len(ex["encoded"]))
    assert s.check() == z3.sat
    m = s.model()
    lengths = {ch: m[L[ch]].as_long() for ch in syms}
    # Verify uniqueness of lengths? Actually extract codes and verify consistency!
    codes = {}
    for ex in lex["examples"]:
        g = ex["gloss"]
        enc = ex["encoded"]
        pos = 0
        for ch in g:
            ln = lengths[ch]
            tok = enc[pos : pos + ln]
            pos += ln
            if ch in codes:
                assert codes[ch] == tok, f"Mismatch for {ch}: {codes[ch]} vs {tok}"
            else:
                codes[ch] = tok
        assert pos == len(enc)
    assert len(codes) == len(syms)
    # Verify prefix-free
    inv_codes = {v: k for k, v in codes.items()}
    assert len(inv_codes) == len(syms)
    # Decode long inscription
    enc = long_ins["encoded"]
    pos = 0
    out = []
    while pos < len(enc):
        matched = False
        for ln in range(mn, mx + 1):
            tok = enc[pos : pos + ln]
            if tok in inv_codes:
                out.append(inv_codes[tok])
                pos += ln
                matched = True
                break
        assert matched, f"Failed decode at pos {pos}"
    msg = "".join(out)
    assert len(msg) == long_ins["symbol_count"]
    assert (zlib.crc32(msg.encode("ascii")) & 0xFFFFFFFF) == long_ins["crc32"]
    return f"{msg}|{','.join(codes[ch] for ch in syms)}"

def solve_parity_coupled_permutation(c):
    obs = c["observations"][0]["json"]
    probes = obs["probes"]
    target = obs["target"]
    want_sha = obs.get("answer_sha256")
    # For each probe, x and y are 32-bit ints
    # Precompute bit-columns as Python big ints (100 bits each) for super-fast XOR + popcount!
    np = len(probes)
    x_cols = [0] * 32
    y_cols = [0] * 32
    for idx, (x, y) in enumerate(probes):
        bit = 1 << idx
        for b in range(32):
            if (x >> b) & 1: x_cols[b] |= bit
            if (y >> b) & 1: y_cols[b] |= bit
    all_mask = (1 << np) - 1

    # Compare y_0 ^ y_j against x_a ^ x_b
    pairs = {}
    c_rel = [0] * 32 # c_0 ^ c_j
    for j in range(1, 32):
        diff_y = y_cols[0] ^ y_cols[j]
        best = (np + 1, None, None)
        for a in range(32):
            xa = x_cols[a]
            for b in range(a + 1, 32):
                d = (diff_y ^ xa ^ x_cols[b]).bit_count()
                if d < best[0]:
                    best = (d, (a, b), 0)
                if np - d < best[0]:
                    best = (np - d, (a, b), 1)
        assert best[0] <= 17, f"j={j} best={best}"
        pairs[j] = set(best[1])
        c_rel[j] = best[2]

    # Common element across all pairs[1..31] is perm[0]
    common = set.intersection(*pairs.values())
    assert len(common) == 1, f"common={common}"
    p0 = next(iter(common))
    perm = [p0] + [next(iter(pairs[j] - {p0})) for j in range(1, 32)]
    assert sorted(perm) == list(range(32))

    # Majority vote across j=0..31 to get exact (<m, x> ^ c_0) for every probe!
    parity_bits = []
    for idx, (x, y) in enumerate(probes):
        votes1 = 0
        for j in range(32):
            val = ((y >> j) & 1) ^ ((x >> perm[j]) & 1) ^ c_rel[j]
            votes1 += val
        parity_bits.append(1 if votes1 > 16 else 0)

    # Solve GF(2) system for 32 bits of m + c_0 (33 unknowns) from 100 exact probes!
    x_masks = [x | (1 << 32) for x, _ in probes]
    sol = solve_gf2_bitmask(x_masks, parity_bits, 33)
    assert sol is not None
    m_mask = sol & ((1 << 32) - 1)
    c0 = (sol >> 32) & 1
    c_bits = [c0 ^ c_rel[j] for j in range(32)]
    c_int = sum(c_bits[j] << j for j in range(32))

    # Verify exactly 17 probes have 1 false bit!
    bad_probes = 0
    bad_bits = 0
    for x, y in probes:
        par = (x & m_mask).bit_count() & 1
        pred = 0
        for j in range(32):
            b = ((x >> perm[j]) & 1) ^ par ^ c_bits[j]
            pred |= (b << j)
        diff = (pred ^ y).bit_count()
        if diff:
            bad_probes += 1
            bad_bits += diff
    assert bad_probes == 17 and bad_bits == 17, f"bad_probes={bad_probes}, bad_bits={bad_bits}"

    # Invert 32x32 matrix A where row j is (1 << perm[j]) ^ m_mask
    A_mat = [[((1 if col == perm[j] else 0) ^ ((m_mask >> col) & 1)) for col in range(32)] for j in range(32)]
    det, invA = det_and_inv_mod(A_mat, 2)
    assert det == 1
    inv_masks = [sum(invA[i][j] << j for j in range(32)) for i in range(32)]

    raw = bytearray()
    for y in target:
        yc = y ^ c_int
        x = 0
        for i in range(32):
            if (yc & inv_masks[i]).bit_count() & 1:
                x |= (1 << i)
        raw.extend(struct.pack("<I", x))
    msg = bytes(raw).rstrip(b"\x00").decode("ascii")
    if want_sha:
        assert hashlib.sha256(msg.encode()).hexdigest() == want_sha
    return msg

def solve_entry_8(rec):
    return solve_unglossed_register(rec["cryptograms"][0]) + "\n" + solve_parity_coupled_permutation(rec["cryptograms"][1])

def solve_residue_mirror(c):
    import itertools
    from sympy.ntheory.modular import crt
    obs = c["observations"][0]["json"]
    rows = obs["rows"]
    want_sha = obs.get("answer_sha256")
    ps = []
    cands_per_row = []
    for p, s, prod, a, b, qtag, ctag in rows:
        roots = [v for v in range(p) if (v * v - s * v + prod) % p == 0]
        good = [v for v in roots if (a * v * v + b * v) % p == qtag % p and (v * v * v + 3 * v + 5) % p == ctag % p]
        if not good:
            good = roots
        ps.append(p)
        cands_per_row.append(good)
    for combo in itertools.product(*cands_per_row):
        val, _ = crt(ps, list(combo))
        val = int(val)
        if val < (1 << 105):
            st = str(val)
            if want_sha is None or hashlib.sha256(st.encode()).hexdigest() == want_sha:
                return st
    raise RuntimeError("Failed Residue Mirror")

def solve_serial_operators(c):
    from collections import defaultdict
    obs = c["observations"][0]["json"]
    p = obs["p"]
    by_op = defaultdict(list)
    for op, x, y in obs["probes"]:
        by_op[op].append((x, y))
    maps = {}
    for op, pts in by_op.items():
        (x0, y0), (x1, y1) = pts[0], pts[1]
        a = ((y1 - y0) * pow((x1 - x0) % p, p - 2, p)) % p
        b = (y0 - a * x0) % p
        for x, y in pts:
            assert (a * x + b) % p == y % p
        maps[op] = (a, b)
    # Check both forward order (program[0] applied first) and reverse order just in case
    prog = obs["program"]
    term = obs["terminal"]
    want_sha = obs.get("answer_sha256")
    for order in (reversed(prog), prog):
        val = term
        for op in order:
            a, b = maps[op]
            val = ((val - b) * pow(a, p - 2, p)) % p
        st = str(val)
        if want_sha is None or hashlib.sha256(st.encode()).hexdigest() == want_sha:
            return st
    raise RuntimeError("Failed Serial Operators")

def solve_entry_9(rec):
    return solve_residue_mirror(rec["cryptograms"][0]) + "\n" + solve_serial_operators(rec["cryptograms"][1])

def solve_sparse_quadratic(c):
    import numpy as np
    obs = c["observations"][0]["json"]
    p = obs["p"]
    probes = obs["probes"]
    want_sha = obs.get("answer_sha256")
    # Build 100 x 29 feature matrix + rhs
    feats = []
    ys = []
    for xs, y in probes:
        row = [1] + [v % p for v in xs]
        for i in range(7):
            for j in range(i + 1, 7):
                row.append((xs[i] * xs[j]) % p)
        feats.append(row)
        ys.append(y % p)
    F = np.array(feats, dtype=np.int64)
    Y = np.array(ys, dtype=np.int64)
    inv_tab = [0] + [pow(i, p - 2, p) for i in range(1, p)]
    nvars = 29

    def solve_np(idxs):
        A = np.empty((nvars, nvars + 1), dtype=np.int64)
        A[:, :nvars] = F[idxs]
        A[:, nvars] = Y[idxs]
        for col in range(nvars):
            piv = None
            for r in range(col, nvars):
                if A[r, col] != 0:
                    piv = r
                    break
            if piv is None:
                return None
            if piv != col:
                A[[col, piv]] = A[[piv, col]]
            iv = inv_tab[int(A[col, col])]
            A[col, col:] = (A[col, col:] * iv) % p
            # Eliminate below and above
            mask = A[:, col] != 0
            mask[col] = False
            if np.any(mask):
                factors = A[mask, col:col+1]
                A[mask, col:] = (A[mask, col:] - factors * A[col:col+1, col:]) % p
        return A[:, nvars]

    rng = random.Random(2026)
    for _ in range(10000):
        idxs = rng.sample(range(len(probes)), nvars)
        sol = solve_np(idxs)
        if sol is None:
            continue
        preds = (F @ sol) % p
        hits = int(np.sum(preds == Y))
        if hits == len(probes) - 18:
            coeffs = [int(v) for v in sol]
            # Check 8 nonzero cross products
            nz_cross = sum(1 for v in coeffs[8:] if v != 0)
            assert nz_cross == 8, f"nz_cross={nz_cross}"
            s = ",".join(str(v) for v in coeffs)
            if want_sha is None or hashlib.sha256(s.encode()).hexdigest() == want_sha:
                return s
    raise RuntimeError("Failed Sparse Quadratic Instrument")

def solve_fractional_press(c):
    import math
    obs = c["observations"][0]["json"]
    alpha = obs["alphabet"]
    weights = obs["weights"]
    length = obs["length"]
    num = int(obs["tag_hex"], 16)
    den = 1 << obs["denominator_power"]
    want_crc = obs["crc32"]
    W = sum(weights)
    cum = [0]
    for w in weights:
        cum.append(cum[-1] + w)
    out = []
    for _ in range(length):
        k = (num * W) // den
        # Find i with cum[i] <= k < cum[i+1]
        lo, hi = 0, len(weights) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if k < cum[mid + 1]:
                hi = mid
            else:
                lo = mid + 1
        i = lo
        assert cum[i] <= k < cum[i + 1]
        out.append(alpha[i])
        num = num * W - cum[i] * den
        den = den * weights[i]
        g = math.gcd(num, den)
        if g > 1:
            num //= g
            den //= g
    msg = "".join(out)
    assert (zlib.crc32(msg.encode("ascii")) & 0xFFFFFFFF) == want_crc
    return msg

def solve_entry_10(rec):
    return solve_sparse_quadratic(rec["cryptograms"][0]) + "\n" + solve_fractional_press(rec["cryptograms"][1])

def solve_rotated_bit_bus(c):
    obs = c["observations"][0]["json"]
    probes = obs["probes"]
    target = obs["target"]
    want_sha = obs.get("answer_sha256")
    np = len(probes)
    x_cols = [0] * 32
    y_cols = [0] * 32
    for idx, (x, y) in enumerate(probes):
        bit = 1 << idx
        for b in range(32):
            if (x >> b) & 1: x_cols[b] |= bit
            if (y >> b) & 1: y_cols[b] |= bit
    perm = []
    c_bits = []
    for j in range(32):
        best = (np + 1, None, None)
        yc = y_cols[j]
        for k in range(32):
            d = (yc ^ x_cols[k]).bit_count()
            if d < best[0]:
                best = (d, k, 0)
            if np - d < best[0]:
                best = (np - d, k, 1)
        assert best[0] <= 9
        perm.append(best[1])
        c_bits.append(best[2])
    assert sorted(perm) == list(range(32))
    # Verify 9 faulty probes
    bad_p = 0
    bad_b = 0
    for x, y in probes:
        pred = 0
        for j in range(32):
            b = ((x >> perm[j]) & 1) ^ c_bits[j]
            pred |= (b << j)
        df = (pred ^ y).bit_count()
        if df:
            bad_p += 1
            bad_b += df
    assert bad_p == 9 and bad_b == 9, f"bad_p={bad_p} bad_b={bad_b}"
    raw = bytearray()
    for y in target:
        x = 0
        for j in range(32):
            b = ((y >> j) & 1) ^ c_bits[j]
            x |= (b << perm[j])
        raw.extend(struct.pack("<I", x))
    msg = bytes(raw).rstrip(b"\x00").decode("ascii")
    if want_sha:
        assert hashlib.sha256(msg.encode()).hexdigest() == want_sha
    return msg

def solve_parity_cathedral(c):
    import sympy as sp
    from sympy.ntheory.residue_ntheory import sqrt_mod
    obs = c["observations"][0]["json"]
    p = obs["modulus"]
    deg = obs["degree_each"]
    bad_n = obs["bad_pairs"]
    surv = [r for r in obs["rows"] if r.get("unordered_pair") is not None and len(r["unordered_pair"]) == 2]
    pts_S = [(r["x"], sum(r["unordered_pair"]) % p) for r in surv]
    S = berlekamp_welch(pts_S, deg, bad_n, p)
    good = []
    bad_xs = []
    for r in surv:
        x = r["x"]
        u, v = r["unordered_pair"]
        if poly_eval_mod(S, x, p) == (u + v) % p:
            good.append((x, u, v))
        else:
            bad_xs.append(x)
    assert len(bad_xs) == bad_n, f"bad_xs={len(bad_xs)}"
    # Interpolate P = A*B (deg 2*deg) from first 2*deg+1 good points
    nP = 2 * deg + 1
    matP = [[pow(x, k, p) for k in range(nP)] + [(u * v) % p] for x, u, v in good[:nP]]
    RP, pivP = rref_mod(matP, p)
    assert len(pivP) == nP
    P = [RP[i][nP] for i in range(nP)]
    for x, u, v in good:
        assert poly_eval_mod(P, x, p) == (u * v) % p
    # Also verify bad_xs differ on product too
    for r in surv:
        if r["x"] in bad_xs:
            u, v = r["unordered_pair"]
            assert poly_eval_mod(P, r["x"], p) != (u * v) % p
    t = sp.Symbol("t")
    polyS = sp.Poly(list(reversed(S)), t, modulus=p)
    polyP = sp.Poly(list(reversed(P)), t, modulus=p)
    disc = polyS * polyS - 4 * polyP
    lc, factors = disc.factor_list()
    rlc = sqrt_mod(int(lc) % p, p)
    D = sp.Poly(rlc, t, modulus=p)
    for f, m in factors:
        assert m % 2 == 0
        D = D * (f ** (m // 2))
    assert D * D == disc
    inv2 = pow(2, p - 2, p)
    A = [int(v) % p for v in reversed(((polyS + D) * inv2).all_coeffs())]
    B = [int(v) % p for v in reversed(((polyS - D) * inv2).all_coeffs())]
    while len(A) < deg + 1: A.append(0)
    while len(B) < deg + 1: B.append(0)
    small, big = sorted([A, B])
    bad_xs.sort()
    return f"{','.join(map(str, small))}|{','.join(map(str, big))}|{','.join(map(str, bad_xs))}"

def solve_entry_11(rec):
    return solve_rotated_bit_bus(rec["cryptograms"][0]) + "\n" + solve_parity_cathedral(rec["cryptograms"][1])

def solve_prism_matrix(c):
    from collections import Counter
    by_name = {o["name"]: o["json"] for o in c["observations"]}
    cal = by_name["calibration.json"]
    cap = by_name["capture.json"]
    p = cal["modulus"]
    # 1. Infer permutation perm where exported[j] == canonical[perm[j]]
    perm_counts = Counter()
    for row in cal["channel_labels"]:
        can = row["canonical"]
        exp = row["exported"]
        if sorted(can) != sorted(exp) or len(set(can)) != len(can):
            continue
        pos_map = {v: i for i, v in enumerate(can)}
        perm = tuple(pos_map[v] for v in exp)
        perm_counts[perm] += 1
    perm, pcnt = perm_counts.most_common(1)[0]
    assert pcnt == len(cal["channel_labels"]) - cal["label_faults"], f"pcnt={pcnt}"

    def unperm(vec):
        out = [0] * len(vec)
        for j, v in enumerate(vec):
            out[perm[j]] = v
        return out

    # 2. Recover affine map y = A*x + b mod p from 36 samples (9 faulty)
    samples = [(s["id"], s["stimulus"], unperm(s["exported"])) for s in cal["samples"]]
    n = 6
    rng = random.Random(314)
    A = b = bad_ids = None
    for _ in range(2000):
        idxs = rng.sample(range(len(samples)), n + 1)
        # Solve for all 6 coordinates simultaneously using same 7 rows
        mat = [samples[i][1][:] + [1] + samples[i][2][:] for i in idxs]
        R, piv = rref_mod(mat, p)
        if len(piv) < n + 1 or piv[:n + 1] != list(range(n + 1)):
            continue
        # R[k][n+1 + out_coord] is weight of input k (or bias for k=n) on out_coord
        candA = [[R[col][n + 1 + row] for col in range(n)] for row in range(n)]
        candb = [R[n][n + 1 + row] for row in range(n)]
        bad = []
        for sid, x, y in samples:
            pred = [(sum(candA[r][col] * x[col] for col in range(n)) + candb[r]) % p for r in range(n)]
            if pred != y:
                bad.append(sid)
        if len(bad) == cal["sample_faults"]:
            A, b, bad_ids = candA, candb, sorted(bad)
            break
    assert A is not None, "Failed Prism Matrix affine recovery"
    det, invA = det_and_inv_mod(A, p)
    assert det != 0

    # 3. Decrypt chained capture
    alpha = cap["alphabet"]
    fb = list(cap["initial_feedback"])
    chars = []
    for blk in cap["blocks"]:
        can_out = unperm(blk)
        yb = [(can_out[r] - b[r]) % p for r in range(n)]
        pre = [sum(invA[r][col] * yb[col] for col in range(n)) % p for r in range(n)]
        pt = [(pre[r] - fb[r]) % p for r in range(n)]
        for v in pt:
            chars.append(alpha[v])
        fb = can_out
    msg = "".join(chars)
    assert (zlib.crc32(msg.encode("ascii")) & 0xFFFFFFFF) == cap["crc32"]
    return f"{msg}|{','.join(bad_ids)}"

def solve_field_of_mirrors(c):
    import itertools, sympy as sp
    from sympy.ntheory.residue_ntheory import sqrt_mod
    by_name = {o["name"]: o["json"] for o in c["observations"]}
    bench = by_name["bench.json"]
    mirrors = by_name["mirrors.json"]
    lo, hi = bench["prime_interval"]
    rtests = bench["register_tests"]
    rfaults = bench["register_faults"]
    # Find prime p in [lo, hi] matching len - rfaults tests
    p = None
    for cand in sp.primerange(lo, hi + 1):
        hits = sum(1 for a, b, cc, res in rtests if (a * b + cc) % cand == res)
        if hits == len(rtests) - rfaults:
            p = int(cand)
            break
    assert p is not None

    # Find gain, bias from tag_calibration
    tcal = bench["tag_calibration"]
    tfaults = bench["tag_faults"]
    gain = bias = None
    for i, j in itertools.combinations(range(len(tcal)), 2):
        x0, t0 = tcal[i]
        x1, t1 = tcal[j]
        if (x1 - x0) % p == 0: continue
        g = ((t1 - t0) * pow((x1 - x0) % p, p - 2, p)) % p
        if g == 0: continue
        b = (t0 - g * x0) % p
        if sum(1 for x, t in tcal if (g * x + b) % p == t % p) == len(tcal) - tfaults:
            gain, bias = g, b
            break
    assert gain is not None

    inv_g = pow(gain, p - 2, p)
    deg = mirrors["degree"]
    bad_n = mirrors["corrupted_pairs"]
    rows = []
    for r in mirrors["rows"]:
        x = ((r["tag"] - bias) * inv_g) % p
        u, v = r["pair"]
        rows.append((x, u, v))
    S = berlekamp_welch([(x, (u + v) % p) for x, u, v in rows], deg, bad_n, p)
    good = []
    bad_xs = []
    for x, u, v in rows:
        if poly_eval_mod(S, x, p) == (u + v) % p:
            good.append((x, u, v))
        else:
            bad_xs.append(x)
    assert len(bad_xs) == bad_n
    nP = 2 * deg + 1
    matP = [[pow(x, k, p) for k in range(nP)] + [(u * v) % p] for x, u, v in good[:nP]]
    RP, pivP = rref_mod(matP, p)
    assert len(pivP) == nP
    P = [RP[i][nP] for i in range(nP)]
    for x, u, v in good:
        assert poly_eval_mod(P, x, p) == (u * v) % p

    t = sp.Symbol("t")
    polyS = sp.Poly(list(reversed(S)), t, modulus=p)
    polyP = sp.Poly(list(reversed(P)), t, modulus=p)
    disc = polyS * polyS - 4 * polyP
    lc, factors = disc.factor_list()
    rlc = sqrt_mod(int(lc) % p, p)
    D = sp.Poly(rlc, t, modulus=p)
    for f, m in factors:
        assert m % 2 == 0
        D = D * (f ** (m // 2))
    assert D * D == disc
    inv2 = pow(2, p - 2, p)
    A = [int(v) % p for v in reversed(((polyS + D) * inv2).all_coeffs())]
    B = [int(v) % p for v in reversed(((polyS - D) * inv2).all_coeffs())]
    while len(A) < deg + 1: A.append(0)
    while len(B) < deg + 1: B.append(0)
    small, big = sorted([A, B])
    bad_xs.sort()
    return f"{p},{gain},{bias}|{','.join(map(str, small))}|{','.join(map(str, big))}|{','.join(map(str, bad_xs))}"

def solve_entry_12(rec):
    return solve_prism_matrix(rec["cryptograms"][0]) + "\n" + solve_field_of_mirrors(rec["cryptograms"][1])

def solve_numbered_shares(c):
    obs = c["observations"][0]["json"]
    p = obs["p"]
    lookup = {((x*x + 17*x + 9) % p, (x*x*x + 3*x) % p): x for x in range(1, 101)}
    pts = [(lookup[(a, b)], y) for a, b, y in obs["shares"]]
    F = berlekamp_welch(pts, 11, 9, p)
    errs = sum(1 for x, y in pts if poly_eval_mod(F, x, p) != y % p)
    assert errs == 9
    s = ",".join(str(v) for v in F)
    if "answer_sha256" in obs:
        assert hashlib.sha256(s.encode()).hexdigest() == obs["answer_sha256"]
    return s

def solve_exponent_ledger(c):
    obs = c["observations"][0]["json"]
    p = obs["p"]
    # Build discrete log table for base(s) in calibration
    dlogs_by_base = {}
    exps = []
    for base, val in obs["calibration"]:
        if base not in dlogs_by_base:
            tbl = {}
            cur = 1
            for e in range(p - 1):
                tbl[cur] = e
                cur = (cur * base) % p
            dlogs_by_base[base] = tbl
        exps.append(dlogs_by_base[base][val])
    inv_exps = [pow(e, -1, p - 1) for e in exps]
    chars = [pow(val, inv_exps[j % len(inv_exps)], p) for j, val in enumerate(obs["target"])]
    msg = bytes(chars).decode("ascii")
    if "answer_sha256" in obs:
        assert hashlib.sha256(msg.encode()).hexdigest() == obs["answer_sha256"]
    return msg

def solve_entry_13(rec):
    return solve_numbered_shares(rec["cryptograms"][0]) + "\n" + solve_exponent_ledger(rec["cryptograms"][1])

def solve_triangular_function(c):
    obs = c["observations"][0]["json"]
    w = obs["width"]
    probes = obs["probes"]
    target = obs["target"]
    want_sha = obs.get("answer_sha256")
    # For each bit i, y_i ^ x_i = c_i ^ sum_{j<i} a_j x_j ^ (x_u & x_v) (for i>=2)
    # Build probe x masks for lower bits + constant bit at position i
    funcs = []
    for i in range(w):
        rhs_base = [((x ^ y) >> i) & 1 for x, y in probes]
        x_low = [(x & ((1 << i) - 1)) | (1 << i) for x, _ in probes]
        if i < 2:
            sol = solve_gf2_bitmask(x_low, rhs_base, i + 1)
            assert sol is not None
            # Verify all probes
            for xm, rb in zip(x_low, rhs_base):
                assert ((xm & sol).bit_count() & 1) == rb
            funcs.append((sol, None))
        else:
            # Find unique pair (u, v) with 0 <= u < v < i
            # Optimize: pick i+1 linearly independent rows of x_low ONCE!
            # Actually solving on first 40 probes then checking all 360 is super fast!
            found = None
            for u in range(i):
                for v in range(u + 1, i):
                    rhs = [rhs_base[idx] ^ (((probes[idx][0] >> u) & (probes[idx][0] >> v)) & 1) for idx in range(len(probes))]
                    sol = solve_gf2_bitmask(x_low[:i + 20], rhs[:i + 20], i + 1)
                    if sol is None:
                        continue
                    if all(((x_low[idx] & sol).bit_count() & 1) == rhs[idx] for idx in range(len(probes))):
                        found = (sol, (u, v))
                        break
                if found is not None:
                    break
            assert found is not None, f"Failed triangular bit {i}"
            funcs.append(found)

    # Invert on target
    raw = bytearray()
    for y in target:
        x = 0
        for i in range(w):
            sol, uv = funcs[i]
            xl = (x & ((1 << i) - 1)) | (1 << i)
            val = (xl & sol).bit_count() & 1
            if uv is not None:
                u, v = uv
                val ^= ((x >> u) & (x >> v)) & 1
            xi = ((y >> i) & 1) ^ val
            x |= (xi << i)
        raw.extend(x.to_bytes(3, "little"))
    msg = bytes(raw).rstrip(b"\x00").decode("ascii")
    if want_sha:
        assert hashlib.sha256(msg.encode()).hexdigest() == want_sha
    return msg

def solve_projective_alphabet(c):
    obs = c["observations"][0]["json"]
    p = obs["p"]
    probes = obs["probes"]
    target = obs["target"]
    want_sha = obs.get("answer_sha256")

    def apply_m(M, x):
        a, b, cc, d = M
        if x == p:
            num, den = a, cc
        else:
            num = (a * x + b) % p
            den = (cc * x + d) % p
        if den == 0:
            return p
        return (num * pow(den, p - 2, p)) % p

    def probe_eq(x, y):
        if x == p and y == p: return [0, 0, 1, 0]
        if x == p: return [1, 0, (-y) % p, 0]
        if y == p: return [0, 0, x % p, 1]
        return [x % p, 1, (-x * y) % p, (-y) % p]

    rng = random.Random(77)
    M = None
    for _ in range(2000):
        trip = rng.sample(range(len(probes)), 3)
        mat = [probe_eq(*probes[i]) for i in trip]
        R, piv = rref_mod(mat, p)
        if len(piv) != 3:
            continue
        fc = [col for col in range(4) if col not in piv][0]
        v = [0] * 4
        v[fc] = 1
        for r, pc in enumerate(piv):
            v[pc] = (-R[r][fc]) % p
        a, b, cc, d = v
        if (a * d - b * cc) % p == 0:
            continue
        hits = sum(1 for x, y in probes if apply_m(v, x) == y)
        if hits == len(probes) - 9:
            M = v
            break
    assert M is not None
    a, b, cc, d = M
    invM = [d % p, (-b) % p, (-cc) % p, a % p]
    out = [apply_m(invM, y) for y in target]
    msg = bytes(out).decode("ascii")
    if want_sha:
        assert hashlib.sha256(msg.encode()).hexdigest() == want_sha
    return msg

def solve_entry_14(rec):
    return solve_triangular_function(rec["cryptograms"][0]) + "\n" + solve_projective_alphabet(rec["cryptograms"][1])

def solve_frozen_recurrence(c):
    obs = c["observations"][0]["json"]
    p = obs["modulus"]
    order = obs["order"]
    traces = obs["traces"]
    seed = obs["terminal_seed"]
    fcnt = obs["forecast_count"]
    # Build equations for first post-seed value t[order] = sum_{k=0}^{order-1} c_k * t[order-1-k]
    eqs = [[t[order - 1 - k] % p for k in range(order)] + [t[order] % p] for t in traces]
    rng = random.Random(555)
    coeffs = None
    for _ in range(1000):
        idxs = rng.sample(range(len(traces)), order)
        R, piv = rref_mod([eqs[i] for i in idxs], p)
        if len(piv) != order or order in piv:
            continue
        cand = [R[i][order] for i in range(order)]
        # Verify on ALL 70 traces that each has EXACTLY 1 altered post-seed value
        ok = True
        for t in traces:
            sim = list(t[:order])
            diffs = 0
            for step in range(len(t) - order):
                nxt = sum(cand[k] * sim[-1 - k] for k in range(order)) % p
                sim.append(nxt)
                if nxt != t[order + step] % p:
                    diffs += 1
                    if diffs > 1:
                        break
            if diffs != 1:
                ok = False
                break
        if ok:
            coeffs = cand
            break
    assert coeffs is not None, "Failed Frozen Recurrence"
    sim = list(seed)
    forecast = []
    for _ in range(fcnt):
        nxt = sum(coeffs[k] * sim[-1 - k] for k in range(order)) % p
        sim.append(nxt)
        forecast.append(nxt)
    return f"{','.join(map(str, coeffs))}|{','.join(map(str, forecast))}"

def inv_mod_2k(M, mod):
    # Invert square matrix M over Z / mod Z (mod = 2^k); returns None if singular mod 2
    n = len(M)
    A = [[x % mod for x in row] + [1 if i == j else 0 for j in range(n)] for i, row in enumerate(M)]
    for col in range(n):
        piv = next((r for r in range(col, n) if A[r][col] & 1), None)
        if piv is None:
            return None
        if piv != col:
            A[col], A[piv] = A[piv], A[col]
        iv = pow(A[col][col], -1, mod)
        A[col] = [(x * iv) % mod for x in A[col]]
        for r in range(n):
            if r != col and A[r][col] != 0:
                f = A[r][col]
                A[r] = [(A[r][j] - f * A[col][j]) % mod for j in range(2 * n)]
    return [row[n:] for row in A]

def solve_composite_ring_cipher(c):
    obs = c["observations"][0]["json"]
    mod = obs["modulus"]
    probes = obs["probes"]
    target = obs["target"]
    want_sha = obs.get("answer_sha256")
    n = len(probes[0][0])
    rng = random.Random(888)
    A = []
    b = []
    for coord in range(n):
        found = None
        for _ in range(2000):
            idxs = rng.sample(range(len(probes)), n + 1)
            M = [probes[i][0][:] + [1] for i in idxs]
            invM = inv_mod_2k(M, mod)
            if invM is None:
                continue
            ys = [probes[i][1][coord] % mod for i in idxs]
            sol = [sum(invM[r][k] * ys[k] for k in range(n + 1)) % mod for r in range(n + 1)]
            hits = sum(1 for x, y in probes if (sum(sol[j] * x[j] for j in range(n)) + sol[n]) % mod == y[coord] % mod)
            if hits >= len(probes) - 4:
                found = sol
                break
        assert found is not None, f"Failed coord {coord}"
        A.append(found[:n])
        b.append(found[n])
    # Verify exact 4 false output cells total
    bad_cells = 0
    for x, y in probes:
        for r in range(n):
            pred = (sum(A[r][j] * x[j] for j in range(n)) + b[r]) % mod
            if pred != y[r] % mod:
                bad_cells += 1
    assert bad_cells == 4, f"bad_cells={bad_cells}"
    invA = inv_mod_2k(A, mod)
    assert invA is not None
    raw = bytearray()
    for y in target:
        yb = [(y[r] - b[r]) % mod for r in range(n)]
        x = [sum(invA[r][j] * yb[j] for j in range(n)) % mod for r in range(n)]
        for w in x:
            raw.extend(struct.pack(">H", w))
    msg = bytes(raw).rstrip(b"\x00").decode("ascii")
    if want_sha:
        assert hashlib.sha256(msg.encode()).hexdigest() == want_sha
    return msg

def solve_entry_15(rec):
    return solve_frozen_recurrence(rec["cryptograms"][0]) + "\n" + solve_composite_ring_cipher(rec["cryptograms"][1])

def solve_column_cipher(c):
    obs = c["observations"][0]["json"]
    probes = obs["probes"]
    target = obs["target"]
    length = obs["length"]
    want_sha = obs.get("answer_sha256")
    # Split into 7-char blocks
    blocks = []
    for x, y in probes:
        for i in range(0, len(x), 7):
            blocks.append((x[i:i+7], y[i:i+7]))
    # Find perm[j] = k such that x_blk[k] -> y_blk[j] is consistent across all blocks
    perm = []
    for j in range(7):
        cands = []
        for k in range(7):
            mp = {}
            ok = True
            for xb, yb in blocks:
                if xb[k] in mp:
                    if mp[xb[k]] != yb[j]:
                        ok = False; break
                else:
                    mp[xb[k]] = yb[j]
            if ok:
                cands.append((k, mp))
        assert len(cands) == 1, f"j={j} cands={[x[0] for x in cands]}"
        perm.append(cands[0][0])
    assert sorted(perm) == list(range(7))
    # Build complete substitution table
    sub = {}
    for xb, yb in blocks:
        for j in range(7):
            k = perm[j]
            if xb[k] in sub:
                assert sub[xb[k]] == yb[j]
            else:
                sub[xb[k]] = yb[j]
    inv_sub = {v: k for k, v in sub.items()}
    assert len(inv_sub) == len(sub)
    # Decrypt target
    out = []
    for i in range(0, len(target), 7):
        yb = target[i:i+7]
        xb = [""] * 7
        for j in range(7):
            xb[perm[j]] = inv_sub[yb[j]]
        out.extend(xb)
    msg = "".join(out)[:length]
    if want_sha:
        assert hashlib.sha256(msg.encode()).hexdigest() == want_sha
    return msg

def solve_interaction_ghost(c):
    import numpy as np
    obs = c["observations"][0]["json"]
    nf = obs["features"]
    bound = obs["bound"]
    corrupt = obs["corrupt_rows"]
    rows = obs["rows"]
    rng = random.Random(2034)
    # Solve over exact prime P = 1000003 (values easily fit in [-15, 15])
    P = 1000003
    for u in range(nf):
        for v in range(u + 1, nf):
            X = np.array([[1] + r["features"] + [r["features"][u] * r["features"][v]] for r in rows], dtype=np.int64)
            Y = np.array([r["output"] for r in rows], dtype=np.int64)
            for _ in range(400):
                idxs = rng.sample(range(len(rows)), 8)
                sub = X[idxs]
                if abs(np.linalg.det(sub.astype(np.float64))) < 0.5:
                    continue
                sol_f = np.linalg.solve(sub.astype(np.float64), Y[idxs].astype(np.float64))
                sol = np.rint(sol_f).astype(np.int64)
                if np.any(np.abs(sol) > bound) or sol[7] == 0:
                    continue
                # Check exact integer predictions
                preds = X @ sol
                bad_ids = [rows[i]["id"] for i in range(len(rows)) if preds[i] != Y[i]]
                if len(bad_ids) == corrupt:
                    coeffs = [int(x) for x in sol]
                    return f"{u},{v}|{','.join(map(str, coeffs))}|{','.join(sorted(bad_ids))}"
    raise RuntimeError("Failed Interaction Ghost")

def solve_entry_16(rec):
    return solve_column_cipher(rec["cryptograms"][0]) + "\n" + solve_interaction_ghost(rec["cryptograms"][1])

def solve_carry_cipher(c):
    obs = c["observations"][0]["json"]
    p = obs["p"]
    probes = obs["probes"]
    target = obs["target"]
    want_sha = obs.get("answer_sha256")
    # y0 = a*x0 + (b + S0)
    x0a, y0a = probes[0][0][0], probes[0][1][0]
    x0b, y0b = probes[1][0][0], probes[1][1][0]
    a = ((y0b - y0a) * pow((x0b - x0a) % p, p - 2, p)) % p
    bs0 = (y0a - a * x0a) % p
    # y1 = a*x1 + b + 3*S0 + 5*x0 + y0 = a*x1 + bs0 + 2*S0 + 5*x0 + y0
    x1a, y1a = probes[0][0][1], probes[0][1][1]
    S0 = ((y1a - a * x1a - bs0 - 5 * x0a - y0a) * pow(2, p - 2, p)) % p
    b = (bs0 - S0) % p
    # Verify on all probes
    for xs, ys in probes:
        S = S0
        for x, y in zip(xs, ys):
            pred = (a * x + b + S) % p
            assert pred == y % p
            S = (3 * S + 5 * x + pred) % p
    # Invert target
    inv_a = pow(a, p - 2, p)
    S = S0
    out = []
    for y in target:
        x = ((y - b - S) * inv_a) % p
        out.append(x)
        S = (3 * S + 5 * x + y) % p
    msg = bytes(out).decode("ascii")
    if want_sha:
        assert hashlib.sha256(msg.encode()).hexdigest() == want_sha
    return msg

def solve_trellis_echo(c):
    by_name = {o["name"]: o["json"] for o in c["observations"]}
    cap = by_name["capture.json"]
    known = by_name["known-experiments.json"]
    mem = known["memory"]
    nch = known["output_channels"]
    # Build (x_5bit, observed_ch_bit) lists from training
    xs_all = []
    obs_ch = [[] for _ in range(nch)]
    for tr in known["training"]:
        inp = [int(ch) for ch in tr["input"]]
        out = [int(ch) for ch in tr["output"]]
        hist = 0
        for t, b in enumerate(inp):
            x = (hist << 1) | b
            xs_all.append(x)
            for k in range(nch):
                obs_ch[k].append(out[t * nch + k])
            hist = x & ((1 << mem) - 1)
    masks = []
    pols = []
    for k in range(nch):
        best = (-1, None, None)
        ob = obs_ch[k]
        for m in range(1, 1 << (mem + 1)):
            for pol in (0, 1):
                hits = sum(1 for x, y in zip(xs_all, ob) if (((x & m).bit_count() & 1) ^ pol) == y)
                if hits > best[0]:
                    best = (hits, m, pol)
        masks.append(best[1])
        pols.append(best[2])

    # Precompute emission table for each x in 0..31
    emit = [tuple((((x & masks[k]).bit_count() & 1) ^ pols[k]) for k in range(nch)) for x in range(1 << (mem + 1))]

    # Viterbi decoding on cap["encoded"]
    enc = [int(ch) for ch in cap["encoded"]]
    nsteps = len(enc) // nch
    assert len(enc) == nsteps * nch
    nstates = 1 << mem
    INF = 10**9
    dp = [INF] * nstates
    dp[0] = 0
    parent = [None] * nsteps
    tail = cap["tail_bits"]
    for t in range(nsteps):
        obs_bits = (enc[t * nch], enc[t * nch + 1], enc[t * nch + 2])
        ndp = [INF] * nstates
        par = [None] * nstates
        allowed_b = (0,) if t >= nsteps - tail else (0, 1)
        for st in range(nstates):
            cost = dp[st]
            if cost >= INF:
                continue
            for b in allowed_b:
                x = (st << 1) | b
                nst = x & (nstates - 1)
                em = emit[x]
                dc = (em[0] != obs_bits[0]) + (em[1] != obs_bits[1]) + (em[2] != obs_bits[2])
                nc = cost + dc
                if nc < ndp[nst]:
                    ndp[nst] = nc
                    par[nst] = (st, b)
        dp = ndp
        parent[t] = par
    assert dp[0] < INF
    bits = []
    st = 0
    for t in range(nsteps - 1, -1, -1):
        pst, b = parent[t][st]
        bits.append(b)
        st = pst
    bits.reverse()
    payload_bits = bits[:-tail]
    assert len(payload_bits) == cap["payload_bytes"] * 8

    # Try MSB-first and LSB-first byte packing
    for msb_first in (True, False):
        bs = bytearray()
        for i in range(0, len(payload_bits), 8):
            val = 0
            for j in range(8):
                if msb_first:
                    val = (val << 1) | payload_bits[i + j]
                else:
                    val |= (payload_bits[i + j] << j)
            bs.append(val)
        msg_bytes, crc_bytes = bytes(bs[:-4]), bytes(bs[-4:])
        if (zlib.crc32(msg_bytes) & 0xFFFFFFFF) == struct.unpack(">I", crc_bytes)[0]:
            msg = msg_bytes.decode("ascii")
            return f"{msg}|{','.join(map(str, masks))}|{''.join(map(str, pols))}"
    raise RuntimeError("CRC mismatch in Trellis Echo")

def solve_entry_17(rec):
    return solve_carry_cipher(rec["cryptograms"][0]) + "\n" + solve_trellis_echo(rec["cryptograms"][1])

def solve_integer_lifts(c):
    obs = c["observations"][0]["json"]
    ops = obs["operations"]
    cells = [int(x) for x in obs["terminal"]]
    for i, j, cc in reversed(ops):
        assert i != j
        cells[i] -= cc * (cells[j] * cells[j])
    s = ",".join(str(x) for x in cells)
    if "answer_sha256" in obs:
        assert hashlib.sha256(s.encode()).hexdigest() == obs["answer_sha256"]
    return s

def solve_latent_channel(c):
    obs = c["observations"][0]["json"]
    states = obs["states"]
    tcost = obs["transition_cost"]
    ecost = obs["emission_cost"]
    start = obs["start"]
    term = obs["terminal"]
    seq = obs["observations"]
    ns = len(states)
    INF = 10**18
    dp = [(tcost[start][j] + ecost[j][seq[0]], states[j]) for j in range(ns)]
    for t in range(1, len(seq)):
        o = seq[t]
        ndp = []
        for j in range(ns):
            best = (INF, "")
            ej = ecost[j][o]
            sj = states[j]
            for i in range(ns):
                cand = (dp[i][0] + tcost[i][j] + ej, dp[i][1] + sj)
                if cand < best:
                    best = cand
            ndp.append(best)
        dp = ndp
    cost, path = dp[term]
    return f"{cost}|{path}"

def solve_entry_18(rec):
    return solve_integer_lifts(rec["cryptograms"][0]) + "\n" + solve_latent_channel(rec["cryptograms"][1])

SOLVERS = {
    1: solve_entry_1,
    2: solve_entry_2,
    3: solve_entry_3,
    4: solve_entry_4,
    5: solve_entry_5,
    6: solve_entry_6,
    7: solve_entry_7,
    8: solve_entry_8,
    9: solve_entry_9,
    10: solve_entry_10,
    11: solve_entry_11,
    12: solve_entry_12,
    13: solve_entry_13,
    14: solve_entry_14,
    15: solve_entry_15,
    16: solve_entry_16,
    17: solve_entry_17,
    18: solve_entry_18,
}

def main():
    cached = {}
    if os.path.exists(CACHE_PATH):
        with open(CACHE_PATH) as f:
            cached = json.load(f)

    prev = DISPATCH
    for seq in range(1, len(ENTRIES) + 1):
        pt = decrypt_entry(seq, prev)
        if seq == len(ENTRIES):
            print(f"\n========== TERMINAL ENTRY {seq} ==========")
            print(pt)
            break
        rec = json.loads(pt)
        key = str(seq)
        if key in cached:
            prev = cached[key]
            print(f"[CACHED] Entry {seq}: keys={list(rec.keys())}")
        elif seq in SOLVERS:
            prev = SOLVERS[seq](rec)
            # Verify it decrypts next entry!
            try:
                _ = decrypt_entry(seq + 1, prev)
            except Exception as ex:
                print(f"[FAIL] Entry {seq} answer failed to decrypt entry {seq+1}: {ex}")
                print("Answer was:", repr(prev))
                raise
            cached[key] = prev
            with open(CACHE_PATH, "w") as f:
                json.dump(cached, f, indent=2)
            print(f"[NEW] Solved Entry {seq}: prev={prev!r}")
        else:
            print(f"\n=== NEED SOLVER FOR ARCHIVE ENTRY {seq} (folio={rec.get('folio')}, n={len(rec.get('cryptograms', []))}) ===")
            for idx, c in enumerate(rec.get("cryptograms", [])):
                print(f"\n--- Cryptogram {idx}: {c['record']} ---")
                print("SPEC:", c["specification"])
                for ob in c["observations"]:
                    print("  obs:", ob["name"], "keys:", list(ob.keys()))
                    if "json" in ob:
                        j = ob["json"]
                        if isinstance(j, dict):
                            for k, v in j.items():
                                if isinstance(v, list):
                                    print(f"    {k}: list len={len(v)}, sample={v[:2]}")
                                else:
                                    s = repr(v)
                                    print(f"    {k}: {s[:200]}")
                        else:
                            print("   ", str(j)[:300])
                    elif "text" in ob:
                        print("    text:", ob["text"][:400])
                    elif "base64" in ob:
                        print("    base64 len:", len(ob["base64"]))
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"entry_{seq:02d}.json"), "w") as ef:
                json.dump(rec, ef, indent=2)
            break

if __name__ == "__main__":
    main()
