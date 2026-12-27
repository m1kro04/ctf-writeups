import hashlib
import io
import itertools
import json
import math
import struct
import wave
import zlib
from collections import defaultdict
from fractions import Fraction

import numpy as np

SOLVERS = {}

def register(name):
    def deco(fn):
        SOLVERS[name] = fn
        return fn
    return deco

@register("Phantom Choir: Detuned Pilot")
def solve_phantom_choir(rec):
    card = json.loads(rec["files"]["receiver-card.json"])
    def read_stereo_diff(wav_bytes):
        with wave.open(io.BytesIO(wav_bytes), "rb") as w:
            sr = w.getframerate()
            nch = w.getnchannels()
            frames = w.readframes(w.getnframes())
        arr = np.frombuffer(frames, dtype=np.int16).reshape(-1, nch).astype(np.float64)
        return sr, arr[:, 0] - arr[:, 1]
    sr, dp = read_stereo_diff(rec["files"]["pilot.wav"])
    sr_r, dr = read_stereo_diff(rec["files"]["receiver.wav"])
    assert sr == sr_r
    nz_idx = np.where(np.abs(dp) > 0)[0]
    gaps = np.where(np.diff(nz_idx) > 20)[0]
    segs = []
    prev = 0
    for g in gaps:
        segs.append((int(nz_idx[prev]), int(nz_idx[g]) + 1))
        prev = g + 1
    segs.append((int(nz_idx[prev]), int(nz_idx[-1]) + 1))
    b0, b1 = segs[0][1] - segs[0][0], segs[1][1] - segs[1][0]
    n0, n1 = card["nominal_pilot_samples"]
    best_fac = None
    for d0 in range(-4, 5):
        for d1 in range(-4, 5):
            f0 = Fraction(b0 + d0, n0)
            f1 = Fraction(b1 + d1, n1)
            if f0 == f1 and f0.denominator <= 200:
                if best_fac is None or abs(d0) + abs(d1) < best_fac[0]:
                    best_fac = (abs(d0) + abs(d1), f0, b0 + d0, b1 + d1)
    fac = float(best_fac[1])
    durs = [best_fac[2], best_fac[3]]
    low_f = [f / fac for f in card["low_nominal_hz"]]
    high_f = [f / fac for f in card["high_nominal_hz"]]
    alpha = card["alphabet"]
    sync = card["sync"]
    plen = card["payload_symbols"]
    total_syms = len(sync) + plen + 7

    # Precompute DFT matrices for both durations
    bases = {}
    for L in set(durs):
        t = np.arange(L) / sr
        low_m = np.exp(-2j * np.pi * np.outer(low_f, t))
        high_m = np.exp(-2j * np.pi * np.outer(high_f, t))
        bases[L] = (low_m, high_m)

    def decode_at(start, first_idx):
        pos = start
        syms = []
        for k in range(total_syms):
            L = durs[(first_idx + k) % 2]
            if pos + L > len(dr):
                return None
            seg = dr[pos:pos+L]
            pos += L
            low_m, high_m = bases[L]
            r = int(np.argmax(np.abs(low_m @ seg)))
            c = int(np.argmax(np.abs(high_m @ seg)))
            syms.append(alpha[r * 8 + c])
            if k == len(sync) - 1 and "".join(syms) != sync:
                return None
        return "".join(syms)

    smin, smax = card["start_interval"]
    nz_r = np.where(np.abs(dr) > 10)[0]
    search_starts = []
    if len(nz_r):
        search_starts.extend(range(max(smin, int(nz_r[0]) - 20), min(smax + 1, int(nz_r[0]) + 20)))
    search_starts.extend(range(smin, smax + 1))
    seen = set()
    for st in search_starts:
        if st in seen:
            continue
        seen.add(st)
        for fi in (0, 1):
            res = decode_at(st, fi)
            if res is not None:
                msg = res[len(sync):len(sync)+plen]
                crc_str = res[len(sync)+plen:]
                val = 0
                for ch in crc_str:
                    val = val * 32 + alpha.index(ch)
                calc = zlib.crc32(msg.encode("ascii")) & 0xffffffff
                if val == calc:
                    return msg
    raise RuntimeError("Phantom Choir: no valid decode")

@register("Archive of Echoes: Broken Directory")
def solve_archive_echoes(rec):
    card = json.loads(rec["files"]["directory-card.json"])
    n_blocks = card["blocks"]
    term_crc = card["terminal_crc32"]
    target_sha = card["archive_sha256"]

    valid_blocks = []
    for fn, raw in sorted(rec["files"].items()):
        if not fn.startswith("fragments/") or len(raw) < 8:
            continue
        for rev in ("A", "B"):
            if rev == "A":
                ptag, ord_, plen, crc = struct.unpack("<BBHI", raw[:8])
            else:
                crc, ord_, ptag, plen = struct.unpack(">IBBH", raw[:8])
            if 8 + plen != len(raw) or plen % 2 != 0:
                continue
            key = (ptag ^ (ord_ * 29)) & 0xff
            unw = bytes(b ^ key for b in raw[8:])
            deltas = bytearray()
            ok = True
            for i in range(0, plen, 2):
                cnt, val = (unw[i], unw[i+1]) if rev == "A" else (unw[i+1], unw[i])
                if cnt == 0:
                    ok = False
                    break
                deltas.extend([val] * cnt)
            if not ok:
                continue
            pt = bytearray(len(deltas))
            prev = 0
            for i, d in enumerate(deltas):
                prev ^= d
                pt[i] = prev
            pt = bytes(pt)
            if (zlib.crc32(pt) & 0xffffffff) == crc:
                valid_blocks.append((fn, rev, ptag, ord_, crc, pt))

    by_key = defaultdict(list)
    for b in valid_blocks:
        by_key[(b[3], b[2])].append(b)

    solutions = []
    def dfs(pos, ptag, path):
        if pos == n_blocks:
            if path[-1][4] == term_crc:
                full = b"".join(x[5] for x in path)
                if hashlib.sha256(full).hexdigest() == target_sha:
                    solutions.append(full)
            return
        o = pos % 8
        for b in by_key.get((o, ptag), []):
            if pos == n_blocks - 1 and b[4] != term_crc:
                continue
            dfs(pos + 1, b[4] & 0xff, path + [b])

    dfs(0, 0, [])
    assert len(solutions) == 1, f"Expected 1 archive solution, got {len(solutions)}"
    return solutions[0].decode("utf-8")

@register("Fragmented Seating")
def solve_fragmented_seating(rec):
    import z3
    data = json.loads(rec["files"]["seating.json"])
    names = data["names"]
    n = len(names)
    pos = {name: z3.Int(f"p_{i}") for i, name in enumerate(names)}
    s = z3.Solver()
    for p in pos.values():
        s.add(p >= 0, p < n)
    s.add(z3.Distinct(*pos.values()))
    for c in data["constraints"]:
        pa, pb = pos[c["a"]], pos[c["b"]]
        diff = z3.If(pa >= pb, pa - pb, pb - pa)
        kind = c["kind"]
        val = c["value"]
        if kind == "distance":
            s.add(diff == val)
        elif kind == "before":
            s.add(pa < pb)
        elif kind == "parity":
            s.add(diff % 2 == val)
        elif kind == "gap":
            s.add(diff >= val)
        else:
            raise ValueError(f"Unknown constraint kind: {kind}")
    assert s.check() == z3.sat, "Fragmented Seating UNSAT"
    m = s.model()
    slots = [None] * n
    for name, p in pos.items():
        slots[m[p].as_long()] = name
    return ",".join(slots)

@register("Residue Mirror")
def solve_residue_mirror(rec):
    data = json.loads(rec["files"]["observations.json"])
    rows = data["rows"]
    target_sha = data.get("answer_sha256")
    # For each row: p, root_sum, root_prod, a, b, quad_tag, cubic_tag
    cands_per_row = []
    for row in rows:
        p, rsum, rprod, a, b, qtag, ctag = row
        cands = []
        for v in range(p):
            if (v * v - rsum * v + rprod) % p != 0:
                continue
            if (a * v * v + b * v) % p != qtag % p:
                continue
            if (v * v * v + 3 * v + 5) % p != ctag % p:
                continue
            cands.append(v)
        cands_per_row.append((p, cands))

    # CRT over combinations
    def crt(pairs):
        M = 1
        for p, _ in pairs:
            M *= p
        x = 0
        for p, r in pairs:
            Mi = M // p
            x = (x + r * Mi * pow(Mi, -1, p)) % M
        return x, M

    ps = [p for p, _ in cands_per_row]
    cand_lists = [cs for _, cs in cands_per_row]
    for combo in itertools.product(*cand_lists):
        x, M = crt(list(zip(ps, combo)))
        if target_sha:
            if hashlib.sha256(str(x).encode("ascii")).hexdigest() == target_sha:
                return str(x)
        else:
            return str(x)
    raise RuntimeError("Residue Mirror: no matching CRT solution")

@register("Phase Mesh")
def solve_phase_mesh(rec):
    from collections import Counter
    data = json.loads(rec["files"]["phase-mesh.json"])
    p = data["modulus"]
    anchor_node, anchor_val = data["anchor"]
    nodes = data["nodes"]
    readings = data["readings"]
    expected_faults = data.get("faults")

    # Directed edge map: edge[(u, v)] = (phase[v] - phase[u]) % p
    edge = {}
    for r in readings:
        u, v, d = r["a"], r["b"], r["delta"] % p
        edge[(u, v)] = d
        edge[(v, u)] = (-d) % p

    # Initial estimate via 2-hop triangles from anchor_node
    phase = {anchor_node: anchor_val % p}
    for v in nodes:
        if v == anchor_node:
            continue
        votes = Counter()
        if (anchor_node, v) in edge:
            votes[(anchor_val + edge[(anchor_node, v)]) % p] += 1
        for w in nodes:
            if w != anchor_node and w != v and (anchor_node, w) in edge and (w, v) in edge:
                votes[(anchor_val + edge[(anchor_node, w)] + edge[(w, v)]) % p] += 1
        phase[v] = votes.most_common(1)[0][0]

    # Refine by iterative majority voting across all neighbors
    for _ in range(5):
        changed = False
        for v in nodes:
            if v == anchor_node:
                continue
            votes = Counter()
            for u in nodes:
                if u != v and (u, v) in edge:
                    votes[(phase[u] + edge[(u, v)]) % p] += 1
            best = votes.most_common(1)[0][0]
            if best != phase[v]:
                phase[v] = best
                changed = True
        if not changed:
            break

    bad_ids = []
    for r in readings:
        u, v, d = r["a"], r["b"], r["delta"] % p
        if (phase[v] - phase[u]) % p != d:
            bad_ids.append(r["id"])
    bad_ids.sort()
    if expected_faults is not None:
        assert len(bad_ids) == expected_faults, f"Expected {expected_faults} faults, got {len(bad_ids)}"
    phases_str = ",".join(str(phase[u]) for u in nodes)
    return f"{phases_str}|{','.join(bad_ids)}"

@register("Threefold Budget")
def solve_threefold_budget(rec):
    from scipy.optimize import milp, LinearConstraint, Bounds
    data = json.loads(rec["files"]["budgets.json"])
    items = sorted(data["items"], key=lambda it: it["id"])
    budgets = data["budgets"]
    n = len(items)
    c = np.array([-it["value"] for it in items], dtype=float)
    A = np.array([[it["costs"][d] for it in items] for d in range(len(budgets))], dtype=float)
    res = milp(
        c=c,
        integrality=np.ones(n),
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(A, -np.inf, np.array(budgets, dtype=float)),
    )
    assert res.success, f"MILP failed: {res.message}"
    opt_val = int(round(-res.fun))

    # Find ALL optimal subsets via z3 or branch-and-bound to guarantee exact lexicographical tie-break
    import z3
    xs = [z3.Int(f"x_{i}") for i in range(n)]
    s = z3.Solver()
    for x in xs:
        s.add(z3.Or(x == 0, x == 1))
    for d in range(len(budgets)):
        s.add(z3.Sum([items[i]["costs"][d] * xs[i] for i in range(n)]) <= budgets[d])
    s.add(z3.Sum([items[i]["value"] * xs[i] for i in range(n)]) == opt_val)
    best_ids = None
    while s.check() == z3.sat:
        m = s.model()
        chosen = [i for i in range(n) if m[xs[i]].as_long() == 1]
        ids = [items[i]["id"] for i in chosen]
        if best_ids is None or ids < best_ids:
            best_ids = ids
        s.add(z3.Or([xs[i] != (1 if i in chosen else 0) for i in range(n)]))
    return f"{opt_val}|{','.join(best_ids)}"

@register("Meridian Ash: Broken Datum")
def solve_meridian_ash(rec):
    from collections import Counter
    cp = json.loads(rec["files"]["control-points.json"])
    sv = json.loads(rec["files"]["surveys.json"])
    scales = cp["scales"]
    vpf = cp["valid_per_frame"]
    ties = cp["ties"]
    stations = sv["stations"]
    valid_ranges = sv["valid_ranges"]
    limit = sv["limit"]

    # 8 signed axis permutations: (swap, sx, sy)
    lin_maps = [
        (swap, sx, sy, sc)
        for swap in (False, True)
        for sx in (-1, 1)
        for sy in (-1, 1)
        for sc in scales
    ]

    def apply_lin(pt, lm):
        swap, sx, sy, sc = lm
        x, y = (pt[1], pt[0]) if swap else (pt[0], pt[1])
        return (sx * sc * x, sy * sc * y)

    frames = sorted(set(t["frame"] for t in ties))
    frame_cands = {}
    for fr in frames:
        fties = [t for t in ties if t["frame"] == fr]
        cands = []
        for lm in lin_maps:
            trans = Counter()
            for t in fties:
                lx, ly = apply_lin(t["local"], lm)
                gx, gy = t["global"]
                trans[(gx - lx, gy - ly)] += 1
            for tr, cnt in trans.items():
                if cnt == vpf:
                    cands.append((lm, tr))
        assert cands, f"No transform found for frame {fr}"
        frame_cands[fr] = cands

    # Try combinations of candidate frame transforms (usually 1 per frame)
    for combo in itertools.product(*(frame_cands[fr] for fr in frames)):
        tf = dict(zip(frames, combo))
        # Transform all stations to global coords and tally circle lattice points
        pts = Counter()
        station_globals = []
        for st in stations:
            lm, (tx, ty) = tf[st["frame"]]
            lx, ly = apply_lin(st["local"], lm)
            gx, gy = lx + tx, ly + ty
            r2 = st["square_range"]
            station_globals.append((st["id"], gx, gy, r2))
            rmax = math.isqrt(r2)
            dx = np.arange(0, rmax + 1, dtype=np.int64)
            rem = r2 - dx * dx
            dy = np.floor(np.sqrt(rem) + 0.5).astype(np.int64)
            mask = (dy * dy == rem)
            for xv, yv in zip(dx[mask].tolist(), dy[mask].tolist()):
                sxs = (xv,) if xv == 0 else (xv, -xv)
                sys_ = (yv,) if yv == 0 else (yv, -yv)
                for sx in sxs:
                    for sy in sys_:
                        px, py = gx + sx, gy + sy
                        if -limit <= px <= limit and -limit <= py <= limit:
                            pts[(px, py)] += 1
        hits = [pt for pt, cnt in pts.items() if cnt == valid_ranges]
        if len(hits) == 1:
            bx, by = hits[0]
            bad_ties = []
            for t in ties:
                lm, (tx, ty) = tf[t["frame"]]
                lx, ly = apply_lin(t["local"], lm)
                if [lx + tx, ly + ty] != t["global"]:
                    bad_ties.append(t["id"])
            bad_ties.sort()
            bad_ranges = []
            for sid, gx, gy, r2 in station_globals:
                if (bx - gx) ** 2 + (by - gy) ** 2 != r2:
                    bad_ranges.append(sid)
            bad_ranges.sort()
            return f"{bx},{by}|{','.join(bad_ties)}|{','.join(bad_ranges)}"
    raise RuntimeError("Meridian Ash: no unique beacon found")

@register("Overlapping Export")
def solve_overlapping_export(rec):
    data = json.loads(rec["files"]["observations.json"])
    records = data["records"]
    indices = data["indices"]
    target_sha = data.get("answer_sha256")
    # Infer source length N from spec or records
    import re
    m = re.search(r"(\d+)-cell source", rec["specification"])
    N = int(m.group(1))
    # Try both undo directions for cyclic left rotation
    for mode in ("right", "left"):
        arr = {}
        ok = True
        for start, rot, frag in records:
            L = len(frag)
            r = rot % L
            if mode == "right":
                unrot = frag[-r:] + frag[:-r] if r else frag
            else:
                unrot = frag[r:] + frag[:r] if r else frag
            for i, v in enumerate(unrot):
                idx = (start + i) % N
                if idx in arr and arr[idx] != v:
                    ok = False
                    break
                arr[idx] = v
            if not ok:
                break
        if ok and all(i in arr for i in indices):
            ans = ",".join(str(arr[i]) for i in indices)
            if not target_sha or hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha:
                return ans
    raise RuntimeError("Overlapping Export: could not reconstruct")

@register("Reversible Loom")
def solve_reversible_loom(rec):
    d = json.loads(rec["files"]["loom.json"])
    W = d["width"]
    mask = (1 << W) - 1

    def rot_str_l(x, r):
        return ((x >> r) | (x << (W - r))) & mask if r else x

    def rot_str_r(x, r):
        return ((x << r) | (x >> (W - r))) & mask if r else x

    def step_F(b, rule):
        # bit 0 is leftmost -> left of bit i is (i-1)%W -> b << 1
        left = ((b << 1) | (b >> (W - 1))) & mask
        center = b
        right = ((b >> 1) | (b << (W - 1))) & mask
        out = 0
        for idx in range(8):
            if (rule >> idx) & 1:
                l = left if (idx & 4) else (~left & mask)
                c = center if (idx & 2) else (~center & mask)
                r = right if (idx & 1) else (~right & mask)
                out |= (l & c & r)
        return out

    found = None
    cal0 = d["calibration"][0]
    for rule in range(256):
        a, b = cal0["initial"]
        for _ in range(cal0["steps"]):
            a, b = b, a ^ step_F(b, rule)
        ea, eb = cal0["exported"]
        for r in range(W):
            if rot_str_l(a, r) == ea and rot_str_l(b, r) == eb:
                ok = True
                for c in d["calibration"][1:]:
                    aa, bb = c["initial"]
                    for _ in range(c["steps"]):
                        aa, bb = bb, aa ^ step_F(bb, rule)
                    if rot_str_l(aa, r) != c["exported"][0] or rot_str_l(bb, r) != c["exported"][1]:
                        ok = False
                        break
                if ok:
                    found = (rule, r)
                    break
        if found:
            break
    assert found is not None, "Reversible Loom: no rule/rot found"
    rule, r = found
    ta, tb = d["exported_terminal"]
    # undo export left rotation
    a, b = rot_str_r(ta, r), rot_str_r(tb, r)
    # rewind main_steps: inverse of (a, b) -> (b, a ^ F(b)) is (a', b') -> (b' ^ F(a'), a')
    for _ in range(d["main_steps"]):
        a, b = b ^ step_F(a, rule), a
    # Wait: check whether export rotation is r (rot_str_l) or (W-r)%W (rot_int_l)
    return f"{rule},{(W - r) % W},{a},{b}"

@register("Adjacent Powers")
def solve_adjacent_powers(rec):
    d = json.loads(rec["files"]["observations.json"])
    inv = {z: y for x, y, z in d["probes"]}
    res = [str(inv[t]) for t in d["target"]]
    ans = ",".join(res)
    if "answer_sha256" in d:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == d["answer_sha256"]
    return ans

@register("Feedback Alphabet")
def solve_feedback_alphabet(rec):
    from collections import Counter
    d = json.loads(rec["files"]["observations.json"])
    probes = d["probes"]
    target = d["target"]
    target_sha = d.get("answer_sha256")
    P = 251

    best = None
    for a in range(P):
        for period in range(5, 11):
            k = [0] * period
            mismatches = 0
            for r in range(period):
                cnt = Counter()
                total = 0
                for m, c in probes:
                    for i in range(1, len(m)):
                        if i % period == r:
                            cnt[(c[i] - m[i] - a * c[i - 1]) % P] += 1
                            total += 1
                val, freq = cnt.most_common(1)[0]
                k[r] = val
                mismatches += total - freq
                if mismatches > 4:
                    break
            if mismatches <= 4:
                # find k[0] + a*IV from i=0
                c0 = Counter((c[0] - m[0]) % P for m, c in probes)
                iv_term = c0.most_common(1)[0][0]
                out = bytearray(len(target))
                out[0] = (target[0] - iv_term) % P
                for i in range(1, len(target)):
                    out[i] = (target[i] - k[i % period] - a * target[i - 1]) % P
                try:
                    txt = out.decode("ascii")
                except UnicodeDecodeError:
                    continue
                if target_sha:
                    if hashlib.sha256(txt.encode("ascii")).hexdigest() == target_sha:
                        return txt
                else:
                    best = (mismatches, txt)
    if best is not None:
        return best[1]
    raise RuntimeError("Feedback Alphabet: no match found")

@register("Frozen Recurrence")
def solve_frozen_recurrence(rec):
    import random
    d = json.loads(rec["files"]["recurrence.json"])
    p = d["modulus"]
    order = d["order"]
    traces = d["traces"]
    seed = d["terminal_seed"]
    fcount = d["forecast_count"]

    def solve_mod_linear(A, b, mod):
        n = len(b)
        M = [row[:] + [bv % mod] for row, bv in zip(A, b)]
        for col in range(n):
            piv = None
            for r in range(col, n):
                if M[r][col] % mod != 0:
                    piv = r
                    break
            if piv is None:
                return None
            M[col], M[piv] = M[piv], M[col]
            inv = pow(M[col][col], -1, mod)
            M[col] = [(v * inv) % mod for v in M[col]]
            for r in range(n):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    M[r] = [(M[r][c] - fac * M[col][c]) % mod for c in range(n + 1)]
        return [M[r][n] for r in range(n)]

    rng = random.Random(42)
    coeffs = None
    for _ in range(500):
        idxs = rng.sample(range(len(traces)), order)
        A = [[traces[i][order - 1 - j] % p for j in range(order)] for i in idxs]
        b = [traces[i][order] % p for i in idxs]
        cand = solve_mod_linear(A, b, p)
        if cand is None:
            continue
        # Verify: every trace has exactly 1 mismatch in its post-seed values
        ok = True
        for tr in traces:
            seq = list(tr[:order])
            mism = 0
            for t in range(order, len(tr)):
                nxt = sum(cand[j] * seq[t - 1 - j] for j in range(order)) % p
                seq.append(nxt)
                if nxt != tr[t]:
                    mism += 1
                    if mism > 1:
                        break
            if mism != 1:
                ok = False
                break
        if ok:
            coeffs = cand
            break
    assert coeffs is not None, "Frozen Recurrence: RANSAC failed"
    seq = list(seed)
    forecast = []
    for _ in range(fcount):
        nxt = sum(coeffs[j] * seq[-1 - j] for j in range(order)) % p
        seq.append(nxt)
        forecast.append(nxt)
    return f"{','.join(map(str, coeffs))}|{','.join(map(str, forecast))}"

@register("Mutual Preference")
def solve_mutual_preference(rec):
    import z3
    d = json.loads(rec["files"]["preferences.json"])
    lpref = d["left_preferences"]
    rpref = d["right_preferences"]
    costs = d["costs"]
    n = len(lpref)
    lrank = [[0] * n for _ in range(n)]
    rrank = [[0] * n for _ in range(n)]
    for l in range(n):
        for pos, r in enumerate(lpref[l]):
            lrank[l][r] = pos
    for r in range(n):
        for pos, l in enumerate(rpref[r]):
            rrank[r][l] = pos

    # Use boolean matrix x[l][r] for clean fast stability constraints in Z3
    x = [[z3.Bool(f"x_{l}_{r}") for r in range(n)] for l in range(n)]
    s = z3.Solver()
    for l in range(n):
        s.add(z3.PbEq([(x[l][r], 1) for r in range(n)], 1))
    for r in range(n):
        s.add(z3.PbEq([(x[l][r], 1) for l in range(n)], 1))
    # Stability: for each (l, r), either x[l][r] OR l matched to someone better than r OR r matched to someone better than l
    for l in range(n):
        for r in range(n):
            better_r_for_l = [x[l][r2] for r2 in range(n) if lrank[l][r2] < lrank[l][r]]
            better_l_for_r = [x[l2][r] for l2 in range(n) if rrank[r][l2] < rrank[r][l]]
            s.add(z3.Or([x[l][r]] + better_r_for_l + better_l_for_r))

    best = None
    while s.check() == z3.sat:
        m = s.model()
        vec = []
        cost = 0
        block = []
        for l in range(n):
            for r in range(n):
                if z3.is_true(m[x[l][r]]):
                    vec.append(r)
                    cost += costs[l][r]
                    block.append(z3.Not(x[l][r]))
        cand = (cost, tuple(vec))
        if best is None or cand < best:
            best = cand
        s.add(z3.Or(block))
    assert best is not None, "No stable matching found"
    return f"{best[0]}|{','.join(map(str, best[1]))}"

@register("Spectrum Card")
def solve_spectrum_card(rec):
    card = json.loads(rec["files"]["terminal-card.json"])
    def read_mono(b):
        with wave.open(io.BytesIO(b), "rb") as w:
            sr = w.getframerate()
            arr = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64)
        return sr, arr

    sr, tr = read_mono(rec["files"]["training.wav"])
    sr2, rec_wav = read_mono(rec["files"]["recording.wav"])
    assert sr == sr2

    ts = card["training_symbols"]
    n_syms = len(ts)
    assert len(tr) % n_syms == 0
    L_train = len(tr) // n_syms
    fac = L_train / card["nominal_training_samples"]
    cands = card["nominal_frequency_candidates"]
    scaled = np.array([f / fac for f in cands], dtype=np.float64)

    t = np.arange(L_train) / sr
    basis_tr = np.exp(-2j * np.pi * np.outer(scaled, t))
    sym_to_pair = {}
    pair_to_sym = {}
    for i, ch in enumerate(ts):
        seg = tr[i * L_train : (i + 1) * L_train]
        mag = np.abs(basis_tr @ seg)
        top2 = sorted(np.argsort(mag)[::-1][:2].tolist())
        pair = (cands[top2[0]], cands[top2[1]])
        sym_to_pair[ch] = pair
        pair_to_sym[tuple(top2)] = ch

    # Precompute pair-index mask for fast symbol lookup from frequency magnitudes
    alpha = card["alphabet"]
    sync = card["sync"]
    plen = card["payload_symbols"]
    total_syms = len(sync) + plen + 7
    smin, smax = card["start_interval"]
    pair_idx_list = [(cands.index(sym_to_pair[ch][0]), cands.index(sym_to_pair[ch][1])) for ch in alpha]
    p_low = np.array([p[0] for p in pair_idx_list])
    p_high = np.array([p[1] for p in pair_idx_list])

    # Build candidate (L_short, L_long) pairs from deltas
    dur_pairs = []
    for delta in card["actual_duration_delta_candidates"]:
        dur_pairs.append((L_train, L_train + delta))
        if L_train > delta:
            dur_pairs.append((L_train - delta, L_train))
        if delta % 2 == 0:
            dur_pairs.append((L_train - delta // 2, L_train + delta // 2))

    bases = {}
    def get_basis(L):
        if L not in bases:
            tt = np.arange(L) / sr
            bases[L] = np.exp(-2j * np.pi * np.outer(scaled, tt))
        return bases[L]

    def decode_sym(seg, L):
        mag = np.abs(get_basis(L) @ seg)
        # Score each symbol by sum of its two tone magnitudes
        scores = mag[p_low] + mag[p_high]
        return alpha[int(np.argmax(scores))]

    # Find rough start from energy onset first, then fall back to full interval
    nz = np.where(np.abs(rec_wav) > 50)[0]
    starts = []
    if len(nz):
        s0 = int(nz[0])
        starts.extend(range(max(smin, s0 - 15), min(smax + 1, s0 + 16)))
    starts.extend(range(smin, smax + 1, 5))
    starts.extend(range(smin, smax + 1))

    seen_starts = set()
    for st in starts:
        if st in seen_starts:
            continue
        seen_starts.add(st)
        for L0, L1 in dur_pairs:
            for durs in ((L0, L1), (L1, L0)):
                # Quick length check
                needed = sum(durs[k % 2] for k in range(total_syms))
                if st + needed > len(rec_wav):
                    continue
                pos = st
                ok = True
                for k, exp_ch in enumerate(sync):
                    L = durs[k % 2]
                    if decode_sym(rec_wav[pos:pos+L], L) != exp_ch:
                        ok = False
                        break
                    pos += L
                if not ok:
                    continue
                syms = []
                for k in range(len(sync), total_syms):
                    L = durs[k % 2]
                    syms.append(decode_sym(rec_wav[pos:pos+L], L))
                    pos += L
                msg = "".join(syms[:plen])
                crc_str = "".join(syms[plen:])
                val = 0
                for ch in crc_str:
                    val = val * 32 + alpha.index(ch)
                calc = zlib.crc32(msg.encode("ascii")) & 0xffffffff
                if val == calc:
                    codebook = ",".join(f"{sym_to_pair[ch][0]}/{sym_to_pair[ch][1]}" for ch in alpha)
                    return f"{msg}|{codebook}"
    raise RuntimeError("Spectrum Card: failed to decode")

@register("Scarred Inscription")
def solve_scarred_inscription(rec):
    from collections import Counter
    d = json.loads(rec["files"]["inscriptions.json"])
    alpha = d["alphabet"]
    L = d["original_length"]
    records = sorted(d["records"], key=lambda r: r["index"])

    def edit_dist(a, b):
        n, m = len(a), len(b)
        dp = list(range(m + 1))
        for i in range(1, n + 1):
            prev = dp[0]
            dp[0] = i
            ai = a[i - 1]
            for j in range(1, m + 1):
                tmp = dp[j]
                if ai == b[j - 1]:
                    dp[j] = prev
                else:
                    dp[j] = 1 + min(prev, dp[j], dp[j - 1])
                prev = tmp
        return dp[m]

    def check_orig(cand, copies, crc):
        if (zlib.crc32(cand.encode("ascii")) & 0xffffffff) != crc:
            return False
        return all(edit_dist(cand, c) <= 2 for c in copies)

    out = []
    for r in records:
        copies = r["copies"]
        crc = r["crc32"]
        # Initial consensus from prefix (left half) and suffix (right half)
        chars = []
        for i in range(L):
            if i < L // 2:
                cnt = Counter(c[i] for c in copies if i < len(c))
            elif i > L // 2:
                cnt = Counter(c[len(c) - (L - i)] for c in copies if len(c) >= L - i)
            else:
                cnt = Counter(c[i] for c in copies if i < len(c))
                cnt.update(c[len(c) - (L - i)] for c in copies if len(c) >= L - i)
            chars.append(cnt.most_common(1)[0][0])
        cand = "".join(chars)

        # Refine consensus using optimal 1-indel alignment of each copy to cand
        for _ in range(3):
            if check_orig(cand, copies, crc):
                break
            pos_votes = [Counter() for _ in range(L)]
            for c in copies:
                best_aligned = None
                best_mm = 999
                if len(c) == L + 1:
                    # one insertion in c -> delete one char from c
                    for skip in range(L + 1):
                        s = c[:skip] + c[skip+1:]
                        mm = sum(a != b for a, b in zip(s, cand))
                        if mm < best_mm:
                            best_mm = mm
                            best_aligned = s
                elif len(c) == L - 1:
                    # one deletion in c -> insert placeholder at one pos
                    for ins in range(L):
                        s = c[:ins] + "?" + c[ins:]
                        mm = sum(a != b for a, b in zip(s, cand) if a != "?")
                        if mm < best_mm:
                            best_mm = mm
                            best_aligned = s
                else:
                    best_aligned = c[:L].ljust(L, "?")
                for i, ch in enumerate(best_aligned):
                    if ch != "?":
                        pos_votes[i][ch] += 1
            cand = "".join(v.most_common(1)[0][0] for v in pos_votes)

        if not check_orig(cand, copies, crc):
            # Try 1-char substitutions
            found = None
            for i in range(L):
                for ch in alpha:
                    t = cand[:i] + ch + cand[i+1:]
                    if check_orig(t, copies, crc):
                        found = t
                        break
                if found:
                    break
            assert found is not None, f"Scarred Inscription failed on record {r['index']}"
            cand = found
        out.append(cand)
    return "".join(out)

@register("Sequence Alignment")
def solve_sequence_alignment(rec):
    d = json.loads(rec["files"]["alignment.json"])
    s1 = d["first"]
    s2 = d["second"]
    sub = d["substitution"]
    dele = d["deletion"]
    ins = d["insertion"]
    n, m = len(s1), len(s2)
    INF = 10**18
    dp = [[INF] * (m + 1) for _ in range(n + 1)]
    dp[n][m] = 0
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i == n and j == m:
                continue
            best = INF
            if i < n:
                c = dele[s1[i]] + dp[i + 1][j]
                if c < best:
                    best = c
            if j < m:
                c = ins[s2[j]] + dp[i][j + 1]
                if c < best:
                    best = c
            if i < n and j < m:
                c = sub[s1[i]][s2[j]] + dp[i + 1][j + 1]
                if c < best:
                    best = c
            dp[i][j] = best

    # Reconstruct lexicographically smallest op string: D < I < M
    ops = []
    i, j = 0, 0
    while i < n or j < m:
        cur = dp[i][j]
        if i < n and dele[s1[i]] + dp[i + 1][j] == cur:
            ops.append("D")
            i += 1
        elif j < m and ins[s2[j]] + dp[i][j + 1] == cur:
            ops.append("I")
            j += 1
        else:
            assert i < n and j < m and sub[s1[i]][s2[j]] + dp[i + 1][j + 1] == cur
            ops.append("M")
            i += 1
            j += 1
    return f"{dp[0][0]}|{''.join(ops)}"

@register("Fractional Press")
def solve_fractional_press(rec):
    d = json.loads(rec["files"]["press.json"])
    alpha = d["alphabet"]
    weights = d["weights"]
    length = d["length"]
    num = int(d["tag_hex"], 16)
    den = 1 << d["denominator_power"]
    crc = d["crc32"]

    W = sum(weights)
    cum = [0]
    for w in weights:
        cum.append(cum[-1] + w)

    out = []
    for _ in range(length):
        # Find i with cum[i] * den <= num * W < cum[i+1] * den
        v = num * W
        lo, hi = 0, len(weights) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if cum[mid] * den <= v:
                lo = mid
            else:
                hi = mid - 1
        i = lo
        assert cum[i] * den <= v < cum[i + 1] * den
        out.append(alpha[i])
        num = v - cum[i] * den
        den = den * weights[i]
    msg = "".join(out)
    assert (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == crc
    return msg

@register("Resonance Kernel")
def solve_resonance_kernel(rec):
    import random
    cal = json.loads(rec["files"]["impulse-calibration.json"])
    ring = json.loads(rec["files"]["shuffled-ring.json"])
    K = cal["kernel_length"]
    cmin, cmax = cal["coefficient_range"]
    bmin, bmax = cal["bias_range"]
    faults = cal["faults"]
    trials = cal["trials"]

    # Each trial is [x_newest_first (len K), y]
    # c[0] = 1, unknowns are [c[1], ..., c[K-1], bias] (K unknowns)
    rng = random.Random(123)
    params = None
    for _ in range(1000):
        sample = rng.sample(trials, K)
        A = np.array([tr[0][1:] + [1] for tr in sample], dtype=np.float64)
        rhs = np.array([tr[1] - tr[0][0] for tr in sample], dtype=np.float64)
        if abs(np.linalg.det(A)) < 1e-6:
            continue
        sol = np.linalg.solve(A, rhs)
        cand = [int(round(v)) for v in sol]
        if any(abs(v - c) > 1e-4 for v, c in zip(sol, cand)):
            continue
        cs = [1] + cand[:-1]
        bias = cand[-1]
        if not (bmin <= bias <= bmax and all(cmin <= c <= cmax for c in cs)):
            continue
        bad = 0
        for xs, y in trials:
            pred = sum(c * x for c, x in zip(cs, xs)) + bias
            if pred != y:
                bad += 1
        if bad == faults:
            params = (cs, bias)
            break
    assert params is not None, "Resonance Kernel: RANSAC failed"
    cs, bias = params

    hist = ring["history_oldest_first"]
    samples = ring["samples"]
    target_crc = ring["message_crc32"]
    n = len(samples)

    for rot in range(n):
        buf = list(hist)
        ok = True
        msg = bytearray()
        for idx in range(n):
            y = samples[(rot + idx) % n]
            x = y - bias - sum(cs[j] * buf[-j] for j in range(1, K))
            if not (0 <= x <= 127):
                ok = False
                break
            buf.append(x)
            msg.append(x)
        if ok and (zlib.crc32(msg) & 0xffffffff) == target_crc:
            return f"{msg.decode('ascii')}|{','.join(map(str, cs + [bias]))}"
    raise RuntimeError("Resonance Kernel: no valid rotation found")

@register("Packed Oracle")
def solve_packed_oracle(rec):
    from collections import Counter
    af = json.loads(rec["files"]["assembler-fixtures.json"])
    ct = json.loads(rec["files"]["compound-traces.json"])
    term = json.loads(rec["files"]["terminal.json"])
    prog = rec["files"]["program.bin"]

    fixtures = af["fixtures"]
    n_faults = af["faults"]
    # 1. Recover field_order (source-field indices in serialized order) and masks
    field_order = None
    masks = None
    for perm in itertools.permutations([0, 1, 2]):
        c_masks = [Counter() for _ in range(3)]
        for fx in fixtures:
            log = fx["logical"]
            pk = bytes.fromhex(fx["packed"])
            for j in range(3):
                c_masks[j][pk[j] ^ log[perm[j]]] += 1
        cand_masks = [c.most_common(1)[0][0] for c in c_masks]
        bad = 0
        for fx in fixtures:
            log = fx["logical"]
            pk = bytes.fromhex(fx["packed"])
            if any((log[perm[j]] ^ cand_masks[j]) != pk[j] for j in range(3)):
                bad += 1
        if bad == n_faults:
            field_order = list(perm)
            masks = cand_masks
            break
    assert field_order is not None, "Packed Oracle: could not infer field order/masks"

    def unpack_stream(raw_bytes):
        ins = []
        for i in range(0, len(raw_bytes), 3):
            b0, b1, b2 = raw_bytes[i], raw_bytes[i+1], raw_bytes[i+2]
            vals = [b0 ^ masks[0], b1 ^ masks[1], b2 ^ masks[2]]
            log = [0, 0, 0]
            for j in range(3):
                log[field_order[j]] = vals[j]
            ins.append(tuple(log))
        return ins

    n_regs = ct["registers"]
    traces = []
    opcodes_seen = set()
    for tr in ct["traces"]:
        bef = list(bytes.fromhex(tr["before"]))
        aft_exp = list(bytes.fromhex(tr["exported_after"]))
        ins = unpack_stream(bytes.fromhex(tr["packed_stream"]))
        for op, a, b in ins:
            opcodes_seen.add(op)
        traces.append((bef, ins, aft_exp))

    # 2. Recover export_order (canonical register index for each export position)
    export_order = []
    for e in range(n_regs):
        scores = [sum(1 for bef, _, aft in traces if aft[e] == bef[r]) for r in range(n_regs)]
        best_r = int(np.argmax(scores))
        export_order.append(best_r)
    assert sorted(export_order) == list(range(n_regs)), f"Bad export_order: {export_order}"

    # Un-export trace after states
    canonical_traces = []
    for bef, ins, aft_exp in traces:
        aft = [0] * n_regs
        for e, r in enumerate(export_order):
            aft[r] = aft_exp[e]
        canonical_traces.append((bef, ins, aft))

    # Also collect any opcode from program.bin
    prog_ins = unpack_stream(prog)
    for op, a, b in prog_ins:
        opcodes_seen.add(op)
    opcodes_sorted = sorted(opcodes_seen)
    assert len(opcodes_sorted) == 7, f"Expected 7 opcodes, got {opcodes_sorted}"

    OPNAMES = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]

    def exec_fwd(regs, ins, opmap):
        r = regs[:]
        for op, a, b in ins:
            name = opmap[op]
            if name == "XOR":
                r[a] ^= b
            elif name == "ADD":
                r[a] = (r[a] + b) & 0xff
            elif name == "ROL":
                s = b & 7
                v = r[a]
                r[a] = ((v << s) | (v >> (8 - s))) & 0xff if s else v
            elif name == "SWAP":
                if b >= n_regs: return None
                r[a], r[b] = r[b], r[a]
            elif name == "MIX":
                if b >= n_regs: return None
                r[a] = (r[a] + r[b]) & 0xff
            elif name == "MUL":
                r[a] = (r[a] * (b | 1)) & 0xff
            elif name == "XORMIX":
                if b >= n_regs: return None
                r[a] ^= r[b]
        return r

    # Filter which opcodes can be SWAP/MIX/XORMIX (must always have b < n_regs)
    reg_b_ok = {op: all(b < n_regs for _, ins, _ in canonical_traces for o, a, b in ins if o == op) and all(b < n_regs for o, a, b in prog_ins if o == op) for op in opcodes_sorted}

    found_opmap = None
    for perm in itertools.permutations(OPNAMES):
        opmap = dict(zip(opcodes_sorted, perm))
        if any(not reg_b_ok[op] for op, nm in opmap.items() if nm in ("SWAP", "MIX", "XORMIX")):
            continue
        ok = True
        for bef, ins, aft in canonical_traces:
            if exec_fwd(bef, ins, opmap) != aft:
                ok = False
                break
        if ok:
            found_opmap = opmap
            break
    assert found_opmap is not None, "Packed Oracle: no valid opcode mapping found"

    # 4. Reverse program.bin from exported terminal state
    exp_term = list(bytes.fromhex(term["exported"]))
    r = [0] * n_regs
    for e, reg_idx in enumerate(export_order):
        r[reg_idx] = exp_term[e]

    for op, a, b in reversed(prog_ins):
        name = found_opmap[op]
        if name == "XOR":
            r[a] ^= b
        elif name == "ADD":
            r[a] = (r[a] - b) & 0xff
        elif name == "ROL":
            s = b & 7
            v = r[a]
            r[a] = ((v >> s) | (v << (8 - s))) & 0xff if s else v
        elif name == "SWAP":
            r[a], r[b] = r[b], r[a]
        elif name == "MIX":
            assert a != b
            r[a] = (r[a] - r[b]) & 0xff
        elif name == "MUL":
            inv = pow(b | 1, -1, 256)
            r[a] = (r[a] * inv) & 0xff
        elif name == "XORMIX":
            assert a != b
            r[a] ^= r[b]

    # Double check forward execution of prog_ins
    check = exec_fwd(r, prog_ins, found_opmap)
    assert [check[reg_idx] for reg_idx in export_order] == exp_term

    init_hex = bytes(r).hex()
    fo_str = ",".join(map(str, field_order))
    mk_str = ",".join(map(str, masks))
    eo_str = ",".join(map(str, export_order))
    op_str = ",".join(f"{op}:{found_opmap[op]}" for op in opcodes_sorted)
    return f"{init_hex}|{fo_str}|{mk_str}|{eo_str}|{op_str}"

@register("Field of Mirrors")
def solve_field_of_mirrors(rec):
    import random, sympy
    bench = json.loads(rec["files"]["bench.json"])
    mir = json.loads(rec["files"]["mirrors.json"])
    p_lo, p_hi = bench["prime_interval"]
    reg_tests = bench["register_tests"]
    reg_faults = bench["register_faults"]
    tag_cal = bench["tag_calibration"]
    tag_faults = bench["tag_faults"]
    deg = mir["degree"]
    rows = mir["rows"]
    n_corrupt = mir["corrupted_pairs"]

    # 1. Find prime p
    prime = None
    for p in sympy.primerange(p_lo, p_hi + 1):
        bad = sum(1 for a, b, c, res in reg_tests if (a * b + c - res) % p != 0)
        if bad == reg_faults:
            prime = int(p)
            break
    assert prime is not None, "Field of Mirrors: prime not found"
    p = prime

    # 2. Find affine relabeling tag = (gain * x + bias) mod p
    gain = bias = None
    for i in range(len(tag_cal)):
        x1, t1 = tag_cal[i]
        for j in range(i + 1, len(tag_cal)):
            x2, t2 = tag_cal[j]
            dx = (x2 - x1) % p
            if dx == 0:
                continue
            g = ((t2 - t1) * pow(dx, -1, p)) % p
            if g == 0:
                continue
            b = (t1 - g * x1) % p
            bad = sum(1 for x, t in tag_cal if (g * x + b - t) % p != 0)
            if bad == tag_faults:
                gain, bias = g, b
                break
        if gain is not None:
            break
    assert gain is not None, "Field of Mirrors: affine tag map not found"
    inv_gain = pow(gain, -1, p)

    # Convert tags to actual x values, compute symmetric sum s = y1+y2 and prod r = y1*y2
    pts = []
    for row in rows:
        x = ((row["tag"] - bias) * inv_gain) % p
        y1, y2 = row["pair"]
        pts.append((x, (y1 + y2) % p, (y1 * y2) % p))

    def solve_mod_linear(A, b, mod):
        n = len(b)
        M = [row[:] + [bv % mod] for row, bv in zip(A, b)]
        for col in range(n):
            piv = None
            for r in range(col, n):
                if M[r][col] % mod != 0:
                    piv = r
                    break
            if piv is None:
                return None
            M[col], M[piv] = M[piv], M[col]
            inv = pow(M[col][col], -1, mod)
            M[col] = [(v * inv) % mod for v in M[col]]
            for r in range(n):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    M[r] = [(M[r][c] - fac * M[col][c]) % mod for c in range(n + 1)]
        return [M[r][n] for r in range(n)]

    def eval_poly(coeffs, x, mod):
        acc = 0
        for c in reversed(coeffs):
            acc = (acc * x + c) % mod
        return acc

    # 3. RANSAC for S(x) = P(x) + Q(x) of degree <= deg
    rng = random.Random(7)
    S = None
    good_pts = None
    bad_xs = None
    for _ in range(1000):
        samp = rng.sample(pts, deg + 1)
        A = [[pow(x, k, p) for k in range(deg + 1)] for x, _, _ in samp]
        b = [s for _, s, _ in samp]
        cand = solve_mod_linear(A, b, p)
        if cand is None:
            continue
        gpts = []
        bxs = []
        for x, s, r in pts:
            if eval_poly(cand, x, p) == s:
                gpts.append((x, s, r))
            else:
                bxs.append(x)
        if len(bxs) == n_corrupt:
            S = cand
            good_pts = gpts
            bad_xs = sorted(bxs)
            break
    assert S is not None, "Field of Mirrors: RANSAC for S(x) failed"

    # 4. Interpolate R(x) = P(x) * Q(x) of degree 2*deg using 2*deg+1 good points
    samp_r = good_pts[: 2 * deg + 1]
    A_r = [[pow(x, k, p) for k in range(2 * deg + 1)] for x, _, _ in samp_r]
    b_r = [r for _, _, r in samp_r]
    R = solve_mod_linear(A_r, b_r, p)
    assert R is not None
    # Verify R on all good points and verify bad points disagree
    for x, s, r in good_pts:
        assert eval_poly(R, x, p) == r

    # 5. Compute H(x) = S(x)^2 - 4*R(x) = (P(x) - Q(x))^2 of degree 2*deg
    H = [0] * (2 * deg + 1)
    for i in range(deg + 1):
        for j in range(deg + 1):
            H[i + j] = (H[i + j] + S[i] * S[j]) % p
    for k in range(2 * deg + 1):
        H[k] = (H[k] - 4 * R[k]) % p

    # Polynomial square root D(x) of degree deg: D^2 = H (mod p)
    assert H[2 * deg] != 0, "Leading coeff of (P-Q)^2 is zero!"
    d_lead = sympy.sqrt_mod(H[2 * deg], p)
    assert d_lead is not None
    D = [0] * (deg + 1)
    D[deg] = int(d_lead)
    inv_2d = pow((2 * D[deg]) % p, -1, p)
    for k in range(deg - 1, -1, -1):
        # coeff of x^(deg + k) in D^2 is 2*D[deg]*D[k] + sum_{i=k+1..deg-1} D[i]*D[deg+k-i]
        rem = H[deg + k]
        for i in range(k + 1, deg):
            j = deg + k - i
            if 0 <= j < deg:
                rem = (rem - D[i] * D[j]) % p
        D[k] = (rem * inv_2d) % p

    # Verify D^2 == H
    for m in range(2 * deg + 1):
        c = sum(D[i] * D[m - i] for i in range(deg + 1) if 0 <= m - i <= deg) % p
        assert c == H[m], f"Poly sqrt mismatch at degree {m}"

    inv2 = pow(2, -1, p)
    P = [((S[k] + D[k]) * inv2) % p for k in range(deg + 1)]
    Q = [((S[k] - D[k]) * inv2) % p for k in range(deg + 1)]
    if Q < P:
        P, Q = Q, P
    return f"{p},{gain},{bias}|{','.join(map(str, P))}|{','.join(map(str, Q))}|{','.join(map(str, bad_xs))}"

@register("State Bus")
def solve_state_bus(rec):
    d = json.loads(rec["files"]["observations.json"])
    trans = {}
    for st, inp, out, nxt in d["probes"]:
        trans[(st, out)] = (inp, nxt)
    st = 0
    inps = []
    for out in d["target"]:
        inp, st = trans[(st, out)]
        inps.append(str(inp))
    ans = "".join(inps)
    if "answer_sha256" in d:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == d["answer_sha256"]
    return ans

@register("Rational Refraction")
def solve_rational_refraction(rec):
    import random
    d = json.loads(rec["files"]["fractional.json"])
    p = d["prime"]
    dn = d["numerator_degree"]
    dd = d["denominator_degree"]
    faults = d["faults"]
    rows = d["rows"]
    n_unk = (dn + 1) + dd

    def solve_mod_linear(A, b, mod):
        n = len(b)
        M = [row[:] + [bv % mod] for row, bv in zip(A, b)]
        for col in range(n):
            piv = None
            for r in range(col, n):
                if M[r][col] % mod != 0:
                    piv = r
                    break
            if piv is None:
                return None
            M[col], M[piv] = M[piv], M[col]
            inv = pow(M[col][col], -1, mod)
            M[col] = [(v * inv) % mod for v in M[col]]
            for r in range(n):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    M[r] = [(M[r][c] - fac * M[col][c]) % mod for c in range(n + 1)]
        return [M[r][n] for r in range(n)]

    def eval_poly(cs, x):
        acc = 0
        for c in reversed(cs):
            acc = (acc * x + c) % p
        return acc

    rng = random.Random(99)
    for _ in range(2000):
        samp = rng.sample(rows, n_unk)
        A = []
        b = []
        for x, y in samp:
            row = [pow(x, k, p) for k in range(dn + 1)] + [(-y * pow(x, k, p)) % p for k in range(dd)]
            A.append(row)
            b.append((y * pow(x, dd, p)) % p)
        sol = solve_mod_linear(A, b, p)
        if sol is None:
            continue
        num = sol[: dn + 1]
        den = sol[dn + 1 :] + [1]
        if num[-1] == 0:
            continue
        bad_xs = []
        ok = True
        for x, y in rows:
            qv = eval_poly(den, x)
            if qv == 0:
                ok = False
                break
            pv = eval_poly(num, x)
            if (pv - y * qv) % p != 0:
                bad_xs.append(x)
        if ok and len(bad_xs) == faults:
            bad_xs.sort()
            return f"{','.join(map(str, num))}|{','.join(map(str, den))}|{','.join(map(str, bad_xs))}"
    raise RuntimeError("Rational Refraction: RANSAC failed")

@register("Postfix Scriptorium")
def solve_postfix_scriptorium(rec):
    d = json.loads(rec["files"]["experiments.json"])
    ops = sorted(d["operators"])
    faults = d["faults"]
    cal = d["calibration"]
    prog = d["program"]
    target_crc = d["crc32"]

    OPNAMES = ["ADD", "SUB", "MUL", "XOR", "ROL", "MIX"]

    def eval_expr(expr, opmap):
        st = []
        for tok in expr:
            if isinstance(tok, int):
                st.append(tok & 0xff)
            else:
                b = st.pop()
                a = st.pop()
                nm = opmap[tok]
                if nm == "ADD":
                    st.append((a + b) & 0xff)
                elif nm == "SUB":
                    st.append((a - b) & 0xff)
                elif nm == "MUL":
                    st.append((a * b) & 0xff)
                elif nm == "XOR":
                    st.append(a ^ b)
                elif nm == "ROL":
                    s = b & 7
                    st.append(((a << s) | (a >> (8 - s))) & 0xff if s else a)
                elif nm == "MIX":
                    st.append((3 * a + 5 * b) & 0xff)
        return st[0]

    for perm in itertools.permutations(OPNAMES):
        opmap = dict(zip(ops, perm))
        bad = 0
        for item in cal:
            if eval_expr(item["expression"], opmap) != item["result"]:
                bad += 1
                if bad > faults:
                    break
        if bad == faults:
            msg_bytes = bytes(eval_expr(e, opmap) for e in prog)
            if (zlib.crc32(msg_bytes) & 0xffffffff) == target_crc:
                pairs = ",".join(f"{tag}:{opmap[tag]}" for tag in ops)
                return f"{msg_bytes.decode('ascii')}|{pairs}"
    raise RuntimeError("Postfix Scriptorium: no valid operator mapping found")

@register("Coupled Placement")
def solve_coupled_placement(rec):
    d = json.loads(rec["files"]["placement.json"])
    dist = d["distance"]
    place = d["placement"]
    inter = d["interaction"]
    n = len(place)

    allowed = [[s for s in range(n) if place[i][s] is not None] for i in range(n)]
    # Order instruments by fewest allowed sites, then highest interaction degree
    order = sorted(range(n), key=lambda i: (len(allowed[i]), -sum(inter[i])))

    # Precompute min pairwise distance between distinct allowed sites for each pair (i, j)
    min_pair = [[0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            w = inter[i][j]
            if w > 0:
                md = min(dist[s1][s2] for s1 in allowed[i] for s2 in allowed[j] if s1 != s2)
                min_pair[i][j] = min_pair[j][i] = w * md

    # Suffix sum of min_pair among unassigned pairs
    rem_pair_lb = [0] * (n + 1)
    for depth in range(n):
        rem = order[depth:]
        s = 0
        for a_idx in range(len(rem)):
            ia = rem[a_idx]
            for b_idx in range(a_idx + 1, len(rem)):
                s += min_pair[ia][rem[b_idx]]
        rem_pair_lb[depth] = s

    # Quick heuristic initial upper bound via randomized greedy + 2-opt
    best_cost = 10**18
    best_assign = None

    # Use backtracking with incremental cost + Gilmore-Lawler lower bound
    assigned = [-1] * n
    used = [False] * n

    # Pre-sort allowed sites for each instrument by placement cost
    allowed_sorted = [sorted(allowed[i], key=lambda s: place[i][s]) for i in range(n)]

    # Precompute for each instrument i the list of earlier instruments in order with nonzero interaction
    prev_inter = []
    for depth in range(n):
        i = order[depth]
        prev_inter.append([(order[k], inter[i][order[k]]) for k in range(depth) if inter[i][order[k]] > 0])

    def dfs(depth, cur_cost):
        nonlocal best_cost, best_assign
        if depth == n:
            if cur_cost < best_cost:
                best_cost = cur_cost
                best_assign = assigned[:]
            return
        # Lower bound: for each remaining instrument r, min over free allowed sites s of
        # place[r][s] + sum_{placed p} inter[r][p]*dist[s][assigned[p]]
        lb = cur_cost + rem_pair_lb[depth]
        if lb >= best_cost:
            return
        for k in range(depth, n):
            r = order[k]
            m = 10**18
            for s in allowed_sorted[r]:
                if not used[s]:
                    c = place[r][s]
                    for pk in range(depth):
                        p = order[pk]
                        w = inter[r][p]
                        if w:
                            c += w * dist[s][assigned[p]]
                    if c < m:
                        m = c
            if m == 10**18:
                return
            lb += m
            if lb >= best_cost:
                return

        i = order[depth]
        # Order candidate sites by immediate incremental cost
        cands = []
        pi = prev_inter[depth]
        for s in allowed_sorted[i]:
            if not used[s]:
                inc = place[i][s]
                for p, w in pi:
                    inc += w * dist[s][assigned[p]]
                if cur_cost + inc < best_cost:
                    cands.append((inc, s))
        cands.sort()
        for inc, s in cands:
            if cur_cost + inc >= best_cost:
                break
            assigned[i] = s
            used[s] = True
            dfs(depth + 1, cur_cost + inc)
            used[s] = False
            assigned[i] = -1

    dfs(0, 0)
    assert best_assign is not None
    return f"{','.join(map(str, best_assign))}|{best_cost}"

@register("Stripe Morgue")
def solve_stripe_morgue(rec):
    card = json.loads(rec["files"]["rack-card.json"])
    p = card["field"]
    deg = card["degree"]
    tag_len = card["classification_tag_bytes"]
    ncols = card["value_columns"]
    n_corrupt = card["corrupt_per_group"]
    k = deg + 1

    groups = defaultdict(list)
    for fn, raw in sorted(rec["files"].items()):
        if not fn.startswith("shards/"):
            continue
        shard_id = fn.split("/")[-1]
        if shard_id.endswith(".bin"):
            shard_id = shard_id[:-4]
        tag = raw[:tag_len]
        x = raw[tag_len]
        vals = list(struct.unpack(f">{ncols}H", raw[tag_len + 1 : tag_len + 1 + 2 * ncols]))
        groups[tag].append((shard_id, x, vals))

    def solve_mod_matrix(xs, Y, mod):
        # Solve V(xs) * C = Y (mod mod) where xs has len k, Y is k x ncols
        n = len(xs)
        M = [[pow(xs[r], c, mod) for c in range(n)] + list(Y[r]) for r in range(n)]
        m_cols = n + len(Y[0])
        for col in range(n):
            piv = next(r for r in range(col, n) if M[r][col] % mod != 0)
            M[col], M[piv] = M[piv], M[col]
            inv = pow(M[col][col], -1, mod)
            M[col] = [(v * inv) % mod for v in M[col]]
            for r in range(n):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    M[r] = [(M[r][c] - fac * M[col][c]) % mod for c in range(m_cols)]
        return [M[r][n:] for r in range(n)]

    bad_shards = []
    chunks = {}
    for tag, shards in groups.items():
        m = len(shards)
        # Try excluding n_corrupt shards
        found = None
        for bad_idx in itertools.combinations(range(m), n_corrupt):
            bad_set = set(bad_idx)
            good = [shards[i] for i in range(m) if i not in bad_set]
            # Interpolate using first k good shards on col 0 first
            xs = [s[1] for s in good[:k]]
            Y0 = [[s[2][0]] for s in good[:k]]
            C0 = [row[0] for row in solve_mod_matrix(xs, Y0, p)]
            # Verify remaining good shards on col 0
            ok = True
            for _, x, vals in good[k:]:
                ev = 0
                for c in reversed(C0):
                    ev = (ev * x + c) % p
                if ev != vals[0]:
                    ok = False
                    break
            if not ok:
                continue
            # Interpolate all ncols
            Y = [s[2] for s in good[:k]]
            C = solve_mod_matrix(xs, Y, p)
            # Verify all remaining good shards on all columns and all bad shards differ in every col
            for _, x, vals in good[k:]:
                for col in range(ncols):
                    ev = 0
                    for r in range(k - 1, -1, -1):
                        ev = (ev * x + C[r][col]) % p
                    if ev != vals[col]:
                        ok = False
                        break
                if not ok:
                    break
            if not ok:
                continue
            # Flatten rows (k rows of ncols bytes)
            flat = [C[r][col] for r in range(k) for col in range(ncols)]
            if any(v >= 256 for v in flat):
                continue
            frame = bytes(flat)
            cidx, clen = frame[0], frame[1]
            if 2 + clen + 4 > len(frame):
                continue
            body = frame[: 2 + clen]
            stored_crc = struct.unpack(">I", frame[2 + clen : 6 + clen])[0]
            if (zlib.crc32(body) & 0xffffffff) != stored_crc:
                continue
            if any(b != 0 for b in frame[6 + clen :]):
                continue
            found = (cidx, frame[2 : 2 + clen].decode("ascii"), [shards[i][0] for i in bad_idx])
            break
        assert found is not None, f"Stripe Morgue: failed on group {tag}"
        chunks[found[0]] = found[1]
        bad_shards.extend(found[2])

    text = "".join(chunks[i] for i in sorted(chunks))
    bad_shards.sort()
    return f"{text}|{','.join(bad_shards)}"

@register("Blackout Timetable")
def solve_blackout_timetable(rec):
    import heapq
    ge = json.loads(rec["files"]["gate-experiments.json"])
    nw = json.loads(rec["files"]["network.json"])
    p_lo, p_hi = ge["period_range"]

    schedules = {}
    for g in ge["gates"]:
        gtag = g["gate"]
        obs = g["observations"]
        nfaults = g["faults"]
        matches = []
        for p in range(p_lo, p_hi + 1):
            for a in range(p):
                for s in range(1, p):
                    bad = 0
                    for t, v in obs:
                        pred = 1 if ((t - a) % p) < s else 0
                        if pred != v:
                            bad += 1
                            if bad > nfaults:
                                break
                    if bad == nfaults:
                        matches.append((p, a, s))
        assert len(matches) == 1, f"Gate {gtag}: expected 1 match, got {matches}"
        schedules[gtag] = matches[0]

    def earliest_dep(t, gtag):
        p, a, s = schedules[gtag]
        rem = (t - a) % p
        if rem < s:
            return t
        return t + (p - rem)

    nodes = nw["nodes"]
    start_node = nodes[0]
    end_node = nodes[-1]
    cp0, cp1 = nw["checkpoints"]
    max_energy = nw["energy"]
    max_risk = nw["risk"]
    deadline = nw["deadline"]
    perm_color = nw["permit_color"]
    perm_disc = nw["permit_discount"]
    change_fee = nw["change_fee"]

    adj = defaultdict(list)
    for e in nw["edges"]:
        eid, u, v, toll, dur, eng, rsk, col, gate = e
        adj[u].append((eid, v, toll, dur, eng, rsk, col, gate))

    # Initial state
    init_cp = (1 if start_node == cp0 else 0) | (2 if start_node == cp1 else 0)
    init_v = 1 if start_node == cp0 else 0
    # PQ item: (cost, time, path_tuple, voucher_id, energy, risk, node, cp_mask, v_state, col_mask, last_col)
    pq = [(0, 0, (start_node,), "", 0, 0, start_node, init_cp, init_v, 0, -1)]
    # Dominance map: key -> list of (time, energy, risk) already popped
    settled = defaultdict(list)

    while pq:
        cost, t, path, vid, eng, rsk, u, cp_m, v_st, col_m, last_c = heapq.heappop(pq)
        key = (u, cp_m, v_st, col_m, last_c)
        dom = False
        for pt, pe, pr in settled[key]:
            if pt <= t and pe <= eng and pr <= rsk:
                dom = True
                break
        if dom:
            continue
        settled[key].append((t, eng, rsk))

        if u == end_node and cp_m == 3 and v_st == 2 and col_m == 0b1111:
            sched_str = ";".join(
                f"{tag}:{schedules[tag][0]},{schedules[tag][1]},{schedules[tag][2]}"
                for tag in sorted(schedules)
            )
            return f"{sched_str}|{'>'.join(path)}|{vid}|{cost}|{t}"

        for eid, v, toll, dur, de, dr, col, gate in adj[u]:
            ne = eng + de
            nr = rsk + dr
            if ne > max_energy or nr > max_risk:
                continue
            nt = earliest_dep(t, gate) + dur
            if nt > deadline:
                continue
            cf = change_fee if (last_c != -1 and col != last_c) else 0
            ncp = cp_m | (1 if v == cp0 else 0) | (2 if v == cp1 else 0)
            ncol = col_m | (1 << col)
            npath = path + (v,)

            # Option 1: don't use voucher on this edge
            nv = v_st
            if nv == 0 and v == cp0:
                nv = 1
            heapq.heappush(pq, (cost + toll + cf, nt, npath, vid, ne, nr, v, ncp, nv, ncol, col))

            # Option 2: use voucher on this edge (only if currently holding unused voucher v_st == 1 and col == perm_color)
            if v_st == 1 and col == perm_color:
                dtoll = max(0, toll - perm_disc)
                heapq.heappush(pq, (cost + dtoll + cf, nt, npath, eid, ne, nr, v, ncp, 2, ncol, col))

    raise RuntimeError("Blackout Timetable: no valid route found")

@register("State Echo")
def solve_state_echo(rec):
    from collections import Counter
    ct = json.loads(rec["files"]["compound-traces.json"])
    rd = json.loads(rec["files"]["recording.json"])
    states = sorted(ct["states"])
    alpha = list(ct["input_symbols"])
    traces = ct["traces"]

    # 1. All first emissions are trusted
    out_tbl = {}
    for tr in traces:
        key = (tr["start"], tr["inputs"][0])
        val = tr["outputs"][0]
        if key in out_tbl:
            assert out_tbl[key] == val
        out_tbl[key] = val

    # Signature of each state: tuple of outputs for alpha
    sig_to_state = {}
    for st in states:
        sig = tuple(out_tbl[(st, ch)] for ch in alpha)
        assert sig not in sig_to_state
        sig_to_state[sig] = st

    # 2. Second emissions vote on next_state's output for inputs[1]
    votes = defaultdict(Counter)
    for tr in traces:
        if len(tr["inputs"]) >= 2:
            votes[(tr["start"], tr["inputs"][0], tr["inputs"][1])][tr["outputs"][1]] += 1

    nxt_tbl = {}
    for st in states:
        for ch in alpha:
            sig = tuple(votes[(st, ch, ch2)].most_common(1)[0][0] for ch2 in alpha)
            assert sig in sig_to_state, f"Unknown signature {sig} for {(st, ch)}"
            nxt_tbl[(st, ch)] = sig_to_state[sig]

    # Cross-check against trace end states
    for tr in traces:
        cur = tr["start"]
        for ch in tr["inputs"]:
            cur = nxt_tbl[(cur, ch)]
        assert cur == tr["end"], f"End state mismatch on trace {tr}"

    # 3. Decode recording.json
    inv_out = {(st, out_tbl[(st, ch)]): ch for st in states for ch in alpha}
    cur = rd["initial"]
    decoded = []
    for b in rd["encoded"]:
        ch = inv_out[(cur, b)]
        decoded.append(ch)
        cur = nxt_tbl[(cur, ch)]
    assert cur == rd["terminal"]
    msg = "".join(decoded)
    assert (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == rd["crc32"]

    # Serialize transition table: state ascending, input alphabet order
    lines = []
    for st in states:
        for ch in alpha:
            lines.append(f"{st},{ch},{out_tbl[(st, ch)]},{nxt_tbl[(st, ch)]}")
    tbl_sha = hashlib.sha256("\n".join(lines).encode("ascii")).hexdigest()
    return f"{msg}|{tbl_sha}"

@register("Violet Transit: Curfew Network")
def solve_violet_transit(rec):
    import heapq
    nw = json.loads(rec["files"]["network.json"])
    nodes = nw["nodes"]
    start_node = nodes[0]
    end_node = nodes[-1]
    cp0, cp1 = nw["checkpoints"]
    max_energy = nw["energy"]
    max_risk = nw["risk"]
    deadline = nw["deadline"]
    perm_color = nw["permit_color"]
    perm_disc = nw["permit_discount"]
    change_fee = nw["change_fee"]

    all_colors = sorted(set(e[7] for e in nw["edges"]))
    full_col_mask = 0
    for c in all_colors:
        full_col_mask |= (1 << c)

    adj = defaultdict(list)
    for e in nw["edges"]:
        eid, u, v, toll, dur, eng, rsk, col, per, ph, span = e
        adj[u].append((eid, v, toll, dur, eng, rsk, col, per, ph, span))

    def earliest_dep(t, per, ph, span):
        rem = (t - ph) % per
        return t if rem < span else t + (per - rem)

    # cp_state: 0 = not visited cp0, 1 = visited cp0 (not cp1 after cp0), 2 = visited cp0 then cp1
    init_cp = 1 if start_node == cp0 else 0
    init_v = 1 if start_node == cp0 else 0
    pq = [(0, 0, (start_node,), "", 0, 0, start_node, init_cp, init_v, 0, -1)]
    settled = defaultdict(list)

    while pq:
        cost, t, path, vid, eng, rsk, u, cp_st, v_st, col_m, last_c = heapq.heappop(pq)
        key = (u, cp_st, v_st, col_m, last_c)
        dom = False
        for pt, pe, pr in settled[key]:
            if pt <= t and pe <= eng and pr <= rsk:
                dom = True
                break
        if dom:
            continue
        settled[key].append((t, eng, rsk))

        if u == end_node and cp_st == 2 and v_st == 2 and col_m == full_col_mask:
            return f"{'>'.join(path)}|{vid}|{cost}|{t}"

        for eid, v, toll, dur, de, dr, col, per, ph, span in adj[u]:
            ne = eng + de
            nr = rsk + dr
            if ne > max_energy or nr > max_risk:
                continue
            nt = earliest_dep(t, per, ph, span) + dur
            if nt > deadline:
                continue
            cf = change_fee if (last_c != -1 and col != last_c) else 0
            ncp = cp_st
            if ncp == 0 and v == cp0:
                ncp = 1
            elif ncp == 1 and v == cp1:
                ncp = 2
            ncol = col_m | (1 << col)
            npath = path + (v,)

            # Option 1: don't use voucher
            nv = v_st
            if nv == 0 and v == cp0:
                nv = 1
            heapq.heappush(pq, (cost + toll + cf, nt, npath, vid, ne, nr, v, ncp, nv, ncol, col))

            # Option 2: use voucher (only if v_st == 1 and col == perm_color)
            if v_st == 1 and col == perm_color:
                dtoll = max(0, toll - perm_disc)
                heapq.heappush(pq, (cost + dtoll + cf, nt, npath, eid, ne, nr, v, ncp, 2, ncol, col))

    raise RuntimeError("Violet Transit: no valid route found")

@register("Interaction Ghost")
def solve_interaction_ghost(rec):
    import random
    d = json.loads(rec["files"]["samples.json"])
    nf = d["features"]
    bound = d["bound"]
    n_corrupt = d["corrupt_rows"]
    rows = d["rows"]
    n_unk = nf + 2

    rng = random.Random(314)
    for fi in range(nf):
        for fj in range(fi + 1, nf):
            # Design matrix for all rows: [1, x0, ..., x_{nf-1}, x_fi * x_fj]
            X_all = np.array(
                [[1] + r["features"] + [r["features"][fi] * r["features"][fj]] for r in rows],
                dtype=np.int64,
            )
            y_all = np.array([r["output"] for r in rows], dtype=np.int64)
            for _ in range(300):
                idxs = rng.sample(range(len(rows)), n_unk)
                A = X_all[idxs].astype(np.float64)
                if abs(np.linalg.det(A)) < 1e-6:
                    continue
                sol = np.linalg.solve(A, y_all[idxs].astype(np.float64))
                cand = [int(round(v)) for v in sol]
                if any(abs(v - c) > 1e-4 for v, c in zip(sol, cand)):
                    continue
                if cand[-1] == 0 or any(abs(c) > bound for c in cand):
                    continue
                pred = X_all @ np.array(cand, dtype=np.int64)
                bad_mask = (pred != y_all)
                if int(np.sum(bad_mask)) == n_corrupt:
                    bad_ids = sorted(rows[k]["id"] for k in range(len(rows)) if bad_mask[k])
                    return f"{fi},{fj}|{','.join(map(str, cand))}|{','.join(bad_ids)}"
    raise RuntimeError("Interaction Ghost: no model found")

@register("Copper Ledger: Split Settlement")
def solve_copper_ledger(rec):
    from collections import Counter
    bal_d = json.loads(rec["files"]["balances.json"])
    clr_d = json.loads(rec["files"]["clearing.json"])
    mer_d = json.loads(rec["files"]["merchant.json"])

    # 1. Terminal clock offsets (raw - trusted)
    off_votes = defaultdict(Counter)
    for c in clr_d["clock_calibration"]:
        off_votes[c["terminal"]][c["raw"] - c["trusted"]] += 1
    offsets = {term: cnt.most_common(1)[0][0] for term, cnt in off_votes.items()}

    rates = clr_d["rates"]
    def convert(rate_id, amt):
        n, d = rates[rate_id]
        return (2 * n * amt + d) // (2 * d)

    # 2. Deduplicate by event ID
    def dedup(lst):
        seen = {}
        out = []
        for item in lst:
            eid = item["id"]
            if eid in seen:
                assert seen[eid] == item, f"Conflicting duplicate {eid}"
            else:
                seen[eid] = item
                out.append(item)
        return out

    payments = dedup(mer_d["events"])
    credits = dedup(clr_d["credits"])
    refunds = dedup(mer_d["refunds"])
    assert len(payments) == len(credits), f"Payment/credit count mismatch: {len(payments)} vs {len(credits)}"

    # 3. Group and match payments to credits
    p_groups = defaultdict(list)
    c_groups = defaultdict(list)
    for p in payments:
        conv = convert(p["rate"], p["minor"])
        p_groups[(p["terminal"], p["auth"], p["rate"], conv)].append(p)
    for c in credits:
        ct = c["raw_time"] - offsets[c["terminal"]]
        c_groups[(c["terminal"], c["auth"], c["rate"], c["settled_minor"])].append((ct, c))

    assert set(p_groups.keys()) == set(c_groups.keys())
    pay_info = {}  # payment_id -> (source, dest, rate, minor, settled_minor)
    for key, plist in p_groups.items():
        clist = c_groups[key]
        assert len(plist) == len(clist)
        plist.sort(key=lambda x: (x["time"], x["id"]))
        clist.sort(key=lambda x: (x[0], x[1]["id"]))
        for p, (ct, c) in zip(plist, clist):
            assert 0 <= ct - p["time"] <= 1, f"Timestamp mismatch for {p['id']}: {p['time']} vs {ct}"
            pay_info[p["id"]] = (p["source"], c["destination"], p["rate"], p["minor"], c["settled_minor"])

    # 4. Compute closing balances
    bal = dict(bal_d["opening"])
    for pid, (src, dst, rate, minor, settled) in pay_info.items():
        bal[src] -= minor
        bal[dst] += settled
    for rf in refunds:
        src, dst, rate, _, _ = pay_info[rf["payment"]]
        bal[src] += rf["minor"]
        bal[dst] -= convert(rate, rf["minor"])

    diffs = []
    for acct in sorted(bal_d["reported_close"]):
        d = bal_d["reported_close"][acct] - bal[acct]
        if d != 0:
            diffs.append(f"{acct}:{d}")
    return ",".join(diffs)

@register("Masked Parity Volume")
def solve_masked_parity_volume(rec):
    from collections import Counter
    d = json.loads(rec["files"]["observations.json"])
    probes = d["probes"]
    target = d["target"]
    target_sha = d.get("answer_sha256")

    # For each exported slot j, find (orig_idx i, mask m) maximizing matches across probes
    exp_map = []
    for j in range(7):
        best = (-1, -1, -1)
        for i in range(7):
            cnt = Counter(exp[j] ^ orig[i] for orig, exp in probes)
            m, freq = cnt.most_common(1)[0]
            if freq > best[0]:
                best = (freq, i, m)
        exp_map.append((best[1], best[2]))
    assert sorted(i for i, _ in exp_map) == list(range(7))

    out = bytearray()
    for row in target:
        orig = [None] * 7
        for j, val in enumerate(row):
            if val is not None:
                i, m = exp_map[j]
                orig[i] = val ^ m
        miss = orig.index(None)
        xor_sum = 0
        for v in orig:
            if v is not None:
                xor_sum ^= v
        orig[miss] = xor_sum
        out.extend(orig[:6])
    ans = out.decode("ascii")
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans

@register("Ghost Instrument: Coupled Sensors")
def solve_ghost_instrument(rec):
    import random
    cal = json.loads(rec["files"]["calibration.json"])
    ia = json.loads(rec["files"]["instrument-a.json"])
    ib = json.loads(rec["files"]["instrument-b.json"])

    fpairs = cal["feature_pairs"]
    nf = len(fpairs[0]["canonical"])
    # 1. Infer B permutation: perm[b_idx] = canonical_idx
    perm = []
    for bi in range(nf):
        scores = [
            sum(1 for p in fpairs if p["sensor_b"][bi] == p["canonical"][ci])
            for ci in range(nf)
        ]
        perm.append(int(np.argmax(scores)))
    assert sorted(perm) == list(range(nf))
    bad_fp = sum(
        1 for p in fpairs
        if any(p["sensor_b"][bi] != p["canonical"][perm[bi]] for bi in range(nf))
    )
    assert bad_fp == cal["feature_pair_faults"]

    # 2. Infer gain and bias
    q = cal["quantum"]
    b_lo, b_hi = cal["bias_bounds"]
    g_matches = []
    for g in cal["gain_options"]:
        for b in range(b_lo, b_hi + 1):
            bad = 0
            for item in cal["gain_calibration"]:
                pred = ((g * item["level"] + b) // q) * q
                if pred != item["reading"]:
                    bad += 1
                    if bad > cal["gain_faults"]:
                        break
            if bad == cal["gain_faults"]:
                g_matches.append((g, b))
    assert len(g_matches) == 1, f"Expected 1 (gain, bias), got {g_matches}"
    gain, bias = g_matches[0]

    # Build matrices for A and B (converting B features to canonical order)
    rows_a = ia["rows"]
    rows_b = ib["rows"]
    bad_a_exp = ia["bad_count"]
    bad_b_exp = ib["bad_count"]
    Xa = np.array([[1] + r["features"] for r in rows_a], dtype=np.int64)
    ya = np.array([r["reading"] for r in rows_a], dtype=np.int64)
    Xb_list = []
    for r in rows_b:
        canon = [0] * nf
        for bi, val in enumerate(r["features"]):
            canon[perm[bi]] = val
        Xb_list.append([1] + canon)
    Xb = np.array(Xb_list, dtype=np.int64)
    yb = np.array([r["reading"] for r in rows_b], dtype=np.int64)

    # Extract coefficient bound from spec (e.g. [-27,27])
    import re
    m = re.search(r"\[-(\d+),(\d+)\]", rec["specification"])
    cbound = int(m.group(1)) if m else 50
    n_unk = nf + 1

    def check_model(cand):
        cvec = np.array(cand, dtype=np.int64)
        bad_a = (Xa @ cvec) != ya
        if int(np.sum(bad_a)) != bad_a_exp:
            return None
        pred_b = ((gain * (Xb @ cvec) + bias) // q) * q
        bad_b = pred_b != yb
        if int(np.sum(bad_b)) != bad_b_exp:
            return None
        rej = [rows_a[i]["id"] for i in range(len(rows_a)) if bad_a[i]]
        rej += [rows_b[i]["id"] for i in range(len(rows_b)) if bad_b[i]]
        rej.sort()
        return rej

    # Peel coherent models from A via RANSAC
    rng = random.Random(2025)
    remaining = list(range(len(rows_a)))
    found = None
    while len(remaining) >= n_unk and found is None:
        peeled = None
        for _ in range(10000):
            idxs = rng.sample(remaining, n_unk)
            A = Xa[idxs].astype(np.float64)
            if abs(np.linalg.det(A)) < 1e-6:
                continue
            sol = np.linalg.solve(A, ya[idxs].astype(np.float64))
            cand = [int(round(v)) for v in sol]
            if any(abs(v - c) > 1e-4 for v, c in zip(sol, cand)):
                continue
            if any(abs(c) > cbound for c in cand):
                continue
            inliers = np.where((Xa @ np.array(cand, dtype=np.int64)) == ya)[0].tolist()
            if len(inliers) >= min(15, len(remaining)):
                rej = check_model(cand)
                if rej is not None:
                    found = (cand, rej)
                    break
                # It's the coherent alternate model -> peel its inliers out of remaining!
                peeled = set(inliers)
                break
        if found is not None:
            break
        assert peeled is not None, "Ghost Instrument: RANSAC could not peel model"
        remaining = [i for i in remaining if i not in peeled]

    assert found is not None, "Ghost Instrument: genuine model not found"
    coeffs, rej = found
    return f"{','.join(map(str, coeffs))}|{','.join(map(str, perm))}|{gain},{bias}|{','.join(rej)}"

@register("Drifted Public Clocks")
def solve_drifted_public_clocks(rec):
    d = json.loads(rec["files"]["observations.json"])
    by_ch = defaultdict(list)
    for ch, u, loc in d["tie_points"]:
        by_ch[ch].append((u, loc))

    models = {}
    for ch, pts in by_ch.items():
        best = (-1, None)
        m = len(pts)
        for i in range(m):
            x1, y1 = pts[i]
            for j in range(i + 1, m):
                x2, y2 = pts[j]
                if x1 == x2:
                    continue
                for k in range(j + 1, m):
                    x3, y3 = pts[k]
                    if x3 == x1 or x3 == x2:
                        continue
                    # Exact rational quadratic through 3 points
                    d12, d13, d23 = x1 - x2, x1 - x3, x2 - x3
                    # a = y1/(d12*d13) - y2/(d12*d23) + y3/(d13*d23)
                    num_a = y1 * d23 - y2 * d13 + y3 * d12
                    den = d12 * d13 * d23
                    if num_a % den != 0:
                        continue
                    a = num_a // den
                    if a <= 0:
                        continue
                    # y1 - a*x1^2 = b*x1 + c, y2 - a*x2^2 = b*x2 + c
                    r1 = y1 - a * x1 * x1
                    r2 = y2 - a * x2 * x2
                    if (r1 - r2) % d12 != 0:
                        continue
                    b = (r1 - r2) // d12
                    c = r1 - b * x1
                    cnt = sum(1 for x, y in pts if a * x * x + b * x + c == y)
                    if cnt > best[0]:
                        best = (cnt, (a, b, c))
        assert best[1] is not None, f"No quadratic model for channel {ch}"
        models[ch] = best[1]

    res = []
    for ch, target_loc in d["targets"]:
        a, b, c = models[ch]
        disc = b * b - 4 * a * (c - target_loc)
        assert disc >= 0
        sq = math.isqrt(disc)
        assert sq * sq == disc
        roots = []
        for sign in (-1, 1):
            num = -b + sign * sq
            if num % (2 * a) == 0:
                t = num // (2 * a)
                if 0 <= t < 100000:
                    roots.append(t)
        assert len(roots) == 1, f"Channel {ch} target {target_loc}: roots {roots}"
        res.append(str(roots[0]))
    ans = ",".join(res)
    if "answer_sha256" in d:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == d["answer_sha256"]
    return ans


@register("Black Pendulum: Phantom Clock")
def solve_black_pendulum(rec):
    from collections import Counter
    d = json.loads(rec["files"]["sensor.json"])
    impulses = d["impulses"]
    T = len(impulses)
    xf = d["final_position"]
    fv_lo, fv_hi = d["final_velocity_bounds"]
    ix_lo, ix_hi = d["initial_x_bounds"]
    iv_lo, iv_hi = d["initial_v_bounds"]
    d_lo, d_hi = d["divisors"]
    k_lo, k_hi = d["clock_shifts"]
    gains = d["gain_options"]
    b_lo, b_hi = d["bias_bounds"]
    corrupt_cnt = d["corrupt_count"]
    readings = d["readings"]
    n_read = len(readings)

    fvs = np.arange(fv_lo, fv_hi + 1, dtype=np.int64)
    matches = []
    for div in range(d_lo, d_hi + 1):
        # Vectorized backward rewind across all fvs simultaneously
        x = np.full_like(fvs, xf)
        v = fvs.copy()
        for t in range(T - 1, -1, -1):
            x = x - v
            # Python floor division // matches numpy floor_divide for int64!
            v = v - impulses[t] + np.floor_divide(x, div)
        mask = (x >= ix_lo) & (x <= ix_hi) & (v >= iv_lo) & (v <= iv_hi)
        for idx in np.where(mask)[0].tolist():
            ix = int(x[idx])
            iv = int(v[idx])
            fv = int(fvs[idx])
            # Forward simulate and record x after each tick (both 0-based and 1-based check)
            xs_after = [0] * T
            cx, cv = ix, iv
            for t in range(T):
                cv = cv + impulses[t] - (cx // div)
                cx = cx + cv
                xs_after[t] = cx
            assert cx == xf and cv == fv
            # Test gain and k
            for k in range(k_lo, k_hi + 1):
                # Check all ticks in range [0, T-1] (or [1, T] if 1-based: xs_after[t+k-1])
                # Spec: on tick t (0-based or 1-based?), update ... samples positions after updates
                # Try 0-based first (tick t -> xs_after[t+k]), and also track if 1-based
                for base_off in (0, -1):
                    ok_range = all(0 <= r["tick"] + k + base_off < T for r in readings)
                    if not ok_range:
                        continue
                    for g in gains:
                        cnt = Counter(r["sensor"] - g * xs_after[r["tick"] + k + base_off] for r in readings)
                        bias, freq = cnt.most_common(1)[0]
                        if freq == n_read - corrupt_cnt and b_lo <= bias <= b_hi:
                            bad_ticks = sorted(
                                r["tick"] for r in readings
                                if r["sensor"] != g * xs_after[r["tick"] + k + base_off] + bias
                            )
                            matches.append((base_off, ix, iv, div, fv, k, g, bias, bad_ticks))
    # Prefer base_off == 0 if both match (remember k shifts by 1 if base_off changes!)
    # Wait: if base_off=0 matches with k, base_off=-1 would match with k+1! Wait — let's inspect!
    m0 = [m for m in matches if m[0] == 0]
    m1 = [m for m in matches if m[0] == -1]
    assert len(m0) == 1 or len(m1) == 1, f"Unexpected matches: {matches}"
    # Note: tick 1..T vs tick 0..T-1: let's check both by inspecting! Use base_off=-1? Wait: check tick values!
    # Look at readings ticks: 8, 12, 16, ..., 128 (all multiples of 4, starting at 8, max 128, T=136).
    # Notice if base_off=-1 (1-based: after tick 1 is impulses[0], after tick 136 is impulses[135]):
    # Wait: spec says "on tick t, update v = v + impulse[t] - floor(x/d) then x = x + v".
    # Python array indexing `impulse[t]` is 0-based (t = 0..135)! So base_off == 0!
    _, ix, iv, div, fv, k, g, bias, bad_ticks = m0[0] if m0 else m1[0]
    return f"{ix},{iv},{div},{fv},{k},{g},{bias}|{','.join(map(str, bad_ticks))}"

@register("Balanced Severance")
def solve_balanced_severance(rec):
    from scipy.optimize import milp, LinearConstraint, Bounds
    d = json.loads(rec["files"]["partition.json"])
    n = d["vertices"]
    left_size = d["left_size"]
    edges = d["edges"]
    quotas = d["quotas"]
    m = len(edges)

    # Variables: x[0..n-1] (binary, 1=left), y[0..m-1] (binary, 1=cut edge)
    nvars = n + m
    c = np.zeros(nvars, dtype=float)
    for ei, (u, v, w) in enumerate(edges):
        c[n + ei] = w

    rows_A = []
    lb = []
    ub = []
    # x[0] == 1
    r = np.zeros(nvars); r[0] = 1.0
    rows_A.append(r); lb.append(1.0); ub.append(1.0)
    # sum(x) == left_size
    r = np.zeros(nvars); r[:n] = 1.0
    rows_A.append(r); lb.append(float(left_size)); ub.append(float(left_size))
    # Quotas
    for q in quotas:
        r = np.zeros(nvars)
        for v in q["vertices"]:
            r[v] = 1.0
        rows_A.append(r); lb.append(float(q["left_count"])); ub.append(float(q["left_count"]))
    # Cut constraints: y_e >= x_u - x_v and y_e >= x_v - x_u
    # Also for exact cut equality during tie-break, add y_e <= x_u + x_v and y_e <= 2 - x_u - x_v
    for ei, (u, v, w) in enumerate(edges):
        r1 = np.zeros(nvars); r1[n + ei] = 1.0; r1[u] = -1.0; r1[v] = 1.0
        rows_A.append(r1); lb.append(0.0); ub.append(np.inf)
        r2 = np.zeros(nvars); r2[n + ei] = 1.0; r2[u] = 1.0; r2[v] = -1.0
        rows_A.append(r2); lb.append(0.0); ub.append(np.inf)

    A = np.vstack(rows_A)
    res = milp(
        c=c,
        integrality=np.ones(nvars),
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(A, lb, ub),
    )
    assert res.success
    opt_cost = int(round(res.fun))

    # Lexicographically smallest ascending left vertex vector == lexicographically largest (x_0, x_1, ..., x_{n-1})
    # Add cut_cost <= opt_cost constraint and fix x_i greedily from i=1..n-1
    rows_A.append(c.copy()); lb.append(-np.inf); ub.append(float(opt_cost) + 1e-6)
    fixed = [None] * n
    fixed[0] = 1
    # Quick check if the current MILP solution already has all remaining feasible, still verify lex-optimally
    for i in range(1, n):
        # Try forcing x[i] = 1
        r_fix = np.zeros(nvars); r_fix[i] = 1.0
        A_try = np.vstack(rows_A + [r_fix])
        lb_try = lb + [1.0]
        ub_try = ub + [1.0]
        r2 = milp(
            c=np.zeros(nvars),
            integrality=np.ones(nvars),
            bounds=Bounds(0, 1),
            constraints=LinearConstraint(A_try, lb_try, ub_try),
        )
        if r2.success:
            fixed[i] = 1
            rows_A.append(r_fix); lb.append(1.0); ub.append(1.0)
        else:
            fixed[i] = 0
            rows_A.append(r_fix); lb.append(0.0); ub.append(0.0)
    left_vs = [i for i in range(n) if fixed[i] == 1]
    assert len(left_vs) == left_size
    calc_cost = sum(w for u, v, w in edges if fixed[u] != fixed[v])
    assert calc_cost == opt_cost
    return f"{opt_cost}|{','.join(map(str, left_vs))}"

@register("Redundant Delta Log")
def solve_redundant_delta_log(rec):
    from collections import Counter
    d = json.loads(rec["files"]["observations.json"])
    target_sha = d.get("answer_sha256")
    by_seq = defaultdict(list)
    for row in d["rows"]:
        seq, key, prev0, stored, crc = row
        by_seq[seq].append((key, prev0, stored, crc))

    def decode_chunk(key, prev0, stored):
        pt = bytearray(len(stored))
        prev = prev0
        for i, sb in enumerate(stored):
            p = sb ^ prev ^ key
            pt[i] = p
            prev = p
        return bytes(pt)

    out = bytearray()
    for seq in sorted(by_seq):
        replicas = by_seq[seq]
        key, prev0, _, crc = replicas[0]
        L = len(replicas[0][2])
        # Build candidate values per byte position ordered by frequency
        pos_cands = []
        for i in range(L):
            cnt = Counter(r[2][i] for r in replicas)
            pos_cands.append([v for v, _ in cnt.most_common()])
        # Try majority first, then combinations of observed values
        found = None
        maj = [c[0] for c in pos_cands]
        pt = decode_chunk(key, prev0, maj)
        if (zlib.crc32(pt) & 0xffffffff) == crc:
            found = pt
        else:
            for combo in itertools.product(*pos_cands):
                pt = decode_chunk(key, prev0, combo)
                if (zlib.crc32(pt) & 0xffffffff) == crc:
                    found = pt
                    break
        assert found is not None, f"Redundant Delta Log failed at seq {seq}"
        out.extend(found)
    ans = out.decode("ascii")
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans

@register("Ghost Instrument: Coupled Sensors")
def solve_ghost_instrument(rec):
    import random
    cal = json.loads(rec["files"]["calibration.json"])
    ia = json.loads(rec["files"]["instrument-a.json"])
    ib = json.loads(rec["files"]["instrument-b.json"])

    fpairs = cal["feature_pairs"]
    nf = len(fpairs[0]["canonical"])
    # 1. Infer B permutation: perm[b_idx] = canonical_idx
    perm = []
    for bi in range(nf):
        scores = [
            sum(1 for p in fpairs if p["sensor_b"][bi] == p["canonical"][ci])
            for ci in range(nf)
        ]
        perm.append(int(np.argmax(scores)))
    assert sorted(perm) == list(range(nf))
    bad_fp = sum(
        1 for p in fpairs
        if any(p["sensor_b"][bi] != p["canonical"][perm[bi]] for bi in range(nf))
    )
    assert bad_fp == cal["feature_pair_faults"]

    # 2. Infer gain and bias
    q = cal["quantum"]
    b_lo, b_hi = cal["bias_bounds"]
    g_matches = []
    for g in cal["gain_options"]:
        for b in range(b_lo, b_hi + 1):
            bad = 0
            for item in cal["gain_calibration"]:
                pred = ((g * item["level"] + b) // q) * q
                if pred != item["reading"]:
                    bad += 1
                    if bad > cal["gain_faults"]:
                        break
            if bad == cal["gain_faults"]:
                g_matches.append((g, b))
    assert len(g_matches) == 1, f"Expected 1 (gain, bias), got {g_matches}"
    gain, bias = g_matches[0]

    # Build matrices for A and B (converting B features to canonical order)
    rows_a = ia["rows"]
    rows_b = ib["rows"]
    bad_a_exp = ia["bad_count"]
    bad_b_exp = ib["bad_count"]
    Xa = np.array([[1] + r["features"] for r in rows_a], dtype=np.int64)
    ya = np.array([r["reading"] for r in rows_a], dtype=np.int64)
    Xb_list = []
    for r in rows_b:
        canon = [0] * nf
        for bi, val in enumerate(r["features"]):
            canon[perm[bi]] = val
        Xb_list.append([1] + canon)
    Xb = np.array(Xb_list, dtype=np.int64)
    yb = np.array([r["reading"] for r in rows_b], dtype=np.int64)

    # Extract coefficient bound from spec (e.g. [-27,27])
    import re
    m = re.search(r"\[-(\d+),(\d+)\]", rec["specification"])
    cbound = int(m.group(1)) if m else 50
    n_unk = nf + 1

    def check_model(cand):
        cvec = np.array(cand, dtype=np.int64)
        bad_a = (Xa @ cvec) != ya
        if int(np.sum(bad_a)) != bad_a_exp:
            return None
        pred_b = ((gain * (Xb @ cvec) + bias) // q) * q
        bad_b = pred_b != yb
        if int(np.sum(bad_b)) != bad_b_exp:
            return None
        rej = [rows_a[i]["id"] for i in range(len(rows_a)) if bad_a[i]]
        rej += [rows_b[i]["id"] for i in range(len(rows_b)) if bad_b[i]]
        rej.sort()
        return rej

    # Peel coherent models from A via RANSAC
    rng = random.Random(2025)
    remaining = list(range(len(rows_a)))
    found = None
    while len(remaining) >= n_unk and found is None:
        peeled = None
        for _ in range(10000):
            idxs = rng.sample(remaining, n_unk)
            A = Xa[idxs].astype(np.float64)
            if abs(np.linalg.det(A)) < 1e-6:
                continue
            sol = np.linalg.solve(A, ya[idxs].astype(np.float64))
            cand = [int(round(v)) for v in sol]
            if any(abs(v - c) > 1e-4 for v, c in zip(sol, cand)):
                continue
            if any(abs(c) > cbound for c in cand):
                continue
            inliers = np.where((Xa @ np.array(cand, dtype=np.int64)) == ya)[0].tolist()
            if len(inliers) >= min(15, len(remaining)):
                rej = check_model(cand)
                if rej is not None:
                    found = (cand, rej)
                    break
                # It's the coherent alternate model -> peel its inliers out of remaining!
                peeled = set(inliers)
                break
        if found is not None:
            break
        assert peeled is not None, "Ghost Instrument: RANSAC could not peel model"
        remaining = [i for i in remaining if i not in peeled]

    assert found is not None, "Ghost Instrument: genuine model not found"
    coeffs, rej = found
    return f"{','.join(map(str, coeffs))}|{','.join(map(str, perm))}|{gain},{bias}|{','.join(rej)}"

@register("Drifted Public Clocks")
def solve_drifted_public_clocks(rec):
    d = json.loads(rec["files"]["observations.json"])
    by_ch = defaultdict(list)
    for ch, u, loc in d["tie_points"]:
        by_ch[ch].append((u, loc))

    models = {}
    for ch, pts in by_ch.items():
        best = (-1, None)
        m = len(pts)
        for i in range(m):
            x1, y1 = pts[i]
            for j in range(i + 1, m):
                x2, y2 = pts[j]
                if x1 == x2:
                    continue
                for k in range(j + 1, m):
                    x3, y3 = pts[k]
                    if x3 == x1 or x3 == x2:
                        continue
                    # Exact rational quadratic through 3 points
                    d12, d13, d23 = x1 - x2, x1 - x3, x2 - x3
                    # a = y1/(d12*d13) - y2/(d12*d23) + y3/(d13*d23)
                    num_a = y1 * d23 - y2 * d13 + y3 * d12
                    den = d12 * d13 * d23
                    if num_a % den != 0:
                        continue
                    a = num_a // den
                    if a <= 0:
                        continue
                    # y1 - a*x1^2 = b*x1 + c, y2 - a*x2^2 = b*x2 + c
                    r1 = y1 - a * x1 * x1
                    r2 = y2 - a * x2 * x2
                    if (r1 - r2) % d12 != 0:
                        continue
                    b = (r1 - r2) // d12
                    c = r1 - b * x1
                    cnt = sum(1 for x, y in pts if a * x * x + b * x + c == y)
                    if cnt > best[0]:
                        best = (cnt, (a, b, c))
        assert best[1] is not None, f"No quadratic model for channel {ch}"
        models[ch] = best[1]

    res = []
    for ch, target_loc in d["targets"]:
        a, b, c = models[ch]
        disc = b * b - 4 * a * (c - target_loc)
        assert disc >= 0
        sq = math.isqrt(disc)
        assert sq * sq == disc
        roots = []
        for sign in (-1, 1):
            num = -b + sign * sq
            if num % (2 * a) == 0:
                t = num // (2 * a)
                if 0 <= t < 100000:
                    roots.append(t)
        assert len(roots) == 1, f"Channel {ch} target {target_loc}: roots {roots}"
        res.append(str(roots[0]))
    ans = ",".join(res)
    if "answer_sha256" in d:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == d["answer_sha256"]
    return ans

















@register("Directory Rollback")
def solve_directory_rollback(rec):
    d = json.loads(rec["files"]["observations.json"])
    files = {k: bytearray.fromhex(v) for k, v in d["initial"].items()}
    snaps = {}
    for entry in sorted(d["journal"], key=lambda e: e[0]):
        op = entry[1]
        if op == "checkpoint":
            cp = entry[2]
            snaps[cp] = {k: bytearray(v) for k, v in files.items()}
        elif op == "rollback":
            cp = entry[2]
            files = {k: bytearray(v) for k, v in snaps[cp].items()}
        elif op == "rename":
            old, new = entry[2], entry[3]
            files[new] = files.pop(old)
        elif op == "xor":
            name, off, hx = entry[2], entry[3], entry[4]
            xb = bytes.fromhex(hx)
            buf = files[name]
            for i, b in enumerate(xb):
                buf[off + i] ^= b
        else:
            raise ValueError(f"Unknown journal op: {op}")
    ans = files[d["target"]].hex()
    if "answer_sha256" in d:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == d["answer_sha256"]
    return ans

@register("Polyform Foundry")
def solve_polyform_foundry(rec):
    d = json.loads(rec["files"]["foundry.json"])
    W, H = d["width"], d["height"]
    holes = {tuple(h) for h in d["holes"]}
    pieces = d["pieces"]
    anchors = {pid: tuple(pt) for pid, pt in d["anchors"].items()}
    other_anchors = {pid: set(anchors.values()) - {anchors[pid]} for pid in pieces}

    all_cells = [(x, y) for x in range(W) for y in range(H) if (x, y) not in holes]
    cell_to_bit = {c: 1 << i for i, c in enumerate(all_cells)}
    full_mask = (1 << len(all_cells)) - 1

    # Generate all 8 dihedral transforms of a polyform
    def orientations(cells):
        res = set()
        for swap in (False, True):
            for sx in (-1, 1):
                for sy in (-1, 1):
                    pts = []
                    for x, y in cells:
                        if swap:
                            x, y = y, x
                        pts.append((sx * x, sy * y))
                    mx = min(p[0] for p in pts)
                    my = min(p[1] for p in pts)
                    norm = tuple(sorted((p[0] - mx, p[1] - my) for p in pts))
                    res.add(norm)
        return res

    # For each piece, generate all valid placements (as bitmask + tuple of cells) covering its anchor
    pids = sorted(pieces.keys())
    placements = {}
    for pid in pids:
        ax, ay = anchors[pid]
        oa = other_anchors[pid]
        opts = []
        seen_masks = set()
        for ori in orientations(pieces[pid]):
            for ox, oy in ori:
                dx, dy = ax - ox, ay - oy
                placed = []
                ok = True
                mask = 0
                for px, py in ori:
                    gx, gy = px + dx, py + dy
                    if not (0 <= gx < W and 0 <= gy < H):
                        ok = False; break
                    if (gx, gy) in holes or (gx, gy) in oa:
                        ok = False; break
                    placed.append((gx, gy))
                    mask |= cell_to_bit[(gx, gy)]
                if ok and mask not in seen_masks:
                    seen_masks.add(mask)
                    opts.append((mask, placed))
        assert opts, f"No valid placement for piece {pid}"
        placements[pid] = opts

    # Exact cover via Z3 (instant and clean!) or MRV backtracking
    import z3
    s = z3.Solver()
    pvars = {pid: [z3.Bool(f"p_{pid}_{k}") for k in range(len(placements[pid]))] for pid in pids}
    for pid in pids:
        s.add(z3.PbEq([(v, 1) for v in pvars[pid]], 1))
    cell_cover = defaultdict(list)
    for pid in pids:
        for k, (mask, cells) in enumerate(placements[pid]):
            v = pvars[pid][k]
            for c in cells:
                cell_cover[c].append(v)
    for c in all_cells:
        s.add(z3.PbEq([(v, 1) for v in cell_cover[c]], 1))
    assert s.check() == z3.sat, "Polyform Foundry UNSAT"
    m = s.model()

    parts = []
    for pid in pids:
        chosen = None
        for k, v in enumerate(pvars[pid]):
            if z3.is_true(m[v]):
                chosen = placements[pid][k][1]
                break
        assert chosen is not None
        # sorted by row (y) then column (x)
        chosen_sorted = sorted(chosen, key=lambda c: (c[1], c[0]))
        parts.append(f"{pid}:{','.join(f'{x}.{y}' for x, y in chosen_sorted)}")
    return "|".join(parts)

@register("Residue Chronicle")
def solve_residue_chronicle(rec):
    import random
    cap = json.loads(rec["files"]["captures.json"])
    cal = json.loads(rec["files"]["channel-calibration.json"])
    fpc = cal["faults_per_channel"]
    cap_map = {r["channel"]: r["captured"] for r in cap["records"]}
    bit_limit = cap["bit_limit"]
    n_faults = cap["faults"]
    target_sha = cap["sha256"]
    nbytes = (bit_limit + 7) // 8

    # Recover (channel, p, residue) for each channel
    ch_res = []
    for ch in cal["channels"]:
        cid = ch["channel"]
        p = ch["modulus"]
        tvs = ch["test_vectors"]
        gain = bias = None
        for i in range(len(tvs)):
            x1, y1 = tvs[i]
            for j in range(i + 1, len(tvs)):
                x2, y2 = tvs[j]
                dx = (x2 - x1) % p
                if dx == 0:
                    continue
                g = ((y2 - y1) * pow(dx, -1, p)) % p
                if g == 0:
                    continue
                b = (y1 - g * x1) % p
                bad = sum(1 for x, y in tvs if (g * x + b - y) % p != 0)
                if bad == fpc:
                    gain, bias = g, b
                    break
            if gain is not None:
                break
        assert gain is not None, f"Calibration failed for {cid}"
        r = ((cap_map[cid] - bias) * pow(gain, -1, p)) % p
        ch_res.append((cid, p, r))

    # Determine minimum k such that product of k smallest primes > 2^bit_limit
    ps_sorted = sorted(x[1] for x in ch_res)
    prod = 1
    k = 0
    limit_val = 1 << bit_limit
    while prod <= limit_val:
        prod *= ps_sorted[k]
        k += 1

    def crt(items):
        M = 1
        for _, p, _ in items:
            M *= p
        x = 0
        for _, p, r in items:
            Mi = M // p
            x = (x + r * Mi * pow(Mi, -1, p)) % M
        return x

    rng = random.Random(777)
    for _ in range(5000):
        samp = rng.sample(ch_res, k)
        x = crt(samp)
        if x >= limit_val:
            continue
        bad = [cid for cid, p, r in ch_res if x % p != r]
        if len(bad) == n_faults:
            if hashlib.sha256(x.to_bytes(nbytes, "big")).hexdigest() == target_sha:
                bad.sort()
                return f"{x}|{','.join(bad)}"
    raise RuntimeError("Residue Chronicle: RANSAC failed")

@register("Composite Register")
def solve_composite_register(rec):
    import random
    d = json.loads(rec["files"]["observations.json"])
    p = d["p"]
    probes = d["probes"]
    target = d["target"]
    target_sha = d.get("answer_sha256")
    dim = len(probes[0][0])

    def solve_mod_linear(A, b, mod):
        n = len(b)
        M = [row[:] + [bv % mod] for row, bv in zip(A, b)]
        for col in range(n):
            piv = None
            for r in range(col, n):
                if M[r][col] % mod != 0:
                    piv = r
                    break
            if piv is None:
                return None
            M[col], M[piv] = M[piv], M[col]
            inv = pow(M[col][col], -1, mod)
            M[col] = [(v * inv) % mod for v in M[col]]
            for r in range(n):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    M[r] = [(M[r][c] - fac * M[col][c]) % mod for c in range(n + 1)]
        return [M[r][n] for r in range(n)]

    rng = random.Random(101)
    A_mat = []
    b_vec = []
    for coord in range(dim):
        best_sol = None
        for _ in range(500):
            samp = rng.sample(probes, dim + 1)
            M = [x + [1] for x, _ in samp]
            rhs = [y[coord] for _, y in samp]
            sol = solve_mod_linear(M, rhs, p)
            if sol is None:
                continue
            bad = sum(
                1 for x, y in probes
                if (sum(sol[j] * x[j] for j in range(dim)) + sol[dim] - y[coord]) % p != 0
            )
            if bad <= 5:
                best_sol = sol
                break
        assert best_sol is not None, f"Composite Register failed on coord {coord}"
        A_mat.append(best_sol[:dim])
        b_vec.append(best_sol[dim])

    # Invert A_mat mod p
    M = [A_mat[r][:] + [1 if r == c else 0 for c in range(dim)] for r in range(dim)]
    for col in range(dim):
        piv = next(r for r in range(col, dim) if M[r][col] % p != 0)
        M[col], M[piv] = M[piv], M[col]
        inv = pow(M[col][col], -1, p)
        M[col] = [(v * inv) % p for v in M[col]]
        for r in range(dim):
            if r != col and M[r][col] != 0:
                fac = M[r][col]
                M[r] = [(M[r][c] - fac * M[col][c]) % p for c in range(2 * dim)]
    A_inv = [M[r][dim:] for r in range(dim)]

    out = bytearray()
    for y in target:
        yb = [(y[i] - b_vec[i]) % p for i in range(dim)]
        x = [sum(A_inv[r][c] * yb[c] for c in range(dim)) % p for r in range(dim)]
        out.extend(x)
    while out and out[-1] == 0:
        out.pop()
    ans = out.decode("ascii")
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans

@register("Binary Lattice")
def solve_binary_lattice(rec):
    import random
    d = json.loads(rec["files"]["binary-calibration.json"])
    W = d["width"]
    traces = d["traces"]
    capture = d["capture"]
    max_faults = d["max_faults_per_output_bit"]
    n_unk = W + 1

    # Represent each row as (W+1)-bit mask + rhs bit at position W+1
    def solve_gf2(rows_masks):
        # rows_masks: list of ints of width W+2 (bits 0..W-1 = x, bit W = 1, bit W+1 = y_b)
        M = rows_masks[:]
        for col in range(n_unk):
            piv = None
            for r in range(col, n_unk):
                if (M[r] >> col) & 1:
                    piv = r
                    break
            if piv is None:
                return None
            M[col], M[piv] = M[piv], M[col]
            pv = M[col]
            for r in range(n_unk):
                if r != col and ((M[r] >> col) & 1):
                    M[r] ^= pv
        sol_mask = 0
        for r in range(n_unk):
            if (M[r] >> n_unk) & 1:
                sol_mask |= (1 << r)
        return sol_mask

    rng = random.Random(2026)
    xs_aug = [(x | (1 << W)) for x, _ in traces]
    ys = [y for _, y in traces]

    A_rows = []
    b_const = 0
    for bit in range(W):
        y_bits = [(y >> bit) & 1 for y in ys]
        found = None
        for _ in range(1000):
            idxs = rng.sample(range(len(traces)), n_unk)
            rm = [xs_aug[i] | (y_bits[i] << n_unk) for i in idxs]
            sol = solve_gf2(rm)
            if sol is None:
                continue
            bad = 0
            for i in range(len(traces)):
                if ((sol & xs_aug[i]).bit_count() & 1) != y_bits[i]:
                    bad += 1
                    if bad > max_faults:
                        break
            if bad <= max_faults:
                found = sol
                break
        assert found is not None, f"Binary Lattice failed on bit {bit}"
        A_rows.append(found & ((1 << W) - 1))
        if (found >> W) & 1:
            b_const |= (1 << bit)

    # Invert W x W matrix A_rows over GF(2)
    aug = [A_rows[r] | (1 << (W + r)) for r in range(W)]
    for col in range(W):
        piv = next(r for r in range(col, W) if (aug[r] >> col) & 1)
        aug[col], aug[piv] = aug[piv], aug[col]
        for r in range(W):
            if r != col and ((aug[r] >> col) & 1):
                aug[r] ^= aug[col]
    A_inv = [aug[r] >> W for r in range(W)]

    hex_w = (W + 3) // 4
    out = []
    for y in capture:
        yb = y ^ b_const
        x = 0
        for r in range(W):
            if (A_inv[r] & yb).bit_count() & 1:
                x |= (1 << r)
        out.append(f"{x:0{hex_w}x}")
    return ",".join(out)

@register("Mosaic of Salt: Damaged Tesserae")
def solve_mosaic_of_salt(rec):
    from PIL import Image
    card = json.loads(rec["files"]["mural-card.json"])
    N = card["size"]
    anchor = card["anchor"]
    thresh = card["threshold"]

    tids = []
    # edges[ti][rot][side] where side: 0=Top, 1=Right, 2=Bottom, 3=Left (clockwise)
    edges = []
    is_dark = []
    for fn in sorted(rec["files"]):
        if not fn.startswith("tiles/"):
            continue
        tid = fn.split("/")[-1]
        if tid.endswith(".ppm"):
            tid = tid[:-4]
        arr = np.array(Image.open(io.BytesIO(rec["files"][fn])), dtype=np.int32)
        tids.append(tid)
        t_edges = []
        t_dark = []
        for k in range(4):
            rot_arr = np.rot90(arr, -k)  # k clockwise quarter turns
            e0 = rot_arr[0, 1:-1]        # Top: L -> R
            e1 = rot_arr[1:-1, -1]       # Right: T -> B
            e2 = rot_arr[-1, -2:0:-1]    # Bottom: R -> L
            e3 = rot_arr[-2:0:-1, 0]     # Left: B -> T
            es = [e0, e1, e2, e3]
            t_edges.append(es)
            t_dark.append([bool(np.all(e <= 6)) for e in es])
        edges.append(t_edges)
        is_dark.append(t_dark)

    T = len(tids)
    assert T == N * N
    anchor_idx = tids.index(anchor)

    # Precompute valid right-neighbors and bottom-neighbors for each (ti, rot)
    # Only interior (non-dark) edges can meet interior edges
    # States are s = ti * 4 + rot (0..4T-1)
    # Wait: classify each (ti, rot) by its 4-bit dark mask (bit 0=T, 1=R, 2=B, 3=L)
    # For cell (r, c), required dark mask is:
    def req_dark(r, c):
        return (
            (1 if r == 0 else 0)
            | (2 if c == N - 1 else 0)
            | (4 if r == N - 1 else 0)
            | (8 if c == 0 else 0)
        )

    dark_mask = [0] * (4 * T)
    by_dark = defaultdict(list)
    for ti in range(T):
        for k in range(4):
            dm = sum((1 << side) for side in range(4) if is_dark[ti][k][side])
            s = ti * 4 + k
            dark_mask[s] = dm
            by_dark[dm].append(s)

    # Precompute right compatibility (s1's Right vs s2's Left reversed) and down compatibility (s1's Bottom vs s2's Top reversed)
    # Only for non-dark matching edges and distinct tiles!
    right_ok = [set() for _ in range(4 * T)]
    down_ok = [set() for _ in range(4 * T)]

    # Vectorize edge distances!
    all_R = np.array([edges[ti][k][1].reshape(-1) for ti in range(T) for k in range(4)], dtype=np.int32)
    all_L_rev = np.array([edges[ti][k][3][::-1].reshape(-1) for ti in range(T) for k in range(4)], dtype=np.int32)
    all_B = np.array([edges[ti][k][2].reshape(-1) for ti in range(T) for k in range(4)], dtype=np.int32)
    all_T_rev = np.array([edges[ti][k][0][::-1].reshape(-1) for ti in range(T) for k in range(4)], dtype=np.int32)

    for s1 in range(4 * T):
        ti1 = s1 // 4
        if not (dark_mask[s1] & 2):  # Right is not dark
            dists = np.sum(np.abs(all_L_rev - all_R[s1]), axis=1)
            for s2 in np.where(dists <= thresh)[0].tolist():
                if (s2 // 4) != ti1 and not (dark_mask[s2] & 8):
                    right_ok[s1].add(s2)
        if not (dark_mask[s1] & 4):  # Bottom is not dark
            dists = np.sum(np.abs(all_T_rev - all_B[s1]), axis=1)
            for s2 in np.where(dists <= thresh)[0].tolist():
                if (s2 // 4) != ti1 and not (dark_mask[s2] & 1):
                    down_ok[s1].add(s2)

    # Precompute candidate lists per (r, c) filtered by dark mask
    cell_base = [[set(by_dark[req_dark(r, c)]) for c in range(N)] for r in range(N)]
    cell_base[0][0] = {s for s in cell_base[0][0] if s // 4 == anchor_idx}
    assert len(cell_base[0][0]) == 1

    grid = [[-1] * N for _ in range(N)]
    used_tile = [False] * T

    # Backtrack row-major with forward compatibility filtering
    def solve(pos):
        if pos == N * N:
            return True
        r, c = divmod(pos, N)
        cands = cell_base[r][c]
        if c > 0:
            cands = cands & right_ok[grid[r][c - 1]]
        if r > 0:
            cands = cands & down_ok[grid[r - 1][c]]
        for s in cands:
            ti = s // 4
            if used_tile[ti]:
                continue
            grid[r][c] = s
            used_tile[ti] = True
            if solve(pos + 1):
                return True
            used_tile[ti] = False
            grid[r][c] = -1
        return False

    assert solve(0), "Mosaic of Salt: backtracking found no solution"
    out = []
    for r in range(N):
        for c in range(N):
            s = grid[r][c]
            out.append(f"{tids[s // 4]}:{s % 4}")
    return ",".join(out)

@register("Prism Matrix")
def solve_prism_matrix(rec):
    import random
    cal = json.loads(rec["files"]["calibration.json"])
    cap = json.loads(rec["files"]["capture.json"])
    p = cal["modulus"]
    labels = cal["channel_labels"]
    dim = len(labels[0]["canonical"])

    # 1. Recover export permutation: perm[exp_idx] = canon_idx
    perm = []
    for ei in range(dim):
        scores = [
            sum(1 for lb in labels if lb["exported"][ei] == lb["canonical"][ci])
            for ci in range(dim)
        ]
        perm.append(int(np.argmax(scores)))
    assert sorted(perm) == list(range(dim))
    bad_lbl = sum(
        1 for lb in labels
        if any(lb["exported"][ei] != lb["canonical"][perm[ei]] for ei in range(dim))
    )
    assert bad_lbl == cal["label_faults"]

    def unperm(v):
        out = [0] * dim
        for ei, val in enumerate(v):
            out[perm[ei]] = val
        return out

    samples = [(s["id"], s["stimulus"], unperm(s["exported"])) for s in cal["samples"]]
    n_faults = cal["sample_faults"]

    def solve_mod_matrix(M_in, Y_in, mod):
        n = len(M_in)
        k = len(Y_in[0])
        M = [[v % mod for v in M_in[r]] + [v % mod for v in Y_in[r]] for r in range(n)]
        for col in range(n):
            piv = None
            for r in range(col, n):
                if M[r][col] % mod != 0:
                    piv = r
                    break
            if piv is None:
                return None
            M[col], M[piv] = M[piv], M[col]
            inv = pow(M[col][col], -1, mod)
            M[col] = [(v * inv) % mod for v in M[col]]
            for r in range(n):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    M[r] = [(M[r][c] - fac * M[col][c]) % mod for c in range(n + k)]
        return [M[r][n:] for r in range(n)]

    rng = random.Random(555)
    A_mat = b_vec = bad_ids = None
    for _ in range(2000):
        samp = rng.sample(samples, dim + 1)
        X = [s[1] + [1] for s in samp]
        Y = [s[2] for s in samp]
        W = solve_mod_matrix(X, Y, p)  # (dim+1) x dim; row j of A is column j of W[:dim]
        if W is None:
            continue
        A_cand = [[W[c][r] for c in range(dim)] for r in range(dim)]
        b_cand = W[dim]
        bad = []
        for sid, x, y in samples:
            pred = [(sum(A_cand[r][c] * x[c] for c in range(dim)) + b_cand[r]) % p for r in range(dim)]
            if pred != y:
                bad.append(sid)
        if len(bad) == n_faults:
            A_mat, b_vec, bad_ids = A_cand, b_cand, sorted(bad)
            break
    assert A_mat is not None, "Prism Matrix: RANSAC failed"

    # Invert A_mat mod p
    I_mat = [[1 if r == c else 0 for c in range(dim)] for r in range(dim)]
    A_inv = solve_mod_matrix(A_mat, I_mat, p)
    assert A_inv is not None

    alpha = cap["alphabet"]
    prev = cap["initial_feedback"]
    chars = []
    for blk_exp in cap["blocks"]:
        blk = unperm(blk_exp)
        yb = [(blk[i] - b_vec[i]) % p for i in range(dim)]
        inp = [sum(A_inv[r][c] * yb[c] for c in range(dim)) % p for r in range(dim)]
        pt = [(inp[i] - prev[i]) % p for i in range(dim)]
        for sym in pt:
            chars.append(alpha[sym])
        prev = blk
    msg = "".join(chars)
    assert (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == cap["crc32"]
    return f"{msg}|{','.join(bad_ids)}"

@register("Quiet Carrier: Overlapping Frames")
def solve_quiet_carrier(rec):
    cfg = json.loads(rec["files"]["receiver.json"])
    pilot = np.frombuffer(rec["files"]["pilot.i16"], dtype="<i2").astype(np.int64)
    cap = np.frombuffer(rec["files"]["capture.i16"], dtype="<i2").astype(np.int64)

    # Infer base and extra_period from pilot sign run-lengths
    signs = np.sign(pilot)
    rls = []
    cur = signs[0]; cnt = 1
    for s in signs[1:]:
        if s == cur:
            cnt += 1
        else:
            rls.append(cnt)
            cur = s; cnt = 1
    rls.append(cnt)
    base = min(rls)
    extra_idx = [i + 1 for i, L in enumerate(rls) if L == base + 1]
    extra_period = extra_idx[0]
    assert base in cfg["base_candidates"] and extra_period in cfg["extra_period_candidates"]

    codes = np.array(cfg["chip_candidates"], dtype=np.int64)  # (ncodes, 31)
    nchips_per_bit = codes.shape[1]
    sync_bits = np.array([1 if ch == "1" else -1 for ch in cfg["sync"]], dtype=np.int64)
    nsync = len(sync_bits)
    pbytes = cfg["payload_bytes"]
    nnib = pbytes * 2
    npayload_bits = nnib * 7
    total_bits = nsync + npayload_bits
    total_chips = total_bits * nchips_per_bit

    # Precompute sample start offsets for each chip (0..total_chips)
    chip_lens = np.full(total_chips, base, dtype=np.int64)
    chip_lens[extra_period - 1 :: extra_period] = base + 1
    chip_starts = np.concatenate(([0], np.cumsum(chip_lens)))
    frame_samples = int(chip_starts[-1])

    # Prefix sum of capture for O(1) chip sum extraction!
    csum = np.concatenate(([0], np.cumsum(cap)))
    smin, smax = cfg["start_interval"]
    sync_chip_starts = chip_starts[: nsync * nchips_per_bit]
    sync_chip_ends = chip_starts[1 : nsync * nchips_per_bit + 1]

    # Collect top candidate (st, code_idx, pol) matching sync
    candidates = []
    for st in range(smin, min(smax + 1, len(cap) - frame_samples + 1)):
        sc_vals = (csum[st + sync_chip_ends] - csum[st + sync_chip_starts]).reshape(nsync, nchips_per_bit)
        # corr[bit, code]
        corr = sc_vals @ codes.T  # (nsync, ncodes)
        # sync match score for each code
        sync_score = sync_bits @ np.sign(corr)  # (ncodes,)
        for ci in range(codes.shape[0]):
            sc = int(sync_score[ci])
            if abs(sc) >= nsync - 2:
                pol = 1 if sc > 0 else -1
                candidates.append((abs(sc), abs(int(sync_bits @ corr[:, ci])), st, ci, pol))

    candidates.sort(reverse=True)
    pay_chip_starts = chip_starts[nsync * nchips_per_bit : total_chips]
    pay_chip_ends = chip_starts[nsync * nchips_per_bit + 1 : total_chips + 1]

    for _, _, st, ci, pol in candidates:
        code = codes[ci]
        pc_vals = (csum[st + pay_chip_ends] - csum[st + pay_chip_starts]).reshape(npayload_bits, nchips_per_bit)
        bit_corr = (pc_vals @ code) * pol
        bits = (bit_corr > 0).astype(np.int64)
        # Deinterleave column-major: 7 rows of nnib bits -> transpose to (nnib, 7)
        cws = bits.reshape(7, nnib).T
        nibbles = []
        for cw in cws:
            b = cw.tolist()
            s1 = b[0] ^ b[2] ^ b[4] ^ b[6]
            s2 = b[1] ^ b[2] ^ b[5] ^ b[6]
            s4 = b[3] ^ b[4] ^ b[5] ^ b[6]
            syn = s1 + 2 * s2 + 4 * s4
            if syn:
                b[syn - 1] ^= 1
            nib = (b[2] << 3) | (b[4] << 2) | (b[5] << 1) | b[6]
            nibbles.append(nib)
        # Pack nibbles into bytes (try high-nibble-first, then low-nibble-first)
        for order in ("hi", "lo"):
            if order == "hi":
                raw = bytes((nibbles[2*i] << 4) | nibbles[2*i+1] for i in range(pbytes))
            else:
                raw = bytes((nibbles[2*i+1] << 4) | nibbles[2*i] for i in range(pbytes))
            msg_b, crc_b = raw[:-4], raw[-4:]
            stored_crc = struct.unpack(">I", crc_b)[0]
            if (zlib.crc32(msg_b) & 0xffffffff) == stored_crc:
                try:
                    return msg_b.decode("ascii")
                except UnicodeDecodeError:
                    pass
    raise RuntimeError("Quiet Carrier: failed to decode genuine frame")

@register("Circular Multiplication")
def solve_circular_multiplication(rec):
    d = json.loads(rec["files"]["observations.json"])
    p = d["p"]
    probes = d["probes"]
    target = d["target"]
    target_sha = d.get("answer_sha256")
    N = len(probes[0][0])

    def solve_mod_mat(A_in, B_in, mod):
        n = len(A_in)
        k = len(B_in[0])
        M = [[v % mod for v in A_in[r]] + [v % mod for v in B_in[r]] for r in range(n)]
        for col in range(n):
            piv = None
            for r in range(col, n):
                if M[r][col] % mod != 0:
                    piv = r
                    break
            if piv is None:
                return None
            M[col], M[piv] = M[piv], M[col]
            inv = pow(M[col][col], -1, mod)
            M[col] = [(v * inv) % mod for v in M[col]]
            for r in range(n):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    M[r] = [(M[r][c] - fac * M[col][c]) % mod for c in range(n + k)]
        return [M[r][n:] for r in range(n)]

    # Solve circulant kernel h from first invertible probe (and verify against majority of probes)
    h = None
    for x, y in probes:
        C_x = [[x[(r - c) % N] for c in range(N)] for r in range(N)]
        sol = solve_mod_mat(C_x, [[v] for v in y], p)
        if sol is None:
            continue
        hc = [row[0] for row in sol]
        ok_cnt = 0
        for px, py in probes:
            pred = [sum(hc[j] * px[(r - j) % N] for j in range(N)) % p for r in range(N)]
            if pred == py:
                ok_cnt += 1
        if ok_cnt >= len(probes) // 2:
            h = hc
            break
    assert h is not None, "Circular Multiplication: could not solve kernel"

    # Build circulant matrix of h and invert it
    C_h = [[h[(r - c) % N] for c in range(N)] for r in range(N)]
    I_n = [[1 if r == c else 0 for c in range(N)] for r in range(N)]
    C_inv = solve_mod_mat(C_h, I_n, p)
    assert C_inv is not None

    out = bytearray()
    for y in target:
        x = [sum(C_inv[r][c] * y[c] for c in range(N)) % p for r in range(N)]
        out.extend(x)
    while out and out[-1] == 0:
        out.pop()
    ans = out.decode("ascii")
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans

@register("Rotated Bit Bus")
def solve_rotated_bit_bus(rec):
    d = json.loads(rec["files"]["observations.json"])
    probes = d["probes"]
    target = d["target"]
    target_sha = d.get("answer_sha256")
    n_p = len(probes)

    # For each output bit j, find (input bit i, xor_mask m) maximizing agreement
    bit_map = []
    for j in range(32):
        best = (-1, -1, -1)
        for i in range(32):
            same = sum(1 for x, y in probes if ((x >> i) & 1) == ((y >> j) & 1))
            if same > best[0]:
                best = (same, i, 0)
            if (n_p - same) > best[0]:
                best = (n_p - same, i, 1)
        bit_map.append((best[1], best[2]))
    assert sorted(i for i, _ in bit_map) == list(range(32))

    out = bytearray()
    for y in target:
        x = 0
        for j, (i, m) in enumerate(bit_map):
            if (((y >> j) & 1) ^ m):
                x |= (1 << i)
        out.extend(struct.pack("<I", x))
    ans = out.decode("ascii")
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans

@register("Sealed Cargo")
def solve_sealed_cargo(rec):
    d = json.loads(rec["files"]["cargo.json"])
    weights = d["weights"]
    cap = d["capacity"]
    incomp = d["incompatibilities"]
    n = len(weights)
    incomp_mask = [0] * n
    for u, v in incomp:
        incomp_mask[u] |= (1 << v)
        incomp_mask[v] |= (1 << u)

    # Precompute all valid non-empty container masks, grouped by their lowest set bit
    valid_by_lsb = [[] for _ in range(n)]
    full = (1 << n) - 1
    valid_w = [0] * (1 << n)
    valid_ok = [False] * (1 << n)
    valid_ok[0] = True
    for m in range(1, 1 << n):
        lsb = (m & -m).bit_length() - 1
        prev = m ^ (1 << lsb)
        if valid_ok[prev] and (prev & incomp_mask[lsb]) == 0 and valid_w[prev] + weights[lsb] <= cap:
            valid_ok[m] = True
            valid_w[m] = valid_w[prev] + weights[lsb]
            valid_by_lsb[lsb].append(m)

    # Top-down memoized DP for minimum container count
    memo = {0: 0}
    def dp(rem):
        if rem in memo:
            return memo[rem]
        lsb = (rem & -rem).bit_length() - 1
        best = n + 1
        for sub in valid_by_lsb[lsb]:
            if (sub & rem) == sub:
                c = 1 + dp(rem ^ sub)
                if c < best:
                    best = c
                    if best == 1:
                        break
        memo[rem] = best
        return best

    opt = dp(full)
    # Reconstruct lexicographically smallest sorted list of sorted containers
    def mask_to_tuple(m):
        return tuple(i for i in range(n) if (m >> i) & 1)

    rem = full
    containers = []
    while rem:
        lsb = (rem & -rem).bit_length() - 1
        target = dp(rem) - 1
        best_tup = None
        best_sub = None
        for sub in valid_by_lsb[lsb]:
            if (sub & rem) == sub and dp(rem ^ sub) == target:
                tup = mask_to_tuple(sub)
                if best_tup is None or tup < best_tup:
                    best_tup = tup
                    best_sub = sub
        containers.append(best_tup)
        rem ^= best_sub
    assert len(containers) == opt
    return f"{opt}|{';'.join(','.join(map(str, c)) for c in containers)}"

@register("Twofold Inventory")
def solve_twofold_inventory(rec):
    d = json.loads(rec["files"]["inventory.json"])
    items = d["items"]
    t_mass = d["total_mass"]
    t_flux = d["total_flux"]
    ccounts = d["class_counts"]
    n_cls = len(ccounts)
    by_cls = [[] for _ in range(n_cls)]
    for it in items:
        by_cls[it["class"]].append(it)

    # Precompute combinations per class: list of (mass, flux, tuple_of_ids)
    cls_combos = []
    for c in range(n_cls):
        arr = []
        for comb in itertools.combinations(by_cls[c], ccounts[c]):
            arr.append((
                sum(x["mass"] for x in comb),
                sum(x["flux"] for x in comb),
                tuple(x["id"] for x in comb),
            ))
        cls_combos.append(arr)

    # Split classes into two groups minimizing total states in group1 + group2
    best_split = None
    for mask in range(1, (1 << n_cls) - 1):
        g1 = [c for c in range(n_cls) if (mask >> c) & 1]
        g2 = [c for c in range(n_cls) if not ((mask >> c) & 1)]
        p1 = math.prod(len(cls_combos[c]) for c in g1)
        p2 = math.prod(len(cls_combos[c]) for c in g2)
        if best_split is None or p1 + p2 < best_split[0]:
            best_split = (p1 + p2, g1, g2)
    _, g1, g2 = best_split

    # Build table for g1
    tbl = {}
    for prod in itertools.product(*(cls_combos[c] for c in g1)):
        m = sum(x[0] for x in prod)
        fl = sum(x[1] for x in prod)
        ids = tuple(i for x in prod for i in x[2])
        tbl[(m, fl)] = ids

    # Search g2
    for prod in itertools.product(*(cls_combos[c] for c in g2)):
        m = sum(x[0] for x in prod)
        fl = sum(x[1] for x in prod)
        key = (t_mass - m, t_flux - fl)
        if key in tbl:
            all_ids = sorted(tbl[key] + tuple(i for x in prod for i in x[2]))
            return ",".join(all_ids)
    raise RuntimeError("Twofold Inventory: no subset found")

@register("Causal Order")
def solve_causal_order(rec):
    import z3
    d = json.loads(rec["files"]["chronology.json"])
    events = d["events"]
    n = len(events)
    pos = {e: z3.Int(f"p_{i}") for i, e in enumerate(events)}
    s = z3.Solver()
    for p in pos.values():
        s.add(p >= 0, p < n)
    s.add(z3.Distinct(*pos.values()))
    for a, b in d["precedence"]:
        s.add(pos[a] < pos[b])
    for g in d["groups"]:
        ms = sorted(g["members"])
        s.add(z3.Sum([pos[m] for m in ms]) == g["slot_sum"])
        s.add(z3.Sum([(rank + 1) * pos[m] for rank, m in enumerate(ms)]) == g["weighted"])

    target_crc = d["order_crc32"]
    while s.check() == z3.sat:
        m = s.model()
        order = [None] * n
        block = []
        for e in events:
            v = m[pos[e]].as_long()
            order[v] = e
            block.append(pos[e] != v)
        ans = ",".join(order)
        if (zlib.crc32(ans.encode("ascii")) & 0xffffffff) == target_crc:
            return ans
        s.add(z3.Or(block))
    raise RuntimeError("Causal Order: no CRC-matching chronology found")

@register("Red Dispatch: Shared Rig")
def solve_red_dispatch(rec):
    from scipy.optimize import milp, LinearConstraint, Bounds
    d = json.loads(rec["files"]["schedule.json"])
    jobs = d["jobs"]
    crews = d["crews"]
    fees = d["fees"]
    init_tr = d["initial_travel"]
    tr_time = d["transfer_time"]
    tr_fee = d["transfer_fee"]
    tr_chg = d["travel_charge"]
    nc = len(crews)
    nj = len(jobs)

    # Generate all feasible (crew_idx, j1, j2, cost, rig_ticks)
    opts = []
    all_rig_ticks = set()
    for c in range(nc):
        ready = crews[c]["ready"]
        for j1 in range(nj):
            f1_fee = fees[c][j1]
            if f1_fee is None:
                continue
            s1 = max(jobs[j1]["earliest"], ready + init_tr[c][j1])
            fin1 = s1 + jobs[j1]["duration"]
            if fin1 > jobs[j1]["latest_finish"]:
                continue
            t1 = list(range(s1, fin1)) if jobs[j1]["equipment"] else []
            for j2 in range(nj):
                if j2 == j1:
                    continue
                f2_fee = fees[c][j2]
                if f2_fee is None:
                    continue
                s2 = max(jobs[j2]["earliest"], fin1 + tr_time[j1][j2])
                fin2 = s2 + jobs[j2]["duration"]
                if fin2 > jobs[j2]["latest_finish"]:
                    continue
                t2 = list(range(s2, fin2)) if jobs[j2]["equipment"] else []
                rt = t1 + t2
                all_rig_ticks.update(rt)
                cost = f1_fee + f2_fee + tr_fee[j1][j2] + init_tr[c][j1] * tr_chg
                opts.append((c, j1, j2, cost, rt))

    nvars = len(opts)
    ticks_list = sorted(all_rig_ticks)
    tick_to_idx = {t: i for i, t in enumerate(ticks_list)}
    nt = len(ticks_list)

    # Constraints:
    # nc rows: each crew picks 1 option (== 1)
    # nj rows: each job covered once (== 1)
    # nt rows: each rig tick used <= 1
    A = np.zeros((nc + nj + nt, nvars), dtype=float)
    lb = np.zeros(nc + nj + nt, dtype=float)
    ub = np.ones(nc + nj + nt, dtype=float)
    lb[: nc + nj] = 1.0  # equality for crews and jobs
    c_obj = np.array([o[3] for o in opts], dtype=float)

    for vi, (c, j1, j2, cost, rt) in enumerate(opts):
        A[c, vi] = 1.0
        A[nc + j1, vi] = 1.0
        A[nc + j2, vi] = 1.0
        for t in rt:
            A[nc + nj + tick_to_idx[t], vi] = 1.0

    res = milp(
        c=c_obj,
        integrality=np.ones(nvars),
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(A, lb, ub),
    )
    assert res.success, f"Red Dispatch MILP failed: {res.message}"
    opt_cost = int(round(res.fun))

    # Enumerate all optimal solutions using MILP cuts to break ties lexicographically in crew ID order
    crew_order = sorted(range(nc), key=lambda c: crews[c]["id"])
    A_ext = np.vstack([A, c_obj.reshape(1, -1)])
    lb_ext = np.append(lb, -np.inf)
    ub_ext = np.append(ub, float(opt_cost) + 1e-6)

    best_vec = None
    best_assign = None
    cuts_A = []
    cuts_ub = []
    while True:
        if cuts_A:
            A_cur = np.vstack([A_ext] + cuts_A)
            lb_cur = np.concatenate([lb_ext, np.full(len(cuts_A), -np.inf)])
            ub_cur = np.concatenate([ub_ext, np.array(cuts_ub, dtype=float)])
        else:
            A_cur, lb_cur, ub_cur = A_ext, lb_ext, ub_ext
        r2 = milp(
            c=np.zeros(nvars),
            integrality=np.ones(nvars),
            bounds=Bounds(0, 1),
            constraints=LinearConstraint(A_cur, lb_cur, ub_cur),
        )
        if not r2.success:
            break
        chosen = [vi for vi in range(nvars) if r2.x[vi] > 0.5]
        by_crew = {opts[vi][0]: (jobs[opts[vi][1]]["id"], jobs[opts[vi][2]]["id"]) for vi in chosen}
        vec = tuple(by_crew[c] for c in crew_order)
        if best_vec is None or vec < best_vec:
            best_vec = vec
            best_assign = by_crew
        # No-good cut: sum_{vi in chosen} x[vi] <= len(chosen) - 1
        cut = np.zeros((1, nvars), dtype=float)
        for vi in chosen:
            cut[0, vi] = 1.0
        cuts_A.append(cut)
        cuts_ub.append(len(chosen) - 1)

    parts = [f"{crews[c]['id']}:{best_assign[c][0]}>{best_assign[c][1]}" for c in crew_order]
    return f"{'|'.join(parts)}|{opt_cost}"

@register("Projection Calc")
def solve_projection_calc(rec):
    from scipy.optimize import milp, LinearConstraint, Bounds
    d = json.loads(rec["files"]["projection.json"])
    W, H = d["width"], d["height"]
    max_c = d["max_cell"]
    rtot = d["row_totals"]
    ctot = d["column_totals"]
    meas = d["measurements"]
    n_faults = d["faults"]
    N = W * H
    M_cnt = len(meas)
    nvars = N + M_cnt  # x[0..N-1] in [0, max_c], f[0..M_cnt-1] in {0, 1}

    rows_A = []
    lb = []
    ub = []
    # Row totals
    for r in range(H):
        row = np.zeros(nvars)
        for c in range(W):
            row[r * W + c] = 1.0
        rows_A.append(row); lb.append(float(rtot[r])); ub.append(float(rtot[r]))
    # Column totals
    for c in range(W):
        row = np.zeros(nvars)
        for r in range(H):
            row[r * W + c] = 1.0
        rows_A.append(row); lb.append(float(ctot[c])); ub.append(float(ctot[c]))
    # Fault count <= n_faults (minimize sum(f) or exact)
    row = np.zeros(nvars)
    row[N:] = 1.0
    rows_A.append(row); lb.append(0.0); ub.append(float(n_faults))

    # Big-M measurement constraints
    for k, m in enumerate(meas):
        msk = np.array(m["mask"], dtype=float)
        rd = float(m["reading"])
        bigM = float(np.sum(np.abs(msk)) * max_c + abs(rd) + 10)
        # msk @ x - bigM * f_k <= rd
        r1 = np.zeros(nvars); r1[:N] = msk; r1[N + k] = -bigM
        rows_A.append(r1); lb.append(-np.inf); ub.append(rd)
        # msk @ x + bigM * f_k >= rd
        r2 = np.zeros(nvars); r2[:N] = msk; r2[N + k] = bigM
        rows_A.append(r2); lb.append(rd); ub.append(np.inf)

    c_obj = np.zeros(nvars)
    c_obj[N:] = 1.0
    b_lo = np.zeros(nvars)
    b_hi = np.concatenate([np.full(N, float(max_c)), np.ones(M_cnt)])

    res = milp(
        c=c_obj,
        integrality=np.ones(nvars),
        bounds=Bounds(b_lo, b_hi),
        constraints=LinearConstraint(np.vstack(rows_A), lb, ub),
    )
    assert res.success, f"Projection Calc MILP failed: {res.message}"
    grid = [int(round(res.x[i])) for i in range(N)]
    bad_ids = []
    for m in meas:
        dot = sum(a * b for a, b in zip(m["mask"], grid))
        if dot != m["reading"]:
            bad_ids.append(m["id"])
    assert len(bad_ids) == n_faults, f"Expected {n_faults} faults, got {len(bad_ids)}"
    bad_ids.sort()
    return f"{''.join(map(str, grid))}|{','.join(bad_ids)}"

@register("The Twelve Notices")
def solve_twelve_notices(rec):
    from collections import Counter
    d = json.loads(rec["files"]["observations.json"])
    P = 10007
    cal_by_clk = defaultdict(list)
    for clk, g, loc in d["calibration"]:
        cal_by_clk[clk].append((g, loc))

    clk_params = {}
    for clk, pts in cal_by_clk.items():
        best = (-1, None)
        for sc in range(2, 8):
            cnt = Counter((loc - sc * g) % P for g, loc in pts)
            bias, freq = cnt.most_common(1)[0]
            if freq > best[0]:
                best = (freq, (sc, bias))
        clk_params[clk] = best[1]

    ev_ticks = defaultdict(Counter)
    for clk, eid, loc in d["logs"]:
        sc, bias = clk_params[clk]
        g = ((loc - bias) * pow(sc, -1, P)) % P
        ev_ticks[eid][g] += 1

    real_events = []
    for eid, cnt in ev_ticks.items():
        t, freq = cnt.most_common(1)[0]
        if freq >= 2 and 1000 <= t <= 4000:
            real_events.append((t, eid))
    real_events.sort()
    ans = ",".join(eid for _, eid in real_events)
    if "answer_sha256" in d:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == d["answer_sha256"]
    return ans

@register("Triangular Function")
def solve_triangular_function(rec):
    d = json.loads(rec["files"]["observations.json"])
    W = d["width"]
    probes = d["probes"]
    target = d["target"]
    target_sha = d.get("answer_sha256")
    n_p = len(probes)
    xs = [p[0] for p in probes]
    ys = [p[1] for p in probes]

    # Recover bit-by-bit: (lin_mask over bits 0..i-1, const, pair (p, q) or None)
    rules = []
    for i in range(W):
        # Build augmented linear basis of size i+1 (bits 0..i-1 + bit i for const 1)
        m = i + 1
        row_vecs = [(x & ((1 << i) - 1)) | (1 << i) for x in xs]
        # Select m linearly independent probes and invert their m x m GF(2) matrix
        piv_idxs = []
        basis = []  # reduced echelon rows for independence test
        piv_cols = []
        for idx, rv in enumerate(row_vecs):
            v = rv
            for b_row, pcol in zip(basis, piv_cols):
                if (v >> pcol) & 1:
                    v ^= b_row
            if v:
                pcol = (v & -v).bit_length() - 1
                basis.append(v)
                piv_cols.append(pcol)
                piv_idxs.append(idx)
                if len(piv_idxs) == m:
                    break
        assert len(piv_idxs) == m

        # Invert the m x m matrix M_sel over GF(2)
        aug = [row_vecs[idx] | (1 << (m + r)) for r, idx in enumerate(piv_idxs)]
        for col in range(m):
            piv = next(r for r in range(col, m) if (aug[r] >> col) & 1)
            aug[col], aug[piv] = aug[piv], aug[col]
            for r in range(m):
                if r != col and ((aug[r] >> col) & 1):
                    aug[r] ^= aug[col]
        inv_rows = [aug[r] >> m for r in range(m)]  # inv_rows[c] has bits for which piv_idxs contribute to coeff c

        base_z = [((ys[k] >> i) ^ (xs[k] >> i)) & 1 for k in range(n_p)]
        pair_cands = [None] if i < 2 else [(p, q) for p in range(i) for q in range(p + 1, i)]
        found = None
        for pq in pair_cands:
            if pq is None:
                z = base_z
            else:
                p_b, q_b = pq
                z = [base_z[k] ^ (((xs[k] >> p_b) & (xs[k] >> q_b)) & 1) for k in range(n_p)]
            # Pack z on piv_idxs into an m-bit int
            z_piv = 0
            for r, idx in enumerate(piv_idxs):
                if z[idx]:
                    z_piv |= (1 << r)
            coeff_mask = 0
            for c in range(m):
                if (inv_rows[c] & z_piv).bit_count() & 1:
                    coeff_mask |= (1 << c)
            # Verify on all probes
            if all(((coeff_mask & row_vecs[k]).bit_count() & 1) == z[k] for k in range(n_p)):
                lin_mask = coeff_mask & ((1 << i) - 1)
                const_b = (coeff_mask >> i) & 1
                found = (lin_mask, const_b, pq)
                break
        assert found is not None, f"Triangular Function failed on bit {i}"
        rules.append(found)

    # Invert each target word bit-by-bit
    nbytes = W // 8
    out = bytearray()
    for y in target:
        x = 0
        for i in range(W):
            lin_mask, const_b, pq = rules[i]
            quad = ((x >> pq[0]) & (x >> pq[1]) & 1) if pq is not None else 0
            xi = ((y >> i) & 1) ^ const_b ^ ((x & lin_mask).bit_count() & 1) ^ quad
            if xi:
                x |= (1 << i)
        out.extend(x.to_bytes(nbytes, "little"))
    while out and out[-1] == 0:
        out.pop()
    ans = out.decode("ascii")
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans

@register("Network Projection")
def solve_network_projection(rec):
    import random
    d = json.loads(rec["files"]["network.json"])
    nodes = d["nodes"]
    N = len(nodes)
    lcal = d["label_calibration"]
    ptests = d["probe_tests"]
    max_corr = d["max_corrupt_per_channel"]

    # 1. Recover export permutation: perm[exp_slot] = canonical_idx
    perm = []
    for ei in range(N):
        scores = [sum(1 for canon, exp in lcal if exp[ei] == canon[ci]) for ci in range(N)]
        perm.append(int(np.argmax(scores)))
    assert sorted(perm) == list(range(N))

    # Build probe matrix X (T x N) and canonical Y (T x N)
    T = len(ptests)
    X = np.array([pt["probe"] for pt in ptests], dtype=np.int64)
    Y = np.zeros((T, N), dtype=np.int64)
    for ti, pt in enumerate(ptests):
        for ei, val in enumerate(pt["measured"]):
            Y[ti, perm[ei]] = val

    # 2. RANSAC per canonical node u (N-1 binary unknowns since A[u,u]=0)
    rng = random.Random(404)
    adj = np.zeros((N, N), dtype=np.int64)
    for u in range(N):
        cols = [v for v in range(N) if v != u]
        Xu = X[:, cols]
        yu = Y[:, u]
        found = None
        for _ in range(1000):
            idxs = rng.sample(range(T), N - 1)
            A = Xu[idxs].astype(np.float64)
            if abs(np.linalg.det(A)) < 1e-6:
                continue
            sol = np.linalg.solve(A, yu[idxs].astype(np.float64))
            cand = [int(round(v)) for v in sol]
            if any(abs(v - c) > 1e-4 or c not in (0, 1) for v, c in zip(sol, cand)):
                continue
            pred = Xu @ np.array(cand, dtype=np.int64)
            if int(np.sum(pred != yu)) <= max_corr:
                found = cand
                break
        assert found is not None, f"Network Projection failed on node {u}"
        for idx_c, v in enumerate(cols):
            adj[u, v] = found[idx_c]

    assert np.array_equal(adj, adj.T), "Adjacency matrix not symmetric!"
    edges = []
    for u in range(N):
        for v in range(u + 1, N):
            if adj[u, v]:
                a, b = sorted((nodes[u], nodes[v]))
                edges.append(f"{a}>{b}")
    edges.sort()
    return f"{','.join(edges)}|{','.join(map(str, perm))}"

@register("Anonymous Erasure Rows")
def solve_anonymous_erasure_rows(rec):
    d = json.loads(rec["files"]["observations.json"])
    p = d["p"]
    lane_x = {lane: x for lane, x in d["lane_calibration"]}
    stripes = defaultdict(list)
    for st, lane, val in d["packets"]:
        stripes[st].append((lane_x[lane], val))
    target_sha = d.get("answer_sha256")
    deg_plus_1 = 6

    def solve_poly(pts, k):
        M = [[pow(pts[r][0], c, p) for c in range(k)] + [pts[r][1] % p] for r in range(k)]
        for col in range(k):
            piv = next(r for r in range(col, k) if M[r][col] % p != 0)
            M[col], M[piv] = M[piv], M[col]
            inv = pow(M[col][col], -1, p)
            M[col] = [(v * inv) % p for v in M[col]]
            for r in range(k):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    M[r] = [(M[r][c] - fac * M[col][c]) % p for c in range(k + 1)]
        return [M[r][k] for r in range(k)]

    out = bytearray()
    for st in sorted(stripes):
        pts = stripes[st]
        cs = solve_poly(pts[:deg_plus_1], deg_plus_1)
        # Verify remaining points
        for x, y in pts[deg_plus_1:]:
            ev = 0
            for c in reversed(cs):
                ev = (ev * x + c) % p
            assert ev == y % p
        out.extend(cs)
    ans = out.decode("ascii")
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans

@register("Weighted Syntax")
def solve_weighted_syntax(rec):
    d = json.loads(rec["files"]["parse.json"])
    syms = d["symbols"]
    terms = d["terminals"]
    leaf_costs = d["leaf_costs"]
    rules = d["rules"]
    root = d["root"]
    n = len(terms)

    # dp[(i, j)][sym] = (cost, tree_str) for span [i, j)
    dp = [[{} for _ in range(n + 1)] for _ in range(n)]
    for i, t in enumerate(terms):
        for sym in syms:
            dp[i][i + 1][sym] = (leaf_costs[sym][t], f"{sym}({t})")

    for length in range(2, n + 1):
        for i in range(n - length + 1):
            j = i + length
            cell = dp[i][j]
            for k in range(i + 1, j):
                left_c = dp[i][k]
                right_c = dp[k][j]
                for par, L, R, rcost in rules:
                    if L in left_c and R in right_c:
                        lc, lt = left_c[L]
                        rc, rt = right_c[R]
                        cand = (lc + rc + rcost, f"{par}({lt},{rt})")
                        if par not in cell or cand < cell[par]:
                            cell[par] = cand
    opt_cost, opt_tree = dp[0][n][root]
    return f"{opt_cost}|{opt_tree}"

@register("Hidden Dendrite")
def solve_hidden_dendrite(rec):
    from collections import Counter
    d = json.loads(rec["files"]["echo-ranges.json"])
    leaves = sorted(d["leaves"])
    votes = defaultdict(Counter)
    for u, v, h in d["replicates"]:
        a, b = (u, v) if u < v else (v, u)
        votes[(a, b)][h] += 1

    dist = {}
    for pair, cnt in votes.items():
        h, freq = cnt.most_common(1)[0]
        dist[pair] = h

    # Group pairs by height in increasing order and merge clusters
    by_h = defaultdict(list)
    for (a, b), h in dist.items():
        by_h[h].append((a, b))

    # Maintain current cluster for each leaf
    cluster = {leaf: frozenset([leaf]) for leaf in leaves}
    merges = []
    for h in sorted(by_h):
        # All pairs at height h should merge exactly two existing clusters
        involved = set()
        for a, b in by_h[h]:
            if cluster[a] != cluster[b]:
                involved.add(cluster[a])
                involved.add(cluster[b])
        assert len(involved) == 2, f"Height {h} merged {len(involved)} clusters"
        c1, c2 = list(involved)
        merged = c1 | c2
        # Verify ultrametric consistency across c1 x c2
        for a in c1:
            for b in c2:
                pair = (a, b) if a < b else (b, a)
                assert dist[pair] == h
        for leaf in merged:
            cluster[leaf] = merged
        merges.append(f"{h}:{','.join(sorted(merged))}")
    assert len(merges) == len(leaves) - 1
    return ";".join(merges)

@register("Last Logbook: Anonymous Media")
def solve_last_logbook(rec):
    from collections import Counter
    amb = json.loads(rec["files"]["amber.json"])
    obs = json.loads(rec["files"]["obsidian.json"])
    hdr = json.loads(rec["files"]["headers.json"])

    # 1. Clock offsets (raw - trusted) per medium
    off_votes = defaultdict(Counter)
    for c in hdr["clock_calibration"]:
        off_votes[c["medium"]][c["raw"] - c["trusted"]] += 1
    off_amb = off_votes["amber"].most_common(1)[0][0]
    off_obs = off_votes["obsidian"].most_common(1)[0][0]

    # Index fragments by corrected timestamp
    amb_by_t = defaultdict(list)
    for f in amb["fragments"]:
        amb_by_t[f["raw_time"] - off_amb].append(f["fragment"])
    obs_by_t = defaultdict(list)
    for f in obs["fragments"]:
        obs_by_t[f["raw_time"] - off_obs].append(f["fragment"])

    # 2. Verify all headers against amber + obsidian fragment pairs first!
    valid_by_digest = {}
    for h in hdr["headers"]:
        t = h["time"]
        a_cands = [f for dt in range(-2, 3) for f in amb_by_t.get(t + dt, [])]
        o_cands = [f for dt in range(-2, 3) for f in obs_by_t.get(t + dt, [])]
        prefix = f"{h['id']}|{h['sequence']}|{h['time']}|"
        suffix = f"|{h['parent']}"
        target = h["digest"]
        found = None
        for af in a_cands:
            for of in o_cands:
                pl = af + of
                if hashlib.sha256((prefix + pl + suffix).encode("utf-8")).hexdigest() == target:
                    found = pl
                    break
            if found is not None:
                break
        if found is not None:
            valid_by_digest[target] = (h, found)

    # 3. Trace genuine chain from terminal back to genesis
    chain = []
    cur = hdr["terminal"]
    while cur != hdr["genesis"]:
        h, pl = valid_by_digest[cur]
        chain.append((h, pl))
        cur = h["parent"]
    chain.reverse()
    assert len(chain) == hdr["records"]
    assert [h["sequence"] for h, _ in chain] == list(range(hdr["records"]))

    ids = [h["id"] for h, _ in chain]
    payloads = [pl for _, pl in chain]
    pl_sha = hashlib.sha256("".join(payloads).encode("utf-8")).hexdigest()
    return f"{','.join(ids)}|{pl_sha}"

@register("Column Cipher")
def solve_column_cipher(rec):
    d = json.loads(rec["files"]["observations.json"])
    probes = d["probes"]
    target = d["target"]
    length = d["length"]
    target_sha = d.get("answer_sha256")
    B = 7

    # Split probes into 7-char blocks
    blocks = []
    for pt, ct in probes:
        assert len(pt) == len(ct) and len(pt) % B == 0
        for i in range(0, len(pt), B):
            blocks.append((pt[i:i+B], ct[i:i+B]))

    # Find for each pt position p, which ct position q gives a consistent bijection
    perm = []  # perm[p] = q
    for p in range(B):
        cands = []
        for q in range(B):
            fmap = {}
            rmap = {}
            ok = True
            for ptb, ctb in blocks:
                a, b = ptb[p], ctb[q]
                if (a in fmap and fmap[a] != b) or (b in rmap and rmap[b] != a):
                    ok = False
                    break
                fmap[a] = b
                rmap[b] = a
            if ok:
                cands.append((q, rmap))
        assert len(cands) == 1, f"Column Cipher pos {p}: cands {[c[0] for c in cands]}"
        perm.append(cands[0])

    # Build unified inverse substitution map across all positions
    inv_sub = {}
    for p, (q, rmap) in enumerate(perm):
        for k, v in rmap.items():
            if k in inv_sub:
                assert inv_sub[k] == v
            inv_sub[k] = v

    out = []
    for i in range(0, len(target), B):
        blk = target[i:i+B]
        for p in range(B):
            q = perm[p][0]
            out.append(inv_sub[blk[q]])
    ans = "".join(out)[:length]
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans

@register("Anonymous Scans")
def solve_anonymous_scans(rec):
    from collections import Counter
    d = json.loads(rec["files"]["clouds.json"])
    gpts = [tuple(p) for p in d["global"]]
    gset = set(gpts)
    m_req = d["matching_points"]

    lin_maps = [
        (axes, signs)
        for axes in itertools.permutations([0, 1, 2])
        for signs in itertools.product((-1, 1), repeat=3)
    ]

    results = []
    for sc in sorted(d["scans"], key=lambda s: s["id"]):
        sid = sc["id"]
        lpts = sc["points"]
        found = None
        for axes, signs in lin_maps:
            a0, a1, a2 = axes
            s0, s1, s2 = signs
            rl = [(s0 * p[a0], s1 * p[a1], s2 * p[a2]) for p in lpts]
            votes = Counter()
            for gx, gy, gz in gpts:
                for lx, ly, lz in rl:
                    votes[(gx - lx, gy - ly, gz - lz)] += 1
            tr, cnt = votes.most_common(1)[0]
            if cnt == m_req:
                # Verify exact set intersection size
                tx, ty, tz = tr
                hits = sum(1 for lx, ly, lz in rl if (lx + tx, ly + ty, lz + tz) in gset)
                if hits == m_req:
                    assert found is None, f"Multiple transforms for {sid}"
                    found = (axes, signs, tr)
        assert found is not None, f"No transform found for {sid}"
        axes, signs, tr = found
        vals = list(axes) + list(signs) + list(tr)
        results.append(f"{sid}:{','.join(map(str, vals))}")
    return ";".join(results)

@register("Serpentine Film")
def solve_serpentine_film(rec):
    d = json.loads(rec["files"]["observations.json"])
    W = d["width"]
    alpha = d["alphabet"]
    target_sha = d.get("answer_sha256")
    grid = {}
    for y, pixels, mx17 in d["rows"]:
        mask = mx17 ^ 17
        row = [px ^ mask for px in pixels]
        if y % 2 == 1:
            row.reverse()
        grid[y] = row
    flat = [val for y in sorted(grid) for val in grid[y]]
    ans = "".join(alpha[flat[idx]] for idx in d["indices"])
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans

@register("Latent Channel")
def solve_latent_channel(rec):
    d = json.loads(rec["files"]["automaton.json"])
    states = d["states"]
    tr = d["transition_cost"]
    em = d["emission_cost"]
    start = d["start"]
    term = d["terminal"]
    obs = d["observations"]
    S = len(states)
    T = len(obs)
    INF = 10**18

    # Backward DP: dp[t][s] = min cost from obs[t..T-1] starting IN state s at step t
    dp = [[INF] * S for _ in range(T)]
    dp[T - 1][term] = em[term][obs[T - 1]]
    for t in range(T - 2, -1, -1):
        ot = obs[t]
        nxt = dp[t + 1]
        for s in range(S):
            best = INF
            trs = tr[s]
            for ns in range(S):
                c = trs[ns] + nxt[ns]
                if c < best:
                    best = c
            dp[t][s] = em[s][ot] + best

    # Lexicographically smallest state order (sort state indices by states[s])
    s_order = sorted(range(S), key=lambda s: states[s])
    opt_cost = min(tr[start][s] + dp[0][s] for s in range(S))
    path = []
    prev = start
    rem = opt_cost
    for t in range(T):
        chosen = None
        for s in s_order:
            if tr[prev][s] + dp[t][s] == rem:
                chosen = s
                break
        assert chosen is not None
        path.append(states[chosen])
        rem -= tr[prev][chosen] + em[chosen][obs[t]]
        prev = chosen
    assert prev == term and rem == 0
    return f"{opt_cost}|{''.join(path)}"

@register("Numbered Shares")
def solve_numbered_shares(rec):
    import random
    d = json.loads(rec["files"]["observations.json"])
    p = d["p"]
    target_sha = d.get("answer_sha256")
    # Precompute lookup (f1, f2) -> x for x in [1, 100]
    pos_map = {}
    for x in range(1, 101):
        f1 = (x * x + 17 * x + 9) % p
        f2 = (x * x * x + 3 * x) % p
        pos_map[(f1, f2)] = x

    pts = [(pos_map[(f1, f2)], y) for f1, f2, y in d["shares"]]
    deg_plus_1 = 12  # degree 11

    def solve_poly(samp):
        k = len(samp)
        M = [[pow(samp[r][0], c, p) for c in range(k)] + [samp[r][1] % p] for r in range(k)]
        for col in range(k):
            piv = None
            for r in range(col, k):
                if M[r][col] % p != 0:
                    piv = r
                    break
            if piv is None:
                return None
            M[col], M[piv] = M[piv], M[col]
            inv = pow(M[col][col], -1, p)
            M[col] = [(v * inv) % p for v in M[col]]
            for r in range(k):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    M[r] = [(M[r][c] - fac * M[col][c]) % p for c in range(k + 1)]
        return [M[r][k] for r in range(k)]

    rng = random.Random(320)
    for _ in range(3000):
        samp = rng.sample(pts, deg_plus_1)
        cs = solve_poly(samp)
        if cs is None:
            continue
        bad = 0
        for x, y in pts:
            ev = 0
            for c in reversed(cs):
                ev = (ev * x + c) % p
            if ev != y % p:
                bad += 1
        if bad == 9:
            ans = ",".join(map(str, cs))
            if not target_sha or hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha:
                return ans
    raise RuntimeError("Numbered Shares: RANSAC failed")

@register("Sable Grammar: Fractured Dialects")
def solve_sable_grammar(rec):
    d = json.loads(rec["files"]["parallel-corpus.json"])
    exs = d["examples"]
    queries = d["queries"]

    def lcp(strs):
        if not strs: return ""
        p = strs[0]
        for s in strs[1:]:
            while not s.startswith(p):
                p = p[:-1]
                if not p: return ""
        return p

    def lcs(strs):
        return lcp([s[::-1] for s in strs])[::-1]

    tenses = sorted({e["gloss"][5] for e in exs if e["gloss"][5] != "?"})

    # 1. Determine role position (ps, po, pv) for each tense
    role_pos = {}
    for t in tenses:
        sub = [e for e in exs if e["gloss"][5] == t]
        # For each role (0=S: (gloss[0],gloss[1]), 1=O: (gloss[3],gloss[4]), 2=V: gloss[2])
        # check which position has functional consistency (each word maps to 1 role value)
        role_keys = [
            lambda g: None if g[0] == "?" else (g[0], g[1]),
            lambda g: None if g[3] == "?" else (g[3], g[4]),
            lambda g: None if g[2] == "?" else g[2],
        ]
        # Score each permutation of (0,1,2) for (ps, po, pv)
        best_perm = None
        for perm in itertools.permutations([0, 1, 2]):
            ok = True
            for ri, pos in enumerate(perm):
                wmap = {}
                for e in sub:
                    rk = role_keys[ri](e["gloss"])
                    if rk is None: continue
                    w = e["utterance"].split()[pos]
                    if w in wmap and wmap[w] != rk:
                        ok = False; break
                    wmap[w] = rk
                if not ok: break
            if ok:
                assert best_perm is None, f"Ambiguous word order for tense {t}"
                best_perm = perm
        assert best_perm is not None, f"No word order found for tense {t}"
        role_pos[t] = best_perm

    # 2. Discover common prefix and suffix for S, O, and each tense's V
    s_words, o_words = [], []
    v_words = defaultdict(list)
    for e in exs:
        t = e["gloss"][5]
        if t == "?": continue
        ws = e["utterance"].split()
        ps, po, pv = role_pos[t]
        s_words.append(ws[ps])
        o_words.append(ws[po])
        v_words[t].append(ws[pv])

    s_pre, s_suf = lcp(s_words), lcs(s_words)
    o_pre, o_suf = lcp(o_words), lcs(o_words)
    v_aff = {t: (lcp(v_words[t]), lcs(v_words[t])) for t in tenses}

    def strip_aff(w, pre, suf):
        assert w.startswith(pre) and w.endswith(suf)
        return w[len(pre) : len(w) - len(suf) if suf else len(w)]

    # 3. Build noun_body -> (noun, num) and verb_stem -> verb dictionaries
    noun_body = {}
    verb_stem = {}
    noun_by_gloss = defaultdict(dict)  # gloss -> {num: body}
    for e in exs:
        s, sn, v, o, on, t = e["gloss"]
        if t == "?": continue
        ws = e["utterance"].split()
        ps, po, pv = role_pos[t]
        sb = strip_aff(ws[ps], s_pre, s_suf)
        ob = strip_aff(ws[po], o_pre, o_suf)
        vp, vs = v_aff[t]
        vb = strip_aff(ws[pv], vp, vs)
        if s != "?":
            noun_body[sb] = (s, sn)
            noun_by_gloss[s][sn] = sb
        if o != "?":
            noun_body[ob] = (o, on)
            noun_by_gloss[o][on] = ob
        if v != "?":
            verb_stem[vb] = v

    # Also learn regular one/many suffix from majority of nouns as fallback
    from collections import Counter
    reg_sufs = Counter()
    for ng, forms in noun_by_gloss.items():
        if "one" in forms and "many" in forms:
            a, b = forms["one"], forms["many"]
            k = 0
            while k < len(a) and k < len(b) and a[k] == b[k]:
                k += 1
            if k >= 2:
                reg_sufs[(a[k:], b[k:])] += 1
    reg_one_suf, reg_many_suf = reg_sufs.most_common(1)[0][0]
    stem_to_noun = {}
    for ng, forms in noun_by_gloss.items():
        if "one" in forms and forms["one"].endswith(reg_one_suf):
            stem_to_noun[forms["one"][: -len(reg_one_suf) if reg_one_suf else None]] = ng
        if "many" in forms and forms["many"].endswith(reg_many_suf):
            st = forms["many"][: -len(reg_many_suf) if reg_many_suf else None]
            if st not in stem_to_noun:
                stem_to_noun[st] = ng

    def lookup_noun(body):
        if body in noun_body:
            return noun_body[body]
        if reg_one_suf and body.endswith(reg_one_suf):
            st = body[:-len(reg_one_suf)]
            if st in stem_to_noun:
                return (stem_to_noun[st], "one")
        if reg_many_suf and body.endswith(reg_many_suf):
            st = body[:-len(reg_many_suf)]
            if st in stem_to_noun:
                return (stem_to_noun[st], "many")
        raise KeyError(f"Unknown noun body: {body}")

    # 4. Decode queries
    answers = []
    for q in queries:
        ws = q.split()
        matched = []
        for t in tenses:
            ps, po, pv = role_pos[t]
            vp, vs = v_aff[t]
            if (ws[ps].startswith(s_pre) and ws[ps].endswith(s_suf)
                and ws[po].startswith(o_pre) and ws[po].endswith(o_suf)
                and ws[pv].startswith(vp) and ws[pv].endswith(vs)):
                sb = strip_aff(ws[ps], s_pre, s_suf)
                ob = strip_aff(ws[po], o_pre, o_suf)
                vb = strip_aff(ws[pv], vp, vs)
                if vb in verb_stem:
                    try:
                        s_g, s_n = lookup_noun(sb)
                        o_g, o_n = lookup_noun(ob)
                        matched.append(f"{s_g}-{s_n}-{verb_stem[vb]}-{o_g}-{o_n}-{t}".lower())
                    except KeyError:
                        pass
        assert len(matched) == 1, f"Query {q}: matched {matched}"
        answers.append(matched[0])
    return "|".join(answers)

@register("Subset Transcript")
def solve_subset_transcript(rec):
    d = json.loads(rec["files"]["observations.json"])
    ws = d["weights"]
    tsum = d["sum"]
    tchk = d["check"]
    target_sha = d.get("answer_sha256")
    n = len(ws)
    import re
    m = re.search(r"exactly (\d+) set bits", rec["specification"])
    k_req = int(m.group(1))
    cubes = [(i + 1) ** 3 for i in range(n)]

    mid = n // 2
    nL, nR = mid, n - mid

    # Build left half table via iterative doubling (super fast!)
    # State lists: (sum_w, sum_c, popcnt, mask)
    wL = np.zeros(1, dtype=np.int64)
    cL = np.zeros(1, dtype=np.int64)
    pL = np.zeros(1, dtype=np.int32)
    for i in range(nL):
        wL = np.concatenate([wL, wL + ws[i]])
        cL = np.concatenate([cL, cL + cubes[i]])
        pL = np.concatenate([pL, pL + 1])

    wR = np.zeros(1, dtype=np.int64)
    cR = np.zeros(1, dtype=np.int64)
    pR = np.zeros(1, dtype=np.int32)
    for i in range(nR):
        wR = np.concatenate([wR, wR + ws[mid + i]])
        cR = np.concatenate([cR, cR + cubes[mid + i]])
        pR = np.concatenate([pR, pR + 1])

    # Group left by popcount and store dict {(w, c): mask} only for feasible counts
    left_dicts = [{} for _ in range(nL + 1)]
    for msk in range(len(wL)):
        pc = int(pL[msk])
        if pc <= k_req and k_req - pc <= nR:
            left_dicts[pc][(int(wL[msk]), int(cL[msk]))] = msk

    for mskR in range(len(wR)):
        pcR = int(pR[mskR])
        needL = k_req - pcR
        if 0 <= needL <= nL:
            key = (tsum - int(wR[mskR]), tchk - int(cR[mskR]))
            if key in left_dicts[needL]:
                mskL = left_dicts[needL][key]
                idxs = [i for i in range(nL) if (mskL >> i) & 1] + [mid + i for i in range(nR) if (mskR >> i) & 1]
                ans = ",".join(map(str, idxs))
                if not target_sha or hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha:
                    return ans
    raise RuntimeError("Subset Transcript: no matching subset")

@register("Two Half-Rounds")
def solve_two_half_rounds(rec):
    d = json.loads(rec["files"]["observations.json"])
    probes = d["probes"]
    target = d["target"]
    target_sha = d.get("answer_sha256")
    for hi_is_L in (True, False):
        F, G = {}, {}
        ok = True
        for x, y in probes:
            L, R = (x >> 4, x & 15) if hi_is_L else (x & 15, x >> 4)
            L1, R1 = (y >> 4, y & 15) if hi_is_L else (y & 15, y >> 4)
            fv = L ^ L1
            gv = R ^ R1
            if (R in F and F[R] != fv) or (L1 in G and G[L1] != gv):
                ok = False
                break
            F[R] = fv
            G[L1] = gv
        if not ok:
            continue
        out = bytearray()
        for y in target:
            L1, R1 = (y >> 4, y & 15) if hi_is_L else (y & 15, y >> 4)
            R = R1 ^ G[L1]
            L = L1 ^ F[R]
            out.append((L << 4) | R if hi_is_L else (R << 4) | L)
        try:
            ans = out.decode("ascii")
        except UnicodeDecodeError:
            continue
        if not target_sha or hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha:
            return ans
    raise RuntimeError("Two Half-Rounds: failed")

@register("Textile Codec")
def solve_textile_codec(rec):
    from collections import Counter
    ac = json.loads(rec["files"]["archive-card.json"])
    cc = json.loads(rec["files"]["codec-calibration.json"])
    n_parts = ac["parts"]
    term_crc = ac["terminal_crc32"]
    arch_sha = ac["archive_sha256"]

    # 1. Infer initial MTF table from witnesses (at least 3 of 4 agree)
    init_mtf = [None] * len(cc["witnesses"])
    for w in cc["witnesses"]:
        val, freq = Counter(w["observations"]).most_common(1)[0]
        assert freq >= 3
        init_mtf[w["index"]] = val
    assert sorted(init_mtf) == sorted(cc["possible_characters"])

    def inv_bwt_candidates(L):
        n = len(L)
        # Build LF mapping: LF[i] = position in F=sorted(L) of L[i]
        # Stable sort of indices by L[i] gives FL!
        # Specifically: F[k] = L[FL[k]], and following k = FL[k] emits F[k] in forward order!
        FL = sorted(range(n), key=lambda i: L[i])
        # Actually verify cycle(s) of FL:
        # Wait: if BWT rows are cyclic rotations of S, row r starts with S[0], ends with S[n-1]=L[r].
        # The row after r (starting with S[1]) is FL[r] (Wait: F[r] = S[0], L[FL_inv[r]] = S[0] -> FL[r] starts with S[1]!).
        # Let's double check: in standard BWT, LF[r] is the row ending in S[n-2] (previous rotation).
        # So FL = inverse of LF is the NEXT rotation!
        # Since FL[k] = index i in L where F[k] sits in L:
        # Wait: row i has last char L[i] = F[k], so row k is the row formed by rotating L[i] to the front!
        # Thus row k is the PREVIOUS rotation of row i -> LF[i] = k, and FL[k] = i is the NEXT rotation of row k!
        # So starting at r, F[r], F[FL[r]], F[FL[FL[r]]], ... yields S forward!
        # Wait: F[k] = L[FL[k]], so L[FL[r]], L[FL^2[r]], ... is also S rotated by 1!
        # Trying all n starting rows r in each full cycle of length n covers every possible primary index!
        visited = [False] * n
        cands = []
        for start in range(n):
            if visited[start]:
                continue
            cyc = []
            cur = start
            while not visited[cur]:
                visited[cur] = True
                cyc.append(L[cur])
                cur = FL[cur]
            if len(cyc) == n:
                bs = bytes(cyc)
                # All n cyclic rotations of bs
                doubled = bs + bs
                for off in range(n):
                    cands.append(doubled[off : off + n])
        return cands

    # 2. Decode all valid blocks from weaves/
    valid_blocks = []  # (chunk_idx, ptag, crc, msg_str, full_bytes)
    for fn, raw in sorted(rec["files"].items()):
        if not fn.startswith("weaves/") or len(raw) < 7:
            continue
        crc, usize, ptag = struct.unpack(">IHB", raw[:7])
        rle = raw[7:]
        if len(rle) % 2 != 0:
            continue
        idxs = []
        ok = True
        for i in range(0, len(rle), 2):
            cnt, idx = rle[i], rle[i + 1]
            if cnt == 0 or idx >= len(init_mtf):
                ok = False
                break
            idxs.extend([idx] * cnt)
        if not ok or len(idxs) != usize:
            continue
        # Undo MTF
        tbl = list(init_mtf)
        bwt_L = bytearray(usize)
        for k, idx in enumerate(idxs):
            ch = tbl.pop(idx)
            tbl.insert(0, ch)
            bwt_L[k] = ch
        # Undo cyclic BWT via CRC32
        for pt in inv_bwt_candidates(bytes(bwt_L)):
            if (zlib.crc32(pt) & 0xffffffff) == crc:
                try:
                    txt = pt.decode("ascii")
                except UnicodeDecodeError:
                    continue
                if len(txt) >= 3 and txt[2] == "|" and txt[:2].isdigit():
                    cidx = int(txt[:2])
                    valid_blocks.append((cidx, ptag, crc, txt[3:], pt))
                    break

    by_key = defaultdict(list)
    for b in valid_blocks:
        by_key[(b[0], b[1])].append(b)

    # DFS chain from cidx=0 (ptag=0) to cidx=n_parts-1 (crc==term_crc)
    solutions = []
    def dfs(pos, ptag, path):
        if pos == n_parts:
            if path[-1][2] == term_crc:
                msg_concat = "".join(x[3] for x in path)
                full_concat = b"".join(x[4] for x in path)
                if (hashlib.sha256(msg_concat.encode("ascii")).hexdigest() == arch_sha
                    or hashlib.sha256(full_concat).hexdigest() == arch_sha):
                    solutions.append(msg_concat)
            return
        for b in by_key.get((pos, ptag), []):
            if pos == n_parts - 1 and b[2] != term_crc:
                continue
            dfs(pos + 1, b[2] & 0xff, path + [b])

    dfs(0, 0, [])
    assert len(solutions) == 1, f"Textile Codec: got {len(solutions)} solutions"
    return solutions[0]

@register("Perspective Survey")
def solve_perspective_survey(rec):
    import random
    d = json.loads(rec["files"]["observations.json"])
    ctrl = [(x, y, Fraction(u), Fraction(v)) for x, y, u, v in d["control"]]
    pu, pv = Fraction(d["photograph"][0]), Fraction(d["photograph"][1])
    target_sha = d.get("answer_sha256")
    D0 = Fraction(101)

    def solve_rat_linear(A, b):
        n = len(b)
        M = [row[:] + [bv] for row, bv in zip(A, b)]
        for col in range(n):
            piv = None
            for r in range(col, n):
                if M[r][col] != 0:
                    piv = r
                    break
            if piv is None:
                return None
            M[col], M[piv] = M[piv], M[col]
            pv_val = M[col][col]
            M[col] = [v / pv_val for v in M[col]]
            for r in range(n):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    M[r] = [M[r][c] - fac * M[col][c] for c in range(n + 1)]
        return [M[r][n] for r in range(n)]

    rng = random.Random(341)
    hom = None
    for _ in range(500):
        samp = rng.sample(ctrl, 4)
        A = []
        b = []
        for x, y, u, v in samp:
            fx, fy = Fraction(x), Fraction(y)
            # a*x + b*y + c - u*g*x - u*h*y = D0*u
            A.append([fx, fy, Fraction(1), Fraction(0), Fraction(0), Fraction(0), -u * fx, -u * fy])
            b.append(D0 * u)
            # d*x + e*y + f - v*g*x - v*h*y = D0*v
            A.append([Fraction(0), Fraction(0), Fraction(0), fx, fy, Fraction(1), -v * fx, -v * fy])
            b.append(D0 * v)
        sol = solve_rat_linear(A, b)
        if sol is None:
            continue
        a, bb, c, dd, e, f, g, h = sol
        bad = 0
        for x, y, u, v in ctrl:
            den = g * x + h * y + D0
            if den == 0 or (a * x + bb * y + c) / den != u or (dd * x + e * y + f) / den != v:
                bad += 1
        if bad <= 5:
            hom = sol
            break
    assert hom is not None, "Perspective Survey: RANSAC failed"
    a, bb, c, dd, e, f, g, h = hom
    for x in range(1, 12):
        for y in range(1, 12):
            den = g * x + h * y + D0
            if den != 0 and (a * x + bb * y + c) / den == pu and (dd * x + e * y + f) / den == pv:
                ans = f"{x},{y}"
                if not target_sha or hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha:
                    return ans
    raise RuntimeError("Perspective Survey: photograph preimage not found")

@register("Parity Cathedral: Twin Choirs")
def solve_parity_cathedral(rec):
    import random, sympy
    d = json.loads(rec["files"]["paired-shares.json"])
    p = d["modulus"]
    deg = d["degree_each"]
    n_bad = d["bad_pairs"]
    pts = []
    for row in d["rows"]:
        if row["unordered_pair"] is None:
            continue
        x = row["x"] % p
        y1, y2 = row["unordered_pair"]
        pts.append((x, (y1 + y2) % p, (y1 * y2) % p))

    def solve_mod_linear(A, b, mod):
        n = len(b)
        M = [row[:] + [bv % mod] for row, bv in zip(A, b)]
        for col in range(n):
            piv = None
            for r in range(col, n):
                if M[r][col] % mod != 0:
                    piv = r
                    break
            if piv is None:
                return None
            M[col], M[piv] = M[piv], M[col]
            inv = pow(M[col][col], -1, mod)
            M[col] = [(v * inv) % mod for v in M[col]]
            for r in range(n):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    M[r] = [(M[r][c] - fac * M[col][c]) % mod for c in range(n + 1)]
        return [M[r][n] for r in range(n)]

    def eval_poly(cs, x):
        acc = 0
        for c in reversed(cs):
            acc = (acc * x + c) % p
        return acc

    rng = random.Random(350)
    S = good_pts = bad_xs = None
    for _ in range(2000):
        samp = rng.sample(pts, deg + 1)
        A = [[pow(x, k, p) for k in range(deg + 1)] for x, _, _ in samp]
        b = [s for _, s, _ in samp]
        cand = solve_mod_linear(A, b, p)
        if cand is None:
            continue
        gp, bx = [], []
        for x, s, r in pts:
            if eval_poly(cand, x) == s:
                gp.append((x, s, r))
            else:
                bx.append(x)
        if len(bx) == n_bad:
            S, good_pts, bad_xs = cand, gp, sorted(bx)
            break
    assert S is not None

    samp_r = good_pts[: 2 * deg + 1]
    A_r = [[pow(x, k, p) for k in range(2 * deg + 1)] for x, _, _ in samp_r]
    b_r = [r for _, _, r in samp_r]
    R = solve_mod_linear(A_r, b_r, p)
    assert R is not None
    for x, s, r in good_pts:
        assert eval_poly(R, x) == r

    H = [0] * (2 * deg + 1)
    for i in range(deg + 1):
        for j in range(deg + 1):
            H[i + j] = (H[i + j] + S[i] * S[j]) % p
    for k in range(2 * deg + 1):
        H[k] = (H[k] - 4 * R[k]) % p

    d_lead = int(sympy.sqrt_mod(H[2 * deg], p))
    D = [0] * (deg + 1)
    D[deg] = d_lead
    inv_2d = pow((2 * d_lead) % p, -1, p)
    for k in range(deg - 1, -1, -1):
        rem = H[deg + k]
        for i in range(k + 1, deg):
            j = deg + k - i
            if 0 <= j < deg:
                rem = (rem - D[i] * D[j]) % p
        D[k] = (rem * inv_2d) % p

    inv2 = pow(2, -1, p)
    P = [((S[k] + D[k]) * inv2) % p for k in range(deg + 1)]
    Q = [((S[k] - D[k]) * inv2) % p for k in range(deg + 1)]
    if Q < P:
        P, Q = Q, P
    return f"{','.join(map(str, P))}|{','.join(map(str, Q))}|{','.join(map(str, bad_xs))}"

@register("Interference Spectrum")
def solve_interference_spectrum(rec):
    from scipy.optimize import milp, LinearConstraint, Bounds
    d = json.loads(rec["files"]["spectrum-graph.json"])
    edges = d["edges"]
    costs = d["costs"]
    n = len(costs)
    K = len(costs[0])
    nvars = n * K

    c_obj = np.array([costs[v][col] for v in range(n) for col in range(K)], dtype=float)
    rows_A = []
    lb = []
    ub = []
    for v in range(n):
        r = np.zeros(nvars)
        r[v * K : (v + 1) * K] = 1.0
        rows_A.append(r); lb.append(1.0); ub.append(1.0)
    for u, v in edges:
        for col in range(K):
            r = np.zeros(nvars)
            r[u * K + col] = 1.0
            r[v * K + col] = 1.0
            rows_A.append(r); lb.append(0.0); ub.append(1.0)

    res = milp(
        c=c_obj,
        integrality=np.ones(nvars),
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(np.vstack(rows_A), lb, ub),
    )
    assert res.success
    opt_cost = int(round(res.fun))

    # Lexicographic tie-break: pin v=0..n-1 to smallest feasible color at opt_cost
    rows_A.append(c_obj.copy()); lb.append(-np.inf); ub.append(float(opt_cost) + 1e-6)
    chosen = []
    for v in range(n):
        for col in range(K):
            r_fix = np.zeros(nvars); r_fix[v * K + col] = 1.0
            r2 = milp(
                c=np.zeros(nvars),
                integrality=np.ones(nvars),
                bounds=Bounds(0, 1),
                constraints=LinearConstraint(np.vstack(rows_A + [r_fix]), lb + [1.0], ub + [1.0]),
            )
            if r2.success:
                chosen.append(col)
                rows_A.append(r_fix); lb.append(1.0); ub.append(1.0)
                break
    assert len(chosen) == n
    return f"{opt_cost}|{''.join(map(str, chosen))}"

@register("Clockwork Oracle: Scrambled Register Bus")
def solve_clockwork_oracle(rec):
    cal = json.loads(rec["files"]["calibration.json"])
    prog = json.loads(rec["files"]["program.json"])
    n_regs = cal["registers"]
    traces = []
    opcodes_seen = set()
    for tr in cal["compound_traces"]:
        bef = list(bytes.fromhex(tr["before"]))
        aft_exp = list(bytes.fromhex(tr["exported_after"]))
        ins = [tuple(x) for x in tr["instructions"]]
        for op, a, b in ins:
            opcodes_seen.add(op)
        traces.append((bef, ins, aft_exp))

    prog_ins = [tuple(x) for x in prog["instructions"]]
    for op, a, b in prog_ins:
        opcodes_seen.add(op)
    opcodes_sorted = sorted(opcodes_seen)
    assert len(opcodes_sorted) == 7

    # 1. Recover export_order (canonical index in export slot order)
    export_order = []
    for e in range(n_regs):
        scores = [sum(1 for bef, _, aft in traces if aft[e] == bef[r]) for r in range(n_regs)]
        export_order.append(int(np.argmax(scores)))
    assert sorted(export_order) == list(range(n_regs))

    canonical_traces = []
    for bef, ins, aft_exp in traces:
        aft = [0] * n_regs
        for e, r in enumerate(export_order):
            aft[r] = aft_exp[e]
        canonical_traces.append((bef, ins, aft))

    OPNAMES = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]
    reg_b_ok = {
        op: all(b < n_regs and a != b for _, ins, _ in canonical_traces for o, a, b in ins if o == op)
        and all(b < n_regs and a != b for o, a, b in prog_ins if o == op)
        for op in opcodes_sorted
    }

    def exec_fwd(regs, ins, opmap):
        r = regs[:]
        for op, a, b in ins:
            name = opmap[op]
            if name == "XOR":
                r[a] ^= b
            elif name == "ADD":
                r[a] = (r[a] + b) & 0xff
            elif name == "ROL":
                s = b & 7
                v = r[a]
                r[a] = ((v << s) | (v >> (8 - s))) & 0xff if s else v
            elif name == "SWAP":
                r[a], r[b] = r[b], r[a]
            elif name == "MIX":
                r[a] = (r[a] + r[b]) & 0xff
            elif name == "MUL":
                r[a] = (r[a] * (b | 1)) & 0xff
            elif name == "XORMIX":
                r[a] ^= r[b]
        return r

    found_opmap = None
    for perm in itertools.permutations(OPNAMES):
        opmap = dict(zip(opcodes_sorted, perm))
        if any(not reg_b_ok[op] for op, nm in opmap.items() if nm in ("SWAP", "MIX", "XORMIX")):
            continue
        if all(exec_fwd(bef, ins, opmap) == aft for bef, ins, aft in canonical_traces):
            found_opmap = opmap
            break
    assert found_opmap is not None

    exp_term = list(bytes.fromhex(prog["exported_terminal"]))
    r = [0] * n_regs
    for e, reg_idx in enumerate(export_order):
        r[reg_idx] = exp_term[e]

    for op, a, b in reversed(prog_ins):
        name = found_opmap[op]
        if name == "XOR":
            r[a] ^= b
        elif name == "ADD":
            r[a] = (r[a] - b) & 0xff
        elif name == "ROL":
            s = b & 7
            v = r[a]
            r[a] = ((v >> s) | (v << (8 - s))) & 0xff if s else v
        elif name == "SWAP":
            r[a], r[b] = r[b], r[a]
        elif name == "MIX":
            r[a] = (r[a] - r[b]) & 0xff
        elif name == "MUL":
            r[a] = (r[a] * pow(b | 1, -1, 256)) & 0xff
        elif name == "XORMIX":
            r[a] ^= r[b]

    check = exec_fwd(r, prog_ins, found_opmap)
    assert [check[reg_idx] for reg_idx in export_order] == exp_term
    eo_str = ",".join(map(str, export_order))
    op_str = ",".join(f"{op}:{found_opmap[op]}" for op in opcodes_sorted)
    return f"{bytes(r).hex()}|{eo_str}|{op_str}"

@register("Trellis Echo")
def solve_trellis_echo(rec):
    ke = json.loads(rec["files"]["known-experiments.json"])
    cap = json.loads(rec["files"]["capture.json"])
    mem = ke["memory"]
    nch = ke["output_channels"]
    nstates = 1 << mem
    state_mask = nstates - 1

    # Collect (x, y_ch) pairs across all training examples
    xs_all = []
    ys_all = [[] for _ in range(nch)]
    for tr in ke["training"]:
        inp = tr["input"]
        out = tr["output"]
        h = 0
        for i, ch_b in enumerate(inp):
            b = int(ch_b)
            x = (h << 1) | b
            xs_all.append(x)
            for c in range(nch):
                ys_all[c].append(int(out[i * nch + c]))
            h = x & state_mask

    masks = []
    pols = []
    for c in range(nch):
        best = (10**9, -1, -1)
        yc = ys_all[c]
        for m in range(1, 1 << (mem + 1)):
            for pol in (0, 1):
                errs = sum(1 for x, y in zip(xs_all, yc) if (((x & m).bit_count() & 1) ^ pol) != y)
                if errs < best[0]:
                    best = (errs, m, pol)
        masks.append(best[1])
        pols.append(best[2])

    # Precompute emitted 3-bit tuples for each (state, bit)
    emit = {}
    for st in range(nstates):
        for b in (0, 1):
            x = (st << 1) | b
            emit[(st, b)] = tuple((((x & masks[c]).bit_count() & 1) ^ pols[c]) for c in range(nch))

    enc = cap["encoded"]
    T = len(enc) // nch
    obs = [tuple(int(enc[i * nch + c]) for c in range(nch)) for i in range(T)]

    # Viterbi decoding from state 0 to state 0
    INF = 10**9
    dp = [INF] * nstates
    dp[0] = 0
    back = [[None] * nstates for _ in range(T)]
    for t in range(T):
        ot = obs[t]
        ndp = [INF] * nstates
        bt = back[t]
        for st in range(nstates):
            cost = dp[st]
            if cost >= INF:
                continue
            for b in (0, 1):
                em = emit[(st, b)]
                d = sum(1 for a, bb in zip(em, ot) if a != bb)
                nst = ((st << 1) | b) & state_mask
                nc = cost + d
                if nc < ndp[nst]:
                    ndp[nst] = nc
                    bt[nst] = (st, b)
        dp = ndp

    bits = []
    st = 0
    for t in range(T - 1, -1, -1):
        prev_st, b = back[t][st]
        bits.append(b)
        st = prev_st
    bits.reverse()
    tail = cap["tail_bits"]
    assert bits[-tail:] == [0] * tail
    pbits = bits[:-tail]
    assert len(pbits) == cap["payload_bytes"] * 8

    for msb_first in (True, False):
        raw = bytearray()
        for i in range(0, len(pbits), 8):
            byte = 0
            for j in range(8):
                if msb_first:
                    byte = (byte << 1) | pbits[i + j]
                else:
                    byte |= (pbits[i + j] << j)
            raw.append(byte)
        msg_b, crc_b = bytes(raw[:-4]), bytes(raw[-4:])
        if (zlib.crc32(msg_b) & 0xffffffff) == struct.unpack(">I", crc_b)[0]:
            m_str = ",".join(map(str, masks))
            p_str = "".join(map(str, pols))
            return f"{msg_b.decode('ascii')}|{m_str}|{p_str}"
    raise RuntimeError("Trellis Echo: CRC check failed after Viterbi")

@register("Congruence Matrix")
def solve_congruence_matrix(rec):
    import random
    d = json.loads(rec["files"]["observations.json"])
    tables = d["tables"]
    target_sha = d.get("answer_sha256")
    dim = len(tables[0]["rows"][0]) - 1

    def solve_mod_linear(A, b, mod):
        n = len(b)
        M = [[v % mod for v in row] + [bv % mod] for row, bv in zip(A, b)]
        for col in range(n):
            piv = None
            for r in range(col, n):
                if M[r][col] % mod != 0:
                    piv = r
                    break
            if piv is None:
                return None
            M[col], M[piv] = M[piv], M[col]
            inv = pow(M[col][col], -1, mod)
            M[col] = [(v * inv) % mod for v in M[col]]
            for r in range(n):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    M[r] = [(M[r][c] - fac * M[col][c]) % mod for c in range(n + 1)]
        return [M[r][n] for r in range(n)]

    rng = random.Random(370)
    mod_sols = []
    for tbl in tables:
        p = tbl["p"]
        rows = tbl["rows"]
        found = None
        for _ in range(1000):
            samp = rng.sample(rows, dim)
            sol = solve_mod_linear([r[:dim] for r in samp], [r[dim] for r in samp], p)
            if sol is None:
                continue
            bad = sum(1 for r in rows if (sum(r[j] * sol[j] for j in range(dim)) - r[dim]) % p != 0)
            if bad == 3:
                found = sol
                break
        assert found is not None, f"Congruence Matrix failed for p={p}"
        mod_sols.append((p, found))

    M_tot = 1
    for p, _ in mod_sols:
        M_tot *= p
    res = []
    for j in range(dim):
        x = 0
        for p, sol in mod_sols:
            Mi = M_tot // p
            x = (x + sol[j] * Mi * pow(Mi, -1, p)) % M_tot
        res.append(str(x))
    ans = ",".join(res)
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans

@register("Circular Bloom: Repeated Islands")
def solve_circular_bloom(rec):
    from collections import Counter
    sr = json.loads(rec["files"]["short-reads.json"])
    pr = json.loads(rec["files"]["paired-reads.json"])
    L = sr["length"]
    k = sr["k"]
    depth = sr["nominal_depth"]
    anchor = sr["anchor"]
    bridges = pr["bridges"]

    tr = str.maketrans("ACGT", "TGCA")
    def rc(s):
        return s.translate(tr)[::-1]
    def can(s):
        r = rc(s)
        return s if s < r else r

    cnt = Counter(can(r) for r in sr["reads"])
    mult = {km: (v + depth // 2) // depth for km, v in cnt.items() if (v + depth // 2) // depth > 0}

    # Build directed multigraph on reachable component from anchor
    adj_all = defaultdict(list)
    for km, m in mult.items():
        for s in {km, rc(km)}:
            adj_all[s[:-1]].append((s[1:], s, km, m))

    # BFS reachable 16-mers from anchor[:-1]
    vis = set()
    q = [anchor[:-1]]
    while q:
        u = q.pop()
        if u in vis:
            continue
        vis.add(u)
        for v, _, _, _ in adj_all[u]:
            if v not in vis:
                q.append(v)
    assert rc(anchor)[:-1] not in vis, "Forward and RC components overlap!"

    # Build compressed unitig multigraph on branching nodes (and anchor[:-1])
    # First get exact directed edges and multiplicities in this component
    in_deg = Counter()
    out_deg = Counter()
    dir_edges = defaultdict(list)  # u -> list of (v, kmer, mult)
    for u in vis:
        for v, s, km, m in adj_all[u]:
            dir_edges[u].append((v, s, m))
            out_deg[u] += 1
            in_deg[v] += 1

    # Anchor edge must be the first edge taken; contract maximal non-branching chains!
    key_nodes = {u for u in vis if in_deg[u] != 1 or out_deg[u] != 1}
    key_nodes.add(anchor[:-1])

    # Unitig edges: (u -> v, added_chars, mult)
    unitigs = defaultdict(list)
    uid = 0
    for u in key_nodes:
        for v, s, m in dir_edges[u]:
            chars = [s[-1]]
            cur = v
            while cur not in key_nodes:
                nxt, ns, nm = dir_edges[cur][0]
                assert nm == m
                chars.append(ns[-1])
                cur = nxt
            unitigs[u].append((uid, cur, "".join(chars), m))
            uid += 1

    # Find anchor unitig
    anchor_uid = None
    for e_id, v, chars, m in unitigs[anchor[:-1]]:
        if chars[0] == anchor[-1]:
            anchor_uid = (e_id, v, chars, m)
            break
    assert anchor_uid is not None

    # Pre-orient bridges to forward strand (whichever of (left, right) or (rc(right), rc(left)) has left in vis)
    fwd_bridges = []
    for br in bridges:
        lf, rt, dist = br["left"], br["right"], br["start_distance"]
        if lf[:-1] in vis and rt[:-1] in vis:
            fwd_bridges.append((lf, rt, dist))
        else:
            rl, rr = rc(rt), rc(lf)
            assert rl[:-1] in vis and rr[:-1] in vis
            fwd_bridges.append((rl, rr, dist))

    # Build remaining edge count array
    rem = {}
    total_steps = 0
    for u, elist in unitigs.items():
        for e_id, v, chars, m in elist:
            rem[e_id] = m
            total_steps += m

    # Enumerate Eulerian cycles starting with anchor_uid and filter by bridges!
    start_node = anchor[:-1]
    e0_id, e0_v, e0_chars, _ = anchor_uid
    rem[e0_id] -= 1
    solutions = []

    def dfs(u, used, pieces):
        if used == total_steps:
            if u != start_node:
                return
            seq = anchor[:-1] + "".join(pieces)
            # Last (k-1) chars equal anchor[:-1] since it's a closed cycle
            assert seq.endswith(anchor[:-1])
            circ = seq[: -(k - 1)]
            if len(circ) != L:
                return
            doubled = circ + circ
            # Verify all bridges!
            for lf, rt, dist in fwd_bridges:
                ok_b = False
                pos = doubled.find(lf)
                while pos != -1 and pos < L:
                    p2 = (pos + dist) % L
                    if doubled[p2 : p2 + k] == rt:
                        ok_b = True
                        break
                    pos = doubled.find(lf, pos + 1)
                if not ok_b:
                    return
            solutions.append(circ)
            return
        for e_id, v, chars, _ in unitigs[u]:
            if rem[e_id] > 0:
                rem[e_id] -= 1
                pieces.append(chars)
                dfs(v, used + 1, pieces)
                pieces.pop()
                rem[e_id] += 1

    dfs(e0_v, 1, [e0_chars])
    assert len(solutions) == 1, f"Circular Bloom: got {len(solutions)} solutions"
    return solutions[0]

@register("Mixed Radix")
def solve_mixed_radix(rec):
    d = json.loads(rec["files"]["observations.json"])
    bases = d["bases"]
    probes = d["probes"]
    target = d["target"]
    target_sha = d.get("answer_sha256")
    k = len(bases)

    def to_digits(val):
        digs = []
        for b in bases:
            digs.append(val % b)
            val //= b
        assert val == 0
        return digs

    canon_probes = [(to_digits(val), exp) for val, exp in probes]
    # perm[exp_idx] = canon_idx
    perm = []
    for ei in range(k):
        cands = [ci for ci in range(k) if all(exp[ei] == can[ci] for can, exp in canon_probes)]
        assert len(cands) == 1
        perm.append(cands[0])

    canon_t = [0] * k
    for ei, val in enumerate(target):
        canon_t[perm[ei]] = val

    res = 0
    mul = 1
    for dig, b in zip(canon_t, bases):
        res += dig * mul
        mul *= b
    ans = str(res)
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans

@register("Carved Record Trail")
def solve_carved_record_trail(rec):
    import base64
    d = json.loads(rec["files"]["observations.json"])
    raw = base64.b64decode(d["image"])
    term = bytes.fromhex(d["terminal"])
    target_sha = d.get("answer_sha256")
    marker = bytes.fromhex("9d5352")

    valid_by_digest = {}
    pos = 0
    while True:
        idx = raw.find(marker, pos)
        if idx == -1:
            break
        pos = idx + 1
        # seq:u16be (2), nonce (4), parent (16), plen:u8 (1) -> 23 bytes after marker
        base = idx + 3
        if base + 23 > len(raw):
            continue
        seq = struct.unpack(">H", raw[base : base + 2])[0]
        parent = raw[base + 6 : base + 22]
        plen = raw[base + 22]
        end_pl = base + 23 + plen
        if end_pl + 20 > len(raw):
            continue
        payload = raw[base + 23 : end_pl]
        digest = raw[end_pl : end_pl + 16]
        crc = struct.unpack(">I", raw[end_pl + 16 : end_pl + 20])[0]
        if (zlib.crc32(raw[base : end_pl + 16]) & 0xffffffff) != crc:
            continue
        if hashlib.sha256(raw[base : end_pl]).digest()[:16] != digest:
            continue
        valid_by_digest[digest] = (seq, parent, payload)

    zero_parent = b"\x00" * 16
    chain = []
    cur = term
    while cur != zero_parent:
        seq, parent, payload = valid_by_digest[cur]
        chain.append((seq, payload))
        cur = parent
    chain.reverse()
    assert [s for s, _ in chain] == list(range(len(chain)))
    ans = b"".join(pl for _, pl in chain).decode("ascii")
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans

@register("Fragment Pool")
def solve_fragment_pool(rec):
    d = json.loads(rec["files"]["observations.json"])
    term = bytes.fromhex(d["terminal"])
    target_sha = d.get("answer_sha256")

    frags = defaultdict(dict)
    counts = {}
    for hx in d["pages"]:
        raw = bytes.fromhex(hx)
        if len(raw) < 10:
            continue
        crc = struct.unpack("<I", raw[-4:])[0]
        if (zlib.crc32(raw[:-4]) & 0xffffffff) != crc:
            continue
        fid, fidx, fcnt = struct.unpack("<IBB", raw[:6])
        frags[fid][fidx] = raw[6:-4]
        counts[fid] = fcnt

    valid_by_digest = {}
    for fid, parts in frags.items():
        fcnt = counts[fid]
        if len(parts) != fcnt or sorted(parts.keys()) != list(range(fcnt)):
            continue
        frame = b"".join(parts[i] for i in range(fcnt))
        if len(frame) != 38:
            continue
        fcrc = struct.unpack("<I", frame[-4:])[0]
        if (zlib.crc32(frame[:-4]) & 0xffffffff) != fcrc:
            continue
        seq = struct.unpack("<H", frame[:2])[0]
        parent = frame[2:14]
        payload = frame[14:22]
        digest = frame[22:34]
        d1 = hashlib.blake2s(frame[:22], digest_size=12).digest()
        d2 = hashlib.blake2s(frame[:22]).digest()[:12]
        if digest != d1 and digest != d2:
            continue
        valid_by_digest[digest] = (seq, parent, payload)

    zero_parent = b"\x00" * 12
    chain = []
    cur = term
    while cur != zero_parent:
        seq, parent, payload = valid_by_digest[cur]
        chain.append((seq, payload))
        cur = parent
    chain.reverse()
    assert [s for s, _ in chain] == list(range(len(chain)))
    ans = b"".join(pl for _, pl in chain).decode("ascii")
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans

@register("Unwritten Parities")
def solve_unwritten_parities(rec):
    d = json.loads(rec["files"]["parity-card.json"])
    W = d["width"]
    N = W * W
    known = {int(k): int(v) for k, v in d["known"].items()}
    unknowns = [i for i in range(N) if i not in known]
    unk_idx = {cell: idx for idx, cell in enumerate(unknowns)}
    U = len(unknowns)

    # Build GF(2) rows: bits 0..U-1 are unknown vars, bit U is rhs
    rows = []
    for eq in d["parities"]:
        mask = 0
        rhs = eq["parity"] & 1
        for c in eq["cells"]:
            if c in known:
                rhs ^= known[c]
            else:
                mask |= (1 << unk_idx[c])
        rows.append(mask | (rhs << U))

    # Gauss-Jordan over GF(2)
    piv_row = 0
    piv_cols = []
    for col in range(U):
        piv = None
        for r in range(piv_row, len(rows)):
            if (rows[r] >> col) & 1:
                piv = r
                break
        if piv is None:
            continue
        rows[piv_row], rows[piv] = rows[piv], rows[piv_row]
        pv = rows[piv_row]
        for r in range(len(rows)):
            if r != piv_row and ((rows[r] >> col) & 1):
                rows[r] ^= pv
        piv_cols.append(col)
        piv_row += 1

    assert len(piv_cols) == U, f"Underdetermined GF(2) system: rank {len(piv_cols)} < {U}"
    grid = [0] * N
    for c, v in known.items():
        grid[c] = v
    for r, col in enumerate(piv_cols):
        grid[unknowns[col]] = (rows[r] >> U) & 1
    ans = "".join(map(str, grid))
    assert (zlib.crc32(ans.encode("ascii")) & 0xffffffff) == d["checksum"]
    return ans

@register("Sheared Codebook")
def solve_sheared_codebook(rec):
    cc = json.loads(rec["files"]["codebook-calibration.json"])
    cap = json.loads(rec["files"]["capture.json"])

    def hamming74_encode(nib):
        # MSB-first at 1-based positions 3,5,6,7 -> 0-based indices 2,4,5,6
        d3 = (nib >> 3) & 1
        d5 = (nib >> 2) & 1
        d6 = (nib >> 1) & 1
        d7 = nib & 1
        p1 = d3 ^ d5 ^ d7
        p2 = d3 ^ d6 ^ d7
        p4 = d5 ^ d6 ^ d7
        return [p1, p2, d3, p4, d5, d6, d7]

    training = [(hamming74_encode(nib), obs) for nib, obs in cc["training"]]
    n_tr = len(training)

    # For each exported bit position e in 0..6, find (canonical index c, polarity pol)
    exp_perm = []
    exp_pol = []
    for e in range(7):
        best = (-1, -1, -1)
        for c in range(7):
            same = sum(1 for canon, obs in training if obs[e] == canon[c])
            if same > best[0]:
                best = (same, c, 0)
            if (n_tr - same) > best[0]:
                best = (n_tr - same, c, 1)
        exp_perm.append(best[1])
        exp_pol.append(best[2])
    assert sorted(exp_perm) == list(range(7))

    # Reassemble exported planes in actual_plane order 0..6
    tag_to_plane = {pt["tag"]: pt["actual_plane"] for pt in cc["plane_tags"]}
    wc = cap["word_count"]
    bits = cap["bits"]
    assert len(bits) == 7 * wc
    planes = [None] * 7
    for idx, tag in enumerate(cap["planes"]):
        planes[tag_to_plane[tag]] = bits[idx * wc : (idx + 1) * wc]

    nibbles = []
    for w in range(wc):
        canon = [0] * 7
        for e in range(7):
            b = int(planes[e][w]) ^ exp_pol[e]
            canon[exp_perm[e]] = b
        # Hamming(7,4) syndrome correction
        s1 = canon[0] ^ canon[2] ^ canon[4] ^ canon[6]
        s2 = canon[1] ^ canon[2] ^ canon[5] ^ canon[6]
        s4 = canon[3] ^ canon[4] ^ canon[5] ^ canon[6]
        syn = s1 + 2 * s2 + 4 * s4
        if syn:
            canon[syn - 1] ^= 1
        nib = (canon[2] << 3) | (canon[4] << 2) | (canon[5] << 1) | canon[6]
        nibbles.append(nib)

    nbytes = wc // 2
    for hi_first in (True, False):
        if hi_first:
            raw = bytes((nibbles[2 * i] << 4) | nibbles[2 * i + 1] for i in range(nbytes))
        else:
            raw = bytes((nibbles[2 * i + 1] << 4) | nibbles[2 * i] for i in range(nbytes))
        msg_b, crc_b = raw[:-4], raw[-4:]
        if (zlib.crc32(msg_b) & 0xffffffff) == struct.unpack(">I", crc_b)[0]:
            perm_s = ",".join(map(str, exp_perm))
            pol_s = "".join(map(str, exp_pol))
            return f"{msg_b.decode('ascii')}|{perm_s}|{pol_s}"
    raise RuntimeError("Sheared Codebook: CRC failed")

@register("Broken Telegraph: Lost Codebook")
def solve_broken_telegraph(rec):
    d = json.loads(rec["files"]["telegraph.json"])
    partial = d["partial_lengths"]
    erased_vals = d["erased_length_multiset"]
    lanes = d["lanes"]
    tbits_str = d["transmitted_bits"]
    L = len(tbits_str)
    windows = d["burst_windows"]
    blens = d["burst_lengths"]
    plen = d["plaintext_length"]
    target_crc = d["crc32"]

    missing_chars = sorted(ch for ch, ln in partial.items() if ln is None)
    assert len(missing_chars) == len(erased_vals)

    # Precompute mapping from transmitted index -> deinterleaved raw bit index!
    # Raw bit index r goes to lane (r % lanes), offset (r // lanes)
    lane_lens = [(L + lanes - 1 - k) // lanes for k in range(lanes)]
    lane_starts = [0]
    for ln in lane_lens:
        lane_starts.append(lane_starts[-1] + ln)

    # Base deinterleaved bits as bytearray of 0/1
    base_raw = bytearray(L)
    t_to_r = [0] * L
    for r in range(L):
        t_idx = lane_starts[r % lanes] + (r // lanes)
        t_to_r[t_idx] = r
        base_raw[r] = 1 if tbits_str[t_idx] == "1" else 0

    # Generate candidate bursts (start, length, list_of_raw_indices_to_flip) for each window
    win_bursts = []
    for w_st, w_en in windows:
        bs = []
        for bl in blens:
            for st in range(w_st, w_en - bl + 1):
                r_idxs = [t_to_r[t] for t in range(st, st + bl)]
                bs.append((st, bl, r_idxs))
        win_bursts.append(bs)

    # Unique permutations of erased_vals
    val_perms = sorted(set(itertools.permutations(erased_vals)))

    def build_huffman_table(lengths):
        # Canonical Huffman: sort by (length, ASCII char)
        items = sorted((ln, ch) for ch, ln in lengths.items())
        # Build flat binary trie as list of [left_idx, right_idx, char_or_None]
        trie = [[-1, -1, None]]
        code = 0
        prev_ln = items[0][0]
        for ln, ch in items:
            if ln > prev_ln:
                code <<= (ln - prev_ln)
                prev_ln = ln
            node = 0
            for shift in range(ln - 1, -1, -1):
                b = (code >> shift) & 1
                nxt = trie[node][b]
                if nxt == -1:
                    nxt = len(trie)
                    trie[node][b] = nxt
                    trie.append([-1, -1, None])
                node = nxt
            trie[node][2] = ch
            code += 1
        # Flatten into parallel arrays for fast decoding
        left = [n[0] for n in trie]
        right = [n[1] for n in trie]
        sym = [n[2] for n in trie]
        return left, right, sym

    def try_decode(bits, left, right, sym):
        pos = 0
        out = []
        n_bits = len(bits)
        for _ in range(plen):
            node = 0
            while True:
                if pos >= n_bits:
                    return None
                node = right[node] if bits[pos] else left[node]
                pos += 1
                if node == -1:
                    return None
                ch = sym[node]
                if ch is not None:
                    out.append(ch)
                    break
        if pos != n_bits:
            return None
        return "".join(out)

    # Pre-filter: find earliest affected raw index across all bursts so we can cache prefix state!
    min_aff = min(min(r_idxs) for bs in win_bursts for _, _, r_idxs in bs)

    for vp in val_perms:
        lengths = dict(partial)
        for ch, ln in zip(missing_chars, vp):
            lengths[ch] = ln
        # Check Kraft sum == 1 (actually exact canonical Huffman tree always has Kraft sum == 1)
        left, right, sym = build_huffman_table(lengths)

        # Decode uncorrupted prefix up to min_aff once!
        pref_out = []
        pos = 0
        ok_pref = True
        last_char_end = 0
        while pos < min_aff and len(pref_out) < plen:
            node = 0
            start_pos = pos
            while pos < min_aff:
                node = right[node] if base_raw[pos] else left[node]
                pos += 1
                if node == -1:
                    ok_pref = False
                    break
                ch = sym[node]
                if ch is not None:
                    pref_out.append(ch)
                    last_char_end = pos
                    break
            if not ok_pref:
                break
            if sym[node] is None:
                # Reached min_aff mid-symbol -> rewind to last_char_end
                pos = last_char_end
                break
        if not ok_pref:
            continue

        rem_plen = plen - len(pref_out)
        pref_str = "".join(pref_out)
        bits = bytearray(base_raw)

        for st1, bl1, r1 in win_bursts[0]:
            for ri in r1:
                bits[ri] ^= 1
            for st2, bl2, r2 in win_bursts[1]:
                for ri in r2:
                    bits[ri] ^= 1
                # Decode from last_char_end
                p = last_char_end
                out = []
                valid = True
                for _ in range(rem_plen):
                    node = 0
                    while True:
                        if p >= L:
                            valid = False
                            break
                        node = right[node] if bits[p] else left[node]
                        p += 1
                        if node == -1:
                            valid = False
                            break
                        ch = sym[node]
                        if ch is not None:
                            out.append(ch)
                            break
                    if not valid:
                        break
                if valid and p == L:
                    msg = pref_str + "".join(out)
                    if (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == target_crc:
                        b_str = f"{st1}:{bl1},{st2}:{bl2}"
                        m_str = ",".join(f"{ch}:{lengths[ch]}" for ch in missing_chars)
                        return f"{msg}|{b_str}|{m_str}"
                for ri in r2:
                    bits[ri] ^= 1
            for ri in r1:
                bits[ri] ^= 1

    raise RuntimeError("Broken Telegraph: failed to recover message")

@register("Exponent Ledger")
def solve_exponent_ledger(rec):
    d = json.loads(rec["files"]["observations.json"])
    p = d["p"]
    phi = p - 1
    cal = d["calibration"]
    target = d["target"]
    target_sha = d.get("answer_sha256")

    # Build discrete log table for each base present in calibration
    bases = {b for b, _ in cal}
    dlog = {}
    for b in bases:
        tbl = {}
        cur = b % p
        b2 = (b * b) % p
        for e in range(1, phi, 2):
            tbl[cur] = e
            cur = (cur * b2) % p
        dlog[b] = tbl

    inv_exps = []
    for b, val in cal:
        e = dlog[b][val]
        inv_exps.append(pow(e, -1, phi))

    nch = len(inv_exps)
    out = bytes(pow(y, inv_exps[j % nch], p) for j, y in enumerate(target))
    ans = out.decode("ascii")
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans

@register("Nonlinear Parity")
def solve_nonlinear_parity(rec):
    import random
    d = json.loads(rec["files"]["logic-samples.json"])
    W = d["width"]
    deg = d["algebraic_degree_bound"]
    examples = d["examples"]
    ct = d["ciphertext"]
    target_crc = d["crc32"]

    # Generate all monomials of degree <= deg over W bits
    monos = [()]
    for r in range(1, deg + 1):
        monos.extend(itertools.combinations(range(W), r))
    M_cnt = len(monos)

    def feat_mask(x):
        m = 0
        for idx, tup in enumerate(monos):
            ok = True
            for b in tup:
                if not ((x >> b) & 1):
                    ok = False
                    break
            if ok:
                m |= (1 << idx)
        return m

    all_feats = [feat_mask(x) for x in range(1 << W)]
    ex_feats = [all_feats[x] for x, _ in examples]
    ex_ys = [y for _, y in examples]
    n_ex = len(examples)

    def solve_gf2(rows_masks):
        M = rows_masks[:]
        for col in range(M_cnt):
            piv = None
            for r in range(col, M_cnt):
                if (M[r] >> col) & 1:
                    piv = r
                    break
            if piv is None:
                return None
            M[col], M[piv] = M[piv], M[col]
            pv = M[col]
            for r in range(M_cnt):
                if r != col and ((M[r] >> col) & 1):
                    M[r] ^= pv
        sol = 0
        for r in range(M_cnt):
            if (M[r] >> M_cnt) & 1:
                sol |= (1 << r)
        return sol

    rng = random.Random(410)
    anf_masks = []
    for bit in range(W):
        y_bits = [(y >> bit) & 1 for y in ex_ys]
        best = (10**9, None)
        for _ in range(400):
            idxs = rng.sample(range(n_ex), M_cnt)
            rm = [ex_feats[i] | (y_bits[i] << M_cnt) for i in idxs]
            sol = solve_gf2(rm)
            if sol is None:
                continue
            errs = sum(1 for i in range(n_ex) if ((sol & ex_feats[i]).bit_count() & 1) != y_bits[i])
            if errs < best[0]:
                best = (errs, sol)
                if errs <= 12:
                    break
        assert best[1] is not None and best[0] <= 20, f"Nonlinear Parity bit {bit} best errs={best[0]}"
        anf_masks.append(best[1])

    # Build full permutation 0..255
    perm = []
    for x in range(1 << W):
        fx = all_feats[x]
        y = 0
        for bit in range(W):
            if (anf_masks[bit] & fx).bit_count() & 1:
                y |= (1 << bit)
        perm.append(y)
    assert len(set(perm)) == (1 << W), "Recovered map is not a bijection!"

    inv_perm = [0] * (1 << W)
    for x, y in enumerate(perm):
        inv_perm[y] = x
    pt = bytes(inv_perm[b] for b in ct)
    assert (zlib.crc32(pt) & 0xffffffff) == target_crc
    return f"{pt.decode('ascii')}|{bytes(perm).hex()}"

@register("Single-Pass Itinerary")
def solve_single_pass_itinerary(rec):
    d = json.loads(rec["files"]["itinerary.json"])
    costs = d["costs"]
    n = len(costs)
    mid_n = n - 2  # intermediate nodes 1..n-2 -> bit indices 0..mid_n-1
    full_mid = (1 << mid_n) - 1

    # pred_mask[v] = bitmask (in 0..mid_n-1) of intermediate predecessors required before v
    pred_mask = [0] * n
    for a, b in d["precedence"]:
        if 1 <= a <= mid_n:
            pred_mask[b] |= (1 << (a - 1))

    INF = 10**18
    # dp[rem][cur] = min cost to start at cur, visit all nodes in rem (subset of 1..mid_n), and end at n-1
    # Note: valid state requires cur is NOT in rem (and cur's preds are not in rem)
    dp = [[INF] * (n - 1) for _ in range(1 << mid_n)]
    # Base case: rem == 0 -> go directly to n-1
    for cur in range(n - 1):
        if costs[cur][n - 1] is not None:
            dp[0][cur] = costs[cur][n - 1]

    # Iterate rem masks in increasing popcount (or simply 1..full_mid since submask < mask!)
    for rem in range(1, full_mid + 1):
        # Collect candidate next nodes in rem whose predecessors are NOT in rem
        ready = []
        tmp = rem
        while tmp:
            lsb = tmp & -tmp
            bit = lsb.bit_length() - 1
            nxt = bit + 1
            if (pred_mask[nxt] & rem) == 0:
                ready.append((nxt, rem ^ lsb))
            tmp ^= lsb
        if not ready:
            continue
        dp_rem = dp[rem]
        # Valid cur nodes: 0 (only when rem == full_mid) or any intermediate node NOT in rem
        if rem == full_mid:
            best = INF
            c0 = costs[0]
            for nxt, nrem in ready:
                w = c0[nxt]
                if w is not None:
                    v = w + dp[nrem][nxt]
                    if v < best:
                        best = v
            dp_rem[0] = best
        else:
            for cur in range(1, n - 1):
                if (rem >> (cur - 1)) & 1:
                    continue
                if (pred_mask[cur] & rem) != 0:
                    continue
                best = INF
                cc = costs[cur]
                for nxt, nrem in ready:
                    w = cc[nxt]
                    if w is not None:
                        v = w + dp[nrem][nxt]
                        if v < best:
                            best = v
                dp_rem[cur] = best

    opt_cost = dp[full_mid][0]
    assert opt_cost < INF

    # Reconstruct lexicographically smallest numeric path
    path = [0]
    rem = full_mid
    cur = 0
    while rem:
        target = dp[rem][cur]
        chosen = None
        for nxt in range(1, n - 1):
            bit = 1 << (nxt - 1)
            if (rem & bit) and (pred_mask[nxt] & rem) == 0 and costs[cur][nxt] is not None:
                if costs[cur][nxt] + dp[rem ^ bit][nxt] == target:
                    chosen = nxt
                    rem ^= bit
                    cur = nxt
                    path.append(nxt)
                    break
        assert chosen is not None
    path.append(n - 1)
    return f"{opt_cost}|{','.join(map(str, path))}"

@register("Signed Road Register")
def solve_signed_road_register(rec):
    import random
    d = json.loads(rec["files"]["observations.json"])
    cons = d["constraints"]
    target_sha = d.get("answer_sha256")
    nodes = sorted({c[0] for c in cons} | {c[1] for c in cons})
    rng = random.Random(420)

    # Randomized spanning-tree RANSAC to find exact 1D embedding with 6 false edges
    for _ in range(1000):
        # Random spanning tree via shuffled Kruskal / BFS
        edges = list(cons)
        rng.shuffle(edges)
        adj = defaultdict(list)
        parent = {u: u for u in nodes}
        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        tree_edges = 0
        for a, b, off in edges:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb
                adj[a].append((b, off))
                adj[b].append((a, -off))
                tree_edges += 1
                if tree_edges == len(nodes) - 1:
                    break
        if tree_edges != len(nodes) - 1:
            continue
        pos = {nodes[0]: 0}
        q = [nodes[0]]
        while q:
            u = q.pop()
            for v, off in adj[u]:
                if v not in pos:
                    pos[v] = pos[u] + off
                    q.append(v)
        bad = sum(1 for a, b, off in cons if pos[b] - pos[a] != off)
        if bad == 6:
            # Test ascending and descending order against answer_sha256
            asc = ",".join(sorted(nodes, key=lambda u: pos[u]))
            desc = ",".join(sorted(nodes, key=lambda u: -pos[u]))
            if not target_sha or hashlib.sha256(asc.encode("ascii")).hexdigest() == target_sha:
                return asc
            if hashlib.sha256(desc.encode("ascii")).hexdigest() == target_sha:
                return desc
    raise RuntimeError("Signed Road Register: RANSAC failed")

@register("Matching Vault")
def solve_matching_vault(rec):
    from collections import Counter
    lr = json.loads(rec["files"]["left-register.json"])
    rr = json.loads(rec["files"]["right-register.json"])
    cal = rr["calibration"]
    cal_faults = rr["calibration_faults"]
    rec_faults = rr["record_faults_per_signature"]
    dim = len(cal[0][0])

    # Recover per right channel j: (left_ch i, sign s, offset b) such that r[j] = s*l[i] + b
    ch_map = []
    for j in range(dim):
        best = (-1, None)
        for i in range(dim):
            for s in (-1, 1):
                cnt = Counter(r[j] - s * l[i] for l, r in cal)
                off, freq = cnt.most_common(1)[0]
                if freq > best[0]:
                    best = (freq, (i, s, off))
        ch_map.append(best[1])
    assert sorted(m[0] for m in ch_map) == list(range(dim))
    bad_cal = sum(
        1 for l, r in cal
        if any(r[j] != s * l[i] + off for j, (i, s, off) in enumerate(ch_map))
    )
    assert bad_cal == cal_faults

    # Match each left record to unique right record differing in rec_faults channels
    matches = []
    used_r = set()
    for lrec in sorted(lr["records"], key=lambda x: x["id"]):
        lsig = lrec["signature"]
        pred = [s * lsig[i] + off for i, s, off in ch_map]
        cands = [
            rrec["id"] for rrec in rr["records"]
            if sum(a != b for a, b in zip(pred, rrec["signature"])) == rec_faults
        ]
        assert len(cands) == 1, f"Left {lrec['id']} matched {cands}"
        assert cands[0] not in used_r
        used_r.add(cands[0])
        matches.append(f"{lrec['id']}:{cands[0]}")
    return ",".join(matches)

@register("Alias Notebooks")
def solve_alias_notebooks(rec):
    d = json.loads(rec["files"]["observations.json"])
    locs = d["locations"]
    aliases = d["aliases"]
    target_sha = d.get("answer_sha256")
    n = len(aliases)

    adj = []
    for aid, avec in aliases:
        cands = [
            j for j, (lid, lvec) in enumerate(locs)
            if sum(a != b for a, b in zip(avec, lvec)) == 11
        ]
        adj.append(cands)

    # Backtracking perfect matching (usually unique degree-1 immediately)
    used = [False] * n
    assign = [-1] * n
    order = sorted(range(n), key=lambda i: len(adj[i]))
    def dfs(k):
        if k == n:
            return True
        i = order[k]
        for j in adj[i]:
            if not used[j]:
                used[j] = True
                assign[i] = j
                if dfs(k + 1):
                    return True
                used[j] = False
                assign[i] = -1
        return False

    assert dfs(0)
    ans = ",".join(locs[assign[i]][0] for i in range(n))
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans

@register("Factory Interlock")
def solve_factory_interlock(rec):
    import heapq
    d = json.loads(rec["files"]["job-shop.json"])
    M = d["machines"]
    jobs = d["jobs"]
    J = len(jobs)
    n_ops = [len(j) for j in jobs]
    total_ops = sum(n_ops)

    # Precompute remaining duration per job and per machine given prog tuple
    job_rem_dur = [[sum(op[1] for op in jobs[j][k:]) for k in range(n_ops[j] + 1)] for j in range(J)]

    def calc_lb(prog, j_ready, m_ready):
        lb = max(m_ready)
        for j in range(J):
            if prog[j] < n_ops[j]:
                v = j_ready[j] + job_rem_dur[j][prog[j]]
                if v > lb:
                    lb = v
        # Machine remaining load lower bound
        m_load = list(m_ready)
        for j in range(J):
            for k in range(prog[j], n_ops[j]):
                m_load[jobs[j][k][0]] += jobs[j][k][1]
        ml = max(m_load)
        return ml if ml > lb else lb

    init_prog = tuple([0] * J)
    init_jr = tuple([0] * J)
    init_mr = tuple([0] * M)
    goal_prog = tuple(n_ops)

    # Step 1: A* to find exact optimal makespan
    lb0 = calc_lb(init_prog, init_jr, init_mr)
    pq = [(lb0, 0, init_prog, init_jr, init_mr)]
    seen = set()
    opt_ms = None
    while pq:
        lb, ms, prog, jr, mr = heapq.heappop(pq)
        state = (prog, jr, mr)
        if state in seen:
            continue
        seen.add(state)
        if prog == goal_prog:
            opt_ms = ms
            break
        for j in range(J):
            k = prog[j]
            if k >= n_ops[j]:
                continue
            mach, dur = jobs[j][k]
            fin = max(jr[j], mr[mach]) + dur
            nprog = list(prog); nprog[j] = k + 1; nprog = tuple(nprog)
            njr = list(jr); njr[j] = 0 if k + 1 == n_ops[j] else fin; njr = tuple(njr)
            nmr = list(mr); nmr[mach] = fin; nmr = tuple(nmr)
            ns = (nprog, njr, nmr)
            if ns not in seen:
                nms = fin if fin > ms else ms
                nlb = max(nms, calc_lb(nprog, njr, nmr))
                heapq.heappush(pq, (nlb, nms, nprog, njr, nmr))
    assert opt_ms is not None

    # Step 2: Lexicographic DFS (j = 0..J-1) with memoized dead states to get lex-smallest optimal dispatch
    dead = set()
    seq = []

    def dfs(prog, jr, mr, ms):
        if prog == goal_prog:
            return ms == opt_ms
        state = (prog, jr, mr)
        if state in dead:
            return False
        for j in range(J):
            k = prog[j]
            if k >= n_ops[j]:
                continue
            mach, dur = jobs[j][k]
            fin = max(jr[j], mr[mach]) + dur
            if fin > opt_ms:
                continue
            nprog = list(prog); nprog[j] = k + 1; nprog = tuple(nprog)
            njr = list(jr); njr[j] = 0 if k + 1 == n_ops[j] else fin; njr = tuple(njr)
            nmr = list(mr); nmr[mach] = fin; nmr = tuple(nmr)
            nms = fin if fin > ms else ms
            if calc_lb(nprog, njr, nmr) > opt_ms:
                continue
            seq.append(j)
            if dfs(nprog, njr, nmr, nms):
                return True
            seq.pop()
        dead.add(state)
        return False

    assert dfs(init_prog, init_jr, init_mr, 0)
    assert len(seq) == total_ops
    return f"{opt_ms}|{','.join(map(str, seq))}"

@register("Ivory Mosaic: Missing Runs")
def solve_ivory_mosaic(rec):
    from scipy.optimize import milp, LinearConstraint, Bounds
    from scipy.sparse import lil_matrix
    d = json.loads(rec["files"]["damaged-clues.json"])
    N = d["size"]
    rows_spec = d["rows"]
    cols_spec = d["columns"]
    quads = d["quadrants"]
    diag_main, diag_anti = d["diagonals"]

    var_count = N * N
    rows_eq = []
    rhs_eq = []
    rows_le = []
    rhs_le = []

    def add_line(spec, cell_indices):
        nonlocal var_count
        runs = spec["runs"]
        tot = spec["total"]
        k = len(runs)
        if k == 0:
            for ci in cell_indices:
                rows_eq.append([(ci, 1.0)]); rhs_eq.append(0.0)
            return
        known_sum = sum(v for v in runs if v is not None)
        nulls = [i for i, v in enumerate(runs) if v is None]
        rem = tot - known_sum
        min_l = [v if v is not None else 1 for v in runs]
        max_l = [v if v is not None else (rem - (len(nulls) - 1)) for v in runs]

        earl = [0] * k
        for i in range(1, k):
            earl[i] = earl[i - 1] + min_l[i - 1] + 1
        late_end = [N] * k
        for i in range(k - 2, -1, -1):
            late_end[i] = late_end[i + 1] - min_l[i + 1] - 1

        run_vars = []
        for i in range(k):
            rv = []
            for ln in range(min_l[i], max_l[i] + 1):
                for st in range(earl[i], late_end[i] - ln + 1):
                    rv.append((var_count, st, ln))
                    var_count += 1
            run_vars.append(rv)
            rows_eq.append([(vi, 1.0) for vi, _, _ in rv])
            rhs_eq.append(1.0)

        if nulls:
            eq = [(vi, float(ln)) for i in nulls for vi, _, ln in run_vars[i]]
            rows_eq.append(eq)
            rhs_eq.append(float(rem))

        for i in range(k - 1):
            for t in range(1, N):
                le = [(vi, 1.0) for vi, st, ln in run_vars[i] if st + ln >= t]
                if not le:
                    continue
                le.extend((vi, -1.0) for vi, st, ln in run_vars[i + 1] if st >= t + 1)
                rows_le.append(le)
                rhs_le.append(0.0)

        for c in range(N):
            eq = [(cell_indices[c], 1.0)]
            for i in range(k):
                for vi, st, ln in run_vars[i]:
                    if st <= c < st + ln:
                        eq.append((vi, -1.0))
            rows_eq.append(eq)
            rhs_eq.append(0.0)

    for r in range(N):
        add_line(rows_spec[r], [r * N + c for c in range(N)])
    for c in range(N):
        add_line(cols_spec[c], [r * N + c for r in range(N)])

    half = N // 2
    rows_eq.append([(r * N + c, 1.0) for r in range(half) for c in range(half)]); rhs_eq.append(float(quads[0]))
    rows_eq.append([(r * N + c, 1.0) for r in range(half) for c in range(half, N)]); rhs_eq.append(float(quads[1]))
    rows_eq.append([(r * N + c, 1.0) for r in range(half, N) for c in range(half)]); rhs_eq.append(float(quads[2]))
    rows_eq.append([(r * N + c, 1.0) for r in range(half, N) for c in range(half, N)]); rhs_eq.append(float(quads[3]))
    rows_eq.append([(i * N + i, 1.0) for i in range(N)]); rhs_eq.append(float(diag_main))
    rows_eq.append([(i * N + (N - 1 - i), 1.0) for i in range(N)]); rhs_eq.append(float(diag_anti))

    n_eq = len(rows_eq)
    n_le = len(rows_le)
    A = lil_matrix((n_eq + n_le, var_count), dtype=float)
    lb = np.empty(n_eq + n_le, dtype=float)
    ub = np.empty(n_eq + n_le, dtype=float)
    for ri, (entries, rhs) in enumerate(zip(rows_eq, rhs_eq)):
        for ci, v in entries:
            A[ri, ci] = v
        lb[ri] = rhs; ub[ri] = rhs
    for ri, (entries, rhs) in enumerate(zip(rows_le, rhs_le)):
        for ci, v in entries:
            A[n_eq + ri, ci] = v
        lb[n_eq + ri] = -np.inf; ub[n_eq + ri] = rhs

    res = milp(
        c=np.zeros(var_count),
        integrality=np.ones(var_count),
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(A.tocsc(), lb, ub),
    )
    assert res.success, f"Ivory Mosaic MILP failed: {res.message}"
    return "".join(str(int(round(res.x[i]))) for i in range(N * N))

@register("Drift Register")
def solve_drift_register(rec):
    from collections import Counter
    d = json.loads(rec["files"]["clock-register.json"])
    gains = d["gain_options"]
    b_lo, b_hi = d["bias_bounds"]
    p_lo, p_hi = d["step_period_bounds"]
    bad_exp = d["bad_per_device"]

    cal_by_dev = defaultdict(list)
    for c in d["calibration"]:
        cal_by_dev[c["device"]].append((c["reference"], c["raw"]))

    params = {}
    for dev in sorted(cal_by_dev):
        pts = cal_by_dev[dev]
        matches = []
        for g in gains:
            for per in range(p_lo, p_hi + 1):
                cnt = Counter(raw - g * t - (t // per) for t, raw in pts)
                bias, freq = cnt.most_common(1)[0]
                if len(pts) - freq == bad_exp and b_lo <= bias <= b_hi:
                    matches.append((g, bias, per))
        assert len(matches) == 1, f"Device {dev}: matches {matches}"
        params[dev] = matches[0]

    # Invert strictly increasing f(t) = g*t + bias + t//per for each event
    ev_times = []
    for ev in d["events"]:
        g, bias, per = params[ev["device"]]
        raw = ev["raw"]
        # Approximate t: raw - bias ~= t*(g + 1/per)
        lo = (raw - bias) // (g + 1) - 10
        hi = (raw - bias) // g + 10
        while lo < hi:
            mid = (lo + hi) // 2
            if g * mid + bias + (mid // per) < raw:
                lo = mid + 1
            else:
                hi = mid
        assert g * lo + bias + (lo // per) == raw
        ev_times.append((lo, ev["id"]))

    ev_times.sort()
    ev_str = ",".join(eid for _, eid in ev_times)
    cal_str = ";".join(
        f"{dev}:{params[dev][0]},{params[dev][1]},{params[dev][2]}"
        for dev in sorted(params)
    )
    return f"{ev_str}|{cal_str}"

@register("Relative Datum")
def solve_relative_datum(rec):
    import random
    from collections import Counter
    rc = json.loads(rec["files"]["relative-control.json"])
    br = json.loads(rec["files"]["beacon-ranges.json"])
    gframe = rc["global_frame"]
    scales = rc["scales"]
    gpp = rc["genuine_per_pair"]
    ties = rc["ties"]

    # Group ties by unordered pair of frames
    pair_ties = defaultdict(list)
    for t in ties:
        pair_ties[(t["a"], t["b"])].append((t["a_local"], t["b_local"], t["id"]))
        pair_ties[(t["b"], t["a"])].append((t["b_local"], t["a_local"], t["id"]))

    lin_maps = [
        (axes, signs, sc)
        for axes in itertools.permutations([0, 1, 2])
        for signs in itertools.product((-1, 1), repeat=3)
        for sc in scales
    ]

    def apply_tf(pt, tf):
        axes, signs, sc, tr = tf
        return (
            signs[0] * sc * pt[axes[0]] + tr[0],
            signs[1] * sc * pt[axes[1]] + tr[1],
            signs[2] * sc * pt[axes[2]] + tr[2],
        )

    # BFS from global_frame (identity transform)
    tfs = {gframe: ((0, 1, 2), (1, 1, 1), 1, (0, 0, 0))}
    queue = [gframe]
    while queue:
        u = queue.pop(0)
        for (fa, fb), tlist in pair_ties.items():
            if fa != u or fb in tfs:
                continue
            gpts = [apply_tf(al, tfs[u]) for al, _, _ in tlist]
            matches = []
            for axes, signs, sc in lin_maps:
                a0, a1, a2 = axes
                s0, s1, s2 = signs
                votes = Counter()
                for (gx, gy, gz), (_, bl, _) in zip(gpts, tlist):
                    lx = s0 * sc * bl[a0]
                    ly = s1 * sc * bl[a1]
                    lz = s2 * sc * bl[a2]
                    votes[(gx - lx, gy - ly, gz - lz)] += 1
                tr, freq = votes.most_common(1)[0]
                if freq == gpp:
                    matches.append((axes, signs, sc, tr))
            assert len(matches) == 1, f"Frame {fb} from {u}: matches {len(matches)}"
            tfs[fb] = matches[0]
            queue.append(fb)
    assert len(tfs) == len(rc["frames"])

    # Identify all corrupted control tie IDs
    bad_ties = []
    for t in ties:
        ga = apply_tf(t["a_local"], tfs[t["a"]])
        gb = apply_tf(t["b_local"], tfs[t["b"]])
        if ga != gb:
            bad_ties.append(t["id"])
    bad_ties.sort()

    # Transform all stations to global frame
    st_glob = []
    for st in br["stations"]:
        gx, gy, gz = apply_tf(st["local"], tfs[st["frame"]])
        st_glob.append((st["id"], gx, gy, gz, st["squared_range"]))

    gen_req = br["genuine_ranges"]
    b_lo, b_hi = br["bounds"]

    # RANSAC with 4 stations -> 3x3 linear system for (x, y, z)
    rng = random.Random(450)
    beacon = None
    for _ in range(5000):
        samp = rng.sample(st_glob, 4)
        _, x0, y0, z0, r0 = samp[0]
        n0 = x0 * x0 + y0 * y0 + z0 * z0
        A = []
        b = []
        for _, xi, yi, zi, ri in samp[1:]:
            ni = xi * xi + yi * yi + zi * zi
            A.append([2 * (x0 - xi), 2 * (y0 - yi), 2 * (z0 - zi)])
            b.append(ri - r0 + n0 - ni)
        A_np = np.array(A, dtype=np.float64)
        if abs(np.linalg.det(A_np)) < 1e-6:
            continue
        sol = np.linalg.solve(A_np, np.array(b, dtype=np.float64))
        cx, cy, cz = (int(round(v)) for v in sol)
        if any(abs(v - c) > 1e-3 for v, c in zip(sol, (cx, cy, cz))):
            continue
        if not (b_lo <= cx <= b_hi and b_lo <= cy <= b_hi and b_lo <= cz <= b_hi):
            continue
        hits = sum(
            1 for _, gx, gy, gz, r2 in st_glob
            if (cx - gx) ** 2 + (cy - gy) ** 2 + (cz - gz) ** 2 == r2
        )
        if hits == gen_req:
            beacon = (cx, cy, cz)
            break
    assert beacon is not None, "Relative Datum: beacon RANSAC failed"
    bx, by, bz = beacon
    bad_ranges = sorted(
        sid for sid, gx, gy, gz, r2 in st_glob
        if (bx - gx) ** 2 + (by - gy) ** 2 + (bz - gz) ** 2 != r2
    )
    return f"{bx},{by},{bz}|{','.join(bad_ties)}|{','.join(bad_ranges)}"

@register("Unglossed Register")
def solve_unglossed_register(rec):
    cl = json.loads(rec["files"]["compound-lexicon.json"])
    li = json.loads(rec["files"]["long-inscription.json"])
    syms = list(cl["symbols"])
    minL = cl["minimum_lexeme_length"]
    maxL = cl["maximum_lexeme_length"]
    exs = [(e["gloss"], e["encoded"]) for e in cl["examples"]]

    # Initialize candidate sets from prefix/suffix/substring constraints
    cands = {s: None for s in syms}
    for g, enc in exs:
        s0, s1, s2 = g[0], g[1], g[2]
        p0 = {enc[:L] for L in range(minL, min(maxL, len(enc)) + 1)}
        p2 = {enc[-L:] for L in range(minL, min(maxL, len(enc)) + 1)}
        p1 = {enc[i:j] for i in range(minL, len(enc) - minL) for j in range(i + minL, min(i + maxL, len(enc) - minL) + 1)}
        for s, p in ((s0, p0), (s1, p1), (s2, p2)):
            cands[s] = p if cands[s] is None else (cands[s] & p)

    # Arc consistency propagation across all 3-symbol examples + prefix-free exclusion
    changed = True
    while changed:
        changed = False
        fixed = {s: next(iter(cs)) for s, cs in cands.items() if len(cs) == 1}
        for s, w in fixed.items():
            for s2 in syms:
                if s2 != s and len(cands[s2]) > 1:
                    new_cs = {x for x in cands[s2] if not (x.startswith(w) or w.startswith(x))}
                    if len(new_cs) < len(cands[s2]):
                        cands[s2] = new_cs
                        changed = True
        for g, enc in exs:
            s0, s1, s2 = g[0], g[1], g[2]
            ok0, ok1, ok2 = set(), set(), set()
            for w0 in cands[s0]:
                if not enc.startswith(w0):
                    continue
                rem = enc[len(w0):]
                for w2 in cands[s2]:
                    if not rem.endswith(w2):
                        continue
                    mid = rem[: len(rem) - len(w2)]
                    if mid in cands[s1]:
                        ok0.add(w0); ok1.add(mid); ok2.add(w2)
            for s, ok in ((s0, ok0), (s1, ok1), (s2, ok2)):
                if len(ok) < len(cands[s]):
                    cands[s] = ok
                    changed = True

    assert all(len(cands[s]) == 1 for s in syms), f"Unresolved symbols: { {s: cands[s] for s in syms if len(cands[s])!=1} }"
    lex = {s: next(iter(cands[s])) for s in syms}
    rev = {w: s for s, w in lex.items()}

    enc = li["encoded"]
    pos = 0
    out = []
    while pos < len(enc):
        matched = None
        for L in range(minL, maxL + 1):
            sub = enc[pos : pos + L]
            if sub in rev:
                matched = (rev[sub], L)
                break
        assert matched is not None, f"Decode failed at pos {pos}"
        out.append(matched[0])
        pos += matched[1]
    assert len(out) == li["symbol_count"]
    msg = "".join(out)
    assert (zlib.crc32(msg.encode("ascii")) & 0xffffffff) == li["crc32"]
    lex_list = ",".join(lex[s] for s in syms)
    return f"{msg}|{lex_list}"

@register("Trajectory Forge")
def solve_trajectory_forge(rec):
    d = json.loads(rec["files"]["tracks.json"])
    x0, y0 = d["anchored_position"]
    v_lo, v_hi = d["velocity_bounds"]
    a_lo, a_hi = d["acceleration_bounds"]
    frames = sorted(d["frames"], key=lambda f: f["tick"])
    ticks = [f["tick"] for f in frames]
    pt_sets = [set(tuple(p) for p in f["points"]) for f in frames]
    x_sets = [{p[0] for p in s} for s in pt_sets]
    y_sets = [{p[1] for p in s} for s in pt_sets]

    vx_ax = []
    for vx in range(v_lo, v_hi + 1):
        for ax in range(a_lo, a_hi + 1):
            if all((x0 + vx * t + ax * t * (t - 1) // 2) in x_sets[i] for i, t in enumerate(ticks)):
                vx_ax.append((vx, ax))

    vy_ay = []
    for vy in range(v_lo, v_hi + 1):
        for ay in range(a_lo, a_hi + 1):
            if all((y0 + vy * t + ay * t * (t - 1) // 2) in y_sets[i] for i, t in enumerate(ticks)):
                vy_ay.append((vy, ay))

    matches = []
    for vx, ax in vx_ax:
        for vy, ay in vy_ay:
            coords = []
            ok = True
            for i, t in enumerate(ticks):
                pt = (x0 + vx * t + ax * t * (t - 1) // 2, y0 + vy * t + ay * t * (t - 1) // 2)
                if pt not in pt_sets[i]:
                    ok = False
                    break
                coords.append(pt)
            if ok:
                matches.append((vx, vy, ax, ay, coords))
    assert len(matches) == 1, f"Trajectory Forge: got {len(matches)} matches"
    vx, vy, ax, ay, coords = matches[0]
    c_str = ";".join(f"{x},{y}" for x, y in coords)
    return f"{x0},{y0},{vx},{vy},{ax},{ay}|{c_str}"

@register("Glass Orchard: False Plates")
def solve_glass_orchard(rec):
    from PIL import Image
    card = json.loads(rec["files"]["plate-card.json"])
    fids = [np.array(c, dtype=np.uint8) for c in card["fiducial_bgr"]]
    fbytes = card["frame_bytes"]
    comb_crc = card["combined_crc32"]

    plate_frames = defaultdict(list)  # part_idx -> list of 20-char strings
    for pi in range(4):
        ref = np.array(Image.open(io.BytesIO(rec["files"][f"plate-{pi}-reference.bmp"])), dtype=np.uint8)[..., ::-1]
        exp = np.array(Image.open(io.BytesIO(rec["files"][f"plate-{pi}-exposed.bmp"])), dtype=np.uint8)[..., ::-1]
        H, W, _ = ref.shape
        pts = [
            [(int(r), int(c)) for r, c in zip(*np.where(np.all(ref == col, axis=-1)))]
            for col in fids
        ]
        found = None
        for p0 in pts[0]:
            for p1 in pts[1]:
                vrx, vcx = p1[0] - p0[0], p1[1] - p0[1]
                if not ((vrx == 0) ^ (vcx == 0)):
                    continue
                step = abs(vrx) + abs(vcx)
                if step == 0:
                    continue
                for p2 in pts[2]:
                    vry, vcy = p2[0] - p0[0], p2[1] - p0[1]
                    if not ((vry == 0) ^ (vcy == 0)):
                        continue
                    if abs(vry) + abs(vcy) != step or (vrx * vry + vcx * vcy) != 0:
                        continue
                    # Check all (x, y) in 1..15 x 1..15 in bounds
                    corners_ok = True
                    for gx in (1, 15):
                        for gy in (1, 15):
                            rr = p0[0] + gx * vrx + gy * vry
                            cc = p0[1] + gx * vcx + gy * vcy
                            if not (0 <= rr < H and 0 <= cc < W):
                                corners_ok = False
                    if not corners_ok:
                        continue
                    # Try c in 0..2 and both row-major conventions (y outer, x inner vs x outer, y inner)
                    for c_off in range(3):
                        for y_outer in (True, False):
                            bits = []
                            if y_outer:
                                coords = [(x, y) for y in range(1, 16) for x in range(1, 16)]
                            else:
                                coords = [(x, y) for x in range(1, 16) for y in range(1, 16)]
                            for x, y in coords[: fbytes * 8]:
                                rr = p0[0] + x * vrx + y * vry
                                cc = p0[1] + x * vcx + y * vcy
                                ch = (x + 2 * y + c_off) % 3
                                bits.append((int(exp[rr, cc, ch]) ^ int(ref[rr, cc, ch])) & 1)
                            raw = bytearray(fbytes)
                            for bi in range(fbytes):
                                val = 0
                                for k in range(8):
                                    val = (val << 1) | bits[bi * 8 + k]
                                raw[bi] = val
                            part, ln = raw[0], raw[1]
                            if part in (0, 1, 2) and ln == 20:
                                stored_crc = struct.unpack(">I", raw[22:26])[0]
                                if (zlib.crc32(raw[:22]) & 0xffffffff) == stored_crc:
                                    try:
                                        msg_part = raw[2:22].decode("ascii")
                                        found = (part, msg_part)
                                        break
                                    except UnicodeDecodeError:
                                        pass
                        if found:
                            break
                    if found:
                        break
                if found:
                    break
            if found:
                break
        assert found is not None, f"Glass Orchard: failed on plate {pi}"
        plate_frames[found[0]].append(found[1])

    for p0_s in plate_frames[0]:
        for p1_s in plate_frames[1]:
            for p2_s in plate_frames[2]:
                full = p0_s + p1_s + p2_s
                if (zlib.crc32(full.encode("ascii")) & 0xffffffff) == comb_crc:
                    return full
    raise RuntimeError("Glass Orchard: no combination matched combined_crc32")

@register("Projective Alphabet")
def solve_projective_alphabet(rec):
    import random
    d = json.loads(rec["files"]["observations.json"])
    p = d["p"]
    probes = d["probes"]
    target = d["target"]
    target_sha = d.get("answer_sha256")

    def eval_mobius(a, b, c, dd, x):
        if x == p:
            return p if c % p == 0 else (a * pow(c, -1, p)) % p
        den = (c * x + dd) % p
        if den == 0:
            return p
        return ((a * x + b) * pow(den, -1, p)) % p

    def row_eq(x, y):
        if x == p and y == p:
            return [0, 0, 1, 0]
        elif x == p:
            return [1, 0, (-y) % p, 0]
        elif y == p:
            return [0, 0, x % p, 1]
        else:
            return [x % p, 1, (-x * y) % p, (-y) % p]

    def nullspace_3x4(rows):
        M = [[v % p for v in r] for r in rows]
        piv_cols = []
        r_idx = 0
        for col in range(4):
            piv = None
            for r in range(r_idx, 3):
                if M[r][col] % p != 0:
                    piv = r
                    break
            if piv is None:
                continue
            M[r_idx], M[piv] = M[piv], M[r_idx]
            inv = pow(M[r_idx][col], -1, p)
            M[r_idx] = [(v * inv) % p for v in M[r_idx]]
            for r in range(3):
                if r != r_idx and M[r][col] != 0:
                    fac = M[r][col]
                    M[r] = [(M[r][c] - fac * M[r_idx][c]) % p for c in range(4)]
            piv_cols.append(col)
            r_idx += 1
        if len(piv_cols) != 3:
            return None
        free_col = [c for c in range(4) if c not in piv_cols][0]
        vec = [0] * 4
        vec[free_col] = 1
        for r, pc in enumerate(piv_cols):
            vec[pc] = (-M[r][free_col]) % p
        return vec

    rng = random.Random(471)
    mob = None
    for _ in range(500):
        samp = rng.sample(probes, 3)
        vec = nullspace_3x4([row_eq(x, y) for x, y in samp])
        if vec is None:
            continue
        a, b, c, dd = vec
        if (a * dd - b * c) % p == 0:
            continue
        bad = sum(1 for x, y in probes if eval_mobius(a, b, c, dd, x) != y)
        if bad == 9:
            mob = (a, b, c, dd)
            break
    assert mob is not None, "Projective Alphabet: RANSAC failed"
    a, b, c, dd = mob
    # Inverse of (a x + b)/(c x + d) is (d y - b)/(-c y + a)
    ia, ib, ic, id_ = dd % p, (-b) % p, (-c) % p, a % p
    out = bytes(eval_mobius(ia, ib, ic, id_, y) for y in target)
    ans = out.decode("ascii")
    if target_sha:
        assert hashlib.sha256(ans.encode("ascii")).hexdigest() == target_sha
    return ans
